from pathlib import Path
from datetime import datetime
import ast
import hashlib
import os
import py_compile
import shutil
import sys
import types

ROOT = Path.cwd()
PLANNER = ROOT / "cloud_ai" / "task_planner.py"
READER = ROOT / "cloud_ai" / "recommendation_reader.py"

MARKER = "SMART_SAVED_RECOMMENDATION_BRIDGE_V1"

HELPER = r'''
def apply_saved_recommendation(task, project, skills, recommendations):
    """
    Give an exact-task saved recommendation priority in the displayed list.
    Never auto-select a skill or create a task.
    """
    if not isinstance(recommendations, list) or not recommendations:
        return recommendations

    try:
        from recommendation_reader import load_latest_recommendation

        saved = load_latest_recommendation()

        if saved.get("execution_authorized") is not False:
            print("Saved recommendation skipped: execution safety check failed.")
            return recommendations

        if saved.get("task_created") is not False:
            print("Saved recommendation skipped: task safety check failed.")
            return recommendations

        def normalize(value):
            return " ".join(str(value).lower().split())

        if normalize(task) != normalize(saved.get("task_description", "")):
            return recommendations

        saved_items = saved.get("recommendations", [])
        if not saved_items or not isinstance(saved_items[0], dict):
            return recommendations

        skill_name = saved_items[0].get("name")
        if not isinstance(skill_name, str) or not skill_name.strip():
            return recommendations

        # Approved registry validation.
        registered = skills.get(skill_name)
        if not isinstance(registered, dict):
            print("Saved recommendation skipped: skill is not approved.")
            return recommendations

        # Project permission validation.
        allowed = registered.get("projects", [])
        permitted = (
            project is None
            or "all" in allowed
            or project in allowed
        )

        if not permitted:
            print("Saved recommendation skipped: project permission denied.")
            return recommendations

        # Only reorder a skill already present in current live recommendations.
        index = next(
            (
                i for i, item in enumerate(recommendations)
                if isinstance(item, dict)
                and item.get("name") == skill_name
            ),
            None
        )

        if index is None:
            print("Saved recommendation skipped: not in current recommendations.")
            return recommendations

        if index > 0:
            recommendations.insert(0, recommendations.pop(index))

        print("Saved recommendation exact-task match: PASS")
        print("Approved skill validation: PASS")
        print("Project permission: PASS")
        print("Saved skill priority:", skill_name)
        print("Manual user selection: REQUIRED")

    except Exception as exc:
        # Reader failure must never break normal task planning.
        print("Saved recommendation bridge safely skipped:", exc)

    return recommendations
'''

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def snapshot(paths):
    result = {}
    for folder in paths:
        if folder.exists():
            for item in folder.rglob("*"):
                if item.is_file() and not item.is_symlink():
                    result[str(item)] = digest(item)
    return result

def test_helper(source):
    tree = ast.parse(source)
    node = next(
        (
            n for n in tree.body
            if isinstance(n, ast.FunctionDef)
            and n.name == "apply_saved_recommendation"
        ),
        None
    )
    if node is None:
        raise RuntimeError("Bridge helper not found.")

    isolated = ast.Module(body=[node], type_ignores=[])
    namespace = {}
    exec(compile(isolated, "<bridge-test>", "exec"), namespace)
    apply = namespace["apply_saved_recommendation"]

    saved_data = {
        "task_description": "Analyze system logs and identify errors",
        "recommendations": [{"name": "error_analyzer"}],
        "execution_authorized": False,
        "task_created": False
    }

    fake_reader = types.ModuleType("recommendation_reader")
    fake_reader.load_latest_recommendation = lambda: saved_data

    previous = sys.modules.get("recommendation_reader")
    sys.modules["recommendation_reader"] = fake_reader

    try:
        skills = {
            "error_analyzer": {
                "description": "Analyze errors",
                "projects": ["all"]
            }
        }

        # Exact task should promote saved skill.
        candidates = [
            {"name": "system_monitor"},
            {"name": "error_analyzer"}
        ]
        result = apply(
            "Analyze system logs and identify errors",
            "TermuxMaster", skills, candidates
        )
        assert result[0]["name"] == "error_analyzer"

        # Different task must not promote it.
        candidates = [
            {"name": "system_monitor"},
            {"name": "error_analyzer"}
        ]
        result = apply(
            "Create a new video",
            "TermuxMaster", skills, candidates
        )
        assert result[0]["name"] == "system_monitor"

        # Project scope denial must not promote it.
        restricted = {
            "error_analyzer": {
                "description": "Analyze errors",
                "projects": ["AnotherProject"]
            }
        }
        candidates = [
            {"name": "system_monitor"},
            {"name": "error_analyzer"}
        ]
        result = apply(
            "Analyze system logs and identify errors",
            "TermuxMaster", restricted, candidates
        )
        assert result[0]["name"] == "system_monitor"

        # Unapproved skill must not be promoted.
        candidates = [
            {"name": "system_monitor"},
            {"name": "error_analyzer"}
        ]
        result = apply(
            "Analyze system logs and identify errors",
            "TermuxMaster", {}, candidates
        )
        assert result[0]["name"] == "system_monitor"

        # Saved skill absent from current recommendations.
        candidates = [{"name": "system_monitor"}]
        result = apply(
            "Analyze system logs and identify errors",
            "TermuxMaster", skills, candidates
        )
        assert result[0]["name"] == "system_monitor"

        return True
    finally:
        if previous is None:
            sys.modules.pop("recommendation_reader", None)
        else:
            sys.modules["recommendation_reader"] = previous

