import json
import re
import subprocess
import sys
import argparse
from pathlib import Path

BASE = Path(__file__).resolve().parent
TASKS_DIR = BASE / "tasks"
CHECKER = BASE / "video_status_checker.py"

PATTERN = re.compile(
    r"check\s+([a-zA-Z0-9_-]+)\s+video\s+status",
    re.IGNORECASE
)


def execute(task_file, approved=False):
    task_path = Path(task_file).resolve()

    if task_path.parent != TASKS_DIR.resolve():
        print("BLOCKED: Invalid task location.")
        return 4

    if not task_path.is_file():
        print("ERROR: Task file not found.")
        return 4

    try:
        task = json.loads(task_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print("ERROR:", error)
        return 4

    if not isinstance(task, dict) or not approved:
        print("BLOCKED: Valid task and explicit approval required.")
        return 4

    if task.get("status") != "planned":
        print("BLOCKED: Task must be planned.")
        return 4

    if task.get("execution_enabled") is not False:
        print("BLOCKED: execution_enabled must be False.")
        return 4

    if task.get("project") != "TermuxMaster":
        print("BLOCKED: Only TermuxMaster allowed.")
        return 4

    skills = task.get("matched_skills", [])
    if not isinstance(skills, list) or not any(
        isinstance(item, dict)
        and item.get("name") == "video_status_checker"
        for item in skills
    ):
        print("BLOCKED: Video status skill not matched.")
        return 4

    command = task.get("task", "")
    match = PATTERN.fullmatch(command.strip()) if isinstance(command, str) else None

    if not match:
        print("BLOCKED: Unsupported task.")
        return 4

    video_name = match.group(1)

    if not CHECKER.is_file():
        print("ERROR: Checker not found.")
        return 3

    print("===== APPROVED READ-ONLY EXECUTION =====")
    print("Video:", video_name)

    try:
        result = subprocess.run(
            [sys.executable, str(CHECKER), video_name],
            cwd=BASE.parent,
            capture_output=True,
            text=True,
            timeout=90,
            check=False
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        print("ERROR:", error)
        return 3

    print(result.stdout)

    if result.stderr:
        print("STDERR:")
        print(result.stderr)

    if result.returncode != 0:
        return 3

    statuses = re.findall(
        r"^\s*(COMPLETED|INCOMPLETE|ERROR)\s*$",
        result.stdout,
        re.MULTILINE
    )

    if len(statuses) != 1:
        print("ERROR: Could not determine one final checker status.")
        return 3

    status = statuses[0]
    print("Detected result:", status)

    return {"COMPLETED": 0, "INCOMPLETE": 2, "ERROR": 3}[status]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("task_file")
    parser.add_argument("--approved", action="store_true")
    args = parser.parse_args()

    sys.exit(execute(args.task_file, args.approved))
