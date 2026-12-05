import tempfile
import unittest
from pathlib import Path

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

    def test_rejects_past_reminder(self):
        with self.assertRaises(ValueError):
            self.store.create("Просрочено", "2000-01-01T00:00:00")


if __name__ == "__main__":
    unittest.main()
