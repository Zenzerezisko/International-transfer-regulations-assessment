"""Run the browser-test API against a fresh, disposable SQLite database."""

import os
import tempfile
from pathlib import Path
import sys

import uvicorn

project_root = Path(__file__).resolve().parents[2]
os.chdir(project_root)
sys.path.insert(0, str(project_root))

with tempfile.TemporaryDirectory(prefix="cross-border-e2e-") as temporary_directory:
    database_path = Path(temporary_directory) / "assessments.sqlite"
    os.environ["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, log_level="warning")
