# =====================================================================
# car_main.py —— 車子主程式（HW-394）
#
# 功能：
#   1. 用 ESP-NOW 接收手套傳來的指令
#   2. 照指令控制四顆馬達
#   3. 安全設計：超過 0.5 秒沒收到訊號就自動停車
#
# 測試沒問題後，在 Thonny 用「另存新檔 → MicroPython 裝置」存成 main.py，
# 之後只要插上電池，板子開機就會自動執行（不用接電腦）。
# =====================================================================

import network        # 控制 Wi-Fi 晶片
import espnow         # ESP-NOW：ESP32 之間直接傳訊息，不用 Wi-Fi 分享器
import time
from machine import Pin
from motors import Car
from extras import Ultrasonic, Buzzer, Light

# ---------------- 設定區 ----------------
CHANNEL = 1          # 無線頻道（1~13），手套和車子一定要一樣
TIMEOUT_MS = 500     # 多久（毫秒）沒收到訊號就停車
GLOVE_MAC = None     # 教室很多人一起測時，填自己手套的 MAC（例如 'aa:bb:cc:dd:ee:ff'），
                     # 車子就只聽自己的手套。None = 誰傳都聽

# ---- 加分配件（腳位用車上剩下的空腳）----
TRIG_PIN = 4         # 超音波 TRIG
ECHO_PIN = 21        # 超音波 ECHO（⚠️ 一定要經過分壓電阻，5V → 約 3.3V）
BUZZER_PIN = 22      # 蜂鳴器模組 I/O 腳
BUZZER_ACTIVE_LOW = True   # MH-FMD 印著「低电平触发」：給 0 才響。一開機就一直叫 → 改 False
BUZZER_PASSIVE = True      # MH-FMD 是無源蜂鳴器：要用 PWM 方波才會「逼」；如果是主動式（通電就響）改 False
LIGHT_PIN = 23       # 車燈：RGB LED 其中一個顏色的腳（串 220Ω）
LIGHT_ACTIVE_LOW = False   # 共陰極 RGB LED 用 False；共陽極（最長腳接 3V3 才會亮）改 True
STOP_CM = 15         # 前方小於 15 公分：禁止前進（還是可以後退、轉彎）
WARN_CM = 30         # 前方小於 30 公分而且在往前開：蜂鳴器慢速嗶嗶
MEASURE_MS = 100     # 每 0.1 秒量一次距離
REPORT_MS = 200      # 每 0.2 秒把距離回傳給手套（手套再上傳 MQTT）

# ---------------- 開啟無線 ----------------
# 【觀念】ESP-NOW 借用 Wi-Fi 的硬體來收發，兩塊板子必須在「同一個頻道」。
# 期末版的手套會連熱點（為了 MQTT），連上後頻道由熱點決定。
# 最簡單的對齊方法：車子也連同一個熱點（只是為了對齊頻道，車子不用 MQTT）。
#   - 板子上有 wifi_config.py → 連熱點，自動用熱點的頻道
#   - 沒有 wifi_config.py 或連不上 → 用上面的 CHANNEL（要跟手套印出的頻道一樣）
sta = network.WLAN(network.STA_IF)   # STA = 一般用戶端模式
try:
    import wifi_config as cfg
except ImportError:
    cfg = None

joined = False
if cfg:
    sta.active(False)                # 先關再開，避免 Wifi Internal State Error
    time.sleep(1)
    sta.active(True)
    try:
        sta.connect(cfg.WIFI_SSID, cfg.WIFI_PASSWORD)
        for i in range(60):          # 最多等 15 秒
            if sta.isconnected():
                joined = True
                break
            time.sleep_ms(250)
    except OSError as err:
        print('Wi-Fi 連線失敗：', err)

if joined:
    CHANNEL = sta.config('channel')
    sta.config(pm=sta.PM_NONE)       # 關掉省電，ESP-NOW 才收得穩
else:
    sta.active(True)
    sta.disconnect()
    sta.config(channel=CHANNEL)
print('★ 車子頻道 =', CHANNEL, '（要跟手套印出的一樣）')

# MAC 位址 = 每塊板子獨一無二的「門牌號碼」，手套要知道這個才能傳給車子
mac = ':'.join('%02x' % b for b in sta.config('mac'))   # 轉成 aa:bb:cc... 的格式
print('車子 MAC =', mac, '（填到手套程式的 CAR_MAC）')

e = espnow.ESPNow()
e.active(True)       # 開始接收 ESP-NOW 訊息

# 如果有填 GLOVE_MAC，把文字 'aa:bb:..' 轉成 bytes，等一下拿來比對寄件人
glove = None
if GLOVE_MAC:
    glove = bytes(int(x, 16) for x in GLOVE_MAC.split(':'))

car = Car()
led = Pin(2, Pin.OUT)    # 板子上的藍色 LED（GPIO 2）：亮 = 有收到訊號
car.stop()

