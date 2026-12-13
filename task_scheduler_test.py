from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

LOG_FILE = LOG_DIR / "task_scheduler_test.log"

with LOG_FILE.open("a", encoding="utf-8") as file:
    file.write(
        f"SUCCESS: Windows Task Scheduler launched Python at "
        f"{datetime.now().isoformat()}\n"
    )
