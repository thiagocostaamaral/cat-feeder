import json
import threading
import time
import urllib.request
import uuid

import camera
from system import get_stats


class Uploader:
    def __init__(self, scale, presence, auto_feeder, leds, base_url, device_id,
                 readings_interval=60.0, photo_interval=5.0, enabled=True,
                 features_enabled=True, poll=1.0, timeout=5.0):
        self.scale = scale
        self.presence = presence
        self.auto_feeder = auto_feeder
        self.leds = leds
        self.base_url = base_url.rstrip("/")
        self.device_id = device_id
        self.readings_interval = readings_interval
        self.photo_interval = photo_interval
        self.enabled = enabled
        self.features_enabled = features_enabled
        self._poll = poll
        self._timeout = timeout
        self._last_reading = 0.0
        self._last_photo = 0.0
        self._lock = threading.Lock()
        self._running = False
        self._thread = None
        self.stats = {
            "readings_sent": 0,
            "photos_sent": 0,
            "failures": 0,
            "last_reading_at": None,
            "last_photo_at": None,
            "last_error": None
        }

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False

    def _presence_now(self):
        if self.presence is None:
            return False
        filtered = getattr(self.presence, "filtered", None)
        if filtered is not None:
            return bool(filtered)
        return bool(getattr(self.presence, "current", False))

    def _loop(self):
        while self._running:
            now = time.time()
            if self.enabled:
                if now - self._last_reading >= self.readings_interval:
                    self._last_reading = now
                    self._send_reading(now)
                if self.features_enabled and self._presence_now() and now - self._last_photo >= self.photo_interval:
                    self._last_photo = now
                    self._send_photo(now)
            time.sleep(self._poll)

    def readings_payload(self, now=None):
        stats = get_stats()
        weight = self.scale.get_state()
        auto = self.auto_feeder.get_state()
        leds = self.leds.get_state()
        return {
            "device": self.device_id,
            "timestamp": round(now if now is not None else time.time(), 3),
            "uptime": stats.get("uptime"),
            "cpu_percent": stats.get("cpu_percent"),
            "ram": stats.get("ram"),
            "temperature_c": stats.get("temperature_c"),
            "presence": self._presence_now(),
            "presence_raw": bool(getattr(self.presence, "current", False)),
            "presence_level": round(float(getattr(self.presence, "level", 0.0)), 3),
            "weight": {
                "grams": weight.get("grams"),
                "raw": weight.get("raw"),
                "calibrated": weight.get("calibrated"),
                "stable": weight.get("stable"),
                "error": weight.get("error")
            },
            "auto_feeding": {
                "enabled": auto.get("enabled"),
                "state": auto.get("state"),
                "message": auto.get("message"),
                "grams_per_step": auto.get("grams_per_step"),
                "low_g": auto.get("low_g"),
                "target_g": auto.get("target_g"),
                "last_refill": auto.get("last_refill")
            },
            "leds": {"on": leds.get("on"), "mode": leds.get("mode")}
        }

    def _post(self, path, body, content_type):
        request = urllib.request.Request(
            self.base_url + path,
            data=body,
            method="POST",
            headers={
                "Content-Type": content_type,
                "User-Agent": "cat-feeder",
                "X-Device-Id": self.device_id
            }
        )
        with urllib.request.urlopen(request, timeout=self._timeout) as response:
            return response.status

    def _send_reading(self, now):
        try:
            body = json.dumps(self.readings_payload(now)).encode("utf-8")
            self._post("/api/v1/readings", body, "application/json")
            with self._lock:
                self.stats["readings_sent"] += 1
                self.stats["last_reading_at"] = now
                self.stats["last_error"] = None
        except Exception as exc:
            self._fail("readings: %s" % exc)

    def _send_photo(self, now):
        try:
            image = camera.capture_blob()
        except Exception as exc:
            self._fail("photo capture: %s" % exc)
            return
        if not image:
            self._fail("photo capture: no image")
            return

        weight = self.scale.get_state()
        grams = weight.get("grams")
        boundary = "----catfeeder" + uuid.uuid4().hex
        filename = "photo_%s.jpg" % time.strftime("%Y%m%d_%H%M%S")
        parts = []
        for key, value in (
            ("device", self.device_id),
            ("timestamp", "%.3f" % now),
            ("weight_g", "" if grams is None else str(grams)),
            ("presence", "true" if self._presence_now() else "false")
        ):
            parts.append(
                ("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n"
                 % (boundary, key, value)).encode("utf-8")
            )
        parts.append(
            ("--%s\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"%s\"\r\n"
             "Content-Type: image/jpeg\r\n\r\n" % (boundary, filename)).encode("utf-8")
        )
        parts.append(image)
        parts.append(("\r\n--%s--\r\n" % boundary).encode("utf-8"))
        body = b"".join(parts)

        try:
            self._post("/api/v1/photos", body, "multipart/form-data; boundary=" + boundary)
            with self._lock:
                self.stats["photos_sent"] += 1
                self.stats["last_photo_at"] = now
                self.stats["last_error"] = None
        except Exception as exc:
            self._fail("photos: %s" % exc)

    def _fail(self, message):
        with self._lock:
            self.stats["failures"] += 1
            self.stats["last_error"] = message

    def get_state(self):
        with self._lock:
            state = dict(self.stats)
        state.update({
            "enabled": self.enabled,
            "features_enabled": self.features_enabled,
            "base_url": self.base_url,
            "device_id": self.device_id,
            "readings_interval": self.readings_interval,
            "photo_interval": self.photo_interval,
            "presence": bool(getattr(self.presence, "current", False))
        })
        return state
