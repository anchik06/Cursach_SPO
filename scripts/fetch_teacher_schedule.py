#!/usr/bin/env py
"""Fetch MAI teacher schedule for all weeks and export to CSV."""

from __future__ import annotations

import argparse
import csv
import re
import sys
import time
import urllib.error
import urllib.parse
from copy import copy
from dataclasses import dataclass
from datetime import date
from html import unescape

from bs4 import BeautifulSoup

from mai_http import MaiHttp

MONTHS = {
    "января": 1,
    "февраля": 2,
    "марта": 3,
    "апреля": 4,
    "мая": 5,
    "июня": 6,
    "июля": 7,
    "августа": 8,
    "сентября": 9,
    "октября": 10,
    "ноября": 11,
    "декабря": 12,
}

BASE_URL = "https://mai.ru/education/studies/schedule/ppc.php"


@dataclass
class WeekInfo:
    number: int
    date_range: str


@dataclass
class LessonRow:
    week: int
    week_dates: str
    date: str
    day: str
    time: str
    subject: str
    type_code: str
    type_full: str
    groups: str
    room: str


def extract_guid(value: str) -> str:
    value = value.strip()
    if "guid=" in value:
        parsed = urllib.parse.urlparse(value)
        params = urllib.parse.parse_qs(parsed.query)
        guid = params.get("guid", [None])[0]
        if not guid:
            raise ValueError(f"Could not find guid in URL: {value}")
        return guid
    if re.fullmatch(r"[0-9a-f-]{36}", value, flags=re.I):
        return value
    raise ValueError(f"Expected MAI ppc.php URL or guid, got: {value}")


def fetch_html(
    http: MaiHttp,
    guid: str,
    week: int | None = None,
) -> str:
    params = {"guid": guid}
    if week is not None:
        params["week"] = str(week)
    url = f"{BASE_URL}?{urllib.parse.urlencode(params)}"
    label = f"week {week}" if week is not None else "home"
    html, _final = http.get(url, label=label)
    return html


def clean_text(node) -> str:
    if node is None:
        return ""
    text = node.get_text(" ", strip=True)
    return re.sub(r"\s+", " ", unescape(text)).strip()


def parse_teacher_name(soup: BeautifulSoup) -> str:
    heading = soup.find("h1", attrs={"itemprop": "headline"})
    if heading:
        return clean_text(heading)
    return ""


def parse_day_date(day: str, week_dates: str) -> str:
    match = re.search(r"(\d{1,2})\s+([а-яё]+)", day, flags=re.I)
    if not match:
        return ""

    day_num = int(match.group(1))
    month_name = match.group(2).lower()
    month = MONTHS.get(month_name)
    if not month:
        return ""

    year_match = re.search(r"(\d{4})", week_dates)
    start_match = re.match(r"(\d{2})\.(\d{2})\.(\d{4})", week_dates.strip())
    if start_match:
        start_day = int(start_match.group(1))
        start_month = int(start_match.group(2))
        start_year = int(start_match.group(3))
        if month < start_month or (month == start_month and day_num < start_day):
            year = start_year + 1
        else:
            year = start_year
    elif year_match:
        year = int(year_match.group(1))
    else:
        # Upcoming schedule without week dates: pick nearest future year.
        today = date.today()
        year = today.year
        candidate = date(year, month, min(day_num, 28))
        if candidate < today:
            year += 1

    return f"{day_num:02d}.{month:02d}.{year}"


def find_schedule_list(soup: BeautifulSoup):
    week_heading = soup.find(
        lambda tag: tag.name == "h3"
        and tag.get("class")
        and "fw-medium" in tag.get("class", [])
        and "Учебная неделя" in tag.get_text(" ", strip=True)
    )
    if week_heading:
        schedule = week_heading.find_next("ul", class_="step")
        if schedule:
            return schedule
    return soup.select_one("ul.step.mb-5")


def parse_subject(title) -> str:
    cloned = copy(title)
    for badge in cloned.select("span.badge"):
        badge.decompose()
    return re.sub(r"\s+", " ", clean_text(cloned)).strip()


def parse_lesson_type(badge) -> tuple[str, str]:
    if badge is None:
        return "", ""

    type_code = clean_text(badge)
    type_full = badge.get("title", "").strip()
    if not type_full:
        type_full = type_code
    return type_code, type_full


def parse_weeks(soup: BeautifulSoup) -> list[WeekInfo]:
    weeks: list[WeekInfo] = []
    week_list = soup.select("#collapseWeeks li.list-group-item")
    for item in week_list:
        badge = item.select_one("span.badge")
        if not badge:
            continue
        number_text = clean_text(badge)
        if not number_text.isdigit():
            continue
        number = int(number_text)
        date_span = item.select_one("span.w-100.d-block.text-center")
        date_range = clean_text(date_span)
        weeks.append(WeekInfo(number=number, date_range=date_range))
    weeks.sort(key=lambda w: w.number)
    return weeks


