"""One-shot setup of a user-selected Z-IOT camera via the host BlueZ D-Bus."""
import ipaddress
import json
import re
import secrets
import struct
import sys
import time
from functools import reduce
from operator import xor

BLUEZ = "org.bluez"
ADAPTER = BLUEZ + ".Adapter1"
DEVICE = BLUEZ + ".Device1"
SERVICE = BLUEZ + ".GattService1"
CHAR = BLUEZ + ".GattCharacteristic1"
UUID_SERVICE = "36000001-0001-0002-0003-010203040506"
UUID_WRITE = "36000002-0001-0002-0003-010203040506"
UUID_NOTIFY = "36000003-0001-0002-0003-010203040506"

class SetupError(Exception):
    pass

def frame(ssid, password, host, port, offset, registration=None, sequence=1):
    """Documented provisioning command only. Does not reset or flash."""
    values = (ssid.encode("utf-8"), password.encode("utf-8"),
              f"{ipaddress.IPv4Address(host)}:{port}".encode("ascii"))
    if not 1 <= len(values[0]) <= 32 or len(values[1]) > 64 or len(values[2]) > 128:
        raise ValueError("SSID (1-32 octets), mot de passe (64 max), serveur (128 max).")
    if type(port) is not int or not 1 <= port <= 65535 or type(offset) is not int or not -720 <= offset <= 840:
        raise ValueError("Port ou fuseau invalide.")
    if registration is None:
        registration = 1 + secrets.randbelow(0xffffffff)
    body = b"\x00\x01" + b"".join(bytes([len(v)]) + v for v in values)
    body += struct.pack(">hI", offset, registration)
    msg = b"\x86\x86" + struct.pack(">HHH", len(body)+5, sequence, len(body)) + body
    return msg + bytes([reduce(xor, msg, 0), 13])

