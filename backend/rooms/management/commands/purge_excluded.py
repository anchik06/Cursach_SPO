from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from bookings.models import Booking
from rooms.importers import EXCLUDED_ROOMS, EXCLUDED_SUBJECT_MARKERS
from rooms.models import Building, Lesson, Room


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        subject_q = Q()
        for marker in EXCLUDED_SUBJECT_MARKERS:
            subject_q |= Q(subject__icontains=marker)

        room_q = Q()
        for building, number in EXCLUDED_ROOMS:
            room_q |= Q(building__name=building, number=number)

        rooms = Room.objects.filter(room_q)
        lessons = Lesson.objects.filter(subject_q | Q(room__in=rooms))

        bookings = Booking.objects.filter(room__in=rooms).count()
        if bookings:
            raise CommandError(
                f"На исключаемые аудитории есть брони: {bookings}. "
                "Сначала отмените их."
            )

        building_ids = list(rooms.values_list("building_id", flat=True).distinct())

        if options["dry_run"]:
            self.stdout.write(self.style.WARNING("DRY RUN: изменения не применены."))
            return

        with transaction.atomic():
            lessons.delete()
            rooms.delete()
            Building.objects.filter(id__in=building_ids, rooms__isnull=True).delete()
