import json
import sys
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent
TASKS_DIR = BASE / "tasks"
MEMORY = BASE / "memory" / "history.jsonl"

ALLOWED = {"completed", "failed", "cancelled"}


def update_memory(task_id, status, task_name):
    MEMORY.parent.mkdir(parents=True, exist_ok=True)
    entries = []

    if MEMORY.exists():
        for line in MEMORY.read_text(encoding="utf-8").splitlines():
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    found = False

    for entry in entries:
        if entry.get("task_id") == task_id:
            entry["status"] = status
            entry["updated_at"] = datetime.now().astimezone().isoformat()
            entry["memory"] = f"Task {status}: {task_name}"
            found = True

    if not found:
        entries.append({
            "time": datetime.now().astimezone().isoformat(),
            "project": "general",
            "memory": f"Task {status}: {task_name}",
            "task_id": task_id,
            "status": status
        })

    temp = MEMORY.with_suffix(".jsonl.tmp")
    with temp.open("w", encoding="utf-8") as f:
        for entry in entries:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    temp.replace(MEMORY)


def main():
    if len(sys.argv) != 3:
        print("Usage: python cloud_ai/task_status.py TASK_FILE completed|failed|cancelled")
        return 4

    filename = sys.argv[1]
    new_status = sys.argv[2].lower()

    if new_status not in ALLOWED:
        print("BLOCKED: Invalid status.")
        return 4

    if Path(filename).name != filename or not filename.endswith(".json"):
        print("BLOCKED: Invalid task filename.")
        return 4

    task_path = TASKS_DIR / filename

    if not task_path.is_file():
        print("ERROR: Task not found.")
        return 4

    try:
        task = json.loads(task_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        print("ERROR: Invalid task JSON.")
        return 4

    if not isinstance(task, dict):
        print("ERROR: Invalid task structure.")
        return 4

    if task.get("status") != "planned":
        print("BLOCKED: Only planned tasks can be updated.")
        return 4

    task["status"] = new_status
    task["updated_at"] = datetime.now().astimezone().isoformat()

    temp = task_path.with_suffix(".json.tmp")
    with temp.open("w", encoding="utf-8") as f:
        json.dump(task, f, indent=4, ensure_ascii=False)

    temp.replace(task_path)

    update_memory(filename, new_status, task.get("task", "Unnamed task"))

    print("\n===== TASK STATUS UPDATED =====")
    print("Task:", task.get("task"))
    print("New status:", new_status.upper())
    print("Memory: UPDATED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
