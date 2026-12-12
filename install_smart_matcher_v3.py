import ast
import os
import sys
import importlib.util
from pathlib import Path
from datetime import datetime

ROOT = Path.cwd()
TARGET = ROOT / "cloud_ai" / "smart_skill_matcher.py"

if not TARGET.is_file():
    raise SystemExit("ERROR: smart_skill_matcher.py not found")

original = TARGET.read_text(encoding="utf-8")
backup = TARGET.with_name(
    TARGET.name + ".backup_v3_" +
    datetime.now().strftime("%Y%m%d_%H%M%S")
)

try:
    tree = ast.parse(original)
except SyntaxError as e:
    raise SystemExit(f"Existing source has syntax error: {e}")

node = next(
    (n for n in tree.body
     if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
     and n.name == "intent_fit"),
    None
)

if node is None:
    raise SystemExit("ERROR: intent_fit() not found. No changes made.")

replacement = r'''
def intent_fit(task, skill_name, description=""):
    """
    Generalized intent scoring.
    Uses task actions, skill metadata and object relevance.
    No project-specific or video-specific ranking rules.
    """
    import re

    STOP = {
        "the", "a", "an", "and", "or", "to", "for", "of",
        "in", "on", "with", "my", "me", "this", "that",
        "please", "task", "work", "do", "it", "is", "are",
        "be", "from", "by", "as", "at", "into", "your"
    }

    ACTION_GROUPS = {
        "inspect": {
            "check", "checker", "inspect", "verify", "validate",
            "monitor", "audit", "review", "examine", "status"
        },
        "create": {
            "create", "creator", "generate", "generator", "produce",
            "build", "make", "develop", "compose", "write"
        },
        "edit": {
            "edit", "editor", "modify", "change", "update",
            "revise", "correct", "improve", "customize"
        },
        "plan": {
            "plan", "planner", "organize", "organizer", "schedule",
            "arrange", "coordinate", "design"
        },
        "manage": {
            "manage", "manager", "management", "control",
            "administer", "track", "handle", "maintain"
        },
        "search": {
            "search", "find", "lookup", "discover", "locate",
            "retrieve", "fetch", "collect"
        },
        "analyze": {
            "analyze", "analysis", "evaluate", "assess",
            "compare", "diagnose", "measure", "calculate"
        },
        "convert": {
            "convert", "converter", "transform", "translate",
            "transcribe", "encode", "decode"
        },
        "install": {
            "install", "installer", "setup", "configure",
            "configuration", "deploy", "initialize"
        },
        "test": {
            "test", "tester", "testing", "debug", "debugger",
            "troubleshoot", "benchmark"
        },
        "backup": {
            "backup", "restore", "recover", "archive"
        },
        "remove": {
            "remove", "delete", "clean", "clear", "uninstall"
        },
        "execute": {
            "run", "execute", "launch", "start", "process"
        },
        "secure": {
            "secure", "protect", "sanitize", "permission",
            "authorize", "authenticate"
        }
    }

    ACTION_LOOKUP = {}
    for group, words in ACTION_GROUPS.items():
        for word in words:
            ACTION_LOOKUP[word] = group

    def tokenize(value):
        value = str(value or "").lower()
        parts = re.findall(r"[a-z0-9]+", value)
        return {
            word for word in parts
            if len(word) > 1 and word not in STOP
        }

    def actions(words):
        return {
            ACTION_LOOKUP[word]
            for word in words
            if word in ACTION_LOOKUP
        }

    task_words = tokenize(task)
    skill_words = tokenize(
        str(skill_name or "").replace("_", " ") + " " +
        str(description or "")
    )

    task_actions = actions(task_words)
    skill_actions = actions(skill_words)

    task_objects = task_words - {
        word for word in task_words if word in ACTION_LOOKUP
    }
    skill_objects = skill_words - {
        word for word in skill_words if word in ACTION_LOOKUP
    }

    if task_objects:
        object_score = (
            len(task_objects & skill_objects) /
            len(task_objects)
        ) * 30
    else:
        object_score = 0

    if task_actions and skill_actions:
        if task_actions & skill_actions:
            action_score = 70
        else:
            action_score = -30
    else:
        action_score = 0

    name_words = tokenize(str(skill_name or "").replace("_", " "))
    name_bonus = min(
        10,
        len(task_words & name_words) * 5
    )

    return round(
        max(-100, min(100, action_score + object_score + name_bonus)),
        2
    )
'''.strip() + "\n"

