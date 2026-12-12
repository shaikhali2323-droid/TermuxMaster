from pathlib import Path
from datetime import datetime
import ast
import json
import os
import re
import shutil
import sys
import tempfile
import py_compile

ROOT = Path.home() / "TermuxMaster"
MASTER = ROOT / "master.py"
MODULE = ROOT / "advanced_input_manager.py"
INPUT_ROOT = ROOT / "input_projects"

if not MASTER.is_file():
    raise SystemExit("ERROR: ~/TermuxMaster/master.py सापडली नाही.")

source = MASTER.read_text(encoding="utf-8")

if "TM_ADVANCED_INPUT_MANAGER_V1" in source:
    raise SystemExit("Advanced Input Manager आधीच install आहे. Duplicate patch केला नाही.")

class_marker = "class Handler(BaseHTTPRequestHandler):"
if source.count(class_marker) != 1:
    raise SystemExit("ERROR: Handler class चा exact marker मिळाला नाही. कोणताही बदल केलेला नाही.")

if "def do_GET(self):" not in source:
    raise SystemExit("ERROR: अपेक्षित do_GET handler मिळाला नाही.")

stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
backup_dir = ROOT / "backups" / f"advanced_input_{stamp}"
backup_dir.mkdir(parents=True, exist_ok=False)

original_master = source
original_module = MODULE.read_bytes() if MODULE.exists() else None

shutil.copy2(MASTER, backup_dir / "master.py")
if MODULE.exists():
    shutil.copy2(MODULE, backup_dir / "advanced_input_manager.py")

