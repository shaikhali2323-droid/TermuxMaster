import json
import re
import os
import shutil
from pathlib import Path
from datetime import datetime
from collections import defaultdict

BASE = Path(__file__).resolve().parent
TASK_DIR = BASE / "tasks"
MEMORY_FILE = BASE / "memory" / "history.jsonl"
LEARNING_DIR = BASE / "learning"
PROFILE = LEARNING_DIR / "skill_performance.json"

STOP = {
    "the", "and", "for", "with", "from", "this", "that",
    "task", "check", "create", "make", "use", "project",
    "video", "status", "a", "an", "to", "of", "in"
}

def tokens(value):
    return {
        x for x in re.findall(r"[a-zA-Z0-9_]+", str(value).lower())
        if len(x) > 2 and x not in STOP
    }

def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None

def get_skills(task):
    result = []
    values = task.get("matched_skills", [])
    if isinstance(values, str):
        values = [values]

    if isinstance(values, list):
        for item in values:
            if isinstance(item, str):
                result.append({"name": item, "description": ""})
            elif isinstance(item, dict) and item.get("name"):
                result.append({
                    "name": str(item["name"]),
                    "description": str(item.get("description", ""))
                })
    return result

def atomic_save(path, data):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )
    os.replace(temp, path)

def main():
    print("\n" + "=" * 52)
    print("          CLOUD AI SELF-LEARNING ENGINE")
    print("=" * 52)

    LEARNING_DIR.mkdir(parents=True, exist_ok=True)

    if not TASK_DIR.exists():
        print("ERROR: Task directory missing.")
        return

    task_files = sorted(TASK_DIR.glob("task_*.json"))
    memory_ids = set()

    if MEMORY_FILE.exists():
        for line in MEMORY_FILE.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(line)
                if item.get("task_id"):
                    memory_ids.add(item["task_id"])
            except Exception:
                pass

    stats = defaultdict(lambda: {
        "completed": 0,
        "failed": 0,
        "total": 0,
        "descriptions": [],
        "description": ""
    })

    counts = defaultdict(int)
    task_results = []
    ignored = 0
    malformed = 0

    for path in task_files:
        task = read_json(path)

        if not isinstance(task, dict):
            malformed += 1
            continue

        status = str(task.get("status", "")).lower()
        if status == "quarantined":
            ignored += 1
            continue

        if status not in ("completed", "failed"):
            ignored += 1
            continue

        counts[status] += 1
        description = str(task.get("task", ""))
        skills = get_skills(task)

        task_results.append({
            "task_id": path.name,
            "status": status,
            "task": description,
            "memory_linked": path.name in memory_ids
        })

        for skill in skills:
            name = skill["name"]
            entry = stats[name]
            entry["total"] += 1
            entry[status] += 1

            if skill["description"]:
                entry["description"] = skill["description"]

            if description and description not in entry["descriptions"]:
                entry["descriptions"].append(description)

    learned_skills = {}

    for name, item in stats.items():
        total = item["total"]
        success_rate = round(item["completed"] / total * 100, 2)

        learned_skills[name] = {
            "completed": item["completed"],
            "failed": item["failed"],
            "total": total,
            "success_rate_percent": success_rate,
            "description": item["description"],
            "successful_task_examples": [
                x["task"] for x in task_results
                if x["status"] == "completed"
                and any(s["name"] == name for s in get_skills(
                    read_json(TASK_DIR / x["task_id"]) or {}
                ))
            ][:20]
        }

    previous_version = None
    if PROFILE.exists():
        previous_version = read_json(PROFILE)

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = PROFILE.with_name(
            PROFILE.stem + ".backup_" + stamp + PROFILE.suffix
        )
        shutil.copy2(PROFILE, backup)
        print("Previous learning profile backed up:", backup.name)

    profile = {
        "engine": "Cloud AI Self-Learning Engine",
        "version": 1,
        "updated_at": datetime.now().astimezone().isoformat(),
        "learning_method": "Local task outcome and skill analysis",
        "source": "Task JSON files",
        "summary": {
            "task_files_scanned": len(task_files),
            "completed_tasks": counts["completed"],
            "failed_tasks": counts["failed"],
            "ignored_tasks": ignored,
            "quarantined_tasks_excluded": ignored,
            "malformed_task_files": malformed,
            "memory_records_linked": sum(
                1 for x in task_results if x["memory_linked"]
            ),
            "skills_learned": len(learned_skills)
        },
        "skills": learned_skills
    }

    atomic_save(PROFILE, profile)

    print("\n===== LEARNING SUMMARY =====")
    print("Tasks scanned:", len(task_files))
    print("Completed:", counts["completed"])
    print("Failed:", counts["failed"])
    print("Ignored / quarantined:", ignored)
    print("Skills learned:", len(learned_skills))
    print("Knowledge saved:", PROFILE)

    print("\n===== SKILL PERFORMANCE =====")
    if not learned_skills:
        print("No completed/failed task skill data available.")
    else:
        for name, item in learned_skills.items():
            print(
                f"{name}: {item['success_rate_percent']}% "
                f"({item['completed']} completed / "
                f"{item['failed']} failed)"
            )

    print("\n===== NEW TASK SKILL RECOMMENDATION =====")
    new_task = input(
        "Enter a new task description (or press Enter to skip): "
    ).strip()

    if new_task and learned_skills:
        query = tokens(new_task)
        ranked = []

        for name, item in learned_skills.items():
            reference = tokens(name + " " + item["description"])
            for example in item["successful_task_examples"]:
                reference |= tokens(example)

            overlap = len(query & reference)
            score = round(
                overlap / max(1, len(query)) * 100, 2
            )
            ranked.append((score, name, item))

        ranked.sort(reverse=True)

        for score, name, item in ranked[:3]:
            print(
                f"- {name}: match {score}% | "
                f"historical success {item['success_rate_percent']}%"
            )
        print("Recommendation only. User approval required.")
    elif new_task:
        print("Not enough historical skill data to recommend.")

    print("\n===== FINAL VERIFICATION =====")
    saved = read_json(PROFILE)
    if saved and saved.get("engine") == "Cloud AI Self-Learning Engine":
        print("PROFILE SAVE: PASS")
        print("PROFILE READBACK: PASS")
    else:
        print("PROFILE VERIFICATION: FAILED")
        return

    print("Original task files: NOT MODIFIED")
    print("Original memory file: NOT MODIFIED")
    print("Automatic execution: DISABLED")
    print("\nSELF-LEARNING ENGINE COMPLETED")
    print("=" * 52)

if __name__ == "__main__":
    main()
