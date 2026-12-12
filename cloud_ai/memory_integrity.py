import json
from pathlib import Path
from collections import Counter

BASE = Path(__file__).resolve().parent
MEMORY = BASE / "memory" / "history.jsonl"
TASKS = BASE / "tasks"

def main():
    print("\n===== CLOUD AI MEMORY INTEGRITY CHECK =====")

    if not MEMORY.exists():
        print("ERROR: Memory file not found.")
        return 1

    records = []
    malformed = 0

    for line_no, line in enumerate(
        MEMORY.read_text(encoding="utf-8").splitlines(), 1
    ):
        try:
            item = json.loads(line)
            if isinstance(item, dict) and item.get("task_id"):
                records.append((line_no, item))
        except json.JSONDecodeError:
            malformed += 1
            print(f"INVALID JSON: line {line_no}")

    ids = [item["task_id"] for _, item in records]
    counts = Counter(ids)

    duplicates = {k: v for k, v in counts.items() if v > 1}
    missing = []
    mismatches = []
    suspicious_completed = []

    for line_no, item in records:
        task_id = item["task_id"]
        task_file = TASKS / task_id

        if not task_file.is_file():
            missing.append(task_id)
            continue

        try:
            task = json.loads(task_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            mismatches.append((task_id, "Invalid task JSON"))
            continue

        for field in ("project", "status"):
            if item.get(field) != task.get(field):
                mismatches.append((
                    task_id,
                    f"{field}: memory={item.get(field)!r}, file={task.get(field)!r}"
                ))

        if (
            task.get("status") == "completed"
            and task.get("task") == "Check fruits_1 video status"
            and (
                task.get("project") != "TermuxMaster"
                or "video_status_checker" not in [
                    s.get("name") for s in task.get("matched_skills", [])
                    if isinstance(s, dict)
                ]
            )
        ):
            suspicious_completed.append(task_id)

    print("\nMemory task records:", len(records))
    print("Malformed lines:", malformed)

    print("\n--- DUPLICATE TASK IDs ---")
    if duplicates:
        for task_id, count in duplicates.items():
            print(task_id, "| records:", count)
    else:
        print("None")

    print("\n--- MISSING TASK FILES ---")
    for item in missing:
        print(item)
    if not missing:
        print("None")

    print("\n--- MEMORY / JSON MISMATCHES ---")
    for task_id, reason in mismatches:
        print(task_id, "|", reason)
    if not mismatches:
        print("None")

    print("\n--- SUSPICIOUS COMPLETED TASKS ---")
    for task_id in sorted(set(suspicious_completed)):
        print(task_id)
    if not suspicious_completed:
        print("None")

    print("\nREAD-ONLY CHECK COMPLETE. No files were modified.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
