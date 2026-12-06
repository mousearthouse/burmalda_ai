import json
from datetime import date as date_type, datetime, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import re


TSU_FACULTIES_URL = "https://intime.tsu.ru/api/web/v1/faculties"
TSU_SCHEDULE_URL = "https://intime.tsu.ru/api/web/v1/schedule/group"
SCHEDULE_DAY_START_HOUR = 8
MAX_SCHEDULE_DAYS = 3
MAX_SCHEDULE_LESSONS = 50

WEEKDAYS = {
    "понедельник": 0,
    "вторник": 1,
    "среду": 2,
    "среда": 2,
    "четверг": 3,
    "пятницу": 4,
    "пятница": 4,
    "субботу": 5,
    "суббота": 5,
    "воскресенье": 6,
}

def resolve_next_weekday_hint(user_message: str) -> str | None:
    message = user_message.casefold()
    weekday_pattern = "|".join(WEEKDAYS)

    match = re.search(
        rf"(?:следующ\w*\s+({weekday_pattern})|"
        rf"({weekday_pattern})\s+следующ)",
        message,
    )

    if not match:
        return None

    weekday_name = match.group(1) or match.group(2)
    today = date_type.today()

    days_until = (WEEKDAYS[weekday_name] - today.weekday()) % 7
    days_until = days_until or 7

    return (today + timedelta(days=days_until)).isoformat()

def _validate_date(value: str) -> str:
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError as error:
        raise ValueError("Date must use YYYY-MM-DD format") from error

    return value


def _format_time(seconds: int) -> str:
    schedule_start = datetime.combine(
        date_type.today(),
        datetime.min.time(),
    ) + timedelta(hours=SCHEDULE_DAY_START_HOUR, seconds=seconds)
    return schedule_start.strftime("%H:%M")


def _format_lesson(day: str, lesson: dict) -> dict:
    audience = lesson.get("audience") or {}
    building = lesson.get("building") or {}
    professor = lesson.get("professor") or {}
    groups = lesson.get("groups") or []

    return {
        "date": day,
        "lesson_number": lesson.get("lessonNumber"),
        "starts": _format_time(lesson["starts"]),
        "ends": _format_time(lesson["ends"]),
        "option": {
            "title": lesson.get("title"),
            "lesson_type": lesson.get("lessonType"),
            "teacher": professor.get("fullName"),
            "room": audience.get("shortName") or audience.get("name"),
            "building": building.get("name"),
            "groups": [group.get("name") for group in groups if group.get("name")],
        },
    }


def _request_json(url: str) -> dict | list:
    request = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "burmalda-ai/1.0",
        },
        method="GET",
    )

    try:
        with urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"TSU API HTTP error {error.code}: {details}") from error
    except URLError as error:
        raise RuntimeError(f"Cannot connect to TSU API: {error.reason}") from error
    except json.JSONDecodeError as error:
        raise RuntimeError("TSU API returned invalid JSON") from error


def get_tsu_faculties(query: str | None = None) -> list[dict]:
    payload = _request_json(TSU_FACULTIES_URL)
    faculties = [
        {
            "id": faculty["id"],
            "name": faculty["name"],
        }
        for faculty in payload
    ]

    if query:
        search = query.casefold()
        faculties = [
            faculty
            for faculty in faculties
            if search in faculty["name"].casefold()
        ]

    return faculties


def get_tsu_groups(
    faculty_name: str | None = None,
    faculty_id: str | None = None,
) -> list[dict]:
    if not faculty_id:
        if not faculty_name:
            raise ValueError("Provide faculty_name or faculty_id")

        search = faculty_name.casefold()
        matches = [
            faculty
            for faculty in get_tsu_faculties()
            if search in faculty["name"].casefold()
        ]

        if not matches:
            raise ValueError(f"Faculty not found: {faculty_name}")
        if len(matches) > 1:
            names = ", ".join(faculty["name"] for faculty in matches)
            raise ValueError(f"Several faculties matched: {names}")

        faculty_id = matches[0]["id"]

    payload = _request_json(f"{TSU_FACULTIES_URL}/{faculty_id}/groups")
    return [
        {
            "id": group["id"],
            "name": group["name"],
            "is_subgroup": group.get("isSubgroup", False),
            "faculty_id": group.get("facultyId", faculty_id),
        }
        for group in payload
    ]


