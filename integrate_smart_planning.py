from pathlib import Path
from datetime import datetime
import shutil
import subprocess
import sys

BASE = Path("cloud_ai")
MATCHER = BASE / "smart_skill_matcher.py"
PLANNER = BASE / "task_planner.py"
STAMP = datetime.now().strftime("%Y%m%d_%H%M%S")
FILES = [MATCHER, PLANNER]
BACKUPS = {}

def abort(message):
    print("\nINSTALLATION FAILED:", message)
    for target, backup in BACKUPS.items():
        if backup.exists():
            shutil.copy2(backup, target)
            print("RESTORED:", target)
    raise SystemExit(1)

def replace_once(source, old, new, label):
    count = source.count(old)
    if count != 1:
        raise RuntimeError(f"{label}: expected 1 matching section, found {count}")
    return source.replace(old, new, 1)

try:
    for path in FILES:
        if not path.is_file():
            raise RuntimeError(f"Required file missing: {path}")

    matcher_text = MATCHER.read_text(encoding="utf-8")
    planner_text = PLANNER.read_text(encoding="utf-8")

    # Do not apply the integration twice.
    if "def recommend_for_task(" in matcher_text:
        raise RuntimeError("Matcher integration already exists; no changes made.")
    if "SMART TASK PLANNING INTEGRATION" in planner_text:
        raise RuntimeError("Planner integration already exists; no changes made.")

    for path in FILES:
        backup = path.with_name(path.name + ".backup_smartplan_" + STAMP)
        shutil.copy2(path, backup)
        BACKUPS[path] = backup
        print("BACKUP:", backup)

    # Add a reusable, non-interactive recommendation function.
    recommendation_function = '''

def recommend_for_task(task, limit=3):
    """Return ranked skill recommendations without prompting or saving."""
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
        score = (
            lexical * 0.80 + performance * 0.20
            if performance is not None else lexical
        )

        ranked.append({
            "name": item["name"],
            "intent_fit": intent_fit(task, item["name"], item["description"]),
            "match_score": round(score, 2),
            "keyword_match": round(lexical, 2),
            "matched_keywords": sorted(overlap),
        })

    ranked.sort(
        key=lambda x: (
            x["intent_fit"], x["match_score"], x["keyword_match"]
        ),
        reverse=True,
    )
    return [item for item in ranked if item["keyword_match"] > 0][:limit]

'''
    matcher_text = replace_once(
        matcher_text,
        "\ndef main():",
        recommendation_function + "\ndef main():",
        "Matcher recommendation function",
    )

    # Planner imports the shared recommendation function.
    planner_text = replace_once(
        planner_text,
        "from memory import remember_task, search_task",
        "from memory import remember_task, search_task\n"
        "from smart_skill_matcher import recommend_for_task",
        "Planner matcher import",
    )

    # Extend create_plan with an optional, validated skill selection.
    planner_text = replace_once(
        planner_text,
        "def create_plan(task, project=None):",
        "def create_plan(task, project=None, selected_skill=None):",
        "Planner function signature",
    )

    # Insert recommendation and selection after loading the skill registry.
    planner_text = replace_once(
        planner_text,
        '''    with open(SKILLS_FILE, "r", encoding="utf-8") as f:
        skills = json.load(f)
    command = task.lower()
''',
        '''    with open(SKILLS_FILE, "r", encoding="utf-8") as f:
        skills = json.load(f)

    # SMART TASK PLANNING INTEGRATION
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
                project_allowed = (
                    project is None or "all" in allowed or project in allowed
                )
                if project_allowed:
                    selected_skill = candidate
                    selected_info = {
                        "name": candidate,
                        "description": registered.get("description", ""),
                        "projects": allowed,
                    }
                else:
                    print("Selected skill is not allowed for this project.")
            else:
                print("Recommendation is not present in the approved skill registry.")

        elif choice != "0":
            print("Invalid selection; using automatic keyword matching.")

    elif selected_skill:
        print("No Smart Skill recommendation available; ignoring manual selection.")
        selected_skill = None

    command = task.lower()
''',
        "Planner recommendation flow",
    )

    # Add selected skill to matched skills without duplicating automatic matches.
    planner_text = replace_once(
        planner_text,
        '''    steps = [
''',
        '''    if selected_info and not any(
        item.get("name") == selected_info["name"] for item in matched
    ):
        matched.insert(0, selected_info)

    steps = [
''',
        "Planner selected skill insertion",
    )

    MATCHER.write_text(matcher_text, encoding="utf-8")
    PLANNER.write_text(planner_text, encoding="utf-8")

    # Compile both changed modules.
    result = subprocess.run(
        [
            sys.executable, "-m", "py_compile",
            str(MATCHER), str(PLANNER),
        ],
        capture_output=True, text=True,
    )
    if result.returncode:
        raise RuntimeError("Python syntax check failed:\n" + result.stderr)

    # Read-only functional test: no task creation or memory writes.
    sys.path.insert(0, str(BASE.resolve()))
    from smart_skill_matcher import recommend_for_task

    test_results = recommend_for_task("Check fruits_1 video status")
    if not test_results:
        raise RuntimeError("Recommendation test returned no skills.")

    top = test_results[0]["name"].lower().replace(" ", "_")
    if top != "video_status_checker":
        raise RuntimeError(
            "Expected video_status_checker as top recommendation; got " + top
        )

    planner_check = PLANNER.read_text(encoding="utf-8")
    if "SMART TASK PLANNING INTEGRATION" not in planner_check:
        raise RuntimeError("Planner integration marker missing.")

    print("\n===== INSTALLATION TESTS =====")
    print("Python syntax: PASS")
    print("Smart recommendation function: PASS")
    print("Video-status ranking test: PASS")
    print("Top recommendation:", test_results[0]["name"])
    print("Planner integration: PASS")
    print("\nTASK FILES: NOT MODIFIED")
    print("MEMORY FILES: NOT MODIFIED")
    print("TASK EXECUTION: DISABLED")
    print("AUTOMATIC SKILL CREATION: DISABLED")
    print("\nSMART TASK PLANNING INTEGRATION: SUCCESS")

except Exception as error:
    abort(str(error))
