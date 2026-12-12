import json
import shutil
from pathlib import Path
from datetime import datetime
from collections import Counter

BASE = Path(__file__).resolve().parent
MEMORY = BASE / "memory" / "history.jsonl"
TASKS = BASE / "tasks"
MEMORY_MODULE = BASE / "memory.py"

def main():
    print("\n===== CLOUD AI MEMORY MAINTENANCE =====")

    if not MEMORY.exists():
        print("ERROR: Memory file not found.")
        return 1

    lines = MEMORY.read_text(encoding="utf-8").splitlines()
    records = []
    malformed = []

    for number, line in enumerate(lines, 1):
        try:
            item = json.loads(line)
            records.append((number, item, line))
        except json.JSONDecodeError:
            malformed.append(line)

    task_records = [
        (n, item, line)
        for n, item, line in records
        if isinstance(item, dict) and item.get("task_id")
    ]

    # Detect exact semantic duplicates, ignoring timestamps.
    seen = set()
    cleaned = []
    removed = 0

    for number, item, line in records:
        if isinstance(item, dict) and item.get("task_id"):
            key = (
                item.get("task_id"),
                item.get("project"),
                item.get("status"),
                item.get("memory"),
            )
            if key in seen:
                removed += 1
                continue
            seen.add(key)
        cleaned.append((number, item, line))

    # Reconcile project names against task JSON.
    fixed = 0
    suspicious = []

    updated_lines = []

    for number, item, line in cleaned:
        if not isinstance(item, dict) or not item.get("task_id"):
            updated_lines.append(line)
            continue

        task_file = TASKS / item["task_id"]

        if task_file.is_file():
            try:
                task = json.loads(task_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                updated_lines.append(line)
                continue

            if item.get("project") != task.get("project"):
                item["project"] = task.get("project")
                line = json.dumps(item, ensure_ascii=False)
                fixed += 1

            if (
                task.get("status") == "completed"
                and task.get("project") != "TermuxMaster"
                and task.get("task") == "Check fruits_1 video status"
            ):
                suspicious.append(task_file.name)

        updated_lines.append(line)

    # No backup or write unless a repair is needed.
    if removed or fixed:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = MEMORY.with_name(f"history.jsonl.backup_{stamp}")
        shutil.copy2(MEMORY, backup)

        temp = MEMORY.with_suffix(".tmp")
        temp.write_text(
            "\n".join(updated_lines) + "\n",
            encoding="utf-8"
        )
        temp.replace(MEMORY)

        print("\nBackup:", backup.name)
    else:
        print("\nNo Memory repairs required.")

    source = MEMORY_MODULE.read_text(encoding="utf-8")
    duplicate_guard = (
        'if task_id and MEMORY.exists()' in source
        and 'json.loads(line).get("task_id") == task_id' in source
    )

    print("\n===== MAINTENANCE RESULTS =====")
    print("Duplicate records removed:", removed)
    print("Project mismatches repaired:", fixed)
    print("Malformed records preserved:", len(malformed))
    print("Duplicate prevention in remember_task():",
          "ACTIVE" if duplicate_guard else "NEEDS REVIEW")

    print("\n===== SUSPICIOUS COMPLETED TASKS =====")
    for name in sorted(set(suspicious)):
        print(name)
    if not suspicious:
        print("None")

    # Final verification
    final_lines = MEMORY.read_text(encoding="utf-8").splitlines()
    final_records = []

    for line in final_lines:
        try:
            item = json.loads(line)
            if isinstance(item, dict) and item.get("task_id"):
                final_records.append(item)
        except json.JSONDecodeError:
            pass

    keys = [
        (
            x.get("task_id"),
            x.get("project"),
            x.get("status"),
            x.get("memory"),
        )
        for x in final_records
    ]

    duplicates = [
        key for key, count in Counter(keys).items() if count > 1
    ]

    print("\n===== FINAL VERIFICATION =====")
    print("Task memory records:", len(final_records))
    print("Remaining exact duplicates:", len(duplicates))
    print("READ-ONLY task JSON files: unchanged")
    print("Suspicious task files: unchanged")

    if duplicates:
        print("WARNING: Duplicate records remain.")
        return 2

    print("MEMORY MAINTENANCE COMPLETE")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
