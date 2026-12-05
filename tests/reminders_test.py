import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from tools.reminders import ReminderStore


class ReminderStoreTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = ReminderStore(Path(self.temp_dir.name) / "reminders.db")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_create_list_and_delete(self):
        reminder = self.store.create(
            "Отправить отчёт",
            "2099-12-06T18:30:00",
        )

        self.assertEqual(self.store.get_all()[0]["id"], reminder["id"])
        self.assertEqual(
            self.store.delete(reminder["id"])["status"],
            "deleted",
        )
        self.assertEqual(self.store.get_all(), [])

    def test_accepts_future_reminder_with_utc_offset(self):
        now = datetime(2099, 12, 6, 18)
        local_time = now + timedelta(minutes=5)
        utc_time = local_time.astimezone(timezone.utc)

        with patch("tools.reminders.datetime", wraps=datetime) as clock:
            clock.now.return_value = now
            reminder = self.store.create("Через пять минут", utc_time.isoformat())

        self.assertEqual(reminder["remind_at"], local_time.isoformat())

    def test_takes_due_reminder_once(self):
        reminder = self.store.create("Пора", "2099-12-06T18:30:00")

        with patch("tools.reminders.datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2099, 12, 6, 18, 30)
            self.assertEqual([row["id"] for row in self.store.take_due()], [reminder["id"]])
            self.assertEqual(self.store.take_due(), [])

    def test_rejects_past_reminder(self):
        with self.assertRaises(ValueError):
            self.store.create("Просрочено", "2000-01-01T00:00:00")


if __name__ == "__main__":
    unittest.main()
