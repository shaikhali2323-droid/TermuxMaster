from pathlib import Path
from datetime import datetime
import ast
import shutil
import subprocess
import sys
import py_compile

HOME = Path.home()
ROOT = HOME / "TermuxMaster"
AI = HOME / "AI_VIDEO_SYSTEM"
AUTO = AI / "scripts" / "auto_shorts.py"
PRO = AI / "scripts" / "ai_shorts_pro.py"
RUN = ROOT / "run.sh"

targets = [AUTO, PRO, RUN]
for p in targets:
    if not p.is_file():
        sys.exit(f"ERROR: फाइल सापडली नाही: {p}")

stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup = ROOT / "backups" / f"pipeline_repair_{stamp}"
backup.mkdir(parents=True, exist_ok=True)

original = {p: p.read_bytes() for p in targets}
changed = []

def replace_once(text, old, new, label):
    count = text.count(old)
    if count != 1:
        raise RuntimeError(
            f"{label}: अपेक्षित 1 match, मिळाले {count}"
        )
    return text.replace(old, new, 1)

try:
    # बॅकअप
    for p in targets:
        shutil.copy2(p, backup / p.name)

    auto = AUTO.read_text(encoding="utf-8")
    pro = PRO.read_text(encoding="utf-8")
    run = RUN.read_text(encoding="utf-8")

    # 1. मुख्य FFmpeg runner: stdin बंद
    auto = replace_once(
        auto,
        "def run(cmd):\n    subprocess.run(cmd, check=True)",
        "def run(cmd):\n"
        "    subprocess.run(cmd, check=True, "
        "stdin=subprocess.DEVNULL)",
        "auto_shorts FFmpeg runner"
    )

    # 2. Wikimedia HTTP retry/backoff
    if "import requests" not in auto:
        raise RuntimeError("auto_shorts.py मध्ये import requests सापडले नाही.")

    if "def http_get(" not in auto:
        helper = '''
# सुरक्षित HTTP retry: Wikimedia rate-limit आणि तात्पुरत्या server errors साठी
_ORIGINAL_REQUESTS_GET = requests.get

def http_get(*args, **kwargs):
    last_error = None
    for attempt in range(4):
        try:
            response = _ORIGINAL_REQUESTS_GET(*args, **kwargs)
            if response.status_code not in (429, 500, 502, 503, 504):
                return response
            last_error = RuntimeError(
                f"HTTP {response.status_code}"
            )
            if attempt == 3:
                return response
            response.close()
        except Exception as exc:
            last_error = exc
            if attempt == 3:
                raise
        time.sleep(2 ** attempt)
    raise last_error

'''
        auto = replace_once(
            auto, "def run(cmd):", helper + "def run(cmd):",
            "HTTP retry helper insertion"
        )

    auto = auto.replace("requests.get(", "http_get(")

    # 3. auto_shorts thumbnail FFmpeg stdin बंद
    old_thumb = '''    subprocess.run([
        "ffmpeg", "-y", "-ss", "1", "-i", str(output),
        "-frames:v", "1", "-q:v", "2", str(thumb)
    ], check=True)'''
    new_thumb = '''    subprocess.run([
        "ffmpeg", "-nostdin", "-y", "-ss", "1", "-i", str(output),
        "-frames:v", "1", "-q:v", "2", str(thumb)
    ], check=True, stdin=subprocess.DEVNULL)'''
    auto = replace_once(
        auto, old_thumb, new_thumb, "auto thumbnail FFmpeg"
    )

    # 4. ai_shorts_pro thumbnail FFmpeg stdin बंद
    old_pro = '''        subprocess.run([
            "ffmpeg", "-y", "-ss", "1", "-i", str(video),
            "-frames:v", "1", "-q:v", "2", str(thumbnail)
        ], check=True)'''
    new_pro = '''        subprocess.run([
            "ffmpeg", "-nostdin", "-y", "-ss", "1", "-i", str(video),
            "-frames:v", "1", "-q:v", "2", str(thumbnail)
        ], check=True, stdin=subprocess.DEVNULL)'''
    pro = replace_once(
        pro, old_pro, new_pro, "AI thumbnail FFmpeg"
    )

    # 5. Shell caption-burn FFmpeg stdin बंद
    run = replace_once(
        run,
        "if ffmpeg -y -i",
        "if ffmpeg -nostdin -y -i",
        "run.sh caption-burn"
    )
    run = replace_once(
        run,
        '"$JOBDIR/final.mp4" >>"$LOG" 2>&1 \\',
        '"$JOBDIR/final.mp4" </dev/null >>"$LOG" 2>&1 \\',
        "run.sh FFmpeg stdin redirect"
    )

    # फाइल लिहिणे
    AUTO.write_text(auto, encoding="utf-8")
    changed.append(AUTO)
    PRO.write_text(pro, encoding="utf-8")
    changed.append(PRO)
    RUN.write_text(run, encoding="utf-8")
    changed.append(RUN)

    # Python syntax validation
    for p in (AUTO, PRO):
        ast.parse(p.read_text(encoding="utf-8"))
        py_compile.compile(str(p), doraise=True)

    # Shell syntax validation
    result = subprocess.run(
        ["bash", "-n", str(RUN)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True
    )
    if result.returncode:
        raise RuntimeError(result.stderr)

    print("\nSUCCESS: Pipeline repair लागू झाली.")
    print("FFmpeg stdin isolation: OK")
    print("Wikimedia retry/backoff: OK")
    print("Python syntax: OK")
    print("Shell syntax: OK")
    print(f"Backup: {backup}")
    print("व्हिडिओ चालवलेला नाही.")

except Exception as exc:
    print(f"\nERROR: {exc}")
    print("Rollback सुरू...")
    for p, data in original.items():
        p.write_bytes(data)
    print("सर्व मूळ फाइल्स परत ठेवल्या.")
    print(f"Backup: {backup}")
    sys.exit(1)
