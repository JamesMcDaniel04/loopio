"""Upgrade the database, preserving pre-Alembic MVP databases."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from loopforge.database import engine


def migrate() -> None:
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    tables = set(inspect(engine).get_table_names())
    if "traces" in tables and "alembic_version" not in tables:
        command.stamp(config, "head")
        print("Stamped existing LoopForge schema at the current migration.")
    else:
        command.upgrade(config, "head")
        print("Database migrations are current.")


if __name__ == "__main__":
    migrate()