lines = original.splitlines(keepends=True)
new_lines = (
    lines[:node.lineno - 1]
    + [replacement]
    + lines[node.end_lineno:]
)
updated = "".join(new_lines)

try:
    compile(updated, str(TARGET), "exec")
except SyntaxError as e:
    raise SystemExit(f"PATCH SYNTAX ERROR: {e}. Original untouched.")

print("Creating backup:", backup.name)
backup.write_text(original, encoding="utf-8")

tmp = TARGET.with_suffix(".py.v3tmp")

try:
    tmp.write_text(updated, encoding="utf-8")
    os.replace(tmp, TARGET)

    # Import the patched module without running its CLI.
    spec = importlib.util.spec_from_file_location(
        "smart_skill_matcher_v3_test", TARGET
    )
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(TARGET.parent))
    spec.loader.exec_module(module)

    if not callable(getattr(module, "intent_fit", None)):
        raise RuntimeError("intent_fit function unavailable")

    if not callable(getattr(module, "recommend_for_task", None)):
        raise RuntimeError("recommend_for_task function unavailable")

    # Generic action-intent unit tests.
    unit_tests = [
        ("Check file status", "file_checker",
         "Check files and verify their status", True),
        ("Create a new video", "video_creator",
         "Create and generate video content", True),
        ("Plan project schedule", "project_manager",
         "Manage projects and plan schedules", True),
        ("Analyze system logs", "log_analyzer",
         "Analyze and evaluate system logs", True),
        ("Convert audio to text", "audio_converter",
         "Convert and transcribe audio", True),
    ]

    print("\n===== GENERIC INTENT TESTS =====")
    for task, name, desc, expected in unit_tests:
        score = module.intent_fit(task, name, desc)
        passed = score > 0
        print(
            f"{task}: score={score} "
            f"{'PASS' if passed == expected else 'FAIL'}"
        )
        if passed != expected:
            raise RuntimeError("Generic intent regression test failed")

    # Real skill-catalog recommendation regression.
    recommendations = module.recommend_for_task(
        "Check sample_video video status", limit=5
    )

    print("\n===== REAL SKILL RECOMMENDATIONS =====")
    for item in recommendations:
        print(
            item["name"],
            "| Intent:", item["intent_fit"],
            "| Match:", item["match_score"]
        )

    if not recommendations:
        raise RuntimeError("No recommendations returned")

    top = recommendations[0]["name"]
    print("Top recommendation:", top)

    if top != "video_status_checker":
        raise RuntimeError(
            "Existing video status regression: expected "
            "video_status_checker, got " + str(top)
        )

    # Confirm planner integration still imports this function.
    planner = TARGET.parent / "task_planner.py"
    planner_source = planner.read_text(encoding="utf-8")
    if "recommend_for_task" not in planner_source:
        raise RuntimeError("Planner integration reference missing")

    compile(planner_source, str(planner), "exec")

    print("\n===== INSTALLATION REPORT =====")
    print("Syntax: PASS")
    print("Generic intent tests: PASS")
    print("Real recommendation regression: PASS")
    print("Planner integration reference: PASS")
    print("Backup:", backup.name)
    print("Tasks modified: NO")
    print("Memory modified: NO")
    print("Execution performed: NO")
    print("\nSMART SKILL MATCHER V3: SUCCESS")

except Exception as e:
    print("\nINSTALLATION/TEST FAILURE:", e)
    print("Rolling back original matcher...")
    TARGET.write_text(original, encoding="utf-8")
    if tmp.exists():
        tmp.unlink()
    print("ROLLBACK: COMPLETE")
    sys.exit(1)

finally:
    if str(TARGET.parent) in sys.path:
        sys.path.remove(str(TARGET.parent))
