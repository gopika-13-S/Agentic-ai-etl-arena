"""Practice area (sandbox): a private temporary folder that belongs to ONE session.

* Every file the helper writes in practice mode goes in here, and nowhere else.
* `safe_path` refuses any name that would escape the folder (no '..', no absolute paths).
* `reset()` empties it; `destroy()` removes it. The scoreboard, the data/ folder and the game are never touched.
"""
import os
import re
import shutil
import tempfile
import weakref


class Sandbox:
    def __init__(self):
        self.path = tempfile.mkdtemp(prefix="pa_sandbox_")
        self._cleanup = weakref.finalize(self, shutil.rmtree, self.path, True)

    def safe_path(self, name):
        base = re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.basename(str(name)))[:80].lstrip(".") or "file"
        full = os.path.realpath(os.path.join(self.path, base))
        if os.path.commonpath([full, os.path.realpath(self.path)]) != os.path.realpath(self.path):
            raise ValueError("That name would leave the practice area.")
        return full

    def write(self, name, data):
        if not os.path.isdir(self.path):
            os.makedirs(self.path)
        full = self.safe_path(name)
        with open(full, "wb") as f:
            f.write(data)
        return full

    def files(self):
        return sorted(os.listdir(self.path)) if os.path.isdir(self.path) else []

    def reset(self):
        """Empty the practice area. Safe to call any time."""
        if os.path.isdir(self.path):
            for n in os.listdir(self.path):
                p = os.path.join(self.path, n)
                shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)

    def destroy(self):
        self._cleanup()
