from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase

from bookings.models import Booking
from rooms.models import Building, Lesson, Room


class RoomAPITests(APITestCase):
    def setUp(self):
        building = Building.objects.create(name="Главный корпус")
        self.room = Room.objects.create(
            building=building, number="301", capacity=40
        )
        self.free_room = Room.objects.create(
            building=building, number="302", capacity=30
        )
        self.user = get_user_model().objects.create_user(username="dasha")

        self.day = timezone.localdate() + timedelta(days=1)
        self.start = timezone.make_aware(datetime.combine(self.day, time(11, 0)))
        self.end = self.start + timedelta(hours=1)

    def available_room_ids(self, start, end):
        response = self.client.get(
            "/api/rooms/available/",
            {"start": start.isoformat(), "end": end.isoformat()},
        )
        self.assertEqual(response.status_code, 200, response.data)
        return [room["id"] for room in response.data["results"]]

    def test_lesson_blocks_room_until_it_ends(self):
        Lesson.objects.create(
            room=self.room,
            start=self.start,
            end=self.end,
            subject="Математика",
        )

        ids = self.available_room_ids(self.start, self.end)
        self.assertEqual(ids, [self.free_room.id])

        ids = self.available_room_ids(self.end, self.end + timedelta(hours=1))
        self.assertCountEqual(ids, [self.room.id, self.free_room.id])

    def test_cancelled_booking_makes_room_available(self):
        booking = Booking.objects.create(
            room=self.room,
            user=self.user,
            start=self.start,
            end=self.end,
        )

        ids = self.available_room_ids(self.start, self.end)
        self.assertEqual(ids, [self.free_room.id])

        self.client.force_authenticate(user=self.user)
        response = self.client.post(f"/api/bookings/{booking.id}/cancel/")
        self.assertEqual(response.status_code, 200, response.data)

        ids = self.available_room_ids(self.start, self.end)
        self.assertCountEqual(ids, [self.room.id, self.free_room.id])

    def test_schedule_shows_lesson_and_booking(self):
        lesson = Lesson.objects.create(
            room=self.room,
            start=self.start,
            end=self.end,
            subject="Математика",
        )
        booking = Booking.objects.create(
            room=self.room,
            user=self.user,
            start=self.end,
            end=self.end + timedelta(hours=1),
        )

        response = self.client.get(
            f"/api/rooms/{self.room.id}/schedule/",
            {"date_from": self.day.isoformat(), "date_to": self.day.isoformat()},
        )
        self.assertEqual(response.status_code, 200, response.data)

        items = response.data["items"]
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["kind"], "lesson")
        self.assertEqual(items[0]["id"], lesson.id)
        self.assertEqual(items[1]["kind"], "booking")
        self.assertEqual(items[1]["id"], booking.id)