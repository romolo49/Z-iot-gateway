#!/usr/bin/env python3
"""Z-IOT Gateway: local signaling and RTP forwarding.
Projet initie et valide par Romuald HAMARD."""
import argparse
import socket
import struct
import select
import time
from functools import reduce
from operator import xor
from pathlib import Path

def u16(n): return struct.pack(">H", n)
def checksum(data): return reduce(xor, data, 0)

def packet(uid, cmd, seq, body=b""):
    data = b"\x86\x86" + struct.pack(">HHHH", cmd, len(uid)+len(body), seq, len(uid)) + uid + body
    return data + bytes([checksum(data), 13])

def frames(buf, uid):
    out = []
    while len(buf) >= 10:
        if buf[:2] != b"\x86\x86":
            buf = buf[1:]
            continue
        cmd, length, seq, uidlen = struct.unpack(">HHHH", buf[2:10])
        if uidlen > length or length > 8192:
            buf = buf[2:]
            continue
        total = 12 + length
        if len(buf) < total:
            break
        f, buf = buf[:total], buf[total:]
        if f[-1] == 13 and checksum(f[:-2]) == f[-2] and f[10:10+uidlen] == uid:
            out.append((cmd, seq, f[10+uidlen:-2]))
    return out, buf

def stun_reply(data, addr):
    if len(data) < 20 or data[:2] != b"\x00\x01": return None
    ip = socket.inet_aton(addr[0]); port = addr[1]
    attrs = struct.pack(">HHBBH4s", 1, 8, 0, 1, port, ip)
    cookie = b"\x21\x12\xa4\x42"
    if data[4:8] == cookie:
        xip = bytes(a ^ b for a,b in zip(ip,cookie))
        attrs += struct.pack(">HHBBH4s", 0x20, 8, 0, 1, port ^ 0x2112, xip)
    return b"\x01\x01" + u16(len(attrs)) + data[4:20] + attrs

def udp_socket(ip, port=0):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if hasattr(s, "ioctl"):
        try: s.ioctl(0x9800000C, False)  # SIO_UDP_CONNRESET (Windows)
        except (OSError, ValueError): pass
    s.bind((ip, port))
    return s

