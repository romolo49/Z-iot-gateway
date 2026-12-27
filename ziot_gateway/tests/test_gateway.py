"""Tests hors matériel : python -m unittest discover -s tests -v."""
import json
import struct
import unittest
from functools import reduce
from operator import xor
from pathlib import Path
import sys
import socket
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import ble_setup
import gateway
import run

class ProtocolTests(unittest.TestCase):
    def test_ble_packet(self):
        pkt = ble_setup.frame("TEST","testpass","192.168.10.10",18882,60,0x12345678,1)
        body = b"\x00\x01\x04TEST\x08testpass" + bytes([len(b"192.168.10.10:18882")])+b"192.168.10.10:18882"+bytes.fromhex("003c12345678")
        self.assertEqual(pkt[8:-2],body)
        self.assertEqual(struct.unpack(">HHH",pkt[2:8]),(len(body)+5,1,len(body)))
        self.assertEqual(pkt[-2:],bytes([reduce(xor,pkt[:-2],0),13]))
    def test_ble_invalid(self):
        with self.assertRaises(ValueError):
            ble_setup.frame("a"*33,"","192.168.10.10",18882,60)
    def test_signaling_packet_split(self):
        uid=b"123456789012"
        packet=gateway.packet(uid,1,7,b"test")
        frames,rest=gateway.frames(packet[:5],uid)
        self.assertEqual(frames,[])
        frames,rest=gateway.frames(rest+packet[5:],uid)
        self.assertEqual(frames,[(1,7,b"test")])
        self.assertEqual(rest,b"")
    def test_stun(self):
        req=bytes.fromhex("000100002112a442")+b"123456789012"
        reply=gateway.stun_reply(req,("192.168.10.50",12345))
        self.assertEqual(reply[:2],b"\x01\x01")
        self.assertEqual(reply[4:20],req[4:20])
    def test_media_config(self):
        o={"rtsp_port":8556,"rtsp_user":"ziot","rtsp_password":"example-only"}
        cfg=run.config_media(o)
        self.assertFalse(cfg["moq"])
        self.assertEqual(cfg["rtspTransports"],["tcp"])
        self.assertEqual(cfg["authInternalUsers"][1]["user"],"ziot")
    def test_audio_and_fps(self):
        o={"rtsp_port":8556,"output_fps":5,"output_resolution":"native","encoder_threads":1,"audio":True}
        cmd=run.ffmpeg_args(o,"camera.sdp")
        self.assertIn("fps=5",cmd)
        self.assertIn("aac",cmd)
        self.assertIn("libx264",cmd)
        self.assertNotIn("-an",cmd)
    def test_reuse_socket(self):
        with socket.socket() as a:
            a.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            a.bind(("127.0.0.1",0));a.listen(1)
            port=a.getsockname()[1]
            with socket.create_connection(("127.0.0.1",port)) as c:
                conn,_=a.accept()
                conn.close()
                c.recv(1)
        with socket.socket() as b:
            b.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            b.bind(("127.0.0.1",port));b.listen(1)

if __name__=="__main__":unittest.main()
