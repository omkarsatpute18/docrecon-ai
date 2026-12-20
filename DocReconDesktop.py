"""Windows desktop companion for DocRecon AI (based on adb191e).

Copy beside setup.bat. Run with the project's virtual-environment Python:
  python DocReconDesktop.py --install pilot
  python DocReconDesktop.py --install daily
  python DocReconDesktop.py --test-samples
  python DocReconDesktop.py --package

The package command is for the project owner. It reads committed code only,
plus this file. No automatic upload, network publication, or changes to Git.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hmac
import http.client
import io
import json
import os
from pathlib import Path, PurePosixPath
import queue
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import tempfile
import time
import webbrowser
import zipfile
from contextlib import closing

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORTS = {"pilot": 8002, "daily": 8003}
TABLES = ("documents", "jobs", "reconciliations", "review_tasks", "audit_events")
NO_CONSOLE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FILE = "DocReconDesktop.py"


class SetupProblem(Exception):
    pass


def local_root():
    directory = os.environ.get("LOCALAPPDATA")
    if not directory or not Path(directory).is_absolute():
        raise SetupProblem("Windows Local AppData is unavailable. Check your Windows profile.")
    return Path(directory)


def data_dir(profile):
    return local_root() / "DocReconAI" / profile.capitalize()


def check_ocr():
    from pipeline.ocr import configure_tesseract
    try:
        cmd = configure_tesseract()
        output = subprocess.run(
            [str(cmd), "--list-langs"], check=True, capture_output=True,
            timeout=15, creationflags=NO_CONSOLE
        )
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        raise SetupProblem("Cannot start Tesseract. Check the installation or TESSERACT_CMD.") from exc
    langs = (output.stdout + b"\n" + output.stderr).decode("utf-8", "replace").split()
    if not {"eng", "osd"}.issubset(langs):
        raise SetupProblem("Install Tesseract English (eng) and orientation (osd) data.")


def workspace(profile):
    # Resolve the application's storage before importing its API module.
    folder = data_dir(profile)
    folder.mkdir(parents=True, exist_ok=True)
    db = folder / "documents.sqlite3"
    os.environ["DOCRECON_DB_PATH"] = str(db)
    for key in ("OPENAI_API_KEY", "OPENAI_ADMIN_KEY", "AZURE_OPENAI_API_KEY"):
        os.environ.pop(key, None)
    from app.database import initialize
    if not db.exists():
        if any(folder.iterdir()):
            raise SetupProblem("Database missing from a nonempty workspace. Restore the whole "
                               "backup to its original location. No replacement was created.")
        initialize(str(db))
    try:
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=4)) as con:
            if con.execute("PRAGMA quick_check(1)").fetchone() != ("ok",):
                raise sqlite3.DatabaseError("Integrity check failed")
            for table in TABLES:
                con.execute(f"SELECT 1 FROM {table} LIMIT 1")
            files = con.execute("SELECT source_path FROM documents")
            if any(not name or not Path(name).is_file() for (name,) in files):
                raise SetupProblem("A stored source file is missing. Check the upload folder "
                                   "and restore the original file paths before continuing.")
    except sqlite3.Error as exc:
        raise SetupProblem("Database could not be verified. Keep the files and contact support.") from exc
    (folder / "workspace.info").touch(exist_ok=True)
    return db


class LocalSession:
    """Restrict the loopback app to the browser opened by this launcher.

    The launch link is single-use. The temporary cookie is checked on every
    request. This convenience guard does not replace user accounts or isolation
    on a shared computer.
    """
    def __init__(self, app, port):
        self.app = app
        self.authority = f"{HOST}:{port}"
        self.base = "http://" + self.authority
        self.cookie = f"docrecon_{port}=" + secrets.token_urlsafe(32)
        self._entry = None
        self._guard = threading.Lock()

    def new_link(self):
        with self._guard:
            self._entry = "/_desktop/" + secrets.token_urlsafe(32)
            return self.base + self._entry

    def claim(self, path):
        with self._guard:
            if self._entry is not None and hmac.compare_digest(self._entry, path):
                self._entry = None
                return True
        return False

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            return await send({"type": "websocket.close", "code": 1008})
        from starlette.responses import PlainTextResponse, RedirectResponse
        from starlette.datastructures import Headers, MutableHeaders
        headers = Headers(scope=scope)
        method = scope["method"]
        same_site = (headers.get("host") == self.authority
                     and headers.get("origin", self.base) == self.base
                     and headers.get("sec-fetch-site", "none") in {"same-origin", "none"})
        if method not in {"GET", "HEAD", "OPTIONS"}:
            same_site = same_site and headers.get("origin") == self.base
        path = scope["path"]
        if same_site and method == "GET" and path.isascii() and self.claim(path):
            response = RedirectResponse("/", status_code=303)
            response.headers["Set-Cookie"] = self.cookie + "; Path=/; HttpOnly; SameSite=Strict"
        elif same_site and self.cookie in [v.strip() for v in headers.get("cookie", "").split(";")]:
            response = self.app
        else:
            response = PlainTextResponse(
                "Use Open dashboard in the DocRecon desktop window to start a session.",
                status_code=403,
            )

        async def protected(message):
            if message["type"] == "http.response.start":
                out = MutableHeaders(scope=message)
                out["Cache-Control"] = "no-store"
                out["Referrer-Policy"] = "same-origin"
                out["X-Frame-Options"] = "DENY"
            await send(message)

        await response(scope, receive, protected)


def get_json(port, path, cookie):
    with closing(http.client.HTTPConnection(HOST, port, timeout=5)) as connection:
        connection.request("GET", path, headers={"Cookie": cookie})
        response = connection.getresponse()
        if response.status != 200:
            raise SetupProblem(f"Startup check failed at {path} (HTTP {response.status}).")
        return json.loads(response.read())


def check_ready(port, session):
    health = get_json(port, "/health", session.cookie)
    summary = get_json(port, "/api/v1/summary", session.cookie)
    if health.get("service") != "docrecon-ai" or health.get("status") != "ok":
        raise SetupProblem("Unexpected health response. Check the installed version.")
    if not all(isinstance(summary.get(t), int) for t in TABLES):
        raise SetupProblem("Storage check failed. Keep your data folder intact.")
    return summary["documents"]


def run_server(profile, events, stop):
    """Run outside the GUI thread. Never redirect users to a pre-existing server."""
    try:
        import uvicorn
        port = PORTS[profile]
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                listener.bind((HOST, port))
            except OSError as exc:
                raise SetupProblem(
                    f"Port {port} is busy. Look for the existing DocRecon {profile.title()} "
                    "window and choose Open dashboard. If another app owns the port, contact support."
                ) from exc
            check_ocr()
            db = workspace(profile)
            from app.api.main import create_app
            session = LocalSession(create_app(db), port)
            cfg = uvicorn.Config(session, host=HOST, port=port, log_config=None, access_log=False,
                                 proxy_headers=False, ws="none", interface="asgi3")
            server = uvicorn.Server(cfg)
            errors = []

            def serve():
                try:
                    server.run(sockets=[listener])
                except (Exception, SystemExit) as exc:
                    errors.append(type(exc).__name__)

            worker = threading.Thread(target=serve, name="DocRecon server")
            worker.start()
            try:
                deadline = time.monotonic() + 30
                while worker.is_alive() and not server.started:
                    if time.monotonic() > deadline:
                        raise SetupProblem("The local server did not start within 30 seconds.")
                    time.sleep(0.08)
                if not server.started or not worker.is_alive():
                    raise SetupProblem("Server startup failed. Check the installation.")
                if not stop.is_set():
                    count = check_ready(port, session)
                    events.put(("ready", session, count))
                while worker.is_alive() and not stop.wait(.2):
                    pass
                if not stop.is_set() or errors:
                    raise SetupProblem("DocRecon stopped unexpectedly. Check the latest job before retrying.")
            finally:
                server.should_exit = True
                worker.join()
        events.put(("stopped",))
    except (Exception, SystemExit) as exc:
        events.put(("error", problem_text(exc)))


def problem_text(exc):
    if isinstance(exc, SetupProblem):
        return str(exc)
    if isinstance(exc, ModuleNotFoundError):
        return f"Missing module {exc.name}. Run setup.bat in the installed folder and try again."
    if isinstance(exc, PermissionError):
        return "Windows denied access. Check permissions for the application and local data folders."
    return f"{type(exc).__name__} during startup. Check setup and the Windows account. Keep the data folder."


def copy_backup(source, destination):
    source = source.resolve()
    destination = destination.resolve()
    if destination.is_relative_to(source):
        raise SetupProblem("Choose a backup location outside the workspace.")
    target = destination / ("DocRecon-" + source.name + dt.datetime.now().strftime("-%Y%m%d-%H%M%S"))
    if target.exists():
        raise SetupProblem("This backup name is already taken. Choose another folder.")
    temporary = target.with_suffix(".incomplete")
    shutil.copytree(source, temporary)
    with closing(sqlite3.connect((temporary / "documents.sqlite3").as_uri() + "?mode=ro",
                                uri=True)) as con:
        if con.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise SetupProblem("Backup database did not pass its integrity check.")
        for (name,) in con.execute("SELECT source_path FROM documents"):
            src = Path(name).resolve()
            if not src.is_relative_to(source) or not (temporary / src.relative_to(source)).is_file():
                raise SetupProblem("A source file is missing from the backup. Keep the original workspace.")
    temporary.rename(target)
    return target


def desktop(profile):
    import tkinter as tk
    from tkinter import filedialog, messagebox
    window = tk.Tk()
    name = "DocRecon " + profile.capitalize()
    window.title(name)
    window.resizable(False, False)
    window.configure(bg="#f5f6f2", padx=24, pady=22)
    ink = "#142d28"
    accent = "#205746" if profile == "daily" else "#20587a"
    events = queue.Queue()
    stop = threading.Event()
    session = None
    dest = None
    ending = False

    def label(text, size=10, color=ink, bold=False):
        widget = tk.Label(window, text=text, bg="#f5f6f2", fg=color,
                          justify="left", wraplength=430,
                          font=("Segoe UI", size, "bold" if bold else "normal"))
        widget.pack(anchor="w", pady=(0, 7))
        return widget

    label("DOCRECON AI    /    " + profile.upper(), 10, accent, True)
    status = label("Starting local OCR…", 18, ink, True)
    label("Use for testing only. Keep client work in Daily." if profile == "pilot"
          else "Use only approved layouts. Check every result against the originals.")
    hint = label("Keep this window open while working in your browser.", 10, "#445a52")
    label("Work folder", 9, accent, True)
    label(str(data_dir(profile)), 9, "#445a52")

    def show_dashboard():
        if session is None or ending:
            return
        try:
            if not webbrowser.open(session.new_link(), new=2):
                raise OSError()
        except (OSError, webbrowser.Error):
            messagebox.showerror(name, "Set a default web browser in Windows, then choose Open dashboard.")

    def finish(backup=False):
        nonlocal ending, dest
        if ending:
            return
        if session:
            if not messagebox.askokcancel(name, "Save any edits and wait for uploads to finish. "
                                         "Stop DocRecon now?", parent=window):
                return
            if backup:
                selected = filedialog.askdirectory(parent=window, mustexist=True,
                    title="Select a protected backup folder. The copy includes original documents.")
                if not selected:
                    return
                dest = Path(selected)
        ending = True
        stop.set()
        status.config(text="Closing safely…")
        hint.config(text="Please wait while active requests finish.")
        for item in buttons:
            item.config(state="disabled")

    row = tk.Frame(window, bg="#f5f6f2")
    row.pack(pady=(14, 0), anchor="w")

    def button(title, action, main=False):
        widget = tk.Button(row, text=title, command=action, bg=accent if main else "#e2e9e4",
                           fg="white" if main else ink, padx=12, pady=7, relief="flat",
                           font=("Segoe UI", 10, "bold"), state="disabled", cursor="hand2")
        widget.pack(side="left", padx=(0, 8))
        return widget

    buttons = [button("Open dashboard", show_dashboard, True),
               button("Back up & exit", lambda: finish(True)), button("Exit", finish)]
    buttons[-1].config(state="normal")
    window.protocol("WM_DELETE_WINDOW", finish)

    # A per-account lock also covers the time after shutdown while copying a backup.
    import msvcrt
    lock_dir = data_dir(profile).parent
    lock_dir.mkdir(parents=True, exist_ok=True)
    lock = (lock_dir / (profile + ".lock")).open("a+b")
    try:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        lock.close()
        messagebox.showinfo(name, "This workspace is already open or being backed up. "
                            "Use Open dashboard in the existing window.")
        window.destroy()
        return

    def backup_task():
        try:
            path = copy_backup(data_dir(profile), dest)
            events.put(("backup", path))
        except Exception as exc:
            detail = str(exc) if isinstance(exc, SetupProblem) else type(exc).__name__
            events.put(("error", "Backup failed. Keep the original workspace. Do not use an "
                        "incomplete copy.\n\n" + detail))

    def poll():
        nonlocal session
        try:
            event = events.get_nowait()
        except queue.Empty:
            window.after(150, poll)
            return
        if event[0] == "ready" and not ending:
            session = event[1]
            status.config(text="Dashboard ready")
            hint.config(text=f"{event[2]} stored documents at startup. Leave this window open.")
            for item in buttons:
                item.config(state="normal")
            show_dashboard()
        elif event[0] == "error":
            messagebox.showerror(name, event[1])
            window.destroy()
            return
        elif event[0] == "stopped":
            if dest is None:
                window.destroy()
                return
            status.config(text="Copying backup…")
            hint.config(text="Keep the computer on until the copy finishes.")
            threading.Thread(target=backup_task).start()
        elif event[0] == "backup":
            messagebox.showinfo(name, f"Backup saved in\n{event[1]}\n\nKeep it private.")
            window.destroy()
            return
        window.after(100, poll)

    try:
        thread = threading.Thread(target=run_server, args=(profile, events, stop))
        thread.start()
        window.after(100, poll)
        window.mainloop()
    finally:
        stop.set()
        lock.close()


SHORTCUT = r"""
$ErrorActionPreference = 'Stop'
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$linkPath = Join-Path $desktop ($env:DR_TITLE + '.lnk')
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($linkPath)
if ((Test-Path -LiteralPath $linkPath) -and
    ($link.TargetPath -ne $env:DR_PYTHON -or $link.Arguments -ne $env:DR_ARGS)) {
    throw "A different shortcut already uses this name. Rename that shortcut and retry."
}
$link.TargetPath = $env:DR_PYTHON
$link.Arguments = $env:DR_ARGS
$link.WorkingDirectory = $env:DR_ROOT
$link.Description = $env:DR_TITLE + ' - invoice and purchase order review'
if ($env:DR_ICON) { $link.IconLocation = $env:DR_ICON + ',0' }
$link.Save()
if (!(Test-Path -LiteralPath $linkPath)) { throw "Shortcut creation failed." }
Write-Output $linkPath
"""


def install(profile):
    import tkinter
    from PIL import Image, ImageDraw, ImageFont
    from tkinter import Tk
    pyw = ROOT / ".venv" / "Scripts" / "pythonw.exe"
    if not pyw.is_file() or Path(sys.prefix).resolve() != (ROOT / ".venv").resolve():
        raise SetupProblem("Run setup.bat, then use the project's .venv Python for installation.")
    # Test GUI availability, Tesseract and application imports before installing a link.
    ui = Tk()
    ui.withdraw()
    ui.destroy()
    check_ocr()
    os.environ["DOCRECON_DB_PATH"] = str(data_dir(profile) / "documents.sqlite3")
    from app.api.main import create_app
    if not callable(create_app):
        raise SetupProblem("App factory not found. Check the DocRecon version.")
    icon_dir = data_dir(profile).parent
    icon_dir.mkdir(parents=True, exist_ok=True)
    icon = icon_dir / f"{profile}.ico"
    try:
        im = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        draw = ImageDraw.Draw(im)
        draw.rounded_rectangle((3, 3, 125, 125), 23,
                               fill="#205746" if profile == "daily" else "#20587a")
        font = ImageFont.truetype(str(Path(os.environ["SystemRoot"]) / "Fonts" / "segoeuib.ttf"), 62)
        draw.text((64, 61), "DR", fill="white", anchor="mm", font=font)
        im.save(icon, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128)])
    except OSError:
        icon = None
    cmd = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    env = dict(os.environ, DR_TITLE="DocRecon " + profile.title(), DR_PYTHON=str(pyw),
               DR_ARGS=f'"{Path(__file__).resolve()}" --run {profile}', DR_ROOT=str(ROOT),
               DR_ICON=str(icon) if icon else "")
    subprocess.run([str(cmd), "-NoProfile", "-NonInteractive", "-Command", SHORTCUT],
                   env=env, check=True)
    print(f"Ready. Double-click DocRecon {profile.title()} on the desktop.")


def installer(profile):
    lines = ['@echo off', 'setlocal', 'cd /d "%~dp0" || exit /b 1']
    if profile == "pilot":
        lines.extend(['call setup.bat', 'if errorlevel 1 goto failed'])
    lines.extend([f'".venv\\Scripts\\python.exe" {FILE} --install {profile}',
                  'if errorlevel 1 goto failed', 'pause', 'exit /b 0',
                  ':failed', 'echo Installation stopped. Check the error above and contact support.',
                  'pause', 'exit /b 1', ''])
    return "\r\n".join(lines).encode("ascii")


def git_bytes(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def package():
    """Export committed source only. Never include a checkout or the user's storage."""
    commit = git_bytes("rev-parse", "--verify", "HEAD").decode().strip()
    if not re.fullmatch(r"[0-9a-f]{40,64}", commit):
        raise SetupProblem("Unexpected Git revision.")
    rules = {"app": {".py", ".sql"}, "pipeline": {".py"}, "evaluation": {".py"},
             "frontend": {".html", ".css", ".js", ".svg", ".ico"}}
    roots = {"requirements.txt", "setup.bat"}
    needed = roots | {"app/api/main.py", "app/api/ingestion.py", "app/database.py",
                      "pipeline/ocr.py", "frontend/index.html", "frontend/app.js"}
    sources = {}
    raw = git_bytes("archive", "--format=zip", commit, "--", *sorted(roots), *rules)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for member in archive.infolist():
            path = PurePosixPath(member.filename)
            if member.is_dir() or path.is_absolute() or "\\" in member.filename:
                continue
            if any(part.startswith(".") or part=="__pycache__" or ":" in part for part in path.parts):
                continue
            if member.filename not in roots and path.suffix not in rules.get(path.parts[0], set()):
                continue
            if (member.external_attr >> 16) & 0o170000 == 0o120000:
                raise SetupProblem(f"Inspect symbolic link before packaging: {path}")
            sources[member.filename] = archive.read(member)
    needed.update("frontend/" + name for name in ("styles.css", "theme.css", "navigation.js",
                        "review.html", "review.css", "review.js", "review_actions.js"))
    if needed - sources.keys():
        raise SetupProblem("Missing project files: " + ", ".join(sorted(needed - sources.keys())))
    if not re.search(rb'mode\s*=\s*["\x27]ocr_only["\x27]', sources["app/api/ingestion.py"]):
        raise SetupProblem("Upload mode changed. Verify local OCR before distributing.")
    if git_bytes("status", "--porcelain", "--", *sorted(roots), *rules).strip():
        raise SetupProblem("Runtime files have uncommitted changes. Review them and package the tested commit.")
    release_dir = local_root() / "DocRecon-Packages"
    release_dir.mkdir(parents=True, exist_ok=True)
    output = release_dir / ("DocRecon-" + commit[:8] + "-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S") + ".zip")
    sources["setup.bat"] = sources["setup.bat"].replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    sources[FILE] = Path(__file__).read_bytes()
    sources["Install-Pilot.cmd"] = installer("pilot")
    sources["Enable-Daily.cmd"] = installer("daily")
    sources["READ-FIRST.txt"] = (
        "DocRecon AI for a single trusted Windows account\r\nSource revision " + commit +
        "\r\n\r\n1. Extract all into a permanent, writable, private local folder. Keep this folder in place."
        "\r\n2. The installer needs Python 3.13 with py and Tk, Tesseract with eng and osd, and internet for setup."
        "\r\n3. Run Install-Pilot.cmd once. Press a key when setup pauses. Stop on any error."
        "\r\n4. Open DocRecon Pilot on the desktop. Test approved, redacted copies first."
        "\r\n5. Run Enable-Daily.cmd once only after the supported layouts pass review."
        "\r\n6. Open DocRecon Daily each morning. It starts with separate records on first use."
        "\r\n7. Upload the purchase order, then the invoice. Verify all fields and lines, then click Reconcile."
        "\r\n8. Review against both originals. Matches need human verification before any payment."
        "\r\n9. Finish uploads, close browser tabs and use Back up & exit. Backups include unencrypted documents."
        "\r\nData: %LOCALAPPDATA%\\DocReconAI\\Pilot or Daily. Restore only to the original location with the app closed."
        "\r\nKeep one installation per Windows account. Do not use a public or shared PC.\r\n"
    ).encode("utf-8")
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in sorted(sources.items()):
            archive.writestr("DocRecon/" + name, content)
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise SetupProblem("Package could not be verified. Do not share it.")
    print("Created", output)
    print("Check contents and test the extracted package on a clean Windows account before sharing.")
    return output


