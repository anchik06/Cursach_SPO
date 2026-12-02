# Скрипты расписания МАИ

Исходные скрипты:

- `fetch_group_schedule.py` — расписание группы по всем неделям → CSV;
- `fetch_teacher_schedule.py` — расписание преподавателя по GUID → CSV;
- `mai_http.py` — общий HTTP-клиент.

## Установка

```powershell
..\..\.venv\Scripts\pip install -r requirements.txt
```

## Сбор расписания Института №3

Список групп: `groups_institute3.txt` (182 группы).

```powershell
python fetch_group_schedule.py -f groups_institute3.txt --outdir output/institute3 --delay 0.8 --semester listed
```

Собирать лучше батчами по курсам, чтобы можно было прерваться. Например, для 1 курса:

```powershell
python fetch_group_schedule.py -f groups_institute3.txt --outdir output\institute3 --delay 0.8 --semester listed
```

Можно собирать батчами по курсам: раздели `groups_institute3.txt` на несколько файлов и запускай их по очереди.

CSV складываются в `scripts/output/` — эта папка не коммитится в git.

## Импорт в PostgreSQL

```powershell
cd ..\backend
..\..\.venv\Scripts\python manage.py import_schedule ..\scripts\output\institute3 --dry-run
..\..\.venv\Scripts\python manage.py import_schedule ..\scripts\output\institute3
```

Команда принимает как один CSV, так и папку с CSV.

После импорта обязательно удалить исключённые занятия и аудитории:

```powershell
..\..\.venv\Scripts\python.exe manage.py purge_excluded
```

Импорт не фильтрует военную кафедру, физкультуру и `Кафедры 317` —
это делает `purge_excluded`.

## Тестовый каталог аудиторий

```powershell
# из папки backend
..\..\.venv\Scripts\python.exe manage.py generate_test_catalog ..\scripts\output\institute3_catalog_test.csv
..\..\.venv\Scripts\python.exe manage.py load_catalog ..\scripts\output\institute3_catalog_test.csv
```

Правила: лекционные аудитории — 150–200 мест, остальные — 20–40,
залы — 200. Доска — 90%, компьютер — 75%, проектор — 60% при наличии
компьютера; для лекционных — доска 100%, проектор 90%, компьютер 10%
при наличии проектора.

## Важно

- Между запросами нужна пауза, иначе сайт МАИ начинает отдавать ошибки.
- Аудитории, созданные импортом, имеют `capacity=0` и `is_active=False`.
  Их нужно заполнить через `python manage.py load_catalog`.
