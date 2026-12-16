from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from django.contrib.auth import get_user_model
from django.db import connections
from rest_framework.test import APIClient, APITestCase, APITransactionTestCase

from rooms.models import Equipment
from .models import Booking
from .tests import create_room, future_slot


class BookingRuleTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(username="admin_test")
        self.client.force_authenticate(user=self.user)
        self.room = create_room()
        self.start, self.end = future_slot()

    def create_booking(self, offset=0):
        return Booking.objects.create(
            user=self.user, room=self.room,
            start=self.start + timedelta(days=offset),
            end=self.end + timedelta(days=offset),
        )

    def test_finished_booking_cannot_be_cancelled(self):
        booking = self.create_booking(offset=-2)
        response = self.client.post(f"/api/bookings/{booking.pk}/cancel/")
        self.assertEqual(response.status_code, 400)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.ACTIVE)
        self.assertIsNone(booking.cancelled_at)

    def test_admin_cannot_book_closed_room(self):
        self.client.force_login(self.user)
        self.room.is_active = False
        self.room.save()
        response = self.client.post("/admin/bookings/booking/add/", {
            "user": self.user.pk, "room": self.room.pk, "status": "active",
            "start_0": self.start.date(), "start_1": "14:30",
            "end_0": self.end.date(), "end_1": "15:30",
        })
        self.assertContains(response, "Аудитория закрыта для бронирования.")
        self.assertFalse(Booking.objects.exists())

    def test_admin_cannot_cancel_finished_booking(self):
        self.client.force_login(self.user)
        booking = self.create_booking(offset=-2)
        response = self.client.post(f"/admin/bookings/booking/{booking.pk}/change/", {
            "user": self.user.pk, "room": self.room.pk, "status": "cancelled",
            "start_0": booking.start.date(), "start_1": "14:30",
            "end_0": booking.end.date(), "end_1": "15:30",
        })
        self.assertContains(response, "Завершившуюся бронь отменить нельзя.")
        booking.refresh_from_db()
        self.assertIsNone(booking.cancelled_at)

    def test_admin_action_skips_finished_bookings(self):
        self.client.force_login(self.user)
        past = self.create_booking(offset=-2)
        future = self.create_booking()
        self.client.post("/admin/bookings/booking/", {
            "action": "cancel_selected", "_selected_action": [past.pk, future.pk],
            "index": 0, "select_across": 0,
        })
        past.refresh_from_db()
        future.refresh_from_db()
        self.assertIsNone(past.cancelled_at)
        self.assertIsNotNone(future.cancelled_at)

    def test_status_filter(self):
        for value in ("wrong", ""):
            response = self.client.get("/api/bookings/my/", {"status": value})
            self.assertEqual(response.status_code, 400)
        for value in ("active", "cancelled"):
            response = self.client.get("/api/bookings/my/", {"status": value})
            self.assertEqual(response.status_code, 200)

    def test_equipment_filter(self):
        for value in ("0", "-1", "1,,2", ",,,", "a", "1,0"):
            response = self.client.get("/api/rooms/", {"equipment": value})
            self.assertEqual(response.status_code, 400)
        equipment = Equipment.objects.create(name="Проектор")
        self.room.equipment.add(equipment)
        response = self.client.get("/api/rooms/", {"equipment": str(equipment.pk)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["id"], self.room.pk)


class ConcurrentCancelTests(APITransactionTestCase):
    def test_only_one_cancel_succeeds(self):
        user = get_user_model().objects.create_user(username="test_student")
        start, end = future_slot()
        booking = Booking.objects.create(user=user, room=create_room(), start=start, end=end)
        ready = Barrier(2)

        def cancel():
            try:
                client = APIClient()
                client.force_authenticate(user=user)
                ready.wait(timeout=10)
                return client.post(f"/api/bookings/{booking.pk}/cancel/").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            requests = [pool.submit(cancel) for _ in range(2)]
            self.assertCountEqual([r.result() for r in requests], [200, 400])

        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)
        self.assertIsNotNone(booking.cancelled_at)
