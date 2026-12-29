import time
import lgpio

HALF_STEP_SEQUENCE = [
    [1,0,0,0],
    [1,1,0,0],
    [0,1,0,0],
    [0,1,1,0],
    [0,0,1,0],
    [0,0,1,1],
    [0,0,0,1],
    [1,0,0,1],
]
FULL_STEP_SEQUENCE = [
    [1,1,0,0],
    [0,1,1,0],
    [0,0,1,1],
    [1,0,0,1],
]

class StepperMotor:
    def __init__(self, pins = [17,18,27,22], mode="full", delay=0.003,
                 ramp=0, start_delay=None):
        self.pins = pins
        self.mode = mode
        self.delay = delay
        self.ramp = ramp
        self.start_delay = delay if start_delay is None else start_delay
        self.handle = lgpio.gpiochip_open(0)
        for pin in self.pins:
            lgpio.gpio_claim_output(
                self.handle,
                pin
            )

    def _sequence(self):
        if self.mode == "half":
            return HALF_STEP_SEQUENCE
        return FULL_STEP_SEQUENCE

    def _pulse_delay(self, index, total, cruise):
        start = self.start_delay
        if self.ramp <= 0 or start <= cruise or total <= 0:
            return cruise
        span = min(self.ramp, total // 2)
        if span <= 0:
            return cruise
        if index < span:
            return start + (cruise - start) * (index / span)
        remaining = total - 1 - index
        if remaining < span:
            return start + (cruise - start) * (remaining / span)
        return cruise

    def rotate(self, steps, delay=None, stop_flag=None):
        if delay is None:
            delay = self.delay
        direction = 1
        if steps < 0:
            direction = -1
            steps = abs(steps)
        sequence = self._sequence()
        if direction < 0:
            sequence = list(reversed(sequence))
        total = steps * len(sequence)
        pulses = 0
        done = 0
        for _ in range(steps):
            if stop_flag is not None and stop_flag():
                self.stop()
                return done
            for state in sequence:
                if stop_flag is not None and stop_flag():
                    self.stop()
                    return done
                for pin, value in zip(self.pins, state):
                    lgpio.gpio_write(
                        self.handle,
                        pin,
                        value
                    )
                time.sleep(self._pulse_delay(pulses, total, delay))
                pulses += 1
            done += 1
        self.stop()
        return done

    def stop(self):
        for pin in self.pins:
            lgpio.gpio_write(
                self.handle,
                pin,
                0
            )

    def close(self):
        self.stop()
        lgpio.gpiochip_close(self.handle)
