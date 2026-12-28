import threading
import time
from collections import deque

try:
    import lgpio as gpio
    GPIO_AVAILABLE = True
except ImportError:
    GPIO_AVAILABLE = False


class PresenceSensor:
    def __init__(self, pin=23, history_seconds=120, on_detect=None,
                 attack_s=3.0, release_s=10.0, threshold=0.5):
        self.pin = pin
        self.samples = deque(maxlen=history_seconds)
        self.filtered_samples = deque(maxlen=history_seconds)
        self.level = 0.0
        self.filtered = False
        self.current = False
        self.attack_s = attack_s
        self.release_s = release_s
        self.threshold = threshold
        self._running = False
        self._thread = None
        self.handle = None
        self._on_detect = on_detect

        if GPIO_AVAILABLE:
            self.handle = gpio.gpiochip_open(0)
            gpio.gpio_claim_input(self.handle, self.pin)
            self._start_polling()

    def _start_polling(self):
        self._running = True
        self._thread = threading.Thread(target=self._poll, daemon=True)
        self._thread.start()

    def _poll(self):
        last = None
        while self._running:
            try:
                value = gpio.gpio_read(self.handle, self.pin)
                now = time.monotonic()
                dt = 1.0 if last is None else now - last
                last = now
                self._process(value, dt)
            except Exception:
                pass
            time.sleep(1)

    def _process(self, value, dt=1.0):
        state = bool(value)
        if state and self._on_detect:
            self._on_detect()
        self.current = state
        self.samples.append(1 if state else 0)
        if state:
            self.level = min(1.0, self.level + dt / max(self.attack_s, 0.001))
        else:
            self.level = max(0.0, self.level - dt / max(self.release_s, 0.001))
        self.filtered = self.level >= self.threshold
        self.filtered_samples.append(round(self.level, 3))
        return self.filtered

    def get_state(self):
        return {
            "current": self.current,
            "filtered": self.filtered,
            "level": round(self.level, 3),
            "threshold": self.threshold,
            "attack_s": self.attack_s,
            "release_s": self.release_s,
            "samples": list(self.samples),
            "filtered_samples": list(self.filtered_samples)
        }

    def close(self):
        self._running = False
        if self.handle is not None:
            gpio.gpiochip_close(self.handle)