def parse_lessons(soup: BeautifulSoup, week: WeekInfo) -> list[LessonRow]:
    rows: list[LessonRow] = []
    schedule = find_schedule_list(soup)
    if not schedule:
        return rows

    for day_item in schedule.select(":scope > li.step-item"):
        day_title = day_item.select_one("span.step-title")
        day = clean_text(day_title)
        date_value = parse_day_date(day, week.date_range)

        step_content = day_item.select_one("div.step-content")
        if not step_content:
            continue

        for lesson_block in step_content.find_all("div", class_="mb-4", recursive=False):
            title = lesson_block.select_one("p.fw-semi-bold")
            if not title:
                continue

            badge = title.select_one("span.badge")
            type_code, type_full = parse_lesson_type(badge)
            subject = parse_subject(title)

            meta_list = lesson_block.select_one("ul.list-inline")
            if not meta_list:
                continue

            time_value = ""
            groups: list[str] = []
            room = ""

            for meta in meta_list.select(":scope > li.list-inline-item"):
                text = clean_text(meta)
                if re.search(r"\d{2}:\d{2}\s*[–-]\s*\d{2}:\d{2}", text):
                    time_value = text.replace("–", "-").replace("—", "-")
                    continue

                group_link = meta.select_one("a[href*='group=']")
                if group_link:
                    groups.append(clean_text(group_link))
                    continue

                if meta.select_one("i.fa-map-marker-alt, i.fad.fa-map-marker-alt"):
                    room = re.sub(r"^\s*[^\wА-Яа-я]+\s*", "", text).strip()
                    continue

            if not time_value and not subject:
                continue

            rows.append(
                LessonRow(
                    week=week.number,
                    week_dates=week.date_range,
                    date=date_value,
                    day=day,
                    time=time_value,
                    subject=subject,
                    type_code=type_code,
                    type_full=type_full,
                    groups=", ".join(groups),
                    room=room,
                )
            )

    return rows


def write_csv(path: str, teacher: str, rows: list[LessonRow], delimiter: str = ";") -> None:
    fieldnames = [
        "преподаватель",
        "неделя",
        "даты_недели",
        "дата",
        "день",
        "время",
        "предмет",
        "тип",
        "тип_полный",
        "группы",
        "аудитория",
    ]
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter=delimiter)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "преподаватель": teacher,
                    "неделя": row.week,
                    "даты_недели": row.week_dates,
                    "дата": row.date,
                    "день": row.day,
                    "время": row.time,
                    "предмет": row.subject,
                    "тип": row.type_code,
                    "тип_полный": row.type_full,
                    "группы": row.groups,
                    "аудитория": row.room,
                }
            )


def week_dates_from_rows(rows: list[LessonRow]) -> str:
    dates = [row.date for row in rows if row.date]
    if not dates:
        return ""
    return f"{dates[0]} - {dates[-1]}"


def page_has_lessons(soup: BeautifulSoup) -> bool:
    schedule = find_schedule_list(soup)
    if not schedule:
        return False
    return bool(schedule.select("div.step-content > div.mb-4, div.step-content div.mb-4"))


def looks_like_spring_list(weeks: list[WeekInfo]) -> bool:
    if not weeks:
        return False
    sample = " ".join(week.date_range for week in weeks[:3])
    return bool(re.search(r"\.(02|03|04)\.\d{4}", sample))


def discover_weeks(
    http: MaiHttp,
    guid: str,
    *,
    start: int,
    end: int,
    delay: float,
) -> tuple[list[WeekInfo], list[LessonRow], list[int]]:
    found: list[WeekInfo] = []
    all_rows: list[LessonRow] = []
    failed: list[int] = []
    print(f"Discovering autumn weeks {start}..{end}...")
    for number in range(start, end + 1):
        time.sleep(delay)
        try:
            html = fetch_html(http, guid, week=number)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"Week {number}: probe failed ({exc})", file=sys.stderr)
            failed.append(number)
            continue

        soup = BeautifulSoup(html, "html.parser")
        probe = WeekInfo(number=number, date_range="")
        rows = parse_lessons(soup, probe)
        if not rows:
            print(f"Week {number:>2}: empty")
            continue

        date_range = week_dates_from_rows(rows)
        week = WeekInfo(number=number, date_range=date_range or f"week {number}")
        # re-parse dates with inferred week range
        rows = parse_lessons(soup, week)
        found.append(week)
        all_rows.extend(rows)
        print(f"Week {number:>2} ({week.date_range}): {len(rows)} lessons")
    return found, all_rows, failed


