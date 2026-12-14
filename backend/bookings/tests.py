from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta
from threading import Barrier

from django.contrib.auth import get_user_model
from django.db import connections
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase, APITransactionTestCase

from bookings.models import Booking
from rooms.models import Building, Lesson, Room


def create_room():
    building = Building.objects.create(name="Главный корпус")
    return Room.objects.create(building=building, number="301", capacity=40)


def future_slot():
    tomorrow = timezone.localdate() + timedelta(days=1)
    start = timezone.make_aware(datetime.combine(tomorrow, time(14, 30)))
    return start, start + timedelta(hours=1)


def booking_data(room, start, end):
    return {
        "room": room.pk,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "purpose": "Подготовка к курсовой",
    }


class BookingAPITests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="dasha")
        self.client.force_authenticate(user=self.user)
        self.room = create_room()
        self.start, self.end = future_slot()
        self.data = booking_data(self.room, self.start, self.end)

    def test_free_room_can_be_booked(self):
        response = self.client.post("/api/bookings/", self.data, format="json")

        self.assertEqual(response.status_code, 201, response.data)
        booking = Booking.objects.get()
        self.assertEqual(booking.user_id, self.user.pk)
        self.assertEqual(booking.room_id, self.room.pk)
        self.assertEqual(booking.status, Booking.Status.ACTIVE)

    def test_lesson_blocks_booking(self):
        Lesson.objects.create(
            room=self.room,
            start=self.start - timedelta(minutes=30),
            end=self.start + timedelta(minutes=30),
            subject="Математика",
        )

        response = self.client.post("/api/bookings/", self.data, format="json")

        self.assertEqual(response.status_code, 409, response.data)
        self.assertEqual(response.data["code"], "lesson_conflict")
        self.assertFalse(Booking.objects.exists())

    def test_cancellation_frees_room(self):
        created = self.client.post("/api/bookings/", self.data, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        booking_id = created.data["id"]

        cancelled = self.client.post(f"/api/bookings/{booking_id}/cancel/")
        self.assertEqual(cancelled.status_code, 200, cancelled.data)
        self.assertEqual(cancelled.data["status"], "cancelled")

        again = self.client.post("/api/bookings/", self.data, format="json")
        self.assertEqual(again.status_code, 201, again.data)
    def test_guest_cannot_create_booking(self):
        # Новый клиент отправляет запрос без входа в аккаунт.
        guest = APIClient()
        response = guest.post("/api/bookings/", self.data, format="json")

        self.assertEqual(response.status_code, 401)
        self.assertFalse(Booking.objects.exists())

    def test_my_bookings_shows_only_own_bookings(self):
        # Создаём бронь под пользователем из setUp().
        created = self.client.post("/api/bookings/", self.data, format="json")
        self.assertEqual(created.status_code, 201)

        # Владелец видит эту бронь в своём кабинете.
        response = self.client.get("/api/bookings/my/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], created.data["id"])

        # Другой студент открывает свой кабинет. У него список пуст.
        student = get_user_model().objects.create_user(username="other_student")
        self.client.force_authenticate(user=student)

        response = self.client.get("/api/bookings/my/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_student_cannot_cancel_another_users_booking(self):
        created = self.client.post("/api/bookings/", self.data, format="json")
        self.assertEqual(created.status_code, 201)
        booking_id = created.data["id"]

        student = get_user_model().objects.create_user(username="other_student")
        self.client.force_authenticate(user=student)

        response = self.client.post(f"/api/bookings/{booking_id}/cancel/")
        self.assertEqual(response.status_code, 403)

        booking = Booking.objects.get(pk=booking_id)
        self.assertEqual(booking.status, Booking.Status.ACTIVE)

class ConcurrentBookingTests(APITransactionTestCase):
    def test_only_one_user_gets_the_room(self):
        room = create_room()
        start, end = future_slot()
        data = booking_data(room, start, end)

        User = get_user_model()
        first_user = User.objects.create_user(username="student_1")
        second_user = User.objects.create_user(username="student_2")

        ready = Barrier(2)

        def send_request(user):
            try:
                client = APIClient()
                client.force_authenticate(user=user)
                ready.wait(timeout=10)
                response = client.post("/api/bookings/", data, format="json")
                return response.status_code, response.data.get("code")
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(send_request, first_user)
            second = pool.submit(send_request, second_user)
            results = [first.result(), second.result()]

        self.assertCountEqual(results, [(201, None), (409, "booking_conflict")])
        self.assertEqual(
            Booking.objects.filter(room=room, status=Booking.Status.ACTIVE).count(),
            1,
        )

class AdminConflictTests(APITestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            username="test_admin",
            password="Test-MaiSpace-4826",
        )
        self.client.force_login(self.admin)

        self.room = create_room()
        self.start, self.end = future_slot()

        self.day = timezone.localtime(self.start).strftime("%Y-%m-%d")
        self.start_time = timezone.localtime(self.start).strftime("%H:%M")
        self.end_time = timezone.localtime(self.end).strftime("%H:%M")

    def test_admin_cannot_add_booking_during_lesson(self):
        Lesson.objects.create(
            room=self.room,
            start=self.start,
            end=self.end,
            subject="Математика",
        )

        response = self.client.post(
            "/admin/bookings/booking/add/",
            {
                "room": self.room.pk,
                "user": self.admin.pk,
                "start_0": self.day,
                "start_1": self.start_time,
                "end_0": self.day,
                "end_1": self.end_time,
                "status": Booking.Status.ACTIVE,
                "purpose": "Подготовка к защите",
            },
        )

        self.assertContains(response, "В это время в аудитории идёт занятие.")
        self.assertFalse(Booking.objects.exists())

    def test_admin_cannot_add_lesson_during_booking(self):
        Booking.objects.create(
            room=self.room,
            user=self.admin,
            start=self.start,
            end=self.end,
        )

        response = self.client.post(
            "/admin/rooms/lesson/add/",
            {
                "room": self.room.pk,
                "start_0": self.day,
                "start_1": self.start_time,
                "end_0": self.day,
                "end_1": self.end_time,
                "subject": "Математика",
                "source": Lesson.Source.MANUAL,
            },
        )

        self.assertContains(response, "В это время аудитория уже забронирована.")
        self.assertFalse(Lesson.objects.exists())