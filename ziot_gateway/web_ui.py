"""Small Home Assistant Ingress server; no public LAN management API."""
import hmac
import ipaddress
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from run import validate_options

ROOT = Path(__file__).parent
PORT = 18790
SUPERVISOR_IP = "172.30.32.2"
TOKEN = secrets.token_urlsafe(32)
LOCK = threading.Lock()
MAX_BODY = 4096
OPTIONS = {}
STATUS = Path("/tmp/ziot/status.json")
SCAN_CACHE = {}
SCAN_AT = 0.0
PENDING = False
EDITABLE = ("server_ip", "camera_ip", "camera_uid", "rtsp_password")

def suggested_ip():
    # UDP connect chooses a local route without transmitting a packet.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 9))
            addr = ipaddress.IPv4Address(sock.getsockname()[0])
            if not (addr.is_loopback or addr.is_unspecified or addr.is_link_local
                    or addr in ipaddress.IPv4Network("172.30.32.0/23")):
                return str(addr)
    except OSError:
        pass
    return ""

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def supervisor(path, data=None):
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        raise RuntimeError("API Supervisor indisponible.")
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    req = Request("http://supervisor/addons/self/" + path,
                  data=json.dumps(data).encode() if data is not None else None,
                  headers=headers)
    # No proxies or redirects: the token must only reach the local Supervisor.
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(req, timeout=8) as response:
            result = json.loads(response.read(1048576))
        if result.get("result") != "ok":
            raise ValueError()
        return result.get("data")
    except (OSError, ValueError, AttributeError):
        raise RuntimeError("Enregistrement Supervisor impossible. Utiliser l'onglet Configuration du module.") from None

def save_options(data):
    global PENDING
    if set(data) - set(EDITABLE):
        raise ValueError("Champs inconnus.")
    if any(not isinstance(value, str) for value in data.values()):
        raise ValueError("Parametres invalides.")
    current = supervisor("options/config")
    info = supervisor("info")
    raw = info.get("options") if isinstance(info,dict) else None
    if not isinstance(current, dict) or not isinstance(raw,dict):
        raise RuntimeError("Configuration Supervisor indisponible.")
    for key in EDITABLE:
        if key in data and (key != "rtsp_password" or data[key]):
            current[key] = data[key].strip() if key != "rtsp_password" else data[key]
            raw[key] = current[key]
    if len(current.get("rtsp_password", "")) > 128:
        raise ValueError("Mot de passe RTSP trop long (128 caracteres maximum).")
    # Camera IP may still be unknown before Bluetooth provisioning.
    validate_options(current, allow_missing_camera=True)
    supervisor("options", {"options": raw})
    PENDING = True
    return {"message":"Parametres enregistres dans Home Assistant. Redemarrer le module pour les appliquer."}

def can_provision():
    if PENDING:
        return False
    try:
        validate_options(OPTIONS, allow_missing_camera=True)
        return True
    except (ValueError, KeyError, TypeError, OSError):
        return False

def public_config():
    return {k: OPTIONS[k] for k in (
        "server_ip","camera_ip","camera_uid","signaling_port","rtsp_port","rtsp_user",
        "output_fps","output_resolution","encoder_threads","audio") if k in OPTIONS}

def current_status():
    try:
        status = json.loads(STATUS.read_text())
        age = time.time() - status["at"]
        state = status.get("state","waiting")
        active = bool(status.get("active")) and 0 <= age < 15
        return {"active":active, "frames":status.get("frames",0) if active else 0,
                "age":round(age,1), "state":state if active or state!="running" else "waiting",
                "message":status.get("message","")}
    except (OSError,ValueError,KeyError,TypeError):
        pass
    return {"active":False,"frames":0,"age":None,"state":"waiting","message":""}

