import os
import subprocess
import tempfile
import time
import threading
from datetime import datetime

PHOTOS_DIR = os.path.join(os.path.dirname(__file__), "Photos")
_capture_lock = threading.Lock()
_camera_cmd = None


def _find_camera_cmd():
    global _camera_cmd
    if _camera_cmd is not None:
        return _camera_cmd
    for cmd in ["rpicam-still", "libcamera-still"]:
        try:
            subprocess.run([cmd, "--version"], capture_output=True, timeout=3)
            _camera_cmd = cmd
            return cmd
        except Exception:
            continue
    return None


def _snapshot(path):
    cmd = _find_camera_cmd()
    if not cmd:
        return False
    try:
        subprocess.run(
            [cmd, "-o", path, "-t", "1", "--width", "640", "--height", "480"],
            capture_output=True,
            timeout=10
        )
    except Exception:
        return False
    return os.path.exists(path) and os.path.getsize(path) > 0


def capture():
    os.makedirs(PHOTOS_DIR, exist_ok=True)
    filename = datetime.now().strftime("%Y%m%d_%H%M%S.jpg")
    path = os.path.join(PHOTOS_DIR, filename)
    with _capture_lock:
        if _snapshot(path):
            return filename
    return None


def capture_blob():
    with _capture_lock:
        fd, path = tempfile.mkstemp(suffix=".jpg")
        os.close(fd)
        os.remove(path)
        try:
            if not _snapshot(path):
                return None
            with open(path, "rb") as f:
                data = f.read()
            return data or None
        finally:
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass


def list_photos():
    os.makedirs(PHOTOS_DIR, exist_ok=True)
    files = sorted(
        [f for f in os.listdir(PHOTOS_DIR) if f.endswith(".jpg")],
        reverse=True
    )[:100]
    return [{"name": f, "url": f"/photos/{f}"} for f in files]


def delete_photo(name):
    path = os.path.join(PHOTOS_DIR, name)
    if os.path.exists(path):
        os.remove(path)
        return True
    return False


class CameraTrigger:
    def __init__(self, cooldown=60, enabled=True):
        self._cooldown = cooldown
        self.enabled = enabled
        self._last_capture = 0
        self._lock = threading.Lock()

    def on_detect(self):
        if not self.enabled:
            return
        now = time.time()
        with self._lock:
            if now - self._last_capture < self._cooldown:
                return
            self._last_capture = now
        threading.Thread(target=capture, daemon=True).start()
