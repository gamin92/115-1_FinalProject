from machine import Pin, PWM


PWM_FREQ = 1000
MIN_DUTY = 0.45

MOTOR_PINS = {
    'FL': (25, 26, False),
    'RL': (27, 13, False),
    'FR': (32, 33, True),
    'RR': (18, 19, True),
}

class Motor:
    def __init__(self, in_a, in_b, invert=False):
        self.a = PWM(Pin(in_a), freq=PWM_FREQ, duty_u16=0)
        self.b = PWM(Pin(in_b), freq=PWM_FREQ, duty_u16=0)
        self.invert = invert

    def set(self, speed):
        speed = max(-100, min(100, int(speed)))
        if self.invert:
            speed = -speed
        if speed == 0:
            self.a.duty_u16(0)
            self.b.duty_u16(0)
            return
        duty = int((MIN_DUTY + (1 - MIN_DUTY) * abs(speed) / 100) * 65535)
        if speed > 0:
            self.b.duty_u16(0)
            self.a.duty_u16(duty)
        else:
            self.a.duty_u16(0)
            self.b.duty_u16(duty)

class Car:
    def __init__(self):
        self.motors = {}
        for name, (a, b, inv) in MOTOR_PINS.items():
            self.motors[name] = Motor(a, b, inv)
    def drive(self, vx, vy=0, w=0):
        fl = vx + vy + w
        fr = vx - vy - w
        rl = vx - vy + w
        rr = vx + vy - w
        biggest = max(100, abs(fl), abs(fr), abs(rl), abs(rr))
        k = 100 / biggest
        self.motors['FL'].set(fl * k)
        self.motors['FR'].set(fr * k)
        self.motors['RL'].set(rl * k)
        self.motors['RR'].set(rr * k)
    def stop(self):
        for m in self.motors.values():
            m.set(0)
