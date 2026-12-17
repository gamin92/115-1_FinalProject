# =====================================================================
# motor_test.py —— 不用手套、不用無線，直接測車子的馬達（在 HW-394 上執行）
#
# 用法：
#   1. 先把 motors.py 存到板子上（Thonny：檔案 → 另存新檔 → MicroPython 裝置）
#   2. 把車架高、輪子離地（避免一測就衝下桌）
#   3. 在 Thonny 打開這支，按綠色執行鍵
#   4. 在下方 Shell 輸入指令、按 Enter
# =====================================================================

import time
from motors import Car    # 從 motors.py 拿 Car 這個類別來用

car = Car()               # 建立一台車（同時設定好 4 顆馬達的腳位）
SPEED = 60                # 測試速度，-100 ~ 100
NAMES = {'FL': '左前', 'FR': '右前', 'RL': '左後', 'RR': '右後'}


def each_wheel():
    """四顆輪子輪流「往前」轉 1 秒，用來檢查接線是否正確"""
    print('=== 一顆一顆測：每顆會「往前」轉 1 秒 ===')
    for name, m in car.motors.items():
        print('現在轉的應該是：', name, NAMES[name], '，方向應該是往前')
        m.set(SPEED)
        time.sleep(1)      # 轉 1 秒
        m.set(0)
        time.sleep(0.5)    # 停 0.5 秒再測下一顆，比較好看清楚
    print('哪顆位置不對 → 改 motors.py 的腳位；哪顆轉反 → 把那顆的 False 改 True')


def run(vx, vy, w, sec=1):
    """整台車做一個動作 sec 秒，然後自動停（測試時比較安全）"""
    car.drive(vx, vy, w)
    time.sleep(sec)
    car.stop()


HELP = """
指令（輸入後按 Enter，每個動作跑 1 秒就自動停）：
  w 前進   s 後退   a 原地左轉   d 原地右轉
  q 向左平移   e 向右平移（麥克納姆輪才會平移，橡膠輪先別按）
  t 一顆一顆測輪子
  數字 10~100 設定速度（目前 {}）
  exit 離開
"""

# try / finally：不管中間發生什麼事（出錯、按 Thonny 的停止鍵），
# 最後都一定會執行 finally 裡的 car.stop()，避免馬達一直轉。
try:
    each_wheel()
    while True:
        print(HELP.format(SPEED))
        c = input('> ').strip().lower()   # strip 去掉空白，lower 轉小寫
        if c == 'w':
            run(SPEED, 0, 0)
        elif c == 's':
            run(-SPEED, 0, 0)
        elif c == 'a':
            run(0, 0, -SPEED)
        elif c == 'd':
            run(0, 0, SPEED)
        elif c == 'q':
            run(0, -SPEED, 0)
        elif c == 'e':
            run(0, SPEED, 0)
        elif c == 't':
            each_wheel()
        elif c.isdigit():                 # 輸入的是數字 → 改速度
            SPEED = max(10, min(100, int(c)))
            print('速度設為', SPEED)
        elif c == 'exit':
            break
finally:
    car.stop()
    print('已停車')
