import threading
import time

try:
    import lgpio as gpio
    GPIO_AVAILABLE = True
    GPIO_ERROR = None
except Exception as exc:
    gpio = None
    GPIO_AVAILABLE = False
    GPIO_ERROR = str(exc)

FOLLOW_INTERVAL = 0.5


class Leds:
    def __init__(self, pin=26, presence=None, enabled=True):
        self.pin = pin
        self.presence = presence
        self.enabled = enabled
        self.on = False
        self.manual = False
        self.available = False
        self.error = None
        self._handle = None
        self._running = False
        self._thread = None
        self._last_presence = False

        if not GPIO_AVAILABLE:
            self.error = "lgpio not available: %s" % GPIO_ERROR
            return

        try:
            self._handle = gpio.gpiochip_open(0)
            gpio.gpio_claim_output(self._handle, pin, 0)
            self.available = True
        except Exception as exc:
            self.error = str(exc)
            return

        if presence is not None:
            self._running = True
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()

    def _presence_now(self):
        if self.presence is None:
            return False
        filtered = getattr(self.presence, "filtered", None)
        if filtered is not None:
            return bool(filtered)
        return bool(getattr(self.presence, "current", False))

    def _write(self, on):
        gpio.gpio_write(self._handle, self.pin, 1 if on else 0)
        self.on = on

    def _loop(self):
        while self._running:
            try:
                self._follow()
            except Exception as exc:
                self.error = str(exc)
            time.sleep(FOLLOW_INTERVAL)

    def _follow(self):
        presence_now = self._presence_now()
        target = presence_now and self.enabled
        changed = presence_now != self._last_presence
        self._last_presence = presence_now
        if changed or not self.enabled:
            self.manual = False
        if self.manual:
            return
        if self.on != target:
            self._write(target)
        self.error = None

    def set(self, on):
        on = bool(on)
        if not self.available:
            return False
        try:
            self._write(on)
            self.manual = True
        except Exception as exc:
            self.error = str(exc)
            return False
        self.error = None
        return True

    def toggle(self):
        return self.set(not self.on)

    def get_state(self):
        return {
            "on": self.on,
            "manual": self.manual,
            "mode": "manual" if self.manual else ("auto" if self.enabled else "disabled"),
            "enabled": self.enabled,
            "presence": self._presence_now() if self.presence is not None else False,
            "presence_raw": bool(getattr(self.presence, "current", False)) if self.presence is not None else False,
            "available": self.available,
            "pin": self.pin,
            "error": self.error
        }

    def close(self):
        self._running = False
        if self._handle is not None:
            try:
                gpio.gpio_write(self._handle, self.pin, 0)
                gpio.gpiochip_close(self._handle)
            except Exception:
                pass