def scrape_weeks(
    http: MaiHttp,
    guid: str,
    weeks: list[WeekInfo],
    *,
    delay: float,
) -> tuple[list[LessonRow], list[int]]:
    all_rows: list[LessonRow] = []
    failed_weeks: list[int] = []
    by_week: dict[int, list[LessonRow]] = {}

    def fetch_one(week: WeekInfo) -> list[LessonRow] | None:
        time.sleep(delay)
        try:
            html = fetch_html(http, guid, week=week.number)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"Week {week.number}: fetch failed ({exc})", file=sys.stderr)
            return None

        soup = BeautifulSoup(html, "html.parser")
        rows = parse_lessons(soup, week)
        if rows and (not week.date_range or week.date_range.startswith("week ")):
            week = WeekInfo(number=week.number, date_range=week_dates_from_rows(rows))
            rows = parse_lessons(soup, week)

        print(f"Week {week.number:>2} ({week.date_range}): {len(rows)} lessons")
        return rows

    for week in weeks:
        rows = fetch_one(week)
        if rows is None:
            failed_weeks.append(week.number)
            continue
        by_week[week.number] = rows

    if failed_weeks:
        print(f"Retrying failed weeks: {', '.join(map(str, failed_weeks))}")
        still: list[int] = []
        week_map = {w.number: w for w in weeks}
        for number in list(failed_weeks):
            rows = fetch_one(week_map[number])
            if rows is None:
                still.append(number)
                continue
            by_week[number] = rows
        failed_weeks = still

    for week in weeks:
        all_rows.extend(by_week.get(week.number, []))

    return all_rows, failed_weeks


def teacher_filename(teacher: str, guid: str) -> str:
    if not teacher:
        return f"schedule_{guid}.csv"
    safe = re.sub(r'[<>:"/\\|?*]', "", teacher)
    safe = re.sub(r"\s+", "_", safe.strip())
    return f"{safe}.csv"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download MAI teacher schedule for all weeks into CSV."
    )
    parser.add_argument(
        "source",
        help="ppc.php URL or guid, e.g. https://mai.ru/.../ppc.php?guid=...&week=2",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Output CSV path (default: <teacher_name>.csv in current directory)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.8,
        help="Delay between requests in seconds (default: 0.8)",
    )
    parser.add_argument(
        "--delimiter",
        default=";",
        help="CSV delimiter (default: ; for Russian Excel)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=25,
        help="HTTP timeout in seconds (default: 25)",
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=12,
        help="Retry count for failed requests (default: 12)",
    )
    parser.add_argument(
        "--semester",
        choices=["auto", "listed", "autumn"],
        default="auto",
        help="auto=detect current semester; autumn=scan fall weeks; listed=only site week list",
    )
    args = parser.parse_args()

    http = MaiHttp(
        timeout=args.timeout,
        retries=args.retries,
        retry_delay=max(args.delay, 1.5),
        referer="https://mai.ru/education/studies/schedule/",
    )

    try:
        guid = extract_guid(args.source)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1

    output = args.output

    try:
        home_html = fetch_html(http, guid, week=None)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"Failed to fetch schedule: {exc}", file=sys.stderr)
        return 1

    home_soup = BeautifulSoup(home_html, "html.parser")
    teacher = parse_teacher_name(home_soup)
    if not output:
        output = teacher_filename(teacher, guid)

    listed_weeks = parse_weeks(home_soup)
    today = date.today()
    in_autumn_season = today.month >= 8 or today.month <= 1
    use_autumn = args.semester == "autumn" or (
        args.semester == "auto"
        and in_autumn_season
        and looks_like_spring_list(listed_weeks)
    )

    print(f"Teacher: {teacher or guid}")

    all_rows: list[LessonRow] = []
    failed_weeks: list[int] = []

    if use_autumn:
        print("Mode: autumn semester (site week list still shows spring)")
        _weeks, all_rows, failed_weeks = discover_weeks(
            http,
            guid,
            start=28,
            end=52,
            delay=args.delay,
        )
        if not all_rows and listed_weeks and not looks_like_spring_list(listed_weeks):
            print("Autumn discovery empty — falling back to site week list")
            all_rows, failed_weeks = scrape_weeks(
                http,
                guid,
                listed_weeks,
                delay=args.delay,
            )
    else:
        if not listed_weeks:
            print("Could not detect week list on the page.", file=sys.stderr)
            return 1
        print(f"Mode: site week list ({listed_weeks[0].number}..{listed_weeks[-1].number})")
        all_rows, failed_weeks = scrape_weeks(
            http,
            guid,
            listed_weeks,
            delay=args.delay,
        )

    if not all_rows:
        print("No lessons collected.", file=sys.stderr)
        return 1

    write_csv(output, teacher, all_rows, delimiter=args.delimiter)
    print(f"Saved {len(all_rows)} rows to {output}")
    if failed_weeks:
        print(
            f"Warning: failed weeks: {', '.join(str(n) for n in failed_weeks)}",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
