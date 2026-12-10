"""
One-time migration: copy existing StudyMatch SQLite data into PostgreSQL.

Run from the StudyMatch project folder after setting DATABASE_URL.
The script refuses to overwrite a PostgreSQL database that already contains
student, connection, or study-session records.
"""

import os
import sqlite3
import psycopg2
from pathlib import Path

SQLITE_FILE = Path(__file__).with_name("studymatch.db")
DATABASE_URL = os.environ.get("DATABASE_URL")

if not DATABASE_URL:
    raise SystemExit(
        "DATABASE_URL is missing. Set it to your Render PostgreSQL External Database URL."
    )

if not SQLITE_FILE.exists():
    raise SystemExit(f"Could not find {SQLITE_FILE}")

# Import the app's schema initializer and run it against PostgreSQL.
from app import init_db
init_db()

sqlite_connection = sqlite3.connect(SQLITE_FILE)
sqlite_connection.row_factory = sqlite3.Row

postgres_connection = psycopg2.connect(
    DATABASE_URL,
    sslmode="require"
)

try:
    with postgres_connection:
        with postgres_connection.cursor() as cursor:
            # Refuse to overwrite existing records.
            for table in ("students", "connections", "study_sessions"):
                cursor.execute(f"SELECT COUNT(*) FROM {table}")
                if cursor.fetchone()[0] > 0:
                    raise SystemExit(
                        f"PostgreSQL table '{table}' already contains data. "
                        "Migration stopped to avoid overwriting it."
                    )

            table_columns = {
                "students": (
                    "id, name, email, password_hash, courses, strengths, "
                    "needs_help, availability, study_preference"
                ),
                "connections": (
                    "id, sender_id, receiver_id, status, created_at"
                ),
                "study_sessions": (
                    "id, organizer_id, partner_id, course, session_date, "
                    "session_time, location, meeting_link, notes, status, created_at"
                ),
            }

            migrated_counts = {}

            for table, columns in table_columns.items():
                rows = sqlite_connection.execute(
                    f"SELECT {columns} FROM {table} ORDER BY id"
                ).fetchall()

                column_names = [item.strip() for item in columns.split(",")]
                placeholders = ", ".join(["%s"] * len(column_names))
                insert_sql = (
                    f"INSERT INTO {table} ({', '.join(column_names)}) "
                    f"VALUES ({placeholders})"
                )

                for row in rows:
                    cursor.execute(insert_sql, tuple(row))

                migrated_counts[table] = len(rows)

            # Reset PostgreSQL auto-increment sequences to the imported IDs.
            for table in ("students", "connections", "study_sessions"):
                cursor.execute(
                    f"""
                    SELECT setval(
                        pg_get_serial_sequence('{table}', 'id'),
                        GREATEST(COALESCE((SELECT MAX(id) FROM {table}), 1), 1),
                        COALESCE((SELECT MAX(id) FROM {table}), 0) > 0
                    )
                    """
                )

    print("Migration completed successfully!")
    for table, count in migrated_counts.items():
        print(f"{table}: {count} records copied")

finally:
    sqlite_connection.close()
    postgres_connection.close()
