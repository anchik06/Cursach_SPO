from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase


class UserAPITests(APITestCase):
    def test_registration_creates_student(self):
        response = self.client.post(
            "/api/auth/register/",
            {"username": "dasha", "password": "Test-MaiSpace-4826"},
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)

        user = get_user_model().objects.get(username="dasha")
        self.assertEqual(user.role, "student")
        self.assertTrue(user.check_password("Test-MaiSpace-4826"))

    def test_user_can_log_in_and_open_profile(self):
        user = get_user_model().objects.create_user(
            username="dasha",
            password="Test-MaiSpace-4826",
        )

        login = self.client.post(
            "/api/auth/login/",
            {"username": "dasha", "password": "Test-MaiSpace-4826"},
            format="json",
        )
        self.assertEqual(login.status_code, 200, login.data)

        token = login.data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        profile = self.client.get("/api/auth/me/")

        self.assertEqual(profile.status_code, 200, profile.data)
        self.assertEqual(profile.data["id"], user.id)
        self.assertEqual(profile.data["username"], "dasha")

    def test_guest_cannot_open_profile(self):
        response = self.client.get("/api/auth/me/")

        self.assertEqual(response.status_code, 401)