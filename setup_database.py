import sqlite3
from pathlib import Path

project_folder = Path(__file__).resolve().parent

database_path = project_folder / "database" / "rasd.db"
schema_path = project_folder / "database" / "sqlite_schema.sql"

if not database_path.is_file():
    raise FileNotFoundError("RASD database file not found!")

if not schema_path.is_file():
    raise FileNotFoundError("SQLite schema file not found!")

connection = sqlite3.connect(database_path)

try:
    connection.execute("PRAGMA foreign_keys = ON")

    schema_sql = schema_path.read_text(encoding="utf-8")
    connection.executescript(schema_sql)

    tables = connection.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
          AND name NOT LIKE 'sqlite_%'
        ORDER BY name
    """).fetchall()

    print("RASD database tables:")
    for table in tables:
        print("-", table[0])

    print(f"\nTotal tables: {len(tables)}")

finally:
    connection.close()