module_code = r'''# Advanced Input Manager - safe additive module
# TM_ADVANCED_INPUT_MANAGER_V1

from pathlib import Path
from datetime import datetime
from email import policy
from email.parser import BytesParser
import json
import os
import re
import uuid
import html
import mimetypes
import subprocess

ROOT = Path.home() / "TermuxMaster"
PROJECTS = ROOT / "input_projects"
MAX_UPLOAD = 200 * 1024 * 1024
MAX_FILES = 30

ALLOWED = {
    ".jpg": "image", ".jpeg": "image", ".png": "image",
    ".webp": "image", ".bmp": "image",
    ".mp4": "video", ".mov": "video", ".mkv": "video",
    ".webm": "video",
    ".mp3": "audio", ".wav": "audio", ".m4a": "audio",
    ".aac": "audio", ".ogg": "audio", ".flac": "audio",
    ".pdf": "pdf",
    ".txt": "text", ".md": "text", ".srt": "text",
}

def safe_name(value):
    value = re.sub(r"[^A-Za-z0-9_-]+", "_", value.strip())
    value = value.strip("_-")
    return value[:50] or "project"

def dashboard_panel():
    return r"""
<hr>
<section style="padding:16px;margin:14px 0;border:1px solid #777;
border-radius:12px;background:#171717;color:#fff">
<h2>Advanced Input Manager</h2>
<p>Photos, videos, audio, PDF आणि text files project-wise upload करा.</p>
<form method="post" action="/advanced-upload"
      enctype="multipart/form-data">
<label>Project ID</label><br>
<input name="project" required maxlength="50"
 placeholder="my_video_project"
 pattern="[A-Za-z0-9_-]+"
 style="width:95%;padding:10px;margin:7px 0"><br>
<label>Video topic / instructions</label><br>
<textarea name="topic" rows="3"
 placeholder="Video कशाबद्दल बनवायचा?"
 style="width:95%;padding:10px;margin:7px 0"></textarea><br>
<label>Input files (एकावेळी अनेक निवडा)</label><br>
<input type="file" name="files" multiple required
 accept=".jpg,.jpeg,.png,.webp,.bmp,.mp4,.mov,.mkv,.webm,.mp3,.wav,.m4a,.aac,.ogg,.flac,.pdf,.txt,.md,.srt"
 style="margin:10px 0"><br>
<button type="submit" style="padding:12px 18px">
Upload Project Inputs
</button>
</form>
<p style="font-size:13px;color:#bbb">
मर्यादा: प्रत्येक upload request 200 MB पर्यंत; जास्तीत जास्त 30 files.
PDF/audio files साठवले जातील. त्यांचे extraction/transcription स्वतंत्र
processing tool उपलब्ध झाल्यावरच होईल.
</p>
</section>
"""

def _video_info(path):
    ffprobe = __import__("shutil").which("ffprobe")
    if not ffprobe:
        return {"analysis": "pending", "reason": "ffprobe unavailable"}
    try:
        p = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries",
             "format=duration:stream=codec_type,width,height",
             "-of", "json", str(path)],
            capture_output=True, text=True, timeout=20
        )
        if p.returncode == 0:
            return {"analysis": "basic_metadata",
                    "data": json.loads(p.stdout)}
        return {"analysis": "pending", "reason": "ffprobe failed"}
    except Exception as exc:
        return {"analysis": "pending", "reason": str(exc)[:200]}

def handle_upload(handler):
    try:
        raw_length = handler.headers.get("Content-Length", "")
        if not raw_length.isdigit():
            raise ValueError("Invalid Content-Length.")
        length = int(raw_length)
        if length <= 0 or length > MAX_UPLOAD:
            raise ValueError("Upload size 1 byte ते 200 MB दरम्यान असावा.")

        content_type = handler.headers.get("Content-Type", "")
        if "multipart/form-data" not in content_type.lower():
            raise ValueError("Multipart upload आवश्यक आहे.")

        body = handler.rfile.read(length)
        if len(body) != length:
            raise ValueError("Upload अपूर्ण मिळाला.")

        message = (
            "Content-Type: " + content_type + "\r\n"
            "MIME-Version: 1.0\r\n\r\n"
        ).encode("utf-8") + body
        parsed = BytesParser(policy=policy.default).parsebytes(message)

        if not parsed.is_multipart():
            raise ValueError("Multipart data वाचता आला नाही.")

        fields = {}
        files = []
        for part in parsed.iter_parts():
            name = part.get_param("name", header="content-disposition")
            filename = part.get_filename()
            payload = part.get_payload(decode=True) or b""
            if filename:
                files.append((filename, payload))
            elif name:
                fields[name] = payload.decode("utf-8", "replace")

        project = safe_name(fields.get("project", ""))
        topic = fields.get("topic", "").strip()[:10000]

        if not files:
            raise ValueError("किमान एक file निवडा.")
        if len(files) > MAX_FILES:
            raise ValueError("एका request मध्ये जास्तीत जास्त 30 files.")

        folder = PROJECTS / project
        upload_dir = folder / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)

        manifest_path = folder / "manifest.json"
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        else:
            manifest = {
                "version": 1,
                "project": project,
                "created_at": datetime.now().isoformat(timespec="seconds"),
                "topic": topic,
                "files": [],
                "settings": {
                    "aspect_ratio": "9:16",
                    "captions": True,
                    "style": "default",
                    "voice": "hi-IN-MadhurNeural",
                    "music": "auto"
                }
            }

        if topic:
            manifest["topic"] = topic

        saved = []
        for original, payload in files:
            ext = Path(original).suffix.lower()
            if ext not in ALLOWED:
                raise ValueError("Unsupported file extension: " + ext)
            if not payload:
                raise ValueError("रिकामी file upload झाली.")
            if len(payload) > MAX_UPLOAD:
                raise ValueError("एक file upload मर्यादेपेक्षा मोठी आहे.")

            clean_stem = safe_name(Path(original).stem)[:45]
            unique = uuid.uuid4().hex[:8]
            filename = f"{clean_stem}_{unique}{ext}"
            destination = upload_dir / filename

            # Exclusive create: existing files are never overwritten.
            with destination.open("xb") as f:
                f.write(payload)

            kind = ALLOWED[ext]
            entry = {
                "filename": filename,
                "original_name": Path(original).name[:200],
                "type": kind,
                "path": str(destination.relative_to(folder)),
                "size": len(payload),
                "uploaded_at": datetime.now().isoformat(timespec="seconds"),
                "status": "stored"
            }

            if kind == "video":
                entry["analysis"] = _video_info(destination)
            elif kind == "pdf":
                entry["processing"] = {
                    "status": "pending_extractor",
                    "note": "PDF parser उपलब्ध झाल्यावर text extraction करता येईल."
                }
            elif kind == "audio":
                entry["processing"] = {
                    "status": "pending_transcription",
                    "note": "Whisper transcription tool सध्या configure केलेले नाही."
                }
            elif kind == "image":
                entry["processing"] = {
                    "status": "stored",
                    "note": "Image project input म्हणून सुरक्षित साठवली."
                }
            elif kind == "text":
                entry["processing"] = {"status": "stored"}

            manifest["files"].append(entry)
            saved.append(filename)

        manifest["updated_at"] = datetime.now().isoformat(timespec="seconds")
        temp = manifest_path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                        encoding="utf-8")
        os.replace(temp, manifest_path)

        rows = "".join(
            "<li>" + html.escape(x) + "</li>" for x in saved
        )
        page = (
            "<!doctype html><html><meta charset='utf-8'><body "
            "style='font-family:sans-serif;padding:20px'>"
            "<h2>Upload complete</h2><p>Project: <b>" +
            html.escape(project) + "</b></p><ul>" + rows +
            "</ul><p>Manifest: " +
            html.escape(str(manifest_path)) +
            "</p><p><a href='/'>Dashboard वर परत जा</a></p></body></html>"
        )
        data = page.encode("utf-8")
        handler.send_response(200)
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        handler.send_header("Content-Length", str(len(data)))
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.end_headers()
        handler.wfile.write(data)

    except Exception as exc:
        data = (
            "<!doctype html><meta charset='utf-8'><h2>Upload failed</h2><p>"
            + html.escape(str(exc)) +
            "</p><a href='/'>Back to Dashboard</a>"
        ).encode("utf-8")
        try:
            handler.send_response(400)
            handler.send_header("Content-Type", "text/html; charset=utf-8")
            handler.send_header("Content-Length", str(len(data)))
            handler.end_headers()
            handler.wfile.write(data)
        except Exception:
            pass
'''