def find_tsu_groups(group_name: str) -> list[dict]:
    group_name = group_name.strip().casefold()
    if not group_name:
        raise ValueError("Group name is required")

    matches = []
    for faculty in get_tsu_faculties():
        groups = get_tsu_groups(faculty_id=faculty["id"])
        for group in groups:
            if group["name"].casefold() == group_name:
                matches.append({
                    **group,
                    "faculty_name": faculty["name"],
                })

    if not matches:
        raise ValueError(f"Group not found: {group_name}")

    return matches


def find_tsu_group(
    faculty_name: str,
    course: int,
    group_number: int,
) -> list[dict]:
    if course < 1 or group_number < 1:
        raise ValueError("course and group_number must be positive")

    groups = get_tsu_groups(faculty_name=faculty_name)
    current_date = date_type.today()
    academic_year_start = current_date.year
    if current_date.month < 9:
        academic_year_start -= 1

    admission_year = academic_year_start - course + 1
    suffix = f"{admission_year % 100:02d}{group_number:02d}"
    matches = [
        group
        for group in groups
        if group["name"].casefold().endswith(suffix.casefold())
    ]

    if not matches:
        raise ValueError(
            f"Group not found for faculty={faculty_name}, "
            f"course={course}, group={group_number}"
        )

    faculty_id = matches[0]["faculty_id"]
    faculty = next(
        faculty
        for faculty in get_tsu_faculties()
        if faculty["id"] == faculty_id
    )

    return [
        {
            **group,
            "faculty_name": faculty["name"],
            "course": course,
            "group_number": group_number,
        }
        for group in matches
    ]


def get_tsu_schedule(
    group_id: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> list[dict]:
    if not group_id:
        raise ValueError("group_id is required")

    today = date_type.today().isoformat()
    date_from = _validate_date(date_from or today)
    date_to = _validate_date(date_to or date_from)

    if date_to < date_from:
        raise ValueError("date_to must not be earlier than date_from")

    date_range = (
        datetime.strptime(date_to, "%Y-%m-%d")
        - datetime.strptime(date_from, "%Y-%m-%d")
    ).days + 1
    if date_range > MAX_SCHEDULE_DAYS:
        raise ValueError(
            "Schedule requests are limited to 3 days. "
            "Please narrow the date range."
        )

    query = urlencode({
        "dateFrom": date_from,
        "dateTo": date_to,
        "id": group_id,
    })
    payload = _request_json(f"{TSU_SCHEDULE_URL}?{query}")

    raw_lessons = []
    for day in payload.get("grid", []):
        for lesson in day.get("lessons", []):
            if lesson.get("type") != "LESSON":
                continue

            raw_lessons.append(_format_lesson(day["date"], lesson))

    if len(raw_lessons) > MAX_SCHEDULE_LESSONS:
        raise ValueError(
            "Schedule result is too large. Please request fewer days."
        )

    grouped = {}
    for lesson in raw_lessons:
        key = (
            lesson["date"],
            lesson["lesson_number"],
            lesson["starts"],
            lesson["ends"],
        )
        slot = grouped.setdefault(
            key,
            {
                "date": lesson["date"],
                "lesson_number": lesson["lesson_number"],
                "starts": lesson["starts"],
                "ends": lesson["ends"],
                "options": [],
            },
        )
        slot["options"].append(lesson["option"])

    result = list(grouped.values())
    for slot in result:
        slot["options_count"] = len(slot["options"])

    return result
