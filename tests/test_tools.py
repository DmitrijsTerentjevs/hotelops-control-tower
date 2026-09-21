import json
import tempfile
import unittest
from pathlib import Path

from src.config import HOTEL_POLICIES_PATH, ROOM_CONTEXT_PATH
from src.tools import DataFileError, get_room_context, lookup_policy


class TestLookupPolicy(unittest.TestCase):
    def test_known_topic_returns_real_data(self):
        result = lookup_policy("maintenance_escalation")
        self.assertTrue(result["found"])
        self.assertEqual(result["policy_id"], "OPS-MNT-01")
        self.assertIn("30 minutes", result["rule"])

    def test_unknown_topic_returns_not_found_without_fabricating(self):
        result = lookup_policy("this_policy_does_not_exist")
        self.assertEqual(
            result,
            {
                "policy_topic": "this_policy_does_not_exist",
                "found": False,
                "policy_id": None,
                "rule": None,
            },
        )

    def test_missing_data_file_raises_clear_error(self):
        missing_path = Path(tempfile.gettempdir()) / "hotelops_test_does_not_exist.json"
        with self.assertRaises(DataFileError):
            lookup_policy("maintenance_escalation", policies_path=missing_path)

    def test_malformed_data_file_raises_clear_error(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            f.write("{not valid json")
            bad_path = Path(f.name)
        try:
            with self.assertRaises(DataFileError):
                lookup_policy("maintenance_escalation", policies_path=bad_path)
        finally:
            bad_path.unlink()

    def test_real_data_file_exists_and_loads(self):
        self.assertTrue(HOTEL_POLICIES_PATH.exists())
        with open(HOTEL_POLICIES_PATH) as f:
            data = json.load(f)
        self.assertIn("compensation", data)


class TestGetRoomContext(unittest.TestCase):
    def test_known_room_returns_real_data(self):
        result = get_room_context("312")
        self.assertTrue(result["found"])
        self.assertTrue(result["occupied"])
        self.assertEqual(result["maintenance_ticket"], "MNT-1042")
        self.assertEqual(result["maintenance_status"], "assigned")

    def test_unknown_room_returns_not_found_without_fabricating(self):
        result = get_room_context("999")
        self.assertEqual(
            result,
            {
                "room_number": "999",
                "found": False,
                "occupied": None,
                "maintenance_ticket": None,
                "maintenance_status": None,
                "next_arrival": None,
            },
        )

    def test_room_with_null_maintenance_fields_passes_through_as_null(self):
        result = get_room_context("418")
        self.assertTrue(result["found"])
        self.assertIsNone(result["maintenance_ticket"])
        self.assertIsNone(result["maintenance_status"])

    def test_missing_data_file_raises_clear_error(self):
        missing_path = Path(tempfile.gettempdir()) / "hotelops_test_rooms_does_not_exist.json"
        with self.assertRaises(DataFileError):
            get_room_context("312", room_context_path=missing_path)

    def test_real_data_file_exists_and_loads(self):
        self.assertTrue(ROOM_CONTEXT_PATH.exists())
        with open(ROOM_CONTEXT_PATH) as f:
            data = json.load(f)
        self.assertIn("312", data)
        self.assertIn("418", data)


if __name__ == "__main__":
    unittest.main()
