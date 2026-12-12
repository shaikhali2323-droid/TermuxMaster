#!/data/data/com.termux/files/usr/bin/bash
set -e

ROOT="$HOME/TermuxMaster"
APP="$ROOT/smart_input_analyzer.py"
BACKUP="$ROOT/backups/smart_input_analyzer_$(date +%Y%m%d_%H%M%S)"

mkdir -p "$ROOT/backups" "$ROOT/reports"
[ -f "$APP" ] && { mkdir -p "$BACKUP"; cp "$APP" "$BACKUP/"; }

cat > "$APP" <<'PY'
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import json, html, subprocess, mimetypes, urllib.parse, os, re

ROOT = Path.home() / "TermuxMaster"
PROJECTS = ROOT / "input_projects"
REPORTS = ROOT / "reports"
REPORTS.mkdir(exist_ok=True)
HOST, PORT = "127.0.0.1", 8766

def safe_project(pid):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", pid or ""):
        raise ValueError("Invalid project ID")
    p = (PROJECTS / pid).resolve()
    if PROJECTS.resolve() not in p.parents or not p.is_dir():
        raise ValueError("Project not found")
    return p

def command(args):
    try:
        return subprocess.run(args, capture_output=True, text=True,
                              timeout=20).stdout.strip()
    except Exception:
        return ""

def inspect_file(project, item):
    rel = item.get("path", "")
    p = (project / rel).resolve()
    if project.resolve() not in p.parents:
        return {"file": rel, "status": "BLOCKED: unsafe path"}

    result = {
        "file": item.get("original_name", p.name),
        "type": item.get("type", "unknown"),
        "exists": p.is_file(),
        "size_bytes": p.stat().st_size if p.is_file() else 0,
        "checks": []
    }
    if not p.is_file():
        result["checks"].append("File missing")
        return result

    ext = p.suffix.lower()
    if ext in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
        try:
            from PIL import Image
            with Image.open(p) as im:
                result["dimensions"] = f"{im.width}x{im.height}"
                result["format"] = im.format
                result["checks"].append("Image readable")
        except ImportError:
            result["checks"].append("Install pillow for image validation")
        except Exception:
            result["checks"].append("Image may be damaged")

    elif ext in {".mp4", ".mov", ".mkv", ".webm", ".avi"}:
        data = command(["ffprobe", "-v", "error", "-show_entries",
            "format=duration:stream=codec_type,width,height,codec_name",
            "-of", "json", str(p)])
        try:
            info = json.loads(data)
            result["media_info"] = info
            result["checks"].append("Video metadata readable")
        except Exception:
            result["checks"].append("ffprobe unavailable or video invalid")

    elif ext in {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}:
        data = command(["ffprobe", "-v", "error", "-show_entries",
            "format=duration:stream=codec_name,sample_rate",
            "-of", "json", str(p)])
        try:
            result["media_info"] = json.loads(data)
            result["checks"].append("Audio metadata readable")
        except Exception:
            result["checks"].append("Audio metadata unavailable")

    elif ext == ".pdf":
        text = command(["pdftotext", "-f", "1", "-l", "3", str(p), "-"])
        result["text_preview"] = text[:2500]
        result["checks"].append(
            "PDF text extracted" if text else
            "PDF text unavailable; may be scanned or pdftotext missing")

    elif ext in {".txt", ".md", ".csv"}:
        try:
            content = p.read_text(encoding="utf-8", errors="replace")
            result["text_preview"] = content[:2500]
            result["checks"].append("Text readable")
        except Exception:
            result["checks"].append("Text read failed")
    else:
        result["checks"].append("File stored; no content extractor configured")

    return result

