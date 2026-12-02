from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from rooms.importers import ImportStats, import_schedule


def merge_stats(total, stats, prefix=""):
    total.rows += stats.rows
    total.created += stats.created
    total.updated += stats.updated
    total.unchanged += stats.unchanged
    total.skipped += stats.skipped
    total.without_room += stats.without_room
    total.buildings_created += stats.buildings_created
    total.rooms_created += stats.rooms_created
    total.errors.extend(f"{prefix}{error}" for error in stats.errors)
    total.conflicts.extend(f"{prefix}{conflict}" for conflict in stats.conflicts)


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("csv")
        parser.add_argument(
            "--source",
            choices=["auto", "group", "teacher"],
            default="auto",
        )
        parser.add_argument("--delimiter", default=";")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        source_path = Path(options["csv"])
        if not source_path.exists():
            raise CommandError(f"Путь не найден: {source_path}")

        if source_path.is_dir():
            files = sorted(source_path.glob("*.csv"))
            if not files:
                raise CommandError(f"В папке нет CSV-файлов: {source_path}")
            stats = ImportStats()
            for path in files:
                try:
                    file_stats = import_schedule(
                        path,
                        source=options["source"],
                        delimiter=options["delimiter"],
                        dry_run=options["dry_run"],
                    )
                except (OSError, ValueError) as exc:
                    raise CommandError(f"{path.name}: {exc}") from exc
                merge_stats(stats, file_stats, prefix=f"{path.name}: ")
        else:
            try:
                stats = import_schedule(
                    source_path,
                    source=options["source"],
                    delimiter=options["delimiter"],
                    dry_run=options["dry_run"],
                )
            except (OSError, ValueError) as exc:
                raise CommandError(str(exc)) from exc

        if options["dry_run"]:
            self.stdout.write(self.style.WARNING("DRY RUN: изменения откатаны"))

        for error in stats.errors:
            self.stderr.write(self.style.WARNING(error))
        for conflict in stats.conflicts:
            self.stderr.write(self.style.WARNING(conflict))