sonar = Ultrasonic(TRIG_PIN, ECHO_PIN)
buzzer = Buzzer(BUZZER_PIN, BUZZER_ACTIVE_LOW, BUZZER_PASSIVE)
light = Light(LIGHT_PIN, LIGHT_ACTIVE_LOW)


def parse(msg):
    """把收到的訊息拆成三個數字。
    我們自己訂的格式：b'GC,vx,vy,w'，例如 b'GC,60,0,-20'
      GC = Gesture Car 的縮寫，當作「暗號」，不是 GC 開頭的訊息一律不理
    格式不對就回傳 None（什麼都不做）"""
    try:
        parts = msg.decode().split(',')     # bytes → 字串 → 用逗號切開
        if parts[0] != 'GC' or len(parts) != 4:
            return None
        # 把後面三個轉成整數，並限制在 -100 ~ 100
        return [max(-100, min(100, int(p))) for p in parts[1:]]
    except Exception:
        return None                          # 亂碼、轉數字失敗 → 不理它


def avoid_obstacle(vx, distance):
    """防撞：前方太近時把「往前」的速度歸零，回傳 (新的 vx, 是否被擋住)。
    只擋前進；後退（vx < 0）和原地轉彎照常，讓使用者可以自己脫困。"""
    if distance is not None and distance < STOP_CM and vx > 0:
        return 0, True
    return vx, False


last_ok = time.ticks_ms()   # 最後一次收到「有效指令」的時間（毫秒）
last_measure = last_report = time.ticks_ms()
lost = True                 # 目前是不是「失聯」狀態
distance = None             # 最新的前方距離（公分），None = 量不到
blocked = False             # 現在是不是因為障礙物被擋住
want_forward = False        # 手套是不是想往前開（決定要不要嗶嗶）
want_backward = False       # 手套是不是在倒車（決定車燈要不要閃）
reply_to = None             # 手套的 MAC：要把距離回傳給它
print('等待手套訊號…')

try:
    while True:
        # recv(20)：最多等 20 毫秒。有訊息就回傳 (寄件人MAC, 內容)，等不到回傳 (None, None)。
        # 等短一點，蜂鳴器和車燈的節奏才會準。
        host, msg = e.recv(20)
        now = time.ticks_ms()

        if msg and (glove is None or host == glove):
            if msg == b'GH':                # 喇叭指令（Dashboard 按鈕 → 手套 → 車子）
                buzzer.horn(400)
            cmd = parse(msg)
            if cmd:
                vx, vy, w = cmd
                want_forward = vx > 0
                want_backward = vx < 0
                vx, blocked = avoid_obstacle(vx, distance)
                car.drive(vx, vy, w)
                last_ok = now               # 更新「最後收到」的時間
                led.on()
                if reply_to != host:        # 記住手套，才能回傳距離
                    try:
                        e.add_peer(host)
                    except OSError:
                        pass                # 已經加過了
                    reply_to = host
                if lost:
                    print('連上手套')
                    lost = False

        # 【安全設計】距離上次收到指令超過 TIMEOUT_MS → 停車
        # ticks_diff(新, 舊) 會正確處理計時器繞回 0 的情況，比直接相減安全
        if not lost and time.ticks_diff(now, last_ok) > TIMEOUT_MS:
            car.stop()
            led.off()
            lost = True
            want_forward = False
            want_backward = False
            blocked = False
            print('超過 0.5 秒沒訊號，自動停車')

        # 每 0.1 秒量一次距離
        if time.ticks_diff(now, last_measure) >= MEASURE_MS:
            last_measure = now
            distance = sonar.read_cm()

        # 蜂鳴器：往前開而且很近 → 快嗶；有點近 → 慢嗶
        if want_forward and distance is not None and distance < STOP_CM:
            buzzer.set_mode('fast')
        elif want_forward and distance is not None and distance < WARN_CM:
            buzzer.set_mode('slow')
        else:
            buzzer.set_mode('off')

        # 車燈（警示燈）：被障礙物擋住或正在倒車 → 閃爍提醒；其他時候（含失聯）→ 不亮
        if not lost and (blocked or want_backward):
            light.set_mode('blink')
        else:
            light.set_mode('off')
        buzzer.update(now)
        light.update(now)

        # 每 0.2 秒把距離回傳給手套：b'CS,距離,是否擋住'（量不到距離送 -1）
        if reply_to and not lost and time.ticks_diff(now, last_report) >= REPORT_MS:
            last_report = now
            report = 'CS,%d,%d' % (int(distance) if distance is not None else -1, blocked)
            try:
                e.send(reply_to, report, False)   # False = 不等回覆，不拖慢迴圈
            except OSError:
                pass
finally:
    # 在 Thonny 按停止、或程式出錯時，一定先停車、關聲音和燈
    car.stop()
    buzzer.off()
    light.set_mode('off')
    light.update(0)
    led.off()
    print('程式結束，已停車')