def sdp_text(video, audio):
    return ("v=0\n"
            "o=- 0 0 IN IP4 127.0.0.1\n"
            "s=Z-IOT A9 - local\n"
            "c=IN IP4 127.0.0.1\n"
            "t=0 0\n"
            f"m=video {video} RTP/AVP 26\n"
            "a=rtpmap:26 JPEG/90000\n"
            f"m=audio {audio} RTP/AVP 0\n"
            "a=rtpmap:0 PCMU/8000/1\n")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--server", required=True)
    p.add_argument("--camera", required=True)
    p.add_argument("--uid", required=True)
    p.add_argument("--tcp-port", type=int, default=18882)
    p.add_argument("--stun-port", type=int, default=18883)
    p.add_argument("--rtp-port", type=int, default=18884)
    p.add_argument("--video-port", type=int, default=5004)
    p.add_argument("--audio-port", type=int, default=5006)
    p.add_argument("--sdp", default=str(Path(__file__).with_name("camera.sdp")))
    p.add_argument("--ack-status", action="store_true", help="Experimental: acknowledge status reports")
    args = p.parse_args()
    uid = args.uid.encode("ascii")
    def log(*a): print(*a, flush=True)
    def padded(n): return args.server.encode("ascii").ljust(n,b"\x00")
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # Permit immediate restart after a previous TCP session entered TIME_WAIT.
    # This does not allow two active listeners to share the same port.
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        server.bind((args.server,args.tcp_port))
        server.listen(5)
    except OSError as exc:
        server.close()
        log(f"Impossible d'ecouter sur {args.server}:{args.tcp_port} (TCP): {exc}")
        raise
    stun = udp_socket(args.server,args.stun_port)
    rtp = udp_socket(args.server,args.rtp_port)
    relay = udp_socket("127.0.0.1")
    Path(args.sdp).write_text(sdp_text(args.video_port,args.audio_port), encoding="ascii")
    client = None; buf = b""; outseq = 0
    logged = False; start_at = None; heartbeat = 0.; last_rtp = 0.; last_request = 0.
    counts = {0:0,26:0}; last_stats = time.monotonic()
    def close_client():
        nonlocal client, buf, logged, start_at
        if client:
            try: client.close()
            except OSError: pass
        client = None; buf = b""; logged = False; start_at = None
    def send(cmd, body=b""):
        nonlocal outseq
        if client is None: return False
        outseq = (outseq+1)&65535
        try:
            client.sendall(packet(uid,cmd,outseq,body))
            log(f"TX 0x{cmd:04X}")
            return True
        except OSError as e:
            log("TCP interrompu :",e)
            close_client()
            return False
    def start_stream():
        nonlocal last_request
        last_request = time.monotonic()
        if send(0x9003,padded(20)+u16(args.rtp_port)):
            send(0x8005)
    log("=== Z-IOT Gateway - moteur local V1.0.3 ===")
    log("Serveur :",args.server,"; camera :",args.camera)
    log("TCP/STUN/RTP :",args.tcp_port,args.stun_port,args.rtp_port)
    log("Relais local : video",args.video_port,"audio",args.audio_port)
    log("SDP :",args.sdp)
    log("En attente de la camera...")
    try:
        while True:
            readable,_,_ = select.select([server,stun,rtp]+([client] if client else []),[],[],0.25)
            for sock in readable:
                if sock is server:
                    c, addr = server.accept()
                    if addr[0] != args.camera:
                        c.close(); continue
                    close_client()
                    client=c; client.settimeout(2)
                    outseq=0; last_rtp=0.; log("Camera connectee :",addr)
                elif sock in (stun,rtp):
                    try: data,addr=sock.recvfrom(65535)
                    except OSError as e:
                        log("UDP ignore :",e); continue
                    if addr[0]!=args.camera: continue
                    if sock is stun:
                        response=stun_reply(data,addr)
                        if response:
                            try: stun.sendto(response,addr); log("STUN OK :",addr)
                            except OSError as e: log("STUN envoi ignore :",e)
                    elif len(data)>=12 and data[0]>>6==2:
                        pt=data[1]&127
                        if pt in counts:
                            counts[pt]+=1; last_rtp=time.monotonic()
                            dest=args.video_port if pt==26 else args.audio_port
                            try: relay.sendto(data,("127.0.0.1",dest))
                            except OSError: pass
                elif sock is client:
                    try: data=client.recv(65535)
                    except OSError as e: log("TCP reception :",e); data=b""
                    if not data:
                        close_client(); log("Camera deconnectee; attente reconnexion"); continue
                    buf+=data
                    received,buf=frames(buf,uid)
                    for cmd,seq,body in received:
                        if not client: break
                        log(f"RX 0x{cmd:04X}, seq={seq}, taille={len(body)}")
                        if cmd==1:
                            log("Firmware :",body[:32].split(b"\x00")[0].decode("ascii","replace"))
                            response=u16(seq)+padded(20)+b"\x00\x00"+u16(args.rtp_port)+padded(32)+u16(args.stun_port)
                            if send(0x8000,response) and not logged:
                                logged=True; heartbeat=time.monotonic(); start_at=heartbeat+1
                        elif cmd==0x21: send(0x8021,struct.pack(">I",int(time.time())))
                        elif cmd==2: send(0x8002)
                        elif args.ack_status and cmd in (3,0x1601):
                            send(0x8001,u16(seq)+u16(cmd)+b"\x00")
                        else: log("Corps :",body.hex(" "))
            now=time.monotonic()
            if client and logged:
                if start_at and now>=start_at:
                    start_at=None; start_stream()
                elif not start_at and last_request and now-max(last_request,last_rtp)>8:
                    log("Pas de RTP recent; nouvelle demande de flux"); start_stream()
                if client and now-heartbeat>=10:
                    send(0x8002); heartbeat=now
            if now-last_stats>=5:
                log("RTP cumules : video",counts[26],"audio",counts[0])
                last_stats=now
    except KeyboardInterrupt:
        log("Arret demande")
    finally:
        close_client()
        for s in (server,stun,rtp,relay): s.close()

if __name__=="__main__": main()