patch = r'''
# TM_ADVANCED_INPUT_MANAGER_V1
from advanced_input_manager import dashboard_panel as _tm_input_panel
from advanced_input_manager import handle_upload as _tm_handle_upload

_tm_original_page = page
def page(message=""):
    return _tm_original_page(message) + _tm_input_panel()

'''

post_method = r'''
    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/advanced-upload":
            _tm_handle_upload(self)
            return
        self.send_error(404, "Unknown POST route")

'''

new_source = source.replace(class_marker, patch + "\n" + class_marker, 1)
new_source = new_source.replace(
    class_marker + "\n",
    class_marker + "\n" + post_method,
    1
)

# Save module and master only after all string checks pass.
if new_source == source or "def do_POST(self):" not in new_source:
    raise SystemExit("Patch validation failed; original files untouched.")

try:
    MODULE.write_text(module_code, encoding="utf-8")
    MASTER.write_text(new_source, encoding="utf-8")

    ast.parse(MASTER.read_text(encoding="utf-8"))
    py_compile.compile(str(MASTER), doraise=True)
    py_compile.compile(str(MODULE), doraise=True)

    # Verify the upload route and panel hooks are present.
    check = MASTER.read_text(encoding="utf-8")
    assert "TM_ADVANCED_INPUT_MANAGER_V1" in check
    assert "_tm_handle_upload(self)" in check
    assert "_tm_input_panel()" in check

except Exception as exc:
    MASTER.write_text(original_master, encoding="utf-8")
    if original_module is None:
        MODULE.unlink(missing_ok=True)
    else:
        MODULE.write_bytes(original_module)
    raise SystemExit(
        "INSTALL FAILED — rollback पूर्ण.\n"
        "कारण: " + str(exc) +
        "\nBackup: " + str(backup_dir)
    )

INPUT_ROOT.mkdir(parents=True, exist_ok=True)
print("\nINSTALL SUCCESS")
print("Dashboard file:", MASTER)
print("Input projects:", INPUT_ROOT)
print("Backup:", backup_dir)
print("Validation: Python AST + compile + route checks PASSED")
print("\nDashboard पुन्हा सुरू करा: python master.py")
print("नंतर Dashboard मध्ये Advanced Input Manager दिसेल.")