def sample_test():
    """Exercise the real local API with two known synthetic pairs, never the demo or daily DB."""
    from fastapi.testclient import TestClient
    from decimal import Decimal
    check_ocr()
    sample_dir = ROOT / "data" / "synthetic"
    if not all((sample_dir / f"{kind}-{pair}.pdf").is_file()
               for pair in ("0001", "0002") for kind in ("po", "inv")):
        raise SetupProblem("Missing seed 42 samples. Run scripts.generate_dataset --seed 42 in a clean "
                           "development checkout. Never overwrite a folder of real documents.")
    source = (ROOT / "app/api/ingestion.py").read_text(encoding="utf-8")
    if not re.search(r"""mode\s*=\s*["']ocr_only["']""", source):
        raise SetupProblem("Check upload settings before testing. Local OCR mode could not be verified.")
    with tempfile.TemporaryDirectory(prefix="docrecon-sample-") as temp:
        database = Path(temp) / "sample.sqlite3"
        os.environ["DOCRECON_DB_PATH"] = str(database)
        from app.database import initialize
        from app.api.main import create_app
        initialize(str(database))

        def expect(response, status=200):
            if response.status_code != status:
                raise SetupProblem(f"Sample API check expected {status}, received {response.status_code}.")
            return response

        with TestClient(create_app(database)) as client:
            for url in ("/", "/review", "/assets/app.js", "/assets/review.js",
                        "/assets/review_actions.js", "/assets/styles.css", "/assets/theme.css",
                        "/assets/review.css", "/assets/navigation.js", "/health"):
                expect(client.get(url))
            if expect(client.get("/api/v1/summary")).json()["documents"] != 0:
                raise SetupProblem("Sample workspace is not empty. Test cancelled.")
            print("PASS  Pages, assets and empty temporary database", flush=True)
            for pair in ("0001", "0002"):
                ids = {}
                for prefix, role in (("po", "purchase_order"), ("inv", "invoice")):
                    path = sample_dir / f"{prefix}-{pair}.pdf"
                    print("Processing", path.name, flush=True)
                    with path.open("rb") as stream:
                        upload = client.post("/api/v1/documents/upload", data={"role": role},
                                             files={"file": (path.name, stream, "application/pdf")})
                    record = expect(upload, 201).json()
                    if record["state"] != "completed" or record["role"] != role:
                        raise SetupProblem(f"{path.name} returned {record['state']}. Check OCR and source layout.")
                    ids[prefix] = record["document_id"]
                    expect(client.get(f"/api/v1/documents/{ids[prefix]}/pages/1"))
                response = client.post(f"/api/v1/reconciliations/{ids['inv']}")
                result = expect(response, 201).json()["result"]
                differences = result["discrepancies"]
                if result.get("purchase_order_id") != ids["po"]:
                    raise SetupProblem(f"Wrong or missing order for INV-{pair}.")
                if pair == "0001":
                    if result["status"] != "matched" or differences:
                        raise SetupProblem("INV-0001 should match PO-0001.")
                    print("PASS  INV-0001 matched the correct order.", flush=True)
                else:
                    quantities = [d for d in differences if d["code"] == "quantity_mismatch"]
                    if result["status"] != "needs_review" or not any(
                        Decimal(str(d["expected"])) == 7 and Decimal(str(d["observed"])) == 8
                        for d in quantities
                    ):
                        raise SetupProblem("INV-0002 should flag 7 ordered versus 8 invoiced.")
                    print("PASS  INV-0002 flagged the quantity mismatch (7 vs 8).", flush=True)
                expect(client.get(f"/api/v1/exports/invoices/{ids['inv']}.json"))
        with TestClient(create_app(database)) as client:
            after = expect(client.get("/api/v1/summary")).json()
            if after["documents"] != 4 or after["reconciliations"] != 2:
                raise SetupProblem("The saved document or reconciliation count changed on restart.")
        print("PASS  Previews, exports and saved counts. Real supplier layouts still need testing.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--run", choices=PORTS)
    actions.add_argument("--install", choices=PORTS)
    actions.add_argument("--package", action="store_true")
    actions.add_argument("--test-samples", action="store_true")
    args = parser.parse_args()
    os.chdir(ROOT)
    try:
        if os.name != "nt":
            raise SetupProblem("This desktop companion is designed for Windows.")
        if args.test_samples:
            sample_test()
        elif args.package:
            output = package()
            os.startfile(str(output.parent))
        elif args.install:
            install(args.install)
        else:
            # pythonw has no terminal. Do not write invoice contents or launch URLs to disk.
            if sys.stdout is None:
                sys.stdout = open(os.devnull, "w")
            if sys.stderr is None:
                sys.stderr = open(os.devnull, "w")
            desktop(args.run)
    except Exception as exc:
        detail = problem_text(exc)
        if args.run:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, detail, "DocRecon", 0x10)
        else:
            print("Stopped:", detail)
            if not isinstance(exc, SetupProblem):
                print(exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
