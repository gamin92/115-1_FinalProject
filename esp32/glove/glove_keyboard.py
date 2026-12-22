import network
import espnow
import time
import sys
import select

CAR_MAC = 'cc:db:a7:31:0f:98'
CHANNEL = 1
SEND_MS = 50


sta = network.WLAN(network.STA_IF)
sta.active(True)
sta.disconnect()
sta.config(channel=CHANNEL)
e = espnow.ESPNow()
e.active(True)
car_mac = bytes(int(x, 16) for x in CAR_MAC.split(':'))
e.add_peer(car_mac)


poll = select.poll()
poll.register(sys.stdin, select.POLLIN)

speed = 60
cmd = (0, 0, 0)
paused = False
last_send = time.ticks_ms()


def make(key):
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
    return table.get(key)


print('準備好了：輸入 w/a/s/d/q/e/x/p 或 1~9，再按 Enter')

while True:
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
    if not paused and time.ticks_diff(time.ticks_ms(), last_send) >= SEND_MS:
        msg = 'GC,%d,%d,%d' % cmd
        try:
            ok = e.send(car_mac, msg)
        except OSError:
            ok = False
        if not ok:
            print('✗ 車子沒回應，檢查 MAC、頻道、車子有沒有在跑 car_main.py')
            time.sleep_ms(500)
        last_send = time.ticks_ms()
    time.sleep_ms(5)
