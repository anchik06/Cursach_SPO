#!/usr/bin/env py
"""Fetch MAI group schedules for all weeks and export to CSV."""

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
from pathlib import Path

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

BASE_URL = "https://mai.ru/education/studies/schedule/index.php"
WARMUP_URL = "https://mai.ru/education/studies/schedule/groups.php"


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
    teacher: str
    room: str


def extract_group(value: str) -> str:
    value = value.strip()
    if not value or value.startswith("#"):
        return ""
    if "group=" in value:
        parsed = urllib.parse.urlparse(value)
        params = urllib.parse.parse_qs(parsed.query)
        group = params.get("group", [None])[0]
        if not group:
            raise ValueError(f"Could not find group in URL: {value}")
        return urllib.parse.unquote(group).strip()
    return value


def load_groups(values: list[str], groups_file: str | None) -> list[str]:
    raw: list[str] = []
    for value in values:
        for part in re.split(r"[,;\s]+", value):
            if part.strip():
                raw.append(part.strip())
    if groups_file:
        text = Path(groups_file).read_text(encoding="utf-8-sig")
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            raw.append(line)

    groups: list[str] = []
    seen: set[str] = set()
    for item in raw:
        group = extract_group(item)
        if not group:
            continue
        key = group.casefold()
        if key in seen:
            continue
        seen.add(key)
        groups.append(group)
    return groups


class MaiSession:
    def __init__(self, http: MaiHttp):
        self.http = http
        self._warmed = False

    def warmup(self) -> None:
        if self._warmed:
            return
        # PHPSESSID from groups.php is required; without it index.php?group=
        # redirects back to the group selector.
        self.http.get(WARMUP_URL, label="warmup")
        self._warmed = True

    def fetch_group(self, group: str, week: int | None = None) -> str:
        self.warmup()
        params = {"group": group}
        if week is not None:
            params["week"] = str(week)
        url = f"{BASE_URL}?{urllib.parse.urlencode(params)}"
        label = f"{group} week {week}" if week is not None else group
        html, final = self.http.get(url, label=label)
        if "groups.php" in final:
            # session expired / missing — refresh cookie once and retry
            self._warmed = False
            self.warmup()
            html, final = self.http.get(url, label=f"{label} retry")
        if "groups.php" in final:
            raise urllib.error.URLError(f"redirected to group selector: {final}")
        return html


def clean_text(node) -> str:
    if node is None:
        return ""
    text = node.get_text(" ", strip=True)
    return re.sub(r"\s+", " ", unescape(text)).strip()


def parse_group_name(soup: BeautifulSoup, fallback: str) -> str:
    heading = soup.find("h1", attrs={"itemprop": "headline"})
    if heading:
        name = clean_text(heading)
        if name and name.casefold() != "расписание":
            return name
    return fallback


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
    return soup.select_one("ul.step.mb-5") or soup.select_one("ul.step")


def parse_subject(title) -> str:
    cloned = copy(title)
    for badge in cloned.select("span.badge"):
        badge.decompose()
    return re.sub(r"\s+", " ", clean_text(cloned)).strip()


def parse_lesson_type(badge) -> tuple[str, str]:
    if badge is None:
        return "", ""
    type_code = clean_text(badge)
    type_full = badge.get("title", "").strip() or type_code
    return type_code, type_full


def parse_weeks(soup: BeautifulSoup) -> list[WeekInfo]:
    weeks: list[WeekInfo] = []
    for item in soup.select("#collapseWeeks li.list-group-item"):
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
            teachers: list[str] = []
            room = ""

            for meta in meta_list.select(":scope > li.list-inline-item"):
                text = clean_text(meta)
                if re.search(r"\d{2}:\d{2}\s*[–-]\s*\d{2}:\d{2}", text):
                    time_value = text.replace("–", "-").replace("—", "-")
                    continue

                teacher_link = meta.select_one("a[href*='ppc.php'], a[href*='guid=']")
                if teacher_link:
                    teachers.append(clean_text(teacher_link))
                    continue

                if meta.select_one("i.fa-map-marker-alt, i.fad.fa-map-marker-alt"):
                    room = re.sub(r"^\s*[^\wА-Яа-я]+\s*", "", text).strip()
                    continue

                # sometimes teacher without icon/link styling still present as text
                if text and not teachers and not re.search(r"\d{2}:\d{2}", text):
                    if "ауд" not in text.lower():
                        teachers.append(text)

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
                    teacher=", ".join(teachers),
                    room=room,
                )
            )

    return rows


