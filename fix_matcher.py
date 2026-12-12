from pathlib import Path
from datetime import datetime
import shutil, py_compile, runpy, sys

target = Path("cloud_ai/smart_skill_matcher.py")
source = target.read_text(encoding="utf-8")

if "def intent_fit(" in source:
    print("Intent matcher already patched.")
    sys.exit(0)

backup = target.with_name(
    target.name + ".backup_" + datetime.now().strftime("%Y%m%d_%H%M%S")
)
shutil.copy2(target, backup)

function = '''
def intent_fit(task, skill_name, description=""):
    task_tokens = tokens(task)
    skill = str(skill_name).lower().replace("-", "_").replace(" ", "_")
    desc = str(description).lower()
    video = {"video", "clip", "movie", "render"}
    status = {"status", "check", "verify", "inspect", "progress"}
    creation = {"create", "generate", "produce", "edit"}
    planning = {"plan", "organize", "coordinate", "schedule"}

    if task_tokens & video and task_tokens & status:
        if skill == "video_status_checker": return 100
        if skill == "project_manager": return -50
        if skill == "video_creator": return -20
        if "video status" in desc: return 70
    if task_tokens & video and task_tokens & creation:
        if skill == "video_creator": return 100
        if skill == "project_manager": return -30
    if task_tokens & planning and skill == "project_manager": return 80
    return 0

'''

try:
    source = source.replace("def tokens(value):", function + "def tokens(value):", 1)

    old = '''        ranked.append({
            "name": item["name"],
            "match_score": round(score, 2),'''
    new = '''        ranked.append({
            "name": item["name"],
            "intent_fit": intent_fit(task, item["name"], item["description"]),
            "match_score": round(score, 2),'''
    assert old in source
    source = source.replace(old, new, 1)

    old_sort = '''    ranked.sort(
        key=lambda x: (x["match_score"], x["keyword_match"]),
        reverse=True
    )'''
    new_sort = '''    ranked.sort(
        key=lambda x: (x["intent_fit"], x["match_score"], x["keyword_match"]),
        reverse=True
    )'''
    assert old_sort in source
    source = source.replace(old_sort, new_sort, 1)

    old_print = '''            "\\nHistorical success:", history,
            "\\nMatched keywords:", ", ".join(item["matched_keywords"])
        )'''
    new_print = '''            "\\nHistorical success:", history,
            "\\nIntent fit:", item["intent_fit"],
            "\\nMatched keywords:", ", ".join(item["matched_keywords"])
        )'''
    assert old_print in source
    source = source.replace(old_print, new_print, 1)

    temp = target.with_name("smart_skill_matcher.tmp.py")
    temp.write_text(source, encoding="utf-8")
    py_compile.compile(str(temp), doraise=True)
    temp.replace(target)
    py_compile.compile(str(target), doraise=True)

    fit = runpy.run_path(str(target))["intent_fit"]
    task = "Check fruits_1 video status"
    scores = {n: fit(task, n) for n in (
        "video_status_checker", "project_manager", "video_creator"
    )}

    print("\n===== TEST RESULTS =====")
    for name, score in scores.items():
        print(name, "=>", score)

    assert (
        scores["video_status_checker"] > scores["project_manager"]
        and scores["video_status_checker"] > scores["video_creator"]
    )
    print("PATCH: PASS")
    print("SYNTAX: PASS")
    print("INTENT TEST: PASS")
    print("BACKUP:", backup)
    print("TASK EXECUTION: DISABLED")
    print("TASKS AND MEMORY: NOT MODIFIED")

except Exception as exc:
    shutil.copy2(backup, target)
    print("PATCH FAILED:", repr(exc))
    print("Original matcher restored.")
    sys.exit(1)
