from pathlib import Path
from datetime import datetime
import shutil
import subprocess
import sys
import re

BASE = Path("cloud_ai")
MATCHER = BASE / "smart_skill_matcher.py"
PLANNER = BASE / "task_planner.py"
STAMP = datetime.now().strftime("%Y%m%d_%H%M%S")
FILES = [MATCHER, PLANNER]
BACKUPS = {}

def replace_regex(source, pattern, replacement, label):
    updated, count = re.subn(pattern, replacement, source, count=1, flags=re.M)
    if count != 1:
        raise RuntimeError(f"{label}: expected one match, got {count}")
    return updated

def rollback(error):
    print("\nINSTALLATION FAILED:", error)
    for target, backup in BACKUPS.items():
        if backup.exists():
            shutil.copy2(backup, target)
            print("RESTORED:", target)
    raise SystemExit(1)

try:
    for path in FILES:
        if not path.is_file():
            raise RuntimeError(f"Missing file: {path}")

    mt = MATCHER.read_text(encoding="utf-8")
    pt = PLANNER.read_text(encoding="utf-8")

    if "def recommend_for_task(" in mt or "SMART TASK PLANNING INTEGRATION" in pt:
        raise RuntimeError("Integration already present. No changes made.")

    for path in FILES:
        backup = path.with_name(path.name + ".backup_smartplan_v2_" + STAMP)
        shutil.copy2(path, backup)
        BACKUPS[path] = backup
        print("BACKUP:", backup)

    helper = '''

def recommend_for_task(task, limit=3):
    """Return ranked recommendations without prompting or saving."""
    query = tokens(task)
    if not query:
        return []

    ranked = []
    for item in load_catalog().values():
        reference = tokens(
            item["name"] + " " + item["description"] + " " +
            " ".join(item["examples"])
        )
        overlap = query & reference
        lexical = len(overlap) / len(query) * 100

        total = item["completed"] + item["failed"]
        performance = item["completed"] / total * 100 if total else None
        score = lexical * 0.80 + performance * 0.20 if performance is not None else lexical

        ranked.append({
            "name": item["name"],
            "intent_fit": intent_fit(task, item["name"], item["description"]),
            "match_score": round(score, 2),
            "keyword_match": round(lexical, 2),
            "matched_keywords": sorted(overlap),
        })

    ranked.sort(
        key=lambda x: (x["intent_fit"], x["match_score"], x["keyword_match"]),
        reverse=True,
    )
    return [x for x in ranked if x["keyword_match"] > 0][:limit]

'''

    mt = replace_regex(mt, r"^def main\(\):", helper + "\ndef main():",
                       "Matcher helper insertion")

    pt = replace_regex(
        pt,
        r"^from memory import remember_task, search_task$",
        "from memory import remember_task, search_task\n"
        "from smart_skill_matcher import recommend_for_task",
        "Planner import",
    )

    pt = replace_regex(
        pt,
        r"^def create_plan\(task, project=None\):$",
        "def create_plan(task, project=None):",
        "Planner function check",
    )

    planning_code = '''    # SMART TASK PLANNING INTEGRATION
    recommendations = recommend_for_task(task, limit=3)
    selected_info = None

    if recommendations:
        print("\\\\n===== SMART SKILL RECOMMENDATIONS =====")
        for index, item in enumerate(recommendations, 1):
            print(
                f"{index}. {item['name']} | "
                f"Match: {item['match_score']}% | "
                f"Intent: {item['intent_fit']}"
            )

        print("0. Use existing automatic keyword matching")
        choice = input("Select recommended skill: ").strip()

        if choice.isdigit() and 1 <= int(choice) <= len(recommendations):
            candidate = recommendations[int(choice) - 1]["name"]
            registered = skills.get(candidate)

            if isinstance(registered, dict):
                allowed = registered.get("projects", [])
                permitted = (
                    project is None or "all" in allowed or project in allowed
                )
                if permitted:
                    selected_info = {
                        "name": candidate,
                        "description": registered.get("description", ""),
                        "projects": allowed,
                    }
                else:
                    print("Skill is not permitted for this project.")
            else:
                print("Skill is not in the approved registry.")
        elif choice != "0":
            print("Invalid selection; using automatic matching.")

'''

    pt = replace_regex(
        pt,
        r"^    command = task\.lower\(\)$",
        planning_code + "    command = task.lower()",
        "Planner recommendation flow",
    )

    selected_code = '''    if selected_info and not any(
        item.get("name") == selected_info["name"] for item in matched
    ):
        matched.insert(0, selected_info)

'''

    pt = replace_regex(
        pt,
        r"^    steps = \[$",
        selected_code + "    steps = [",
        "Selected skill insertion",
    )

    MATCHER.write_text(mt, encoding="utf-8")
    PLANNER.write_text(pt, encoding="utf-8")

    check = subprocess.run(
        [sys.executable, "-m", "py_compile", str(MATCHER), str(PLANNER)],
        capture_output=True, text=True,
    )
    if check.returncode:
        raise RuntimeError("Syntax check failed:\n" + check.stderr)

    sys.path.insert(0, str(BASE.resolve()))
    from smart_skill_matcher import recommend_for_task

    results = recommend_for_task("Check fruits_1 video status")
    if not results or results[0]["name"].lower().replace(" ", "_") != "video_status_checker":
        raise RuntimeError("Video status recommendation test failed.")

    text = PLANNER.read_text(encoding="utf-8")
    required = [
        "SMART TASK PLANNING INTEGRATION",
        "selected_info",
        "recommend_for_task",
    ]
    if not all(x in text for x in required):
        raise RuntimeError("Planner integration verification failed.")

    print("\n===== TEST RESULTS =====")
    print("Syntax check: PASS")
    print("Matcher function: PASS")
    print("Video status ranking: PASS")
    print("Top recommendation:", results[0]["name"])
    print("Planner integration: PASS")
    print("\nTASKS: NOT MODIFIED")
    print("MEMORY: NOT MODIFIED")
    print("EXECUTION: DISABLED")
    print("\nSMART PLANNING INTEGRATION: SUCCESS")

except Exception as error:
    rollback(error)
