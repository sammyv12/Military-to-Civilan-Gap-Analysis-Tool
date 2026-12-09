"""Share database rebuild progress between the build script and the app server.

The build writes a small JSON file next to the database; the server reads it so the
app can show a progress bar while the live database is locked.
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path


def progress_path(database):
    return Path(database).resolve().with_name("rebuild.progress.json")


def process_running(pid):
    if os.name == "nt":
        import ctypes
        kernel = ctypes.windll.kernel32
        handle = kernel.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        ok = kernel.GetExitCodeProcess(handle, ctypes.byref(code))
        kernel.CloseHandle(handle)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class Progress:
    """Record each named step of a rebuild; the file is removed when the rebuild ends."""

    def __init__(self, database, steps):
        self.path = progress_path(database)
        self.steps = list(steps)
        self.started = datetime.now(timezone.utc).isoformat()
        self.step = 0

    def advance(self, label=None):
        label = label or self.steps[self.step]
        self.step = min(self.step + 1, len(self.steps))
        print(f"[{self.step}/{len(self.steps)}] {label}...", flush=True)
        self._write(label)

    def _write(self, label):
        state = {"pid": os.getpid(), "started_at": self.started, "step": self.step,
                 "total": len(self.steps), "label": label}
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(json.dumps(state), encoding="utf-8")
        os.replace(temporary, self.path)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.path.unlink(missing_ok=True)
        return False


def read_status(database):
    """Report whether the database is being rebuilt, with step progress when known."""
    path = progress_path(database)
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = None
    if state and process_running(state.get("pid", 0)):
        return {"rebuilding": True, **{k: state.get(k) for k in ("step", "total", "label", "started_at")}}
    # A write in progress without a progress file (for example an older build script).
    journal = Path(database).resolve().with_name(Path(database).name + "-journal")
    if journal.exists():
        return {"rebuilding": True, "step": None, "total": None,
                "label": "Updating the career database", "started_at": None}
    return {"rebuilding": False}
