"""Regression tests for BlueZ GATT matching (no physical Bluetooth required)."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import ble_setup as b

DEVICE="/org/bluez/hci0/dev_00_11_22_33_44_55"
SERVICE=DEVICE+"/service0010"
WRITE=SERVICE+"/char0011"
NOTIFY=SERVICE+"/char0012"

def objects(flags=("write","write-without-response"),notify=("notify","read"),resolved=True):
    return {
        DEVICE:{b.DEVICE:{"Connected":True,"ServicesResolved":resolved}},
        SERVICE:{b.SERVICE:{"Device":DEVICE,"UUID":b.UUID_SERVICE}},
        WRITE:{b.CHAR:{"Service":SERVICE,"UUID":b.UUID_WRITE,"Flags":list(flags),"Value":b"SECRET"}},
        NOTIFY:{b.CHAR:{"Service":SERVICE,"UUID":b.UUID_NOTIFY,"Flags":list(notify)}},
    }

class GattTests(unittest.TestCase):
    def test_dual_mode_preserves_request(self):
        target,linked,resolved,detail=b.gatt_snapshot(objects(),DEVICE)
        self.assertEqual(target,(WRITE,NOTIFY,"request"))
        self.assertTrue(linked and resolved)
        self.assertNotIn("SECRET",detail)
    def test_command_only(self):
        self.assertEqual(b.gatt_snapshot(objects(flags=("write-without-response",)),DEVICE)[0],(WRITE,NOTIFY,"command"))
    def test_parent_fallback(self):
        obs=objects()
        del obs[SERVICE][b.SERVICE]["Device"]
        del obs[WRITE][b.CHAR]["Service"]
        del obs[NOTIFY][b.CHAR]["Service"]
        self.assertEqual(b.gatt_snapshot(obs,DEVICE)[0],(WRITE,NOTIFY,"request"))
    def test_mismatched_explicit_parent_rejected(self):
        obs=objects()
        obs[SERVICE][b.SERVICE]["Device"]="/org/bluez/hci1/dev_other"
        self.assertIsNone(b.gatt_snapshot(obs,DEVICE)[0])
    def test_other_device_rejected(self):
        obs=objects()
        self.assertIsNone(b.gatt_snapshot(obs,"/org/bluez/hci1/dev_other")[0])
    def test_no_write_no_target(self):
        self.assertIsNone(b.gatt_snapshot(objects(flags=("read",)),DEVICE)[0])
    def test_indication_supported(self):
        self.assertEqual(b.gatt_snapshot(objects(notify=("indicate",)),DEVICE)[0],(WRITE,NOTIFY,"request"))
    def test_unresolved_metadata(self):
        target,linked,resolved,detail=b.gatt_snapshot(objects(resolved=False),DEVICE)
        self.assertIsNotNone(target)
        self.assertTrue(linked)
        self.assertFalse(resolved)
        self.assertIn("services resolus=False",detail)
    def test_duplicate_characteristic_rejected(self):
        obs=objects()
        obs[SERVICE+"/char0013"]=obs[WRITE]
        self.assertIsNone(b.gatt_snapshot(obs,DEVICE)[0])
    def test_unknown_service_rejected(self):
        obs=objects()
        obs[SERVICE][b.SERVICE]["UUID"]="00001800-0000-1000-8000-00805f9b34fb"
        self.assertIsNone(b.gatt_snapshot(obs,DEVICE)[0])
    def test_disconnected_indicated(self):
        obs=objects()
        obs[DEVICE][b.DEVICE]["Connected"]=False
        self.assertFalse(b.gatt_snapshot(obs,DEVICE)[1])
