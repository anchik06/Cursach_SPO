from playwright.sync_api import expect


SITE = "http://127.0.0.1:5173"


def test_home_page_opens(page):
    page.goto(SITE)

    expect(
        page.get_by_role(
            "heading",
            name="Умный сервис подбора и бронирования кабинетов",
        )
    ).to_be_visible()


def test_booking_requires_login(page):
    page.goto(SITE)
    page.get_by_role("link", name="Забронировать аудиторию").click()

    expect(page).to_have_url(f"{SITE}/auth?next=%2Fbooking")
    expect(page.get_by_role("button", name="Войти", exact=True)).to_be_visible()


def test_wrong_password_shows_error(page):
    page.route(
        "**/api/auth/login/",
        lambda route: route.fulfill(status=401, json={"detail": "Ошибка входа"}),
    )

    page.goto(f"{SITE}/auth")
    page.get_by_label("Логин", exact=True).fill("student")
    page.get_by_label("Пароль", exact=True).fill("wrong-password")
    page.get_by_role("button", name="Войти", exact=True).click()

    expect(page.get_by_role("alert")).to_have_text("Неверный логин или пароль.")