"""HA add-on supervisor. Retains V0.3 receiver, publishes FFmpeg RTSP."""
import ipaddress
import json
import os
import queue
import re
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

def log(*a): print(*a, flush=True)

def validate_options(o, *, allow_missing_camera=False):
    o = dict(o)
    for k in ("server_ip", "camera_ip"):
        if k == "camera_ip" and allow_missing_camera and not o.get(k):
            continue
        try:
            ip = ipaddress.IPv4Address(o.get(k, ""))
        except (ValueError, TypeError):
            raise ValueError(f"{k}: renseigner une adresse IPv4.")
        if ip.is_unspecified or ip.is_loopback or ip.is_multicast or ip.is_link_local:
            raise ValueError(f"{k}: renseigner une adresse IPv4 locale utilisable.")
        o[k] = str(ip)
    # Check that the selected address actually belongs to the HA host.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind((o["server_ip"], 0))
    except OSError:
        raise ValueError("server_ip: adresse absente du serveur Home Assistant. Corriger la configuration.") from None
    if o.get("camera_ip") == o["server_ip"]:
        raise ValueError("camera_ip doit etre differente de server_ip.")
    if not isinstance(o.get("camera_uid"), str) or not re.fullmatch(r"[0-9]{12}", o["camera_uid"]) or o["camera_uid"] == "000000000000":
        raise ValueError("camera_uid: 12 chiffres attendus")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,32}", o["rtsp_user"]) or o["rtsp_user"] == "any":
        raise ValueError("rtsp_user: lettres/chiffres/._- (pas 'any')")
    if len(o["rtsp_password"]) < 8:
        raise ValueError("Definir rtsp_password (8 caracteres minimum) dans Configuration avant de demarrer.")
    keys = ("signaling_port","stun_port","rtp_port","local_video_port","local_audio_port","rtsp_port")
    ports = [o[k] for k in keys]
    if any(type(n) is not int for n in ports):
        raise ValueError("Ports entiers requis.")
    if any(not 1024 <= n <= 65534 for n in ports) or len(set(ports)) != len(ports):
        raise ValueError("Ports distincts entre 1024 et 65534 requis.")
    # FFmpeg allocates the next adjacent port for RTCP.
    occupied = ports + [o["local_video_port"]+1, o["local_audio_port"]+1]
    if 18790 in occupied:
        raise ValueError("Port 18790 reserve a Ingress.")
    if len(set(occupied)) != len(occupied):
        raise ValueError("Conflit entre ports RTP et RTCP adjacents.")
    o.setdefault("output_fps", 5)
    o.setdefault("output_resolution", "native")
    o.setdefault("encoder_threads", 1)
    if not isinstance(o["output_fps"], int) or not 0 <= o["output_fps"] <= 30:
        raise ValueError("output_fps: 0 (natif) ou 1 a 30")
    if o["output_resolution"] not in ("native", "640x480", "320x240"):
        raise ValueError("output_resolution invalide")
    if not isinstance(o["encoder_threads"], int) or not 1 <= o["encoder_threads"] <= 4:
        raise ValueError("encoder_threads: 1 a 4")
    return o

def options():
    return validate_options(json.loads(Path("/data/options.json").read_text()))

def config_media(o):
    return {
        "logLevel":"info",
        "rtsp":True, "rtspAddress":f":{o['rtsp_port']}", "rtspTransports":["tcp"],
        "rtmp":False,"hls":False,"webrtc":False,"srt":False,"moq":False,"api":False,
        "metrics":False,"pprof":False,"playback":False,"ui":False,
        "authMethod":"internal",
        "authInternalUsers":[
            {"user":"any","pass":"","ips":["127.0.0.1","::1"],
             "permissions":[{"action":"publish","path":"ziot"}]},
            {"user":o["rtsp_user"],"pass":o["rtsp_password"],"ips":[],
             "permissions":[{"action":"read","path":"ziot"}]}
        ],
        "paths":{"ziot":{"source":"publisher"}}
    }

def ffmpeg_args(o, sdp):
    fps = o.get("output_fps", 5)
    resolution = o.get("output_resolution", "native")
    filters = []
    if fps:
        filters.append(f"fps={fps}")
    if resolution != "native":
        w, h = resolution.split("x")
        filters.append(f"scale=w='min(iw,{w})':h='min(ih,{h})':force_original_aspect_ratio=decrease:force_divisible_by=2:flags=fast_bilinear")
    args = [
        "ffmpeg","-nostdin","-hide_banner","-loglevel","warning","-nostats",
        "-progress","pipe:1","-filter_threads","1","-protocol_whitelist","file,udp,rtp",
        "-fflags","+genpts+discardcorrupt","-analyzeduration","3000000",
        "-probesize","1500000","-f","sdp","-i",str(sdp),
        "-map","0:v:0"
    ]
    if filters:
        args += ["-vf", ",".join(filters)]
    args += [
        "-c:v","libx264","-preset","ultrafast",
        "-tune","zerolatency","-pix_fmt","yuv420p",
        "-threads:v",str(o.get("encoder_threads",1)),"-g",str(2*fps if fps else 20)
    ]
    if o["audio"]:
        args += ["-map","0:a:0?","-c:a","aac","-b:a","32k","-ac","1","-ar","8000"]
    else:
        args += ["-an"]
    args += ["-f","rtsp","-rtsp_transport","tcp",f"rtsp://127.0.0.1:{o['rtsp_port']}/ziot"]
    return args

