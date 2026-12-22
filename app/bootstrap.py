"""Apply the schema and ordered, repeatable SQL migrations on Compose startup."""

from pathlib import Path

from app.database import connect


def main():
    root = Path(__file__).resolve().parents[1] / "db"
    with connect() as connection:
        # Migration files manage their own transactions.
        connection.autocommit = True
        for script in [
            root / "schema.sql",
            *sorted((root / "migrations").glob("*.sql")),
        ]:
            connection.execute(script.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
