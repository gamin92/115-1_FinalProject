import network
import espnow
import time
import math
import json
from machine import Pin, I2C
from mpu6050 import MPU6050


CAR_MAC = 'cc:db:a7:31:0f:98'
CHANNEL = 1

MODE = 'tank'

DEAD_ANGLE = 12
FULL_ANGLE = 40
TURN_GAIN = 0.7

INVERT_PITCH = True
INVERT_ROLL = False

SEND_MS = 50
SMOOTH = 0.3

REPORT_MS = 500
RETRY_MS = 5000
CAR_LOST_COUNT = 10


try:
    import wifi_config as cfg
except ImportError:
    cfg = None
    print('⚠️ 找不到 wifi_config.py：只用 ESP-NOW 開車，不連 MQTT')

try:
    from umqtt.simple import MQTTClient
except ImportError:
    MQTTClient = None
    print('⚠️ 這個韌體沒有 umqtt：只用 ESP-NOW 開車')


BASE = (cfg.STUDENT_ID + '/aita/esp32/') if cfg else ''
TOPIC_IMU = BASE + 'imu'
TOPIC_STATUS = BASE + 'status'
TOPIC_EVENT = BASE + 'event'
TOPIC_CMD = BASE + 'cmd'


i2c = I2C(0, scl=Pin(9), sda=Pin(8), freq=400000)
print('I2C 掃描到的裝置：', [hex(a) for a in i2c.scan()], '（應該要有 0x68）')
try:
    imu = MPU6050(i2c)
except OSError:
    imu = None
    print('⚠️ MPU6050 沒回應，檢查 SDA/SCL 接線')


try:
    import neopixel
    rgb = neopixel.NeoPixel(Pin(48), 1)
except Exception:
    rgb = None


def show(color):
    if rgb:
        rgb[0] = color
        rgb.write()


sta = network.WLAN(network.STA_IF)


def connect_wifi(timeout_s=15):
    if cfg is None:
        return False
    sta.active(False)
    time.sleep(1)
    sta.active(True)
    try:
        sta.connect(cfg.WIFI_SSID, cfg.WIFI_PASSWORD)
    except OSError as err:
        print('Wi-Fi 連線失敗：', err)
        return False
    start = time.time()
    while not sta.isconnected():
        if time.time() - start > timeout_s:
            print('Wi-Fi 逾時，先只用 ESP-NOW')
            return False
        show((0, 0, 10))
        time.sleep_ms(250)
    return True


show((0, 0, 10))
if connect_wifi():
    CHANNEL = sta.config('channel')
    sta.config(pm=sta.PM_NONE)
    print('Wi-Fi 已連線，IP =', sta.ifconfig()[0])
else:
    sta.active(True)
    sta.disconnect()
    sta.config(channel=CHANNEL)
print('★ 目前頻道 =', CHANNEL, '（車子的頻道必須一樣）')


e = espnow.ESPNow()
e.active(True)
car_mac = bytes(int(x, 16) for x in CAR_MAC.split(':'))
e.add_peer(car_mac)


estop = False
speed_limit = 100
pending_events = []
horn_pending = False


distance = None
blocked = False


def on_cmd(topic, msg):
    global estop, speed_limit, horn_pending
    text = msg.decode().strip().lower()
    if text == 'stop':
        estop = True
        pending_events.append({'type': 'estop'})
    elif text == 'go':
        estop = False
        pending_events.append({'type': 'resume'})
    elif text == 'horn':
        horn_pending = True
    elif text.startswith('limit:'):
        try:
            speed_limit = max(0, min(100, int(text[6:])))
            pending_events.append({'type': 'limit', 'value': speed_limit})
        except ValueError:
            print('看不懂的限速：', text)
    print('收到指令：', text, '→ estop =', estop, 'limit =', speed_limit)


def mqtt_connect():
    if cfg is None or MQTTClient is None or not sta.isconnected():
        return None
    try:
        client = MQTTClient(cfg.STUDENT_ID.encode(), cfg.MQTT_BROKER,
                            port=cfg.MQTT_PORT, user=cfg.MQTT_USER,
                            password=cfg.MQTT_PASSWORD, keepalive=30)
        client.set_callback(on_cmd)
        client.set_last_will(TOPIC_STATUS, b'offline', retain=True, qos=1)
        client.connect()
        client.subscribe(TOPIC_CMD, qos=1)
        client.publish(TOPIC_STATUS, b'online', retain=True, qos=1)
        print('MQTT 已連線')
        return client
    except Exception as err:
        print('MQTT 連線失敗：', err)
        return None


mqtt = mqtt_connect()
last_retry = time.ticks_ms()


def read_angles():
    ax, ay, az, gx, gy, gz = imu.read()
    pitch = math.degrees(math.atan2(ax, math.sqrt(ay * ay + az * az)))
    roll = math.degrees(math.atan2(ay, az))
    return pitch, roll


def angle_diff(a, b):
    d = a - b
    while d > 180:
        d -= 360
    while d < -180:
        d += 360
    return d


