import json
import unittest
from unittest.mock import patch

from tools.tsu_schedule import find_tsu_group, find_tsu_groups, get_tsu_groups, get_tsu_schedule


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class TsuScheduleTest(unittest.TestCase):
    @patch("tools.tsu_schedule.urlopen")
    def test_returns_only_real_lessons(self, mocked_urlopen):
        mocked_urlopen.return_value = FakeResponse({
            "grid": [{
                "date": "2026-12-07",
                "lessons": [
                    {"type": "EMPTY", "starts": 6300, "ends": 12000},
                    {
                        "type": "LESSON",
                        "lessonNumber": 1,
                        "title": "Профессиональный английский язык",
                        "lessonType": "SEMINAR",
                        "starts": 6300,
                        "ends": 12000,
                        "groups": [{"name": "042402 (1)"}],
                        "professor": {"fullName": "Артамонова Лидия Викторовна"},
                        "audience": {"shortName": "218 (2)"},
                        "building": {"name": "2 корпус"},
                    },
                ],
            }],
        })

        result = get_tsu_schedule(
            group_id="group-id",
            date_from="2026-12-07",
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(
            result[0]["options"][0]["title"],
            "Профессиональный английский язык",
        )
        self.assertEqual(result[0]["starts"], "09:45")
        self.assertEqual(result[0]["options"][0]["groups"], ["042402 (1)"])
        mocked_urlopen.assert_called_once()

    def test_rejects_reversed_date_range(self):
        with self.assertRaises(ValueError):
            get_tsu_schedule(
                date_from="2026-12-08",
                date_to="2026-12-07",
            )

    @patch("tools.tsu_schedule.urlopen")
    def test_finds_groups_by_faculty_name(self, mocked_urlopen):
        mocked_urlopen.side_effect = [
            FakeResponse([
                {
                    "id": "math-id",
                    "name": "Механико-математический факультет",
                },
            ]),
            FakeResponse([
                {
                    "id": "group-id",
                    "name": "972401",
                    "facultyId": "math-id",
                    "isSubgroup": False,
                },
            ]),
        ]

        result = get_tsu_groups(
            faculty_name="Механико-математический факультет"
        )

        self.assertEqual(result[0]["name"], "972401")
        self.assertEqual(mocked_urlopen.call_count, 2)

    @patch("tools.tsu_schedule.urlopen")
    def test_finds_group_without_faculty(self, mocked_urlopen):
        mocked_urlopen.side_effect = [
            FakeResponse([
                {"id": "math-id", "name": "Механико-математический факультет"},
            ]),
            FakeResponse([
                {"id": "group-id", "name": "042402", "facultyId": "math-id"},
            ]),
        ]

        result = find_tsu_groups("042402")

        self.assertEqual(result[0]["faculty_name"], "Механико-математический факультет")

    @patch("tools.tsu_schedule.urlopen")
    def test_finds_group_by_faculty_course_and_number(self, mocked_urlopen):
        mocked_urlopen.side_effect = [
            FakeResponse([
                {"id": "faculty-id", "name": "Высшая ИТ школа"},
            ]),
            FakeResponse([
                    {"id": "group-id", "name": "972301", "facultyId": "faculty-id"},
            ]),
            FakeResponse([
                {"id": "faculty-id", "name": "Высшая ИТ школа"},
            ]),
        ]

        result = find_tsu_group("Высшая ИТ школа", 4, 1)

        self.assertEqual(result[0]["name"], "972301")


if __name__ == "__main__":
    unittest.main()
