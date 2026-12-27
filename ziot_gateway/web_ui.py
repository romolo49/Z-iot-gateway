"""Small Home Assistant Ingress server; no public LAN management API."""
import hmac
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

def public_config():
    return {k: OPTIONS[k] for k in (
        "server_ip","camera_ip","camera_uid","signaling_port","rtsp_port","rtsp_user",
        "output_fps","output_resolution","encoder_threads","audio") if k in OPTIONS}

def current_status():
    try:
        status = json.loads(STATUS.read_text())
        age = time.time() - status["at"]
        if age < 15 and age >= 0:
            return {"active":bool(status.get("active")), "frames":status.get("frames",0),
                    "age":round(age,1)}
    except (OSError,ValueError,KeyError,TypeError):
        pass
    return {"active":False,"frames":0,"age":None}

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
            self.reply(200,{"config":public_config(),"stream":current_status(),"busy":LOCK.locked()})
        else: self.reply(404,{"error":"Page inconnue."})

    def do_POST(self):
        global SCAN_AT, SCAN_CACHE
        if not self.trusted(): return
        if not hmac.compare_digest(self.headers.get("X-Ziot-Token",""),TOKEN):
            self.reply(403,{"error":"Session expiree. Recharger la page."}); return
        path = urlsplit(self.path).path
        if path not in ("/api/scan","/api/provision"):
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
            if path == "/api/scan":
                SCAN_CACHE = {}
                response = call_worker({"operation":"scan"})
                SCAN_CACHE = {d["address"].upper():d for d in response.get("devices",[])}
                SCAN_AT = time.monotonic()
            else:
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
    OPTIONS = json.loads(Path("/data/options.json").read_text())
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
