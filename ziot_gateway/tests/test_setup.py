"""Regression tests for the first-run UI, without HA or camera hardware."""
import json
import http.client
import threading
import sys
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import run
import web_ui

def config(**kwargs):
    result = dict(server_ip="192.168.10.10",camera_ip="",camera_uid="123456789012",
                  rtsp_user="ziot",rtsp_password="test-only",signaling_port=18882,
                  stun_port=18883,rtp_port=18884,local_video_port=15004,
                  local_audio_port=15006,rtsp_port=8556,audio=True,ack_status=False)
    result.update(kwargs)
    return result

class SetupTests(unittest.TestCase):
    def setUp(self):
        web_ui.PENDING=False
    def tearDown(self):
        web_ui.PENDING=False

    @patch("run.socket.socket")
    def test_partial_configuration(self, sock):
        self.assertEqual(run.validate_options(config(),allow_missing_camera=True)["camera_ip"],"")
        with self.assertRaisesRegex(ValueError,"camera_ip"):
            run.validate_options(config())

    @patch("run.socket.socket")
    def test_server_must_be_local(self,sock):
        sock.return_value.__enter__.return_value.bind.side_effect=OSError(99,"not available")
        with self.assertRaisesRegex(ValueError,"adresse absente"):
            run.validate_options(config(camera_ip="192.168.10.50"))

    @patch("run.socket.socket")
    def test_unconfigured_uid_and_password(self,sock):
        for args in ({"camera_uid":"000000000000"},{"rtsp_password":""}):
            with self.assertRaises(ValueError):
                run.validate_options(config(camera_ip="192.168.10.50",**args))

    @patch("run.socket.socket")
    def test_ingress_reserved_rtcp(self,sock):
        with self.assertRaisesRegex(ValueError,"18790"):
            run.validate_options(config(camera_ip="192.168.10.50",local_audio_port=18789))

    @patch("run.socket.socket")
    @patch("web_ui.supervisor")
    def test_save_uses_self_options_and_preserves_password(self,api,sock):
        api.side_effect=[config(),{"options":config()},{}]
        result=web_ui.save_options({"server_ip":"192.168.10.11","camera_uid":"123456789012","rtsp_password":""})
        self.assertIn("Redemarrer",result["message"])
        self.assertTrue(web_ui.PENDING)
        self.assertFalse(web_ui.can_provision())
        path,payload=api.call_args.args
        self.assertEqual(path,"options")
        self.assertEqual(payload["options"]["rtsp_password"],"test-only")
        self.assertEqual(payload["options"]["server_ip"],"192.168.10.11")
        self.assertTrue(payload["options"]["audio"])

    @patch("run.socket.socket")
    @patch("web_ui.supervisor")
    def test_preserve_secret_reference(self,api,sock):
        api.side_effect=[config(),{"options":config(rtsp_password="!secret rtsp_pw")},{}]
        web_ui.save_options({"server_ip":"192.168.10.11","rtsp_password":""})
        self.assertEqual(api.call_args.args[1]["options"]["rtsp_password"],"!secret rtsp_pw")

    @patch("web_ui.supervisor")
    def test_reject_unknown_fields(self,api):
        with self.assertRaises(ValueError): web_ui.save_options({"ack_status":True})
        api.assert_not_called()

    @patch("run.socket.socket")
    @patch("web_ui.supervisor")
    def test_failed_save_does_not_mark_pending(self,api,sock):
        api.side_effect=[config(),{"options":config()},RuntimeError("failed")]
        with self.assertRaises(RuntimeError): web_ui.save_options({"camera_uid":"123456789012"})
        self.assertFalse(web_ui.PENDING)

    def test_status_omits_password(self):
        with patch.object(web_ui,"OPTIONS",config()):
            self.assertNotIn("rtsp_password",web_ui.public_config())

    def test_invalid_configuration_keeps_web_running(self):
        web=MagicMock()
        web.poll.return_value=None
        def stop(_):
            run.STOP=True
        with patch.object(run,"STOP",False), patch("run.signal.signal"), patch("run.os.umask"), \
             patch("run.Path"), patch("run.publish_status") as status, \
             patch("run.subprocess.Popen",return_value=web) as popen, \
             patch("run.options",side_effect=ValueError("configuration incomplete")), \
             patch("run.run_gateway") as gateway, patch("run.time.sleep",side_effect=stop), \
             patch("run.terminate") as terminate:
            run.main()
            popen.assert_called_once()
            self.assertIn("web_ui.py",popen.call_args.args[0][-1])
            gateway.assert_not_called()
            status.assert_any_call(state="setup",message="configuration incomplete")
            terminate.assert_called_once_with(web)

    def test_gateway_failure_keeps_web_running(self):
        web=MagicMock();web.poll.return_value=None
        def stop(_): run.STOP=True
        with patch.object(run,"STOP",False), patch("run.signal.signal"), patch("run.os.umask"), \
             patch("run.Path"), patch("run.publish_status") as status, \
             patch("run.subprocess.Popen",return_value=web), patch("run.options",return_value=config()), \
             patch("run.run_gateway",side_effect=RuntimeError("port conflict")), \
             patch("run.time.sleep",side_effect=stop), patch("run.terminate") as terminate:
            run.main()
            self.assertEqual(status.call_args.kwargs["state"],"error")
            terminate.assert_called_once_with(web)

class HttpTests(unittest.TestCase):
    def setUp(self):
        self.server = web_ui.ThreadingHTTPServer(("127.0.0.1",0),web_ui.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
    def request(self,method,path,body=None,token=None):
        headers={"Content-Type":"application/json"}
        if token is not None: headers["X-Ziot-Token"]=token
        with __import__("contextlib").closing(http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=3)) as c:
            c.request(method,path,body=body,headers=headers)
            r=c.getresponse()
            return r.status,r.read()
    def test_ingress_source_restriction(self):
        status,_=self.request("GET","/")
        self.assertEqual(status,403)
    def test_first_run_page_and_csrf(self):
        with patch.object(web_ui,"SUPERVISOR_IP","127.0.0.1"), patch.object(web_ui,"OPTIONS",config(rtsp_password="")):
            status,page=self.request("GET","/")
            self.assertEqual(status,200)
            self.assertIn(b'id="settings"',page)
            self.assertNotIn(b'__TOKEN__',page)
            status,body=self.request("GET","/api/status")
            self.assertEqual(status,200)
            result=json.loads(body)
            self.assertFalse(result["has_password"])
            self.assertNotIn("rtsp_password",result["config"])
            status,_=self.request("POST","/api/configure",body="{}")
            self.assertEqual(status,403)