def week_dates_from_rows(rows: list[LessonRow]) -> str:
    dates = [row.date for row in rows if row.date]
    if not dates:
        return ""
    return f"{dates[0]} - {dates[-1]}"


def scrape_weeks(
    session: MaiSession,
    group: str,
    weeks: list[WeekInfo],
    *,
    delay: float,
) -> tuple[list[LessonRow], list[int]]:
    all_rows: list[LessonRow] = []
    failed: list[int] = []
    by_week: dict[int, list[LessonRow]] = {}

    def fetch_one(week: WeekInfo) -> list[LessonRow] | None:
        time.sleep(delay)
        try:
            html = session.fetch_group(group, week=week.number)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"  week {week.number}: fetch failed ({exc})", file=sys.stderr)
            return None
        soup = BeautifulSoup(html, "html.parser")
        rows = parse_lessons(soup, week)
        if rows and (not week.date_range or week.date_range.startswith("week ")):
            week = WeekInfo(number=week.number, date_range=week_dates_from_rows(rows))
            rows = parse_lessons(soup, week)
        print(f"  week {week.number:>2} ({week.date_range}): {len(rows)} lessons")
        return rows

    for week in weeks:
        rows = fetch_one(week)
        if rows is None:
            failed.append(week.number)
            continue
        by_week[week.number] = rows

    if failed:
        print(f"  retrying failed weeks: {', '.join(map(str, failed))}")
        still_failed: list[int] = []
        week_map = {w.number: w for w in weeks}
        for number in list(failed):
            rows = fetch_one(week_map[number])
            if rows is None:
                still_failed.append(number)
                continue
            by_week[number] = rows
        failed = still_failed

    for week in weeks:
        all_rows.extend(by_week.get(week.number, []))
    return all_rows, failed


def discover_weeks(
    session: MaiSession,
    group: str,
    *,
    start: int,
    end: int,
    delay: float,
    stop_after_empty: int = 3,
) -> tuple[list[WeekInfo], list[LessonRow], list[int]]:
    found: list[WeekInfo] = []
    all_rows: list[LessonRow] = []
    failed: list[int] = []
    empty_streak = 0
    print(f"  discovering weeks {start}..{end}...")
    for number in range(start, end + 1):
        time.sleep(delay)
        try:
            html = session.fetch_group(group, week=number)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"  week {number}: probe failed ({exc})", file=sys.stderr)
            failed.append(number)
            continue
        soup = BeautifulSoup(html, "html.parser")
        probe = WeekInfo(number=number, date_range="")
        rows = parse_lessons(soup, probe)
        if not rows:
            empty_streak += 1
            print(f"  week {number:>2}: empty")
            if found and empty_streak >= stop_after_empty:
                break
            continue
        empty_streak = 0
        date_range = week_dates_from_rows(rows)
        week = WeekInfo(number=number, date_range=date_range or f"week {number}")
        rows = parse_lessons(soup, week)
        found.append(week)
        all_rows.extend(rows)
        print(f"  week {number:>2} ({week.date_range}): {len(rows)} lessons")
    return found, all_rows, failed


def write_csv(path: Path, group: str, rows: list[LessonRow], delimiter: str = ";") -> None:
    fieldnames = [
        "группа",
        "неделя",
        "даты_недели",
        "дата",
        "день",
        "время",
        "предмет",
        "тип",
        "тип_полный",
        "преподаватель",
        "аудитория",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter=delimiter)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "группа": group,
                    "неделя": row.week,
                    "даты_недели": row.week_dates,
                    "дата": row.date,
                    "день": row.day,
                    "время": row.time,
                    "предмет": row.subject,
                    "тип": row.type_code,
                    "тип_полный": row.type_full,
                    "преподаватель": row.teacher,
                    "аудитория": row.room,
                }
            )


def safe_filename(group: str) -> str:
    safe = re.sub(r'[<>:"/\\|?*]', "", group)
    safe = re.sub(r"\s+", "_", safe.strip())
    return f"{safe}.csv"


