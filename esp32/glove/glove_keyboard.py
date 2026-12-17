# =====================================================================
# glove_keyboard.py —— 沒有 MPU6050 也能測！用 Thonny 鍵盤遙控車子
#
# 在 ESP32-S3 上執行（之後裝 MPU6050 再換 glove_main.py）。
# 它會「假裝自己是手套」，用一樣的格式傳 ESP-NOW 給車子，
# 所以車子那邊（car_main.py）完全不用改，可以先把車子端做完。
#
# 用法：在 Thonny 下方 Shell 輸入一個字母、按 Enter
#   w 前進  s 後退  a 左轉  d 右轉  q 左平移  e 右平移  x 停
#   p 暫停傳送（模擬手套斷電 → 車子應該在 0.5 秒內自己停下）
#   1~9 改速度（1 = 10%，9 = 90%）
# =====================================================================

import network
import espnow
import time
import sys
import select

CAR_MAC = 'aa:bb:cc:dd:ee:ff'   # ⚠️ 改成車子的 MAC
CHANNEL = 1
SEND_MS = 50

# ---------------- 開啟 ESP-NOW（跟 glove_main.py 一樣）----------------
sta = network.WLAN(network.STA_IF)
sta.active(True)
sta.disconnect()
sta.config(channel=CHANNEL)
e = espnow.ESPNow()
e.active(True)
car_mac = bytes(int(x, 16) for x in CAR_MAC.split(':'))
e.add_peer(car_mac)

# ---------------- 「不卡住」地讀鍵盤 ----------------
# 一般的 input() 會停在那邊等你打字，等的時候就不會傳訊號，
# 車子 0.5 秒後就會停。所以改用 select.poll：
# 「有字就讀，沒字就繼續做別的事」，才能一邊等鍵盤、一邊持續傳指令。
poll = select.poll()
poll.register(sys.stdin, select.POLLIN)

speed = 60
cmd = (0, 0, 0)          # 目前的指令 (vx, vy, w)
paused = False
last_send = time.ticks_ms()


def make(key):
    """按鍵 → (vx, vy, w)"""
    turn = int(speed * 0.7)
    table = {
        'w': (speed, 0, 0),
        's': (-speed, 0, 0),
        'a': (0, 0, -turn),
        'd': (0, 0, turn),
        'q': (0, -speed, 0),
        'e': (0, speed, 0),
        'x': (0, 0, 0),
    }
    return table.get(key)    # 不在表裡就回傳 None


print('準備好了：輸入 w/a/s/d/q/e/x/p 或 1~9，再按 Enter')

while True:
    # poll(0)：看一下有沒有字，0 = 不等待
    if poll.poll(0):
        ch = sys.stdin.read(1).lower()
        if ch == 'p':
            paused = not paused
            print('⏸ 暫停傳送（車子應該 0.5 秒內自己停）' if paused else '▶ 繼續傳送')
        elif ch.isdigit() and ch != '0':
            speed = int(ch) * 10
            print('速度 =', speed)
        elif make(ch) is not None:
            cmd = make(ch)
            print('指令 →', cmd)
        # 換行等其他字元就忽略

    # 每 SEND_MS 毫秒傳一次目前的指令（就算沒按鍵也要一直傳，車子才知道「手套還活著」）
    if not paused and time.ticks_diff(time.ticks_ms(), last_send) >= SEND_MS:
        msg = 'GC,%d,%d,%d' % cmd
        try:
            ok = e.send(car_mac, msg)
        except OSError:
            ok = False
        if not ok:
            print('✗ 車子沒回應，檢查 MAC、頻道、車子有沒有在跑 car_main.py')
            time.sleep_ms(500)    # 避免一直刷屏
        last_send = time.ticks_ms()

    time.sleep_ms(5)
