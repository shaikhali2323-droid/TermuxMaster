from pathlib import Path
from datetime import datetime
import ast
import py_compile
import shutil

ROOT = Path.home() / "TermuxMaster"
FILE = ROOT / "master.py"

src = FILE.read_text(encoding="utf-8")

if "TM_INPUT_ENV_FIX_V1" in src:
    raise SystemExit("Already patched. No duplicate change.")

start = src.find("def start_video_job(")
end = src.find("\ndef ", start + 5)
if start < 0 or end < 0:
    raise SystemExit("SAFETY STOP: start_video_job structure not found.")

section = src[start:end]
old = '''                ["bash", str(RUN_SCRIPT), title, topic],
                  cwd=str(ROOT), stdin=subprocess.DEVNULL,
                  stdout=out, stderr=subprocess.STDOUT,
                  start_new_session=True
              )'''

if section.count(old) != 1:
    raise SystemExit("SAFETY STOP: Exact Popen block mismatch. No changes made.")

new = '''                ["bash", str(RUN_SCRIPT), title, topic],
                  cwd=str(ROOT), stdin=subprocess.DEVNULL,
                  stdout=out, stderr=subprocess.STDOUT,
                  start_new_session=True,
                  env={
                      **os.environ,
                      **(
                          {"TM_INPUT_MANIFEST": os.environ["TM_INPUT_MANIFEST"]}
                          if os.environ.get("TM_INPUT_MANIFEST")
                          else {}
                      )
                  }
              )'''

patched_section = section.replace(old, new, 1)
patched_section += "\n    # TM_INPUT_ENV_FIX_V1\n"
updated = src[:start] + patched_section + src[end:]

backup_dir = ROOT / "backups" / (
    "input_env_fix_" + datetime.now().strftime("%Y%m%d_%H%M%S")
)
backup_dir.mkdir(parents=True, exist_ok=False)
shutil.copy2(FILE, backup_dir / "master.py")

try:
    FILE.write_text(updated, encoding="utf-8")
    ast.parse(updated)
    py_compile.compile(str(FILE), doraise=True)

    check = FILE.read_text(encoding="utf-8")
    assert "TM_INPUT_ENV_FIX_V1" in check
    assert 'env={' in check
    assert 'os.environ["TM_INPUT_MANIFEST"]' in check

except Exception as exc:
    FILE.write_text(src, encoding="utf-8")
    raise SystemExit(f"ROLLBACK COMPLETE: {exc}\nBackup: {backup_dir}")

print("SUCCESS: Manifest environment propagation fixed.")
print("Backup:", backup_dir)
print("AST + compile validation: PASSED")
