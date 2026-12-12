from pathlib import Path
from datetime import datetime
import json
import sys

BASE = Path(__file__).parent
MEMORY = BASE / "memory" / "history.jsonl"

def remember(text, project="general"):
    MEMORY.parent.mkdir(parents=True, exist_ok=True)

    entry = {
        "time": datetime.now().isoformat(),
        "project": project,
        "memory": text
    }

    with MEMORY.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    print("Memory saved successfully.")

def remember_task(text, project="general", task_id=None, status="planned"):
    MEMORY.parent.mkdir(parents=True, exist_ok=True)

    if task_id and MEMORY.exists():
        for line in MEMORY.read_text(encoding="utf-8").splitlines():
            try:
                if json.loads(line).get("task_id") == task_id:
                    print("Task memory already exists.")
                    return
            except json.JSONDecodeError:
                continue

    entry = {
        "time": datetime.now().astimezone().isoformat(),
        "project": project,
        "memory": text,
        "task_id": task_id,
        "status": status
    }

    with MEMORY.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    print("Task memory saved successfully.")


def show_memory():
    if not MEMORY.exists():
        print("No memory available.")
        return

    for line in MEMORY.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
            print(
                item["time"],
                "|", item["project"],
                "|", item["memory"]
            )
        except json.JSONDecodeError:
            continue

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "add":
        remember("Cloud AI Project Manager detected 10 projects.")
    else:
        show_memory()


def search_task(task_text=None, project=None, status=None):
    """Search task history without modifying stored records."""
    if not MEMORY.exists():
        return []

    query = " ".join((task_text or "").casefold().split())
    results = []

    for line in MEMORY.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue

        if not isinstance(item, dict) or not item.get("task_id"):
            continue

        if query:
            memory_text = " ".join(
                str(item.get("memory", "")).casefold().split()
            )
            if query not in memory_text:
                continue

        if project and item.get("project") != project:
            continue

        if status and item.get("status") != status:
            continue

        results.append(item)

    return results


def show_task_search(task_text=None, project=None, status=None):
    results = search_task(task_text, project, status)

    print("\\n===== TASK MEMORY SEARCH =====")

    if not results:
        print("No matching task history found.")
        return

    for item in results:
        print("Task ID:", item.get("task_id"))
        print("Project:", item.get("project"))
        print("Status:", item.get("status", "unknown"))
        print("Memory:", item.get("memory"))
        print("-" * 35)