def main():
    if not PLANNER.is_file():
        raise RuntimeError("task_planner.py not found.")

    if not READER.is_file():
        raise RuntimeError("recommendation_reader.py not found.")

    original = PLANNER.read_text(encoding="utf-8")

    if MARKER in original:
        print("Bridge already installed.")
        print("No changes made.")
        return

    anchor = (
        "    recommendations = recommend_for_task(task, limit=3)\n"
        "    selected_info = None"
    )

    if original.count(anchor) != 1:
        raise RuntimeError(
            "Planner integration anchor is missing or ambiguous. "
            "No changes made."
        )

    if "def create_plan(" not in original:
        raise RuntimeError("create_plan() not found.")

    helper_block = (
        "\n\n" + HELPER.strip("\n") + "\n\n"
    )

    updated = original.replace(
        "def create_plan(",
        helper_block + "def create_plan(",
        1
    )

    invocation = (
        "    recommendations = recommend_for_task(task, limit=3)\n"
        f"    # {MARKER}\n"
        "    recommendations = apply_saved_recommendation(\n"
        "        task, project, skills, recommendations\n"
        "    )\n"
        "    selected_info = None"
    )

    updated = updated.replace(anchor, invocation, 1)

    # Static syntax and integration checks before writing.
    ast.parse(updated)
    assert updated.count(MARKER) == 1
    assert "execution_enabled\": False" in updated
    assert "Select recommended skill:" in updated

    protected = [
        ROOT / "cloud_ai" / "tasks",
        ROOT / "cloud_ai" / "memory"
    ]
    before = snapshot(protected)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup = PLANNER.with_name(
        PLANNER.name + ".backup_bridge_" + stamp
    )
    temp = PLANNER.with_name(PLANNER.name + ".bridge_tmp")

    shutil.copy2(PLANNER, backup)
    print("Backup:", backup.name)

    try:
        temp.write_text(updated, encoding="utf-8")
        py_compile.compile(str(temp), doraise=True)

        # Unit tests run against the proposed source before replacement.
        test_helper(updated)
        print("Exact task matching test: PASS")
        print("Project permission test: PASS")
        print("Approved skill test: PASS")
        print("Missing candidate test: PASS")
        print("Manual selection preservation: PASS")

        os.replace(temp, PLANNER)

        # Final verification.
        check = PLANNER.read_text(encoding="utf-8")
        ast.parse(check)
        py_compile.compile(str(PLANNER), doraise=True)

        if MARKER not in check:
            raise RuntimeError("Installed bridge marker missing.")

        if snapshot(protected) != before:
            raise RuntimeError("Task or memory files changed.")

        print("\n===== INSTALLATION REPORT =====")
        print("Planner syntax: PASS")
        print("Bridge integration: PASS")
        print("Reader source: READ ONLY")
        print("Task files unchanged: PASS")
        print("Memory files unchanged: PASS")
        print("Manual skill selection: ENABLED")
        print("Automatic task creation: DISABLED")
        print("Task execution: DISABLED")
        print("Backup:", backup.name)
        print("\nSMART PLANNER BRIDGE: SUCCESS")

    except Exception:
        if backup.exists():
            shutil.copy2(backup, PLANNER)
            print("ROLLBACK: Original planner restored.")
        raise
    finally:
        if temp.exists():
            temp.unlink()

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("\nINSTALLATION FAILED:", exc)
        sys.exit(1)