def scrape_group(
    session: MaiSession,
    group: str,
    *,
    delay: float,
    semester: str,
) -> tuple[str, list[LessonRow], list[int]]:
    html = session.fetch_group(group, week=None)
    soup = BeautifulSoup(html, "html.parser")
    group_name = parse_group_name(soup, group)
    listed = parse_weeks(soup)

    print(f"Group: {group_name}")

    all_rows: list[LessonRow] = []
    failed: list[int] = []

    if semester == "discover" or (semester == "auto" and len(listed) <= 2):
        # осень часто сначала отдаёт 1 неделю — добираем опросом
        start = listed[0].number if listed else 1
        end = max(start + 17, 18)
        _weeks, all_rows, failed = discover_weeks(
            session,
            group,
            start=start,
            end=end,
            delay=delay,
        )
        if not all_rows and listed:
            print("  discover empty — falling back to site week list")
            all_rows, failed = scrape_weeks(session, group, listed, delay=delay)
    else:
        if not listed:
            raise RuntimeError("Could not detect week list on the page")
        print(f"  mode: site week list ({listed[0].number}..{listed[-1].number})")
        all_rows, failed = scrape_weeks(session, group, listed, delay=delay)

    return group_name, all_rows, failed


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download MAI group schedules for all weeks into CSV."
    )
    parser.add_argument(
        "groups",
        nargs="*",
        help="Group codes or index.php URLs, e.g. М3О-136БВ-26",
    )
    parser.add_argument(
        "-f",
        "--groups-file",
        help="Text file with groups (one per line). Lines starting with # are comments.",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Output CSV path. Default: one file per group in --outdir, or combined if set.",
    )
    parser.add_argument(
        "--outdir",
        default=".",
        help="Directory for per-group CSV files (default: current directory)",
    )
    parser.add_argument(
        "--combined",
        action="store_true",
        help="Write all groups into one CSV (default if -o is set)",
    )
    parser.add_argument("--delay", type=float, default=0.8, help="Delay between requests")
    parser.add_argument("--delimiter", default=";", help="CSV delimiter (default: ;)")
    parser.add_argument("--timeout", type=float, default=25, help="HTTP timeout seconds")
    parser.add_argument("--retries", type=int, default=12, help="Retries per request")
    parser.add_argument(
        "--semester",
        choices=["auto", "listed", "discover"],
        default="auto",
        help="auto/discover=scan forward when few weeks listed; listed=only site week list",
    )
    args = parser.parse_args()

    try:
        groups = load_groups(args.groups, args.groups_file)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1

    if not groups:
        print("Укажи группы аргументами или через -f groups.txt", file=sys.stderr)
        return 1

    http = MaiHttp(
        timeout=args.timeout,
        retries=args.retries,
        retry_delay=max(args.delay, 1.5),
        referer=WARMUP_URL,
    )
    session = MaiSession(http)

    outdir = Path(args.outdir)
    combined_rows: list[tuple[str, LessonRow]] = []
    any_ok = False

    for group in groups:
        print("-" * 40)
        try:
            group_name, rows, failed = scrape_group(
                session,
                group,
                delay=args.delay,
                semester=args.semester,
            )
        except Exception as exc:
            print(f"Group {group}: FAILED ({exc})", file=sys.stderr)
            continue

        if not rows:
            print(f"Group {group_name}: no lessons")
            continue

        any_ok = True
        if args.output or args.combined:
            for row in rows:
                combined_rows.append((group_name, row))
        else:
            path = outdir / safe_filename(group_name)
            write_csv(path, group_name, rows, delimiter=args.delimiter)
            print(f"Saved {len(rows)} rows to {path}")

        if failed:
            print(
                f"Warning: failed weeks for {group_name}: {', '.join(map(str, failed))}",
                file=sys.stderr,
            )

    if args.output or args.combined:
        if not combined_rows:
            print("No lessons collected.", file=sys.stderr)
            return 1
        path = Path(args.output) if args.output else outdir / "groups_schedule.csv"
        # flatten write
        flat = []
        # reuse writer via temporary LessonRow list per group write differently
        fieldnames = [
            "группа",
            "неделя",
            "даты_недели",
            "дата",
            "день",
            "время",
            "предмет",
            "тип",
            "тип_полный",
            "преподаватель",
            "аудитория",
        ]
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter=args.delimiter)
            writer.writeheader()
            for group_name, row in combined_rows:
                writer.writerow(
                    {
                        "группа": group_name,
                        "неделя": row.week,
                        "даты_недели": row.week_dates,
                        "дата": row.date,
                        "день": row.day,
                        "время": row.time,
                        "предмет": row.subject,
                        "тип": row.type_code,
                        "тип_полный": row.type_full,
                        "преподаватель": row.teacher,
                        "аудитория": row.room,
                    }
                )
        print(f"Saved {len(combined_rows)} rows to {path}")

    return 0 if any_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
