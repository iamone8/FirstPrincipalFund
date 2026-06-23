from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Show the configured default database backend and connection target."

    def handle(self, *args, **options):
        config = settings.DATABASES["default"]
        engine = config.get("ENGINE", "")
        if engine.endswith("sqlite3"):
            backend = "SQLite"
            name = config.get("NAME")
            if isinstance(name, Path):
                name = str(name)
            self.stdout.write(f"Database backend: {backend}")
            self.stdout.write(f"Database file: {name}")
            return

        if engine.endswith("postgresql"):
            self.stdout.write("Database backend: PostgreSQL")
            self.stdout.write(f"Database name: {config.get('NAME')}")
            self.stdout.write(f"Database host: {config.get('HOST')}")
            self.stdout.write(f"Database port: {config.get('PORT')}")
            self.stdout.write(f"Database user: {config.get('USER')}")
            return

        self.stdout.write(f"Database backend: {engine or 'unknown'}")
