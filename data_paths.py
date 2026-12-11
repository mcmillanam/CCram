import os

from pathlib import Path


ROOT = Path(__file__).resolve().parent


# Use external storage when configured.
# Otherwise, preserve the existing local behavior.

DATA_DIR = Path(
    os.getenv(
        "COACH_CRAM_DATA_DIR",
        str(ROOT)
    )
).resolve()


DATA_DIR.mkdir(
    parents=True,
    exist_ok=True
)


DATABASE_PATH = DATA_DIR / "coach_cram.db"

STUDY_PLAN_FILE = DATA_DIR / "study_plan.txt"

MEMORY_FILE = DATA_DIR / "memory.md"

TRACE_DIR = DATA_DIR / "traces"

WORKSPACE = DATA_DIR / "workspace"


TRACE_DIR.mkdir(
    parents=True,
    exist_ok=True
)

WORKSPACE.mkdir(
    parents=True,
    exist_ok=True
)