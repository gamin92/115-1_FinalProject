import time
from machine import Pin, PWM, time_pulse_us


class Ultrasonic:
    def __init__(self, trig_pin, echo_pin, timeout_us=25000):
        self.trig = Pin(trig_pin, Pin.OUT, value=0)
        self.echo = Pin(echo_pin, Pin.IN, Pin.PULL_DOWN)
        self.timeout_us = timeout_us

    def read_cm(self):
        self.trig.value(0)
        time.sleep_us(2)
        self.trig.value(1)
        time.sleep_us(10)
        self.trig.value(0)
        try:
            us = time_pulse_us(self.echo, 1, self.timeout_us)
        except OSError:
            return None
        if us < 0:
            return None
        cm = us / 58
        if cm < 2 or cm > 400:
            return None
        return cm


class Buzzer:
    PERIODS = {'slow': 400, 'fast': 120}
    def __init__(self, pin, active_low=True, passive=False, freq=2000):
        self.active_low = active_low
        self.passive = passive
        self.freq = freq
        self.pwm = None
        self.is_on = False
        self.pin = Pin(pin, Pin.OUT, value=1 if active_low else 0)
        self.mode = 'off'
        self.horn_until = time.ticks_ms()
    def _set(self, on):
        if on == self.is_on:
            return
        self.is_on = on
        if not self.passive:
            self.pin.value((not on) if self.active_low else on)
        elif on:
            self.pwm = PWM(self.pin, freq=self.freq, duty_u16=32768)
        else:
            if self.pwm:
                self.pwm.deinit()
                self.pwm = None
            self.pin.init(Pin.OUT, value=1 if self.active_low else 0)
    def set_mode(self, mode):
        self.mode = mode
    def horn(self, ms=400):
        self.horn_until = time.ticks_add(time.ticks_ms(), ms)
    def update(self, now):
        if time.ticks_diff(self.horn_until, now) > 0:
            self._set(True)
        elif self.mode in self.PERIODS:
            half = self.PERIODS[self.mode]
            self._set((now // half) % 2 == 1)
        else:
            self._set(False)
    def off(self):
        self.mode = 'off'
        self.horn_until = time.ticks_ms()
        self._set(False)


class Light:
    def __init__(self, pin, active_low=False):
        self.active_low = active_low
        self.pin = Pin(pin, Pin.OUT, value=1 if active_low else 0)
        self.mode = 'off'
    def _set(self, on):
        self.pin.value((not on) if self.active_low else on)
    def set_mode(self, mode):
        self.mode = mode
    def update(self, now):
        if self.mode == 'on':
            self._set(True)
        elif self.mode == 'blink':
            self._set((now // 250) % 2 == 1)
        else:
            self._set(False)