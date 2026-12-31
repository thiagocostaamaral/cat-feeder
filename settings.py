import json
import os

import config

SETTINGS_FILE = os.path.join(os.path.dirname(__file__), "settings.json")

DEFAULTS = {
    "open_steps": int(getattr(config, "OPEN_STEPS", 512)),
    "motor_mode": "full",
    "motor_delay_ms": float(getattr(config, "MOTOR_DELAY_MS", 3.0)),
    "motor_ramp_pulses": int(getattr(config, "MOTOR_RAMP_PULSES", 60)),
    "motor_start_delay_ms": float(getattr(config, "MOTOR_START_DELAY_MS", 8.0)),
    "readings_interval_s": float(getattr(config, "READINGS_INTERVAL_S", 60)),
    "photo_interval_s": float(getattr(config, "PHOTO_INTERVAL_S", 5)),
    "presence_attack_s": float(getattr(config, "PRESENCE_ATTACK_S", 3.0)),
    "presence_release_s": float(getattr(config, "PRESENCE_RELEASE_S", 10.0)),
    "presence_threshold": float(getattr(config, "PRESENCE_THRESHOLD", 0.5)),
    "upload_enabled": bool(getattr(config, "UPLOAD_ENABLED", True)),
    "presence_features": bool(getattr(config, "PRESENCE_FEATURES", True)),
    "server_url": str(getattr(config, "SERVER_URL", "http://192.168.15.28:8088")),
    "device_id": str(getattr(config, "DEVICE_ID", "cat-feeder")),
}

INT_KEYS = {"open_steps", "motor_ramp_pulses"}
FLOAT_KEYS = {
    "motor_delay_ms", "motor_start_delay_ms", "readings_interval_s",
    "photo_interval_s", "presence_attack_s", "presence_release_s",
    "presence_threshold"
}


class Settings:
    def __init__(self, path=None):
        self._path = path or SETTINGS_FILE
        self.values = dict(DEFAULTS)
        self._load()

    def _load(self):
        try:
            with open(self._path) as f:
                stored = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return
        if not isinstance(stored, dict):
            return
        candidate = dict(DEFAULTS)
        for key, value in stored.items():
            if key in DEFAULTS:
                try:
                    candidate[key] = self._coerce(key, value)
                except ValueError:
                    continue
        try:
            self._check(candidate)
        except ValueError:
            return
        self.values = candidate

    def _save(self):
        with open(self._path, "w") as f:
            json.dump(self.values, f, indent=2)

    def _coerce(self, key, value):
        if key in INT_KEYS:
            try:
                return int(value)
            except (TypeError, ValueError):
                raise ValueError("invalid value for %s" % key)
        if key in FLOAT_KEYS:
            try:
                return float(value)
            except (TypeError, ValueError):
                raise ValueError("invalid value for %s" % key)
        if key in ("upload_enabled", "presence_features"):
            return bool(value)
        if key == "motor_mode":
            if value not in ("full", "half"):
                raise ValueError("motor_mode must be full or half")
            return value
        if key == "server_url":
            text = str(value).strip()
            if not (text.startswith("http://") or text.startswith("https://")):
                raise ValueError("server_url must start with http:// or https://")
            return text.rstrip("/")
        if key == "device_id":
            text = str(value).strip()
            if not text:
                raise ValueError("device_id must not be empty")
            return text
        return value

    def _check(self, candidate):
        if candidate["open_steps"] == 0:
            raise ValueError("open_steps must not be zero")
        if candidate["motor_delay_ms"] <= 0:
            raise ValueError("motor_delay_ms must be positive")
        if candidate["motor_ramp_pulses"] < 0:
            raise ValueError("motor_ramp_pulses must be zero or positive")
        if candidate["motor_start_delay_ms"] < 0:
            raise ValueError("motor_start_delay_ms must be zero or positive")
        for key in ("readings_interval_s", "photo_interval_s",
                    "presence_attack_s", "presence_release_s"):
            if candidate[key] <= 0:
                raise ValueError("%s must be positive" % key)
        if not (0.0 <= candidate["presence_threshold"] <= 1.0):
            raise ValueError("presence_threshold must be between 0 and 1")

    def get(self, key=None):
        if key is None:
            return dict(self.values)
        return self.values[key]

    def update(self, patch):
        if not isinstance(patch, dict):
            raise ValueError("settings must be an object")
        candidate = dict(self.values)
        for key, value in patch.items():
            if key not in DEFAULTS:
                continue
            candidate[key] = self._coerce(key, value)
        self._check(candidate)
        self.values = candidate
        self._save()
        return dict(self.values)
