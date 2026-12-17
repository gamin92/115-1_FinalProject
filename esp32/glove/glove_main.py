# =====================================================================
# glove_main.py —— 手套主程式（ESP32-S3 + MPU6050），期末版：ESP-NOW + MQTT
#
# 兩條路同時跑：
#   開車（快、不靠網路）：讀 MPU6050 → 算傾斜角 → 換成車速 → ESP-NOW 傳給車子
#   回報（給 Dashboard）：每 0.5 秒把傾角、車速、車子回傳的前方距離用 MQTT 發到 Broker，
#                        並訂閱 cmd topic，接收 Dashboard 的「緊急停止／解除／限速／喇叭」
#
# 網路斷了也照樣能開車，只是 Dashboard 看不到；程式每 5 秒試著重連一次。
#
# 板子上要有的檔案（都放根目錄）：
#   glove_main.py（測好後另存成 main.py）、mpu6050.py、wifi_config.py
#
# 開始前：
#   1. 在車子上跑 get_mac.py，把 MAC 填到下面的 CAR_MAC
#   2. 照 wifi_config.example.py 做一份 wifi_config.py 存到板子上
#   3. 執行後前 1 秒手要「放平不要動」，程式會記住這個姿勢當作「停」
# =====================================================================

import network
import espnow
import time
import math
import json
from machine import Pin, I2C
from mpu6050 import MPU6050

# ======================= 設定區（常常要改的都在這）=======================
CAR_MAC = 'aa:bb:cc:dd:ee:ff'   # ⚠️ 改成車子的 MAC
CHANNEL = 1                     # 「沒有 Wi-Fi」時用的頻道；有連上 Wi-Fi 就會改用熱點的頻道

MODE = 'tank'     # 'tank'：手左右傾 = 原地轉彎（橡膠輪）；'mecanum'：左右傾 = 平移

DEAD_ANGLE = 12   # 死區：傾斜小於 12 度當作「沒傾斜」
FULL_ANGLE = 40   # 傾斜 40 度以上 = 全速
TURN_GAIN = 0.7   # 轉彎打七折，不然原地轉太快很難控制

INVERT_PITCH = False   # 手往前傾車子卻後退 → 改 True
INVERT_ROLL = False    # 左右相反 → 改 True

SEND_MS = 50           # 每 50 毫秒傳一次 ESP-NOW（遠小於車子 500 毫秒的失聯門檻）
SMOOTH = 0.3           # 平滑係數 0~1：越小越穩但反應越慢

REPORT_MS = 500        # 每 500 毫秒發一次 MQTT 遙測
RETRY_MS = 5000        # MQTT 斷線後，每 5 秒重試一次
CAR_LOST_COUNT = 10    # 連續 10 次（0.5 秒）車子沒回 ACK → 發「車子失聯」事件
# ======================================================================


# ---------------- 0. 讀設定檔（沒有也不會當機，只是不上網）----------------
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

# topic 開頭：老師伺服器規定「學號/aita/esp32/名稱」，不照規則資料會被丟掉
BASE = (cfg.STUDENT_ID + '/aita/esp32/') if cfg else ''
TOPIC_IMU = BASE + 'imu'         # 手套 → Broker：傾角與車速（QoS 0）
TOPIC_STATUS = BASE + 'status'   # 手套 → Broker：online / offline（LWT，retain）
TOPIC_EVENT = BASE + 'event'     # 手套 → Broker：緊急停止、感測器錯誤等事件（QoS 1）
TOPIC_CMD = BASE + 'cmd'         # Dashboard → 手套：stop / go / limit:60 / horn（QoS 1）


# ---------------- 1. 開啟 MPU6050 ----------------
i2c = I2C(0, scl=Pin(9), sda=Pin(8), freq=400000)
print('I2C 掃描到的裝置：', [hex(a) for a in i2c.scan()], '（應該要有 0x68）')
try:
    imu = MPU6050(i2c)
except OSError:
    imu = None        # 線沒接好：先不當機，主迴圈會一直送「停」並回報錯誤
    print('⚠️ MPU6050 沒回應，檢查 SDA/SCL 接線')

