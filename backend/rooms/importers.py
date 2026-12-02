import csv
import re
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction

from rooms.models import Building, Lesson, Room

TZ = ZoneInfo(settings.TIME_ZONE)
DATE_FORMAT = "%d.%m.%Y"

# Служебные/небронируемые занятия, которые не должны попадать в поиск аудиторий.
EXCLUDED_SUBJECT_MARKERS = ("военная подготовка", "физическая культура")
EXCLUDED_ROOMS = {
    ("Кафедры", "."),
    ("Кафедры", "317"),
    ("Кафедры", "919"),
    ("Спортивные объекты", "Стадион"),
}

TIME_RANGE_RE = re.compile(r"(\d{1,2}):(\d{2})\s*[-–—]\s*(\d{1,2}):(\d{2})")
SPACES_RE = re.compile(r"\s+")

COLUMN_ALIASES = {
    "date": ("дата",),
    "time": ("время",),
    "subject": ("предмет", "дисциплина"),
    "type": ("тип",),
    "teacher": ("преподаватель", "фио"),
    "groups": ("группа", "группы"),
    "room": ("аудитория", "ауд"),
}


class RoomKey:
    def __init__(self, building, number, kind):
        self.building = building
        self.number = number
        self.kind = kind


class MissingRoomError(ValueError):
    """Строка без аудитории: занятие не создаётся."""


class ParsedRow:
    def __init__(self, start, end, subject, lesson_type, teacher, groups, room):
        self.start = start
        self.end = end
        self.subject = subject
        self.lesson_type = lesson_type
        self.teacher = teacher
        self.groups = groups
        self.room = room


class ImportStats:
    def __init__(self):
        self.rows = 0
        self.created = 0
        self.updated = 0
        self.unchanged = 0
        self.skipped = 0
        self.without_room = 0
        self.buildings_created = 0
        self.rooms_created = 0
        self.errors = []
        self.conflicts = []


def norm_header(value):
    text = str(value or "").strip().lower().replace("ё", "е")
    return SPACES_RE.sub(" ", text)


def normalize_room(value):
    """Разбирает строку аудитории из расписания МАИ на корпус и номер."""
    text = SPACES_RE.sub(" ", (value or "").strip())
    if not text:
        return RoomKey("Неизвестный корпус", "", "unknown")

    text = text.replace("–", "-").replace("—", "-")

    if text.casefold() in {"стадион", "спортзал", "бассейн"}:
        return RoomKey("Спортивные объекты", text.capitalize(), "sport")

    match = re.match(r"^орш\.?\s*-?\s*(.+)$", text, re.IGNORECASE)
    if match:
        return RoomKey("Оршанский корпус", match.group(1).strip(), "room")

    match = re.match(r"^гук[\s-]*(.+)$", text, re.IGNORECASE)
    if match:
        return RoomKey("ГУК", match.group(1).strip(), "room")

    match = re.match(r"^гак[\s-]*(.+)$", text, re.IGNORECASE)
    if match:
        return RoomKey("ГАК", match.group(1).strip(), "room")

    match = re.match(r"^каф\.?\s*(.+)$", text, re.IGNORECASE)
    if match:
        return RoomKey("Кафедры", match.group(1).strip(), "department")

    match = re.match(r"^(\d+)\s*-\s*(.+)$", text)
    if match:
        return RoomKey(f"Корпус {match.group(1)}", match.group(2).strip(), "room")

    return RoomKey("Неизвестный корпус", text, "unknown")


def parse_date(value):
    try:
        return datetime.strptime(value.strip(), DATE_FORMAT).date()
    except ValueError as exc:
        raise ValueError(f"не удалось разобрать дату {value!r}") from exc


def parse_time_range(value):
    match = TIME_RANGE_RE.search(value or "")
    if not match:
        raise ValueError(f"не удалось разобрать время {value!r}")
    start_hour, start_minute, end_hour, end_minute = (int(part) for part in match.groups())
    start = time(start_hour, start_minute)
    end = time(end_hour, end_minute)
    if end <= start:
        raise ValueError(f"время окончания не позже начала: {value!r}")
    return start, end


def merge_values(existing, incoming):
    """Объединяет группы/преподавателей без дублей, сохраняя порядок."""
    values = []
    seen = set()
    for chunk in (existing, incoming):
        for part in re.split(r"[,;]\s*", chunk or ""):
            part = part.strip()
            if part and part.casefold() not in seen:
                seen.add(part.casefold())
                values.append(part)
    return ", ".join(values)


def read_csv(path, delimiter=";"):
    csv_path = Path(path)
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=delimiter)
        if not reader.fieldnames:
            raise ValueError("CSV пустой: нет строки заголовка")
        fieldnames = list(reader.fieldnames)
        rows = [
            {key: (value or "").strip() for key, value in row.items() if key is not None}
            for row in reader
        ]
    return fieldnames, rows


