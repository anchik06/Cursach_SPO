import csv
import hashlib
from pathlib import Path

from django.core.management.base import BaseCommand

from rooms.importers import EXCLUDED_ROOMS
from rooms.models import Room


def stable_int(*parts):
    key = "|".join(parts).encode("utf-8")
    return int(hashlib.sha1(key).hexdigest(), 16)


def is_hall(number):
    return "зал" in number.casefold()


def is_service(building):
    return building.casefold() == "кафедры"


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument(
            "output",
            nargs="?",
            default="../scripts/output/institute3_catalog_test.csv",
        )

    def handle(self, *args, **options):
        rooms = [
            room
            for room in Room.objects.select_related("building").order_by(
                "building__name", "number"
            )
            if (room.building.name, room.number) not in EXCLUDED_ROOMS
        ]
        lecture_ids = set()
        for room in rooms:
            total = room.lessons.count()
            lectures = room.lessons.filter(lesson_type="ЛК").count()
            if lectures > total - lectures:
                lecture_ids.add(room.id)

        lecture = [
            room
            for room in rooms
            if room.id in lecture_ids
            and not is_hall(room.number)
            and not is_service(room.building.name)
        ]
        other = [
            room
            for room in rooms
            if room.id not in lecture_ids
            and not is_hall(room.number)
            and not is_service(room.building.name)
        ]
        def key(room):
            return room.building.name, room.number

        lecture_ordered = sorted(lecture, key=lambda r: stable_int("lecture", *key(r)))
        lecture_projector = {
            key(r) for r in lecture_ordered[: round(len(lecture) * 0.90)]
        }
        lecture_computer = {
            key(r) for r in lecture_ordered[: round(len(lecture) * 0.10)]
        }

        other_ordered = sorted(other, key=lambda r: stable_int("other", *key(r)))
        other_computer = {key(r) for r in other_ordered[: round(len(other) * 0.75)]}
        other_projector = {key(r) for r in other_ordered[: round(len(other) * 0.60)]}

        board_ordered = sorted(other, key=lambda r: stable_int("board", *key(r)))
        other_board = {key(r) for r in board_ordered[: round(len(other) * 0.90)]}

        rows = []

        for room in rooms:
            building, number = key(room)
            room_key = (building, number)

            if is_service(building):
                capacity, active, equipment = 0, False, []
            elif is_hall(number):
                capacity, active, equipment = 200, True, ["Доска", "Проектор"]
            elif room.id in lecture_ids:
                capacity = 150 + stable_int("capacity_lecture", building, number) % 51
                active = True
                equipment = ["Доска"]
                if room_key in lecture_projector:
                    equipment.append("Проектор")
                if room_key in lecture_computer:
                    equipment.append("Компьютер")
            else:
                capacity = 20 + stable_int("capacity_other", building, number) % 21
                active = True
                equipment = []
                if room_key in other_board:
                    equipment.append("Доска")
                if room_key in other_computer:
                    equipment.append("Компьютер")
                if room_key in other_projector:
                    equipment.append("Проектор")

            rows.append(
                [building, number, capacity, 1 if active else 0, ", ".join(equipment)]
            )

        output = Path(options["output"])
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerow(["building", "number", "capacity", "is_active", "equipment"])
            writer.writerows(rows)

        self.stdout.write(f"Файл: {output.resolve()}")