def validate_target(mac, uid):
    if not re.fullmatch(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", mac):
        raise ValueError("Adresse Bluetooth invalide.")
    if not re.fullmatch(r"[0-9]{12}", uid):
        raise ValueError("Identifiant camera invalide.")

def gatt_snapshot(objects, device_path):
    """Match only the selected peripheral and its documented GATT UUIDs.

    BlueZ exports remote services below the device object path. Use this
    hierarchy when an optional parent property is absent, never when it
    explicitly names a different object.
    """
    dev = objects.get(device_path, {}).get(DEVICE, {})
    services = {}
    for p, obj in objects.items():
        path = str(p)
        service = obj.get(SERVICE)
        if service is None or not path.startswith(device_path + "/"):
            continue
        parent = str(service.get("Device", ""))
        if parent and parent != device_path:
            continue
        services[path] = str(service.get("UUID", "")).lower()
    chars = []
    writes, notifications = [], []
    for p, obj in objects.items():
        path = str(p)
        char = obj.get(CHAR)
        if char is None or not path.startswith(device_path + "/"):
            continue
        parent = str(char.get("Service", "")) or path.rsplit("/", 1)[0]
        if parent not in services or not path.startswith(parent + "/"):
            continue
        uuid = str(char.get("UUID", "")).lower()
        flags = {str(f).lower() for f in char.get("Flags", [])}
        chars.append((uuid, sorted(flags)))
        if services[parent] != UUID_SERVICE:
            continue
        if uuid == UUID_WRITE:
            if "write" in flags:
                writes.append((path, "request"))
            elif "write-without-response" in flags:
                writes.append((path, "command"))
        if uuid == UUID_NOTIFY and flags.intersection({"notify","indicate"}):
            notifications.append(path)
    # Refuse ambiguous duplicate characteristics rather than guessing.
    target = (writes[0][0], notifications[0], writes[0][1]) if len(writes)==1 and len(notifications)==1 and writes[0][0].rsplit("/",1)[0]==notifications[0].rsplit("/",1)[0] else None
    # Only UUIDs/flags associated with the selected device; never characteristic values.
    def safe_uuid(value):
        return value if re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",value) else "UUID inconnu"
    known_flags = {"read","write","write-without-response","notify","indicate","encrypt-read","encrypt-write","encrypt-authenticated-write","encrypt-authenticated-read","authenticated-signed-writes","reliable-write","broadcast","writable-auxiliaries"}
    detail = "connecte=" + str(bool(dev.get("Connected"))) + ", services resolus=" + str(bool(dev.get("ServicesResolved")))
    detail += "; services: " + (", ".join(safe_uuid(v) for v in list(services.values())[:12]) or "aucun")
    detail += "; caracteristiques: " + (", ".join(safe_uuid(u)+" ["+"/".join(f for f in flags if f in known_flags)+"]" for u,flags in chars[:20]) or "aucune")
    return target, bool(dev.get("Connected")), bool(dev.get("ServicesResolved")), detail

def dbus_reason(exc):
    """Expose known machine-readable BlueZ reasons, never raw D-Bus messages."""
    name = str(getattr(exc,"get_dbus_name",lambda:"")() or "")
    message = str(getattr(exc,"get_dbus_message",lambda:"")() or "").lower()
    if not re.fullmatch(r"org\.(?:bluez|freedesktop\.DBus)\.Error\.[A-Za-z0-9_]+",name):
        name = "Erreur D-Bus"
    markers = ("le-connection-abort-by-local","le-connection-failed-to-be-established",
               "le-connection-abort-by-remote","br-connection-profile-unavailable",
               "connection refused","connection timed out","connection timeout",
               "connection terminated","not connected","already connected",
               "operation already in progress","in progress","not permitted",
               "not authorized","not supported","not ready","input/output error",
               "no reply","failed to initiate","software caused connection abort",
               "resource temporarily unavailable","insufficient authentication",
               "insufficient encryption","attribute not found","unlikely error",
               "no route to host","device or resource busy")
    reason = next((marker for marker in markers if marker in message),"")
    # ATT error codes are allowed only as fixed-form hexadecimal status values.
    if not reason:
        match=re.search(r"(?<![a-z0-9])0x[0-9a-f]{2}(?![a-z0-9])",message)
        reason=match.group(0) if match else ""
    return name + (" : "+reason if reason else "")

class BlueZ:
    def __init__(self):
        # Imports are deferred so tests and the web interface do not require radio access.
        import dbus
        from dbus.mainloop.glib import DBusGMainLoop
        from gi.repository import GLib
        DBusGMainLoop(set_as_default=True)
        self.dbus = dbus
        self.context = GLib.MainContext.default()
        self.bus = dbus.SystemBus(private=True)
        self.manager = self.iface("/", "org.freedesktop.DBus.ObjectManager")

    def iface(self, path, interface):
        return self.dbus.Interface(self.bus.get_object(BLUEZ, path), interface)

    def objects(self):
        return self.manager.GetManagedObjects(timeout=5)

    def pump(self, delay):
        end = time.monotonic() + delay
        while time.monotonic() < end:
            while self.context.pending():
                self.context.iteration(False)
            time.sleep(min(0.03, max(0, end-time.monotonic())))

    def scan(self, seconds=7):
        objects = self.objects()
        adapters = [str(p) for p, obj in objects.items()
                    if ADAPTER in obj and obj[ADAPTER].get("Powered", False)]
        if not adapters:
            raise SetupError("Aucun adaptateur Bluetooth actif. Verifier l'integration Bluetooth de HA.")
        running = []
        try:
            for path in adapters:
                adapter = self.iface(path, ADAPTER)
                try:
                    adapter.SetDiscoveryFilter(self.dbus.Dictionary(
                        {"Transport": self.dbus.String("le")}, signature="sv"), timeout=5)
                    adapter.StartDiscovery(timeout=5)
                    running.append(adapter)
                except self.dbus.DBusException:
                    continue
            if not running:
                raise SetupError("Impossible de lancer la recherche BLE. Verifier BlueZ et les autorisations.")
            self.pump(seconds)
            found = []
            for p, obj in self.objects().items():
                dev = obj.get(DEVICE, {})
                name = str(dev.get("Name", ""))
                if not re.fullmatch(r"ZIOTA_[0-9]{12}", name):
                    continue
                found.append({"name": name, "uid": name[6:], "address": str(dev.get("Address", "")),
                              "rssi": int(dev["RSSI"]) if "RSSI" in dev else None,
                              "path": str(p), "connected": bool(dev.get("Connected", False))})
            found.sort(key=lambda d: d["rssi"] if d["rssi"] is not None else -999, reverse=True)
            return found
        finally:
            # Release only discovery sessions opened by this D-Bus connection.
            for adapter in running:
                try: adapter.StopDiscovery(timeout=3)
                except self.dbus.DBusException: pass

    def connect_camera(self, path, dev):
        """Retry only a failed connection, before any GATT write.

        The retry holds a dedicated discovery session on the peripheral's
        adapter. No global scanning/power changes, pairing, or cache deletion.
        """
        objects = self.objects()
        if objects.get(path,{}).get(DEVICE,{}).get("Connected"):
            raise SetupError("Camera deja connectee. Fermer l'application qui utilise le Bluetooth.")
        try:
            dev.Connect(timeout=15)
            return
        except self.dbus.DBusException as exc:
            first = dbus_reason(exc)
            if exc.get_dbus_name() not in ("org.bluez.Error.Failed","org.bluez.Error.ConnectionAttemptFailed"):
                raise SetupError("Connexion BLE : "+first+". Aucun parametre envoye.") from None
        self.pump(0.7)
        objects = self.objects()
        state = objects.get(path,{}).get(DEVICE,{})
        if not state or state.get("Connected"):
            raise SetupError("Connexion BLE : "+first+". Etat de connexion modifie ; aucun parametre envoye.") 
        adapter_path = str(state.get("Adapter","")) or path.rsplit("/",1)[0]
        if adapter_path != path.rsplit("/",1)[0] or ADAPTER not in objects.get(adapter_path,{}):
            raise SetupError("Connexion BLE : "+first+". Adaptateur non identifie ; aucun parametre envoye.")
        adapter = self.iface(adapter_path,ADAPTER)
        started = False
        try:
            try:
                adapter.SetDiscoveryFilter(self.dbus.Dictionary({"Transport":self.dbus.String("le")},signature="sv"),timeout=3)
                adapter.StartDiscovery(timeout=3)
                started = True
                self.pump(0.7)
            except self.dbus.DBusException as exc:
                raise SetupError("Connexion BLE : "+first+". Relance de recherche : "+dbus_reason(exc)+". Aucun parametre envoye.") from None
            if self.objects().get(path,{}).get(DEVICE,{}).get("Connected"):
                raise SetupError("Connexion BLE : camera deja connectee avant la relance ; aucun parametre envoye.")
            try:
                dev.Connect(timeout=15)
            except self.dbus.DBusException as exc:
                raise SetupError("Connexion BLE impossible (2 essais) : "+first+" / "+dbus_reason(exc)+". Aucun parametre envoye.") from None
        finally:
            if started:
                try: adapter.StopDiscovery(timeout=3)
                except self.dbus.DBusException: pass

    def send(self, mac, uid, payload):
        validate_target(mac, uid)
        found = [d for d in self.scan(5) if d["address"].upper() == mac.upper() and d["uid"] == uid]
        if not found:
            raise SetupError("Camera non trouvee. Activer son mode configuration et recommencer.")
        selected = found[0]
        if selected["connected"]:
            raise SetupError("Camera deja connectee en Bluetooth. Fermer Open ZIOT/nRF Connect et recommencer.")
        path = selected["path"]
        dev = self.iface(path, DEVICE)
        connected = False
        notify = None
        notified = False
        count = 0
        chunks = [payload[n:n+20] for n in range(0, len(payload), 20)]
        notifications = []
        def signal_changed(interface, changed, invalidated):
            if interface == CHAR and "Value" in changed:
                # The protocol does not document a definitive success status.
                # Count notifications; never expose their contents.
                notifications.append(1)
        match = None
        phase = "Connexion BLE"
        try:
            self.connect_camera(path,dev)
            connected = True
            phase = "Decouverte GATT"
            end = time.monotonic()+22
            target = None
            previous = None
            stable_since = None
            detail = "Aucun objet GATT."
            while time.monotonic() < end:
                candidate, linked, resolved, detail = gatt_snapshot(self.objects(),path)
                if candidate and linked:
                    if candidate != previous:
                        previous, stable_since = candidate, time.monotonic()
                    # Some BlueZ versions expose complete GATT objects before
                    # ServicesResolved changes. Accept only an exact, stable
                    # match on the connected camera, never on a different device.
                    if resolved or time.monotonic()-stable_since >= 3:
                        target = candidate
                        break
                else:
                    previous, stable_since = None, None
                self.pump(0.35)
            if not target:
                raise SetupError("Service GATT Z-IOT incomplet ou incompatible. Aucun parametre envoye. Diagnostic : "+detail)
            write_path, notify, write_type = target
            phase = "Ouverture des caracteristiques GATT"
            write = self.iface(write_path, CHAR)
            notify_iface = self.iface(notify, CHAR)
            match = self.bus.add_signal_receiver(signal_changed, signal_name="PropertiesChanged",
                       dbus_interface="org.freedesktop.DBus.Properties", path=notify, bus_name=BLUEZ)
            phase = "Activation des notifications GATT"
            notify_iface.StartNotify(timeout=5)
            notified = True
            self.pump(0.2)
            phase = "Ecriture GATT"
            for i, chunk in enumerate(chunks):
                try:
                    write.WriteValue(self.dbus.Array(chunk, signature="y"),
                        self.dbus.Dictionary({"type":self.dbus.String(write_type)}, signature="sv"), timeout=5)
                    count += 1
                except self.dbus.DBusException as exc:
                    name = dbus_reason(exc)
                    if i == len(chunks)-1:
                        return {"result":"uncertain", "written":count,"total":len(chunks),
                            "message":"Derniere ecriture non confirmee ("+name+"). Verifier le retour du flux avant de recommencer."}
                    raise SetupError(f"Transmission BLE interrompue au bloc {i+1}/{len(chunks)} ({name}, mode {write_type}). Verifier la camera et son mode configuration.")
                self.pump(0.15)
            self.pump(1.0)
            return {"result":"sent","written":count,"total":len(chunks),"notifications":len(notifications),
                    "message":"Parametres transmis (mode "+write_type+"). Attendre la reconnexion Wi-Fi et verifier le flux. Ce n'est pas une confirmation de configuration."}
        except self.dbus.DBusException as exc:
            suffix = "Aucun parametre envoye." if count == 0 else f"{count}/{len(chunks)} blocs acceptes. Verifier le flux avant de recommencer."
            raise SetupError(phase+" : "+dbus_reason(exc)+". "+suffix) from None
        finally:
            if notified:
                try: notify_iface.StopNotify(timeout=2)
                except self.dbus.DBusException: pass
            if match is not None:
                try: match.remove()
                except self.dbus.DBusException: pass
            if connected:
                try: dev.Disconnect(timeout=3)
                except self.dbus.DBusException: pass

def main():
    request = json.load(sys.stdin)
    # Construct and validate the frame before connecting.
    if request["operation"] == "provision":
        payload = frame(request["ssid"],request["password"],request["host"],request["port"],request["offset"])
        validate_target(request["address"],request["uid"])
    blue = BlueZ()
    try:
        if request["operation"] == "scan":
            return {"devices":[{k:v for k,v in d.items() if k != "path"} for d in blue.scan()]}
        if request["operation"] == "provision":
            return blue.send(request["address"],request["uid"],payload)
        raise ValueError("Operation inconnue.")
    finally:
        blue.bus.close()

if __name__ == "__main__":
    try:
        print(json.dumps(main()))
    except SetupError as exc:
        print(json.dumps({"error":str(exc)}))
        sys.exit(1)
    except Exception as exc:
        # Never log SSID/password, bytes, full D-Bus exception or traceback.
        name = dbus_reason(exc) if hasattr(exc,"get_dbus_name") else ""
        print(json.dumps({"error":"Bluetooth/configuration indisponible ("+type(exc).__name__+
             (": "+name if name else "")+"). Consulter l'integration Bluetooth de Home Assistant."}))
        sys.exit(1)
