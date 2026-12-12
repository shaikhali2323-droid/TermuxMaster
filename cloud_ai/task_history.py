import json
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent
TASKS = BASE / "tasks"
MEMORY = BASE / "memory" / "history.jsonl"

def load_memory():
    entries = []
    if MEMORY.exists():
        for line in MEMORY.read_text(encoding="utf-8").splitlines():
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return entries

def sync_tasks():
    MEMORY.parent.mkdir(parents=True, exist_ok=True)
    entries = load_memory()

    saved_ids = {
        item.get("task_id")
        for item in entries
        if item.get("task_id")
    }

    added = 0

    for file in sorted(TASKS.glob("task_*.json")):
        try:
            task = json.loads(file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue

        task_id = file.name

        if task_id in saved_ids:
            continue

        entry = {
            "time": task.get("created_at", datetime.now().astimezone().isoformat()),
            "project": task.get("project") or "general",
            "memory": "Task planned: " + task.get("task", "Unnamed task"),
            "task_id": task_id,
            "status": task.get("status", "planned")
        }

        with MEMORY.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

        saved_ids.add(task_id)
        added += 1

    print("Memory sync complete.")
    print("New task records:", added)
    print("Already recorded:", len(saved_ids) - added)

def show_history():
    if not TASKS.exists():
        print("No task history available.")
        return

    files = sorted(TASKS.glob("task_*.json"))

    print("\n===== CLOUD AI TASK HISTORY =====")
    print("Total tasks:", len(files))

    for file in files:
        try:
            task = json.loads(file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue

        print("\nTask:", task.get("task", "Unknown"))
        print("Project:", task.get("project") or "Not specified")
        print("Status:", task.get("status", "unknown"))
        print("File:", file.name)

if __name__ == "__main__":
    sync_tasks()
    show_history()
