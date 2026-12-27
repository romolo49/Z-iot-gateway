"""Bluetooth connection retries and diagnostic redaction, without hardware."""
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import ble_setup as b

class DBusError(Exception):
    def __init__(self,name="org.bluez.Error.Failed",message="le-connection-abort-by-local"):
        self.name,self.message=name,message
    def get_dbus_name(self): return self.name
    def get_dbus_message(self): return self.message

ADAPTER="/org/bluez/hci0"
DEVICE=ADAPTER+"/dev_00_11_22_33_44_55"
MAC="00:11:22:33:44:55"
UID="123456789012"
SERVICE=DEVICE+"/service0010"
WRITE=SERVICE+"/char0011"
NOTIFY=SERVICE+"/char0012"

def make_blue():
    blue=b.BlueZ.__new__(b.BlueZ)
    blue.dbus=MagicMock()
    blue.dbus.DBusException=DBusError
    blue.pump=MagicMock()
    blue.objects=MagicMock(return_value={DEVICE:{b.DEVICE:{"Adapter":ADAPTER,"Connected":False}},ADAPTER:{b.ADAPTER:{}}})
    blue.iface=MagicMock()
    return blue

class ConnectionTests(unittest.TestCase):
    def test_reason_redacted(self):
        exc=DBusError(message="le-connection-abort-by-local WiFiPassword=do-not-show")
        self.assertIn("le-connection-abort-by-local",b.dbus_reason(exc))
        self.assertNotIn("do-not-show",b.dbus_reason(exc))
        self.assertEqual(b.dbus_reason(DBusError(message="arbitrary secret")),"org.bluez.Error.Failed")

    def test_retry_owns_discovery(self):
        blue=make_blue()
        dev=MagicMock()
        dev.Connect.side_effect=[DBusError(),None]
        blue.connect_camera(DEVICE,dev)
        self.assertEqual(dev.Connect.call_count,2)
        blue.iface.assert_called_once_with(ADAPTER,b.ADAPTER)
        adapter=blue.iface.return_value
        adapter.StartDiscovery.assert_called_once()
        adapter.StopDiscovery.assert_called_once()

    def test_retry_failure_reports_stage(self):
        blue=make_blue();dev=MagicMock()
        dev.Connect.side_effect=DBusError()
        with self.assertRaisesRegex(b.SetupError,"Connexion BLE impossible \\(2 essais\\)"):
            blue.connect_camera(DEVICE,dev)
        blue.iface.return_value.StopDiscovery.assert_called_once()

    def test_busy_connection_is_not_retried(self):
        blue=make_blue();dev=MagicMock()
        dev.Connect.side_effect=DBusError("org.bluez.Error.InProgress","in progress")
        with self.assertRaisesRegex(b.SetupError,"Connexion BLE"):
            blue.connect_camera(DEVICE,dev)
        self.assertEqual(dev.Connect.call_count,1)
        blue.iface.assert_not_called()

    def test_notification_failure_prevents_writes(self):
        blue=make_blue(); blue.bus=MagicMock()
        blue.scan=MagicMock(return_value=[{"address":MAC,"uid":UID,"connected":False,"path":DEVICE}])
        blue.connect_camera=MagicMock()
        blue.objects.return_value={
            DEVICE:{b.DEVICE:{"Connected":True,"ServicesResolved":True}},
            SERVICE:{b.SERVICE:{"Device":DEVICE,"UUID":b.UUID_SERVICE}},
            WRITE:{b.CHAR:{"Service":SERVICE,"UUID":b.UUID_WRITE,"Flags":["write"]}},
            NOTIFY:{b.CHAR:{"Service":SERVICE,"UUID":b.UUID_NOTIFY,"Flags":["notify"]}},
        }
        dev,write,notify=MagicMock(),MagicMock(),MagicMock()
        blue.iface.side_effect=lambda path,iface: {DEVICE:dev,WRITE:write,NOTIFY:notify}[path]
        notify.StartNotify.side_effect=DBusError(message="not permitted")
        with self.assertRaisesRegex(b.SetupError,"Activation des notifications GATT"):
            blue.send(MAC,UID,b"fake packet")
        write.WriteValue.assert_not_called()
        dev.Disconnect.assert_called_once()
