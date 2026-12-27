try:
    import lgpio as gpio
    GPIO_AVAILABLE = True
    GPIO_ERROR = None
except Exception as exc:
    gpio = None
    GPIO_AVAILABLE = False
    GPIO_ERROR = str(exc)


class Leds:
    def __init__(self, pin=26):
        self.pin = pin
        self.on = False
        self.available = False
        self.error = None
        self._handle = None

        if not GPIO_AVAILABLE:
            self.error = "lgpio not available: %s" % GPIO_ERROR
            return

        try:
            self._handle = gpio.gpiochip_open(0)
            gpio.gpio_claim_output(self._handle, pin, 0)
            self.available = True
        except Exception as exc:
            self.error = str(exc)

    def set(self, on):
        on = bool(on)
        if not self.available:
            return False
        try:
            gpio.gpio_write(self._handle, self.pin, 1 if on else 0)
        except Exception as exc:
            self.error = str(exc)
            return False
        self.on = on
        self.error = None
        return True

    def toggle(self):
        return self.set(not self.on)

    def get_state(self):
        return {
            "on": self.on,
            "available": self.available,
            "pin": self.pin,
            "error": self.error
        }

    def close(self):
        if self._handle is not None:
            try:
                gpio.gpio_write(self._handle, self.pin, 0)
                gpio.gpiochip_close(self._handle)
            except Exception:
                pass