def gateway_args(o, sdp):
    args = [sys.executable,"-u","/opt/ziot/gateway.py","--server",o["server_ip"],
            "--camera",o["camera_ip"],"--uid",o["camera_uid"],
            "--tcp-port",str(o["signaling_port"]),"--stun-port",str(o["stun_port"]),
            "--rtp-port",str(o["rtp_port"]),"--video-port",str(o["local_video_port"]),
            "--audio-port",str(o["local_audio_port"]),"--sdp",str(sdp)]
    if o["ack_status"]: args.append("--ack-status")
    return args

def terminate(p):
    if p and p.poll() is None:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill(); p.wait()

STOP=False
def on_signal(*_):
    global STOP
    STOP=True

def publish_status(active=False, frames=0, state="waiting", message=""):
    try:
        path=Path("/tmp/ziot/status.json")
        tmp=path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"active":active,"frames":frames,"at":time.time(),
                                   "state":state,"message":message}))
        tmp.replace(path)
    except OSError:
        pass

def run_gateway(o):
    temp=Path("/tmp/ziot")
    sdp=temp/"camera.sdp"
    sdp.unlink(missing_ok=True)
    cfg=temp/"mediamtx.yml"
    cfg.write_text(json.dumps(config_media(o),indent=2))
    cfg.chmod(0o600)
    media=gate=ff=None
    publish_status(state="starting")

    try:
        log("=== Z-IOT Gateway Home Assistant V1.0.3 ===")
        log("Projet initie par Romuald HAMARD - passerelle independante")
        log("Video:", o["output_fps"] or "native", "fps;", o["output_resolution"], "; encodeur threads:", o["encoder_threads"], "; audio:", o["audio"])
        log("Camera:",o["camera_ip"],"; serveur:",o["server_ip"])
        log(f"RTSP : rtsp://{o['rtsp_user']}:***@{o['server_ip']}:{o['rtsp_port']}/ziot")
        media=subprocess.Popen(["/usr/local/bin/mediamtx",str(cfg)])
        deadline=time.monotonic()+15
        while not STOP:
            if media.poll() is not None: raise RuntimeError("MediaMTX a quitte: verifier le port et les logs.")
            try:
                with socket.create_connection(("127.0.0.1",o["rtsp_port"]),timeout=0.5): break
            except OSError:
                if time.monotonic()>deadline: raise RuntimeError("MediaMTX ne repond pas.")
                time.sleep(0.5)
        if STOP: return
        gate=subprocess.Popen(gateway_args(o,sdp))
        deadline=time.monotonic()+15
        while not STOP and not sdp.exists():
            if gate.poll() is not None: raise RuntimeError("Passerelle arretee au demarrage.")
            if time.monotonic()>deadline: raise RuntimeError("SDP absent.")
            time.sleep(0.25)
        if not o["audio"]:
            # Prevent FFmpeg from waiting for audio during SDP probing.
            text=sdp.read_text()
            sdp.write_text(text.split("m=audio ",1)[0])
        while not STOP:
            if media.poll() is not None or gate.poll() is not None:
                raise RuntimeError("Passerelle ou serveur RTSP arrete.")
            publish_status(False)
            log("Demarrage du transcodage FFmpeg (attente video)...")
            ff=subprocess.Popen(ffmpeg_args(o,sdp),stdout=subprocess.PIPE,text=True,bufsize=1)
            events=queue.Queue()
            def progress(proc, q):
                for line in proc.stdout:
                    if line.startswith("frame="):
                        try: q.put(int(line.split("=",1)[1]))
                        except ValueError: pass
            threading.Thread(target=progress,args=(ff,events),daemon=True).start()
            last_progress=time.monotonic()
            last_frame=0
            next_log=last_progress
            next_status=last_progress
            while not STOP and ff.poll() is None:
                if gate.poll() is not None or media.poll() is not None:
                    raise RuntimeError("Processus de service arrete.")
                try:
                    value=events.get(timeout=1)
                    if value>last_frame:
                        last_frame=value
                        last_progress=time.monotonic()
                        if last_progress>=next_status:
                            publish_status(True,last_frame,state="running")
                            next_status=last_progress+3
                        if last_progress>=next_log:
                            log("RTSP actif; images transcodees :",last_frame)
                            next_log=last_progress+15
                except queue.Empty: pass
                if time.monotonic()-last_progress>35:
                    log("Aucune nouvelle image depuis 35 s; relance FFmpeg.")
                    terminate(ff)
            publish_status(False)
            if not STOP:
                log("FFmpeg arrete; nouvel essai dans 3 secondes.")
                time.sleep(3)
    finally:
        publish_status(False)
        for proc in (ff,gate,media): terminate(proc)

def main():
    signal.signal(signal.SIGTERM,on_signal)
    signal.signal(signal.SIGINT,on_signal)
    os.umask(0o077)
    Path("/tmp/ziot").mkdir(exist_ok=True)
    publish_status(state="starting")
    web = subprocess.Popen([sys.executable,"-u","/opt/ziot/web_ui.py"])
    try:
        try:
            o=options()
        except (ValueError, KeyError, TypeError, OSError) as exc:
            message = str(exc) if type(exc) is ValueError else "Configuration incomplete. Verifier les options Home Assistant."
            publish_status(state="setup",message=message)
            log("Configuration requise:",message)
        else:
            try:
                run_gateway(o)
            except Exception:
                # The child processes report their diagnostics in the addon log.
                message="Passerelle indisponible. Verifier les IP, les ports et le journal, puis redemarrer le module."
                log("ERREUR:",message)
                publish_status(state="error",message=message)
        # Keep Ingress available even if the gateway cannot start.
        while not STOP:
            if web.poll() is not None:
                raise RuntimeError("Interface Ingress arretee. Verifier le port 18790.")
            time.sleep(0.5)
    finally:
        terminate(web)

if __name__=="__main__":
    try: main()
    except Exception as e:
        log("ERREUR:",e)
        sys.exit(1)
