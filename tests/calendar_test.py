import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tools.calendar import CalendarStore, delete_calendar_event


class CalendarStoreTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = CalendarStore(Path(self.temp_dir.name) / "calendar.db")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_create_filter_and_delete_event(self):
        event = self.store.create(
            "Защита проекта",
            "2099-12-07T15:00:00",
            "2099-12-07T16:30:00",
            "Показать работу ассистента",
        )

        events = self.store.get_all("2099-12-07")
        self.assertEqual(events[0]["id"], event["id"])
        self.assertEqual(events[0]["title"], "Защита проекта")
        self.assertEqual(
            self.store.delete(event["id"])["status"],
            "deleted",
        )
        self.assertEqual(self.store.get_all(), [])

    def test_rejects_reversed_time_range(self):
        with self.assertRaises(ValueError):
            self.store.create(
                "Некорректное событие",
                "2099-12-07T16:00:00",
                "2099-12-07T15:00:00",
            )

    def test_offset_event_uses_local_calendar_date(self):
        local_start = datetime(2099, 12, 7, 1, 0).astimezone()
        local_end = local_start + timedelta(hours=1)
        event = self.store.create(
            "Событие после полуночи",
            local_start.astimezone(timezone.utc).isoformat(),
            local_end.astimezone(timezone.utc).isoformat(),
        )

        self.assertEqual(event["start_at"], "2099-12-07T01:00:00")
        self.assertEqual(self.store.get_all("2099-12-07")[0]["id"], event["id"])

    def test_calendar_delete_accepts_compatibility_alias(self):
        event = self.store.create(
            "Удаляемое событие",
            "2099-12-07T15:00:00",
            "2099-12-07T16:00:00",
        )

        original_store = __import__("tools.calendar", fromlist=["_store"])._store
        try:
            import tools.calendar as calendar_module
            calendar_module._store = self.store
            self.assertEqual(
                delete_calendar_event(reminder_id=event["id"])["status"],
                "deleted",
            )
        finally:
            calendar_module._store = original_store


if __name__ == "__main__":
    unittest.main()
