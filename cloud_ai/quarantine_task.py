
import json
import shutil
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent
TASKS = BASE / "tasks"
MEMORY = BASE / "memory" / "history.jsonl"
TARGET = "task_20261212_141248_698683.json"

def main():
    task_path = TASKS / TARGET

    if not task_path.is_file() or not MEMORY.is_file():
        print("BLOCKED: Required task or memory file missing.")
        return 1

    try:
        task = json.loads(task_path.read_text(encoding="utf-8"))
        lines = MEMORY.read_text(encoding="utf-8").splitlines()
    except (OSError, json.JSONDecodeError) as exc:
        print("BLOCKED:", exc)
        return 1

    skills = task.get("matched_skills", [])
    skill_names = [
        x.get("name") for x in skills if isinstance(x, dict)
    ]

    valid = (
        task.get("task") == "Check fruits_1 video status"
        and task.get("project") == "TermuxMaste"
        and task.get("status") == "completed"
        and task.get("execution_enabled") is False
        and "project_manager" in skill_names
    )

    if not valid:
        print("BLOCKED: Task does not match the exact quarantine criteria.")
        return 2

    parsed = []
    matches = 0

    for line in lines:
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            print("BLOCKED: Malformed memory line. No changes made.")
            return 3

        if isinstance(item, dict) and item.get("task_id") == TARGET:
            matches += 1
            if item.get("status") != "completed":
                print("BLOCKED: Memory status is not completed.")
                return 3
            item["status"] = "quarantined"
            item["memory"] = "Task quarantined: " + task["task"]
            item["updated_at"] = datetime.now().astimezone().isoformat()
            line = json.dumps(item, ensure_ascii=False)

        parsed.append(line)

    if matches != 1:
        print("BLOCKED: Expected exactly one matching memory record; found", matches)
        return 4

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    task_backup = task_path.with_name(TARGET + ".backup_" + stamp)
    memory_backup = MEMORY.with_name("history.jsonl.backup_" + stamp)

    try:
        shutil.copy2(task_path, task_backup)
        shutil.copy2(MEMORY, memory_backup)

        task["status"] = "quarantined"
        task["updated_at"] = datetime.now().astimezone().isoformat()
        task["quarantine_reason"] = (
            "Project name mismatch and unsupported skill for the read-only video checker."
        )

        task_tmp = task_path.with_suffix(".json.tmp")
        memory_tmp = MEMORY.with_suffix(".jsonl.tmp")

        task_tmp.write_text(
            json.dumps(task, ensure_ascii=False, indent=4) + "\n",
            encoding="utf-8"
        )
        memory_tmp.write_text("\n".join(parsed) + "\n", encoding="utf-8")

        task_tmp.replace(task_path)
        memory_tmp.replace(MEMORY)

    except Exception as exc:
        print("ERROR during maintenance:", exc)
        print("Backups, if created:", task_backup.name, memory_backup.name)
        return 5

    check_task = json.loads(task_path.read_text(encoding="utf-8"))
    check_memory = [
        json.loads(x) for x in MEMORY.read_text(encoding="utf-8").splitlines()
    ]
    check_records = [
        x for x in check_memory if x.get("task_id") == TARGET
    ]

    if (
        check_task.get("status") == "quarantined"
        and len(check_records) == 1
        and check_records[0].get("status") == "quarantined"
    ):
        print("\nQUARANTINE SUCCESSFUL")
        print("Task:", TARGET)
        print("Task and memory status: QUARANTINED")
        print("Task backup:", task_backup.name)
        print("Memory backup:", memory_backup.name)
        print("No other task was intentionally modified.")
        return 0

    print("WARNING: Final verification failed. Check backups.")
    return 6

if __name__ == "__main__":
    raise SystemExit(main())
