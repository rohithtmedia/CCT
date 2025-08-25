from pathlib import Path

# Current directory (CCT)
base_dir = Path(".")

# Subdirectories
data_dir = base_dir / "data"
reports_dir = data_dir / "reports"

# Files to create in CCT root
files = [
    "main.py",
    "scraper.py",
    "database.py",
    "config.py",
    "scheduler.py",   # optional
    "test_setup.py"
]

# Create files in root
for file in files:
    file_path = base_dir / file
    file_path.touch(exist_ok=True)  # Creates empty file if not exists

# Create data/ and data/reports/ directories
reports_dir.mkdir(parents=True, exist_ok=True)

# Create placeholder for competitor_data.db (optional, SQLite can generate later)
db_path = data_dir / "competitor_data.db"
if not db_path.exists():
    db_path.touch()

print("✅ Structure created inside CCT!")
