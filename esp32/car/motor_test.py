import time
from motors import Car

car = Car()
SPEED = 60
NAMES = {'FL': '左前', 'FR': '右前', 'RL': '左後', 'RR': '右後'}


def each_wheel():
    print('=== 一顆一顆測：每顆會「往前」轉 1 秒 ===')
    for name, m in car.motors.items():
        print('現在轉的應該是：', name, NAMES[name], '，方向應該是往前')
        m.set(SPEED)
        time.sleep(1)
        m.set(0)
        time.sleep(0.5)
    print('哪顆位置不對 → 改 motors.py 的腳位；哪顆轉反 → 把那顆的 False 改 True')
def run(vx, vy, w, sec=1):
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
