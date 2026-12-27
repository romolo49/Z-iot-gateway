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
        try:
            dev.Connect(timeout=18)
            connected = True
            end = time.monotonic()+12
            write_path = None
            while time.monotonic() < end:
                objects = self.objects()
                service_paths = {str(p) for p, obj in objects.items()
                    if SERVICE in obj and str(obj[SERVICE].get("Device", "")) == path
                    and str(obj[SERVICE].get("UUID", "")).lower() == UUID_SERVICE}
                if objects.get(path, {}).get(DEVICE, {}).get("ServicesResolved", False):
                    for p, obj in objects.items():
                        char = obj.get(CHAR, {})
                        if str(char.get("Service", "")) not in service_paths:
                            continue
                        uuid = str(char.get("UUID", "")).lower()
                        flags = list(char.get("Flags", []))
                        if uuid == UUID_WRITE and "write" in flags: write_path = str(p)
                        if uuid == UUID_NOTIFY and "notify" in flags: notify = str(p)
                    if write_path and notify: break
                self.pump(0.25)
            if not write_path or not notify:
                raise SetupError("Service GATT Z-IOT incomplet ou incompatible. Aucun parametre envoye.")
            write = self.iface(write_path, CHAR)
            notify_iface = self.iface(notify, CHAR)
            match = self.bus.add_signal_receiver(signal_changed, signal_name="PropertiesChanged",
                       dbus_interface="org.freedesktop.DBus.Properties", path=notify, bus_name=BLUEZ)
            notify_iface.StartNotify(timeout=5)
            notified = True
            self.pump(0.2)
            for i, chunk in enumerate(chunks):
                try:
                    write.WriteValue(self.dbus.Array(chunk, signature="y"),
                        self.dbus.Dictionary({"type":self.dbus.String("request")}, signature="sv"), timeout=5)
                    count += 1
                except self.dbus.DBusException:
                    if i == len(chunks)-1:
                        return {"result":"uncertain", "written":count,"total":len(chunks),
                            "message":"Derniere ecriture non confirmee. Verifier le retour du flux avant de recommencer."}
                    raise SetupError("Transmission BLE interrompue avant la fin. Verifier la camera et son mode configuration.")
                self.pump(0.15)
            self.pump(1.0)
            return {"result":"sent","written":count,"total":len(chunks),"notifications":len(notifications),
                    "message":"Parametres transmis. Attendre la reconnexion Wi-Fi et verifier le flux. Ce n'est pas une confirmation de configuration."}
        finally:
            if notified:
                try: notify_iface.StopNotify(timeout=2)
                except self.dbus.DBusException: pass
            if match is not None: match.remove()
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
        name = getattr(exc,"get_dbus_name", lambda:"")()
        print(json.dumps({"error":"Bluetooth/configuration indisponible ("+type(exc).__name__+
             (": "+name if name else "")+"). Consulter l'integration Bluetooth de Home Assistant."}))
        sys.exit(1)