def to_speed(angle):
    a = abs(angle)
    if a < DEAD_ANGLE:
        return 0
    s = min(100, (a - DEAD_ANGLE) / (FULL_ANGLE - DEAD_ANGLE) * 100)
    return int(s) if angle > 0 else -int(s)


p0 = r0 = 0
if imu:
    print('校正中：手放平，不要動…')
    show((10, 10, 0))
    N = 50
    for i in range(N):
        p, r = read_angles()
        p0 += p
        r0 += r
        time.sleep_ms(20)
    p0 /= N
    r0 /= N
    print('校正完成：基準 pitch=%.1f roll=%.1f' % (p0, r0))


pitch_f = roll_f = 0
last_print = last_report = time.ticks_ms()
sensor_ok = imu is not None
fail_count = 0
car_ok = True

try:
    while True:
        now = time.ticks_ms()
        try:
            if imu is None:
                raise OSError('no imu')
            p, r = read_angles()
            p = angle_diff(p, p0)
            r = angle_diff(r, r0)
            pitch_f = pitch_f + SMOOTH * (p - pitch_f)
            roll_f = roll_f + SMOOTH * (r - roll_f)
            if not sensor_ok:
                sensor_ok = True
                pending_events.append({'type': 'sensor_ok'})
        except OSError:
            if sensor_ok:
                sensor_ok = False
                pending_events.append({'type': 'sensor_error'})
                print('⚠️ MPU6050 讀取失敗，送出停車')
        if sensor_ok and not estop:
            fwd = to_speed(-pitch_f if INVERT_PITCH else pitch_f)
            side = to_speed(-roll_f if INVERT_ROLL else roll_f)
            if MODE == 'mecanum':
                vx, vy, w = fwd, side, 0
            else:
                vx, vy, w = fwd, 0, int(side * TURN_GAIN)
            vx = vx * speed_limit // 100
            vy = vy * speed_limit // 100
            w = w * speed_limit // 100
        else:
            vx = vy = w = 0
        msg = 'GC,%d,%d,%d' % (vx, vy, w)
        try:
            ok = e.send(car_mac, msg)
        except OSError:
            ok = False
        if horn_pending:
            horn_pending = False
            try:
                e.send(car_mac, 'GH')
            except OSError:
                pass
        fail_count = 0 if ok else fail_count + 1
        if car_ok and fail_count >= CAR_LOST_COUNT:
            car_ok = False
            pending_events.append({'type': 'car_lost'})
        elif not car_ok and ok:
            car_ok = True
            pending_events.append({'type': 'car_ok'})
        while True:
            host, back = e.recv(0)
            if not back:
                break
            if back.startswith(b'CS,'):
                try:
                    parts = back.decode().split(',')
                    d = int(parts[1])
                    distance = d if d >= 0 else None
                    now_blocked = parts[2] == '1'
                except (ValueError, IndexError):
                    continue
                if now_blocked and not blocked:
                    pending_events.append({'type': 'obstacle', 'distance': distance})
                elif blocked and not now_blocked:
                    pending_events.append({'type': 'obstacle_clear'})
                blocked = now_blocked
        if not ok or not sensor_ok:
            show((20, 0, 0))
        elif estop:
            show((15, 0, 15))
        elif vx == 0 and vy == 0 and w == 0:
            show((0, 0, 15))
        else:
            show((0, 20, 0))
        if mqtt:
            try:
                mqtt.check_msg()
                while pending_events:
                    mqtt.publish(TOPIC_EVENT, json.dumps(pending_events.pop(0)), qos=1)
                if time.ticks_diff(now, last_report) >= REPORT_MS:
                    last_report = now
                    report = {'pitch': round(pitch_f, 1), 'roll': round(roll_f, 1),
                              'vx': vx, 'vy': vy, 'w': w,
                              'estop': estop, 'limit': speed_limit, 'car_ok': car_ok,
                              'dist': distance, 'blocked': blocked}
                    mqtt.publish(TOPIC_IMU, json.dumps(report))
            except Exception as err:
                print('MQTT 斷線：', err, '（照樣可以開車）')
                mqtt = None
                last_retry = now
        elif time.ticks_diff(now, last_retry) >= RETRY_MS:
            last_retry = now
            if not sta.isconnected() and cfg:
                try:
                    sta.connect(cfg.WIFI_SSID, cfg.WIFI_PASSWORD)
                except OSError:
                    pass
            mqtt = mqtt_connect()
        del pending_events[:-20]

        if time.ticks_diff(now, last_print) > 200:
            print('pitch=%6.1f roll=%6.1f → %s  %s  距離:%s  MQTT:%s' %
                  (pitch_f, roll_f, msg, '✓' if ok else '✗ 車子沒回應',
                   distance, '✓' if mqtt else '✗'))
            last_print = now

        time.sleep_ms(SEND_MS)
finally:
    show((0, 0, 0))
    if mqtt:
        try:
            mqtt.publish(TOPIC_STATUS, b'offline', retain=True, qos=1)
            mqtt.disconnect()
        except Exception:
            pass