def analyze(pid):
    project = safe_project(pid)
    manifest_path = project / "manifest.json"
    if not manifest_path.is_file():
        raise ValueError("manifest.json missing")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = manifest.get("files", [])
    results = [inspect_file(project, f) for f in files]

    missing = sum(not x.get("exists", False) for x in results)
    total = len(results)
    recommendations = []
    if not total:
        recommendations.append("No uploaded files found. Upload project material first.")
    if missing:
        recommendations.append(f"{missing} file(s) are missing. Re-upload them.")
    if any(x.get("type") == "pdf" for x in results):
        recommendations.append("Review extracted PDF text before generating the script.")
    if any(x.get("type") == "audio" for x in results):
        recommendations.append("Audio is inventoried; transcription is not enabled yet.")
    if any(x.get("type") == "video" for x in results):
        recommendations.append("Video metadata is checked; scene understanding is not enabled.")
    if any(x.get("type") == "image" for x in results):
        recommendations.append("Review image dimensions and choose relevant images for scenes.")
    if not recommendations:
        recommendations.append("Inputs passed the available local checks.")

    report = {
        "project": pid,
        "topic": manifest.get("topic", ""),
        "settings": manifest.get("settings", {}),
        "file_count": total,
        "missing_count": missing,
        "results": results,
        "recommendations": recommendations,
        "note": "Local file inspection only; no cloud AI or transcription is claimed."
    }
    out = REPORTS / f"{pid}_input_analysis.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report, out

class Handler(BaseHTTPRequestHandler):
    def send_page(self, body, status=200):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        projects = []
        if PROJECTS.exists():
            for m in PROJECTS.glob("*/manifest.json"):
                try:
                    d = json.loads(m.read_text(encoding="utf-8"))
                    projects.append((m.parent.name, d.get("topic", "")))
                except Exception:
                    pass
        rows = "".join(
            f'<option value="{html.escape(pid)}">{html.escape(pid)} — {html.escape(topic)}</option>'
            for pid, topic in projects
        )
        self.send_page(f"""
        <!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
        <title>Smart Input Analyzer</title><style>
        body{{background:#101522;color:#eee;font:17px Arial;padding:18px}}
        main{{max-width:760px;margin:auto;background:#1b2438;padding:22px;border-radius:16px}}
        select,button{{width:100%;padding:15px;margin:10px 0;border-radius:9px;font-size:16px}}
        button{{background:#2563eb;color:white;border:0;font-weight:bold}}
        pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#0b1020;padding:12px;border-radius:8px}}
        a{{color:#93c5fd}}</style></head><body><main>
        <h2>Smart Input Analyzer</h2>
        <p>Existing Advanced Input Manager projects तपासा.</p>
        <form method="POST"><select name="project" required>{rows}</select>
        <button>ANALYZE PROJECT</button></form>
        <p>Projects found: {len(projects)}</p>
        <p>Reports folder: {html.escape(str(REPORTS))}</p>
        </main></body></html>""")

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 4096:
                raise ValueError("Request too large")
            data = urllib.parse.parse_qs(self.rfile.read(length).decode())
            pid = data.get("project", [""])[0]
            report, path = analyze(pid)
            body = f"<h2>Analysis: {html.escape(pid)}</h2>"
            body += f"<p>Files: {report['file_count']} | Missing: {report['missing_count']}</p>"
            body += "<h3>Recommendations</h3><ul>"
            body += "".join(f"<li>{html.escape(x)}</li>" for x in report["recommendations"])
            body += "</ul><h3>File details</h3><pre>"
            body += html.escape(json.dumps(report["results"], indent=2, ensure_ascii=False))
            body += "</pre><p>Saved report: " + html.escape(str(path)) + "</p>"
            body += '<p><a href="/">Back</a></p>'
            self.send_page("<html><meta name='viewport' content='width=device-width,initial-scale=1'><body style='background:#101522;color:white;font:16px Arial;padding:18px'>" + body + "</body></html>")
        except Exception as e:
            self.send_page("<h3>Analysis failed</h3><pre>" + html.escape(str(e)) + '</pre><a href="/">Back</a>', 400)

    def log_message(self, *args):
        pass

print(f"Smart Input Analyzer: http://{HOST}:{PORT}", flush=True)
HTTPServer((HOST, PORT), Handler).serve_forever()
PY

python -m py_compile "$APP"
echo "INSTALL OK"
echo "Starting Smart Input Analyzer..."
exec python "$APP"