# ---------------- 2. 板子上的全彩 LED ----------------
try:
    import neopixel
    rgb = neopixel.NeoPixel(Pin(48), 1)   # 不亮的話改成 38
except Exception:
    rgb = None


def show(color):
    """點亮全彩 LED。color = (紅, 綠, 藍)，各 0~255，用小數字比較不刺眼。"""
    if rgb:
        rgb[0] = color
        rgb.write()


# ---------------- 3. 連 Wi-Fi（一定要在 ESP-NOW 之前）----------------
sta = network.WLAN(network.STA_IF)


def connect_wifi(timeout_s=15):
    """連上 wifi_config 裡的熱點，成功回傳 True，逾時回傳 False。
    先 active(False) → 等 1 秒 → active(True)，避免 'Wifi Internal State Error'。"""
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
        show((0, 0, 10))              # 藍燈 = 連線中
        time.sleep_ms(250)
    return True


show((0, 0, 10))
if connect_wifi():
    # 連上熱點後，ESP-NOW 只能用「熱點的頻道」→ 車子也要在同一個頻道
    CHANNEL = sta.config('channel')
    sta.config(pm=sta.PM_NONE)       # 關掉省電，ESP-NOW 才收得穩
    print('Wi-Fi 已連線，IP =', sta.ifconfig()[0])
else:
    sta.active(True)
    sta.disconnect()
    sta.config(channel=CHANNEL)
print('★ 目前頻道 =', CHANNEL, '（車子的頻道必須一樣）')

# ---------------- 4. 開啟 ESP-NOW ----------------
e = espnow.ESPNow()
e.active(True)
car_mac = bytes(int(x, 16) for x in CAR_MAC.split(':'))
e.add_peer(car_mac)


# ---------------- 5. MQTT ----------------
# Dashboard 傳來的狀態（on_cmd 會改這兩個值）
estop = False          # True = Dashboard 按了緊急停止，手怎麼傾都不會動
speed_limit = 100      # 限速百分比 0~100
pending_events = []    # 等著發出去的事件（不在 callback 裡直接發，避免卡住）
horn_pending = False   # Dashboard 按了喇叭，下一圈轉送給車子

# 車子回傳的資料（車子每 0.2 秒用 ESP-NOW 送 b'CS,距離,是否擋住' 回來）
distance = None        # 前方距離（公分），None = 量不到或沒接超音波
blocked = False        # 車子是不是因為障礙物停住


def on_cmd(topic, msg):
    """收到 cmd topic 的訊息時，umqtt 會呼叫這個函式。
    支援四種指令：b'stop'、b'go'、b'limit:60'、b'horn'；看不懂的指令直接忽略。"""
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
    """連上 Broker、設定遺囑（LWT）、訂閱 cmd，成功回傳 client，失敗回傳 None。"""
    if cfg is None or MQTTClient is None or not sta.isconnected():
        return None
    try:
        client = MQTTClient(cfg.STUDENT_ID.encode(), cfg.MQTT_BROKER,
                            port=cfg.MQTT_PORT, user=cfg.MQTT_USER,
                            password=cfg.MQTT_PASSWORD, keepalive=30)
        client.set_callback(on_cmd)
        # 遺囑：手套突然斷電或斷網，Broker 會替我們發 offline（retain → 新開的 Dashboard 也看得到）
        client.set_last_will(TOPIC_STATUS, b'offline', retain=True, qos=1)
        client.connect()
        client.subscribe(TOPIC_CMD, qos=1)
        client.publish(TOPIC_STATUS, b'online', retain=True, qos=1)
        print('MQTT 已連線')
        return client
    except Exception as err:          # OSError、MQTTException 都算失敗
        print('MQTT 連線失敗：', err)
        return None


mqtt = mqtt_connect()
last_retry = time.ticks_ms()


# ---------------- 6. 角度與速度 ----------------
def read_angles():
    """用加速度計算出 pitch（前後傾）和 roll（左右傾），單位：度。
    手不動時加速度計只量到重力，用 atan2 從各軸的比例算回角度。"""
    ax, ay, az, gx, gy, gz = imu.read()
    pitch = math.degrees(math.atan2(ax, math.sqrt(ay * ay + az * az)))
    roll = math.degrees(math.atan2(ay, az))
    return pitch, roll