def call_worker(req):
    # Password travels over stdin only. Worker output is deliberately metadata-only.
    try:
        result = subprocess.run([sys.executable,str(ROOT/"ble_setup.py")],
                    input=json.dumps(req),capture_output=True,text=True,timeout=85)
        data = json.loads(result.stdout)
        if not isinstance(data,dict):
            raise ValueError()
        return data
    except subprocess.TimeoutExpired:
        return {"error":"Delai Bluetooth depasse. Verifier le flux avant un nouvel envoi."}
    except (OSError,ValueError):
        return {"error":"Impossible de lancer la configuration Bluetooth."}

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, fmt, *args):
        # Do not log request data or auth information.
        pass

    def send_data(self, code, data, content_type="application/json; charset=utf-8", nonce=None):
        self.send_response(code)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        if nonce:
            self.send_header("Content-Security-Policy",
                f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; connect-src 'self'; base-uri 'none'; frame-ancestors 'self'; form-action 'none'")
        self.end_headers()
        try: self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError): pass

    def reply(self,code,obj):
        self.send_data(code,json.dumps(obj,ensure_ascii=False).encode("utf-8"))

    def trusted(self):
        if self.client_address[0] != SUPERVISOR_IP:
            self.reply(403,{"error":"Ouvrir cette interface depuis Home Assistant (Ingress)."})
            return False
        return True

    def do_GET(self):
        if not self.trusted(): return
        path = urlsplit(self.path).path
        if path in ("/",""):
            nonce = secrets.token_urlsafe(20)
            data = (ROOT/"dashboard.html").read_text().replace("__NONCE__",nonce).replace("__TOKEN__",TOKEN)
            self.send_data(200,data.encode(), "text/html; charset=utf-8",nonce)
        elif path == "/api/status":
            self.reply(200,{"config":public_config(),"stream":current_status(),"busy":LOCK.locked(),
                "suggested_ip":suggested_ip(),"can_provision":can_provision(),"pending":PENDING,
                "has_password":len(OPTIONS.get("rtsp_password",""))>=8})
        else: self.reply(404,{"error":"Page inconnue."})

    def do_POST(self):
        global SCAN_AT, SCAN_CACHE
        if not self.trusted(): return
        if not hmac.compare_digest(self.headers.get("X-Ziot-Token",""),TOKEN):
            self.reply(403,{"error":"Session expiree. Recharger la page."}); return
        path = urlsplit(self.path).path
        if path not in ("/api/scan","/api/provision","/api/configure"):
            self.reply(404,{"error":"Operation inconnue."}); return
        if self.headers.get("Content-Type","").split(";")[0] != "application/json":
            self.reply(415,{"error":"Requete JSON requise."}); return
        try:
            n = int(self.headers.get("Content-Length","0"))
            if not 0 < n <= MAX_BODY: raise ValueError()
            data = json.loads(self.rfile.read(n))
            if not isinstance(data,dict): raise ValueError()
        except (OSError,ValueError):
            self.reply(400,{"error":"Requete invalide."}); return
        if not LOCK.acquire(blocking=False):
            self.reply(409,{"error":"Une operation Bluetooth est deja en cours."}); return
        try:
            if path == "/api/configure":
                try:
                    self.reply(200,save_options(data))
                except (ValueError,RuntimeError) as exc:
                    self.reply(400,{"error":str(exc)})
                except (KeyError,TypeError):
                    self.reply(400,{"error":"Configuration incomplete; verifier les options Home Assistant."})
                return
            if path == "/api/scan":
                SCAN_CACHE = {}
                response = call_worker({"operation":"scan"})
                SCAN_CACHE = {d["address"].upper():d for d in response.get("devices",[])}
                SCAN_AT = time.monotonic()
            else:
                if not can_provision():
                    self.reply(400,{"error":"Enregistrer la configuration puis redemarrer le module avant l'appairage."}); return
                mac = data.get("address")
                ssid = data.get("ssid")
                pw = data.get("password")
                offset = data.get("offset")
                expected_uid = OPTIONS["camera_uid"]
                if (not isinstance(mac,str) or not re.fullmatch(r"(?:[\da-fA-F]{2}:){5}[\da-fA-F]{2}",mac)
                    or not isinstance(ssid,str) or not 1<=len(ssid.encode("utf-8"))<=32
                    or not isinstance(pw,str) or len(pw.encode("utf-8"))>64
                    or type(offset) is not int or not -720<=offset<=840
                    or data.get("confirm") is not True):
                    self.reply(400,{"error":"Parametres invalides ou confirmation manquante."}); return
                target = SCAN_CACHE.get(mac.upper())
                if time.monotonic()-SCAN_AT>300 or not target or target["uid"]!=expected_uid:
                    self.reply(400,{"error":"Relancer la recherche et selectionner la camera configuree dans le module."}); return
                # Server settings come only from the existing HA configuration.
                response = call_worker({"operation":"provision","address":mac,"uid":expected_uid,
                           "ssid":ssid,"password":pw,"offset":offset,"host":OPTIONS["server_ip"],
                           "port":OPTIONS["signaling_port"]})
                SCAN_CACHE = {}
            self.reply(400 if "error" in response else 200,response)
        finally:
            LOCK.release()

def main():
    global OPTIONS
    try:
        OPTIONS = json.loads(Path("/data/options.json").read_text())
    except (OSError,ValueError):
        OPTIONS = {}
    for k,v in (("output_fps",5),("output_resolution","native"),("encoder_threads",1)):
        OPTIONS.setdefault(k,v)
    # Host networking is required for the existing gateway. Restrict HTTP by
    # actual peer address, not forwarding headers that a LAN client can spoof.
    server = ThreadingHTTPServer(("0.0.0.0",PORT),Handler)
    print(f"Interface Ingress Z-IOT active sur le port {PORT} (Supervisor uniquement).",flush=True)
    server.serve_forever()

if __name__=="__main__":
    try: main()
    except Exception as exc:
        print("Interface Ingress indisponible:",type(exc).__name__,flush=True)
        sys.exit(1)
