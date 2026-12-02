import csv
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from rooms.importers import EXCLUDED_ROOMS
from rooms.models import Building, Equipment, Room

DEFAULT_CATALOG = Path(__file__).resolve().parents[2] / "fixtures" / "test_catalog.csv"


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument(
            "csv",
            nargs="?",
            default=str(DEFAULT_CATALOG),
        )
        parser.add_argument("--delimiter", default=";")

    def handle(self, *args, **options):
        path = Path(options["csv"])
        if not path.exists():
            raise CommandError(f"Файл не найден: {path}")

        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, delimiter=options["delimiter"])
            fieldnames = set(reader.fieldnames or [])
            required = {"building", "number", "capacity", "is_active", "equipment"}
            missing = required - fieldnames
            if missing:
                raise CommandError(
                    "В CSV не хватает колонок: " + ", ".join(sorted(missing))
                )
            rows = list(reader)

        for line_no, row in enumerate(rows, start=2):
            building_name = (row.get("building") or "").strip()
            number = (row.get("number") or "").strip()
            if not building_name or not number:
                raise CommandError(f"строка {line_no}: пустой корпус или номер")

            if (building_name, number) in EXCLUDED_ROOMS:
                continue

            try:
                capacity = int((row.get("capacity") or "0").strip())
            except ValueError as exc:
                raise CommandError(
                    f"строка {line_no}: capacity должно быть целым числом"
                ) from exc
            if capacity < 0:
                raise CommandError(f"строка {line_no}: capacity не может быть отрицательной")

            is_active = (row.get("is_active") or "").strip().lower() in {
                "1",
                "true",
                "yes",
                "да",
            }
            equipment_names = [
                part.strip()
                for part in (row.get("equipment") or "").split(",")
                if part.strip()
            ]

            building, _ = Building.objects.get_or_create(name=building_name)

            room, room_created = Room.objects.get_or_create(
                building=building,
                number=number,
                defaults={"capacity": capacity, "is_active": is_active},
            )
            if not room_created:
                room.capacity = capacity
                room.is_active = is_active
                room.save(update_fields=["capacity", "is_active"])

            equipment = []
            for name in equipment_names:
                item, _ = Equipment.objects.get_or_create(name=name)
                equipment.append(item)
            room.equipment.set(equipment)