def angle_diff(a, b):
    """回傳 a - b，並保持在 -180 ~ 180 度之間。"""
    d = a - b
    while d > 180:
        d -= 360
    while d < -180:
        d += 360
    return d


def to_speed(angle):
    """角度 → 速度（-100 ~ 100）：死區內為 0，死區到 FULL_ANGLE 之間線性增加。"""
    a = abs(angle)
    if a < DEAD_ANGLE:
        return 0
    s = min(100, (a - DEAD_ANGLE) / (FULL_ANGLE - DEAD_ANGLE) * 100)
    return int(s) if angle > 0 else -int(s)


# ---------------- 7. 校正：記住「手放平」的姿勢 ----------------
p0 = r0 = 0
if imu:
    print('校正中：手放平，不要動…')
    show((10, 10, 0))                 # 黃燈 = 校正中
    N = 50
    for i in range(N):
        p, r = read_angles()
        p0 += p
        r0 += r
        time.sleep_ms(20)
    p0 /= N
    r0 /= N
    print('校正完成：基準 pitch=%.1f roll=%.1f' % (p0, r0))

# ---------------- 8. 主迴圈 ----------------
pitch_f = roll_f = 0
last_print = last_report = time.ticks_ms()
sensor_ok = imu is not None
fail_count = 0           # 車子連續沒回 ACK 的次數
car_ok = True

try:
    while True:
        now = time.ticks_ms()

        # --- 8-1 讀感測器（讀不到就當作要停車）---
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

        # --- 8-2 算車速 ---
        if sensor_ok and not estop:
            fwd = to_speed(-pitch_f if INVERT_PITCH else pitch_f)
            side = to_speed(-roll_f if INVERT_ROLL else roll_f)
            if MODE == 'mecanum':
                vx, vy, w = fwd, side, 0
            else:
                vx, vy, w = fwd, 0, int(side * TURN_GAIN)
            # 套用 Dashboard 設定的限速
            vx = vx * speed_limit // 100
            vy = vy * speed_limit // 100
            w = w * speed_limit // 100
        else:
            vx = vy = w = 0           # 感測器壞了或緊急停止 → 一律停

        # --- 8-3 ESP-NOW 傳給車子 ---
        msg = 'GC,%d,%d,%d' % (vx, vy, w)
        try:
            ok = e.send(car_mac, msg)
        except OSError:
            ok = False
        if horn_pending:                  # 轉送喇叭指令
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

        # --- 8-4 收車子回傳的距離（recv(0) = 不等待，沒有就馬上回來）---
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

        # --- 8-5 LED：紅 = 有問題；紫 = 緊急停止；藍 = 停；綠 = 在動 ---
        if not ok or not sensor_ok:
            show((20, 0, 0))
        elif estop:
            show((15, 0, 15))
        elif vx == 0 and vy == 0 and w == 0:
            show((0, 0, 15))
        else:
            show((0, 20, 0))

        # --- 8-6 MQTT：收指令、發遙測與事件 ---
        if mqtt:
            try:
                mqtt.check_msg()      # 有 cmd 就會呼叫 on_cmd；沒有就馬上回來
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
                    sta.connect(cfg.WIFI_SSID, cfg.WIFI_PASSWORD)   # 不等它，下次再檢查
                except OSError:
                    pass
            mqtt = mqtt_connect()
        # 斷線期間事件太多就只留最新 20 筆，避免吃光記憶體
        del pending_events[:-20]

        # --- 8-7 每 0.2 秒印一次，方便在 Thonny 調參數 ---
        if time.ticks_diff(now, last_print) > 200:
            print('pitch=%6.1f roll=%6.1f → %s  %s  距離:%s  MQTT:%s' %
                  (pitch_f, roll_f, msg, '✓' if ok else '✗ 車子沒回應',
                   distance, '✓' if mqtt else '✗'))
            last_print = now

        time.sleep_ms(SEND_MS)
finally:
    show((0, 0, 0))
    # 正常結束時自己說 offline（不是突然斷線，LWT 不會觸發）
    if mqtt:
        try:
            mqtt.publish(TOPIC_STATUS, b'offline', retain=True, qos=1)
            mqtt.disconnect()
        except Exception:
            pass
