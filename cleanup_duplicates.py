
import sqlite3
import shutil
import os

DATABASE = "studymatch.db"

# Make a backup before changing anything
if os.path.exists(DATABASE):
    shutil.copy2(DATABASE, "studymatch_backup.db")
else:
    print("Database not found. Make sure this file is in your StudyMatch folder.")
    raise SystemExit

connection = sqlite3.connect(DATABASE)

# Keep the oldest copy of each identical session
cursor = connection.execute("""
    DELETE FROM study_sessions
    WHERE id NOT IN (
        SELECT MIN(id)
        FROM study_sessions
        GROUP BY
            organizer_id,
            partner_id,
            course,
            session_date,
            session_time,
            COALESCE(location, ''),
            COALESCE(meeting_link, ''),
            COALESCE(notes, ''),
            status
    )
""")

connection.commit()

print("Duplicate sessions removed:", cursor.rowcount)

remaining = connection.execute("""
    SELECT COUNT(*) FROM study_sessions
""").fetchone()[0]

print("Study sessions remaining:", remaining)

connection.close()