def detect_source(fieldnames):
    names = {norm_header(name) for name in fieldnames}
    if "группы" in names:
        return "teacher"
    if "группа" in names:
        return "group"
    raise ValueError("Не удалось определить источник: нет колонки «группа» или «группы»")


def map_columns(fieldnames):
    normalized = {norm_header(name): name for name in fieldnames}
    mapping = {}
    for field_name, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[field_name] = normalized[alias]
                break

    required = ("date", "time", "subject", "room")
    missing = [name for name in required if name not in mapping]
    if missing:
        raise ValueError("В CSV не хватает колонок: " + ", ".join(missing))
    return mapping


def parse_row(row, mapping):
    def get(field_name):
        column = mapping.get(field_name)
        return (row.get(column, "") if column else "").strip()

    date_value = get("date")
    time_value = get("time")
    subject = get("subject")
    room_value = get("room")
    if not date_value or not time_value or not subject:
        raise ValueError("пустые обязательные поля (дата/время/предмет)")
    if not room_value:
        raise MissingRoomError("пустая аудитория")

    lesson_date = parse_date(date_value)
    start_time, end_time = parse_time_range(time_value)
    room = normalize_room(room_value)
    if not room.number:
        raise ValueError(f"не удалось выделить номер аудитории из {room_value!r}")

    return ParsedRow(
        start=datetime.combine(lesson_date, start_time, tzinfo=TZ),
        end=datetime.combine(lesson_date, end_time, tzinfo=TZ),
        subject=subject,
        lesson_type=get("type"),
        teacher=get("teacher"),
        groups=get("groups"),
        room=room,
    )


def import_schedule(path, *, source="auto", delimiter=";", dry_run=False):
    fieldnames, rows = read_csv(path, delimiter)
    if source == "auto":
        source = detect_source(fieldnames)
    if source not in {"group", "teacher"}:
        raise ValueError("source должен быть auto, group или teacher")

    mapping = map_columns(fieldnames)
    lesson_source = (
        Lesson.Source.GROUP_SCRIPT if source == "group" else Lesson.Source.TEACHER_SCRIPT
    )
    stats = ImportStats()

    with transaction.atomic():
        for line_no, row in enumerate(rows, start=2):
            stats.rows += 1
            if not any(row.values()):
                stats.skipped += 1
                continue

            try:
                parsed = parse_row(row, mapping)
            except MissingRoomError:
                stats.skipped += 1
                stats.without_room += 1
                continue
            except ValueError as exc:
                stats.skipped += 1
                stats.errors.append(f"строка {line_no}: {exc}")
                continue

            building, building_created = Building.objects.get_or_create(
                name=parsed.room.building
            )
            room, room_created = Room.objects.get_or_create(
                building=building,
                number=parsed.room.number,
                defaults={"capacity": 0, "is_active": False},
            )
            stats.buildings_created += int(building_created)
            stats.rooms_created += int(room_created)

            lesson, created = Lesson.objects.get_or_create(
                room=room,
                start=parsed.start,
                end=parsed.end,
                defaults={
                    "subject": parsed.subject,
                    "lesson_type": parsed.lesson_type,
                    "teacher": parsed.teacher,
                    "groups": parsed.groups,
                    "source": lesson_source,
                },
            )
            if created:
                stats.created += 1
                continue

            changed = False
            groups = merge_values(lesson.groups, parsed.groups)
            if groups != lesson.groups:
                lesson.groups = groups
                changed = True

            teacher = merge_values(lesson.teacher, parsed.teacher)
            if teacher != lesson.teacher:
                lesson.teacher = teacher
                changed = True

            if not lesson.subject:
                lesson.subject = parsed.subject
                changed = True
            elif lesson.subject != parsed.subject:
                stats.conflicts.append(
                    f"строка {line_no}: {room} {parsed.start:%d.%m.%Y %H:%M}: "
                    f"предмет {lesson.subject!r} != {parsed.subject!r}"
                )

            if not lesson.lesson_type and parsed.lesson_type:
                lesson.lesson_type = parsed.lesson_type
                changed = True

            if (
                lesson.source == Lesson.Source.TEACHER_SCRIPT
                and lesson_source == Lesson.Source.GROUP_SCRIPT
            ):
                lesson.source = lesson_source
                changed = True

            if changed:
                lesson.save(
                    update_fields=["groups", "teacher", "subject", "lesson_type", "source"]
                )
                stats.updated += 1
            else:
                stats.unchanged += 1

        if dry_run:
            transaction.set_rollback(True)

    return stats
