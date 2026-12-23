import network
import espnow
import time
from machine import Pin
from motors import Car
from extras import Ultrasonic, Buzzer, Light


CHANNEL = 1
TIMEOUT_MS = 500
GLOVE_MAC = None


TRIG_PIN = 4
ECHO_PIN = 21
BUZZER_PIN = 22
BUZZER_ACTIVE_LOW = True
BUZZER_PASSIVE = True
LIGHT_PIN = 23
LIGHT_ACTIVE_LOW = False
STOP_CM = 15
WARN_CM = 30
MEASURE_MS = 100
REPORT_MS = 200


sta = network.WLAN(network.STA_IF)
try:
    import wifi_config as cfg
except ImportError:
    cfg = None

joined = False
if cfg:
    sta.active(False)
    time.sleep(1)
    sta.active(True)
    try:
        sta.connect(cfg.WIFI_SSID, cfg.WIFI_PASSWORD)
        for i in range(60):
            if sta.isconnected():
                joined = True
                break
            time.sleep_ms(250)
    except OSError as err:
        print('Wi-Fi 連線失敗：', err)

if joined:
    CHANNEL = sta.config('channel')
    sta.config(pm=sta.PM_NONE)
else:
    sta.active(True)
    sta.disconnect()
    sta.config(channel=CHANNEL)
print('★ 車子頻道 =', CHANNEL, '（要跟手套印出的一樣）')


mac = ':'.join('%02x' % b for b in sta.config('mac'))
print('車子 MAC =', mac, '（填到手套程式的 CAR_MAC）')

e = espnow.ESPNow()
e.active(True)

glove = None
if GLOVE_MAC:
    glove = bytes(int(x, 16) for x in GLOVE_MAC.split(':'))

car = Car()
led = Pin(2, Pin.OUT)
car.stop()

sonar = Ultrasonic(TRIG_PIN, ECHO_PIN)
buzzer = Buzzer(BUZZER_PIN, BUZZER_ACTIVE_LOW, BUZZER_PASSIVE)
light = Light(LIGHT_PIN, LIGHT_ACTIVE_LOW)


def parse(msg):
    try:
        parts = msg.decode().split(',')
        if parts[0] != 'GC' or len(parts) != 4:
            return None
        return [max(-100, min(100, int(p))) for p in parts[1:]]
    except Exception:
        return None


def avoid_obstacle(vx, distance):
    if distance is not None and distance < STOP_CM and vx > 0:
        return 0, True
    return vx, False


last_ok = time.ticks_ms()
last_measure = last_report = time.ticks_ms()
lost = True
distance = None
blocked = False
want_forward = False
want_backward = False
reply_to = None
print('等待手套訊號…')

try:
    while True:
        host, msg = e.recv(20)
        now = time.ticks_ms()

        if msg and (glove is None or host == glove):
            if msg == b'GH':
                buzzer.horn(400)
            cmd = parse(msg)
            if cmd:
                vx, vy, w = cmd
                want_forward = vx > 0
                want_backward = vx < 0
                vx, blocked = avoid_obstacle(vx, distance)
                car.drive(vx, vy, w)
                last_ok = now
                led.on()
                if reply_to != host:
                    try:
                        e.add_peer(host)
                    except OSError:
                        pass
                    reply_to = host
                if lost:
                    print('連上手套')
                    lost = False
        if not lost and time.ticks_diff(now, last_ok) > TIMEOUT_MS:
            car.stop()
            led.off()
            lost = True
            want_forward = False
            want_backward = False
            blocked = False
            print('超過 0.5 秒沒訊號，自動停車')
        if time.ticks_diff(now, last_measure) >= MEASURE_MS:
            last_measure = now
            distance = sonar.read_cm()
        if want_forward and distance is not None and distance < STOP_CM:
            buzzer.set_mode('fast')
        elif want_forward and distance is not None and distance < WARN_CM:
            buzzer.set_mode('slow')
        else:
            buzzer.set_mode('off')
        if not lost and (blocked or want_backward):
            light.set_mode('blink')
        else:
            light.set_mode('off')
        buzzer.update(now)
        light.update(now)
        if reply_to and not lost and time.ticks_diff(now, last_report) >= REPORT_MS:
            last_report = now
            report = 'CS,%d,%d' % (int(distance) if distance is not None else -1, blocked)
            try:
                e.send(reply_to, report, False)
            except OSError:
                pass
finally:
    car.stop()
    buzzer.off()
    light.set_mode('off')
    light.update(0)
    led.off()
    print('程式結束，已停車')
