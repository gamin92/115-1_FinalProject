# =====================================================================
# motors.py —— 車子的四顆馬達控制（存到 HW-394 板子上）
#
# 這個檔案是「工具箱」，自己不會動，給 car_main.py 和 motor_test.py
# 用 `from motors import Car` 拿來用。
#
# 支援兩種輪子：
#   - 一般橡膠輪：前進、後退、原地轉彎（像坦克一樣左右兩邊反轉）
#   - 麥克納姆輪：再多一個「平移」（車頭不轉，整台往左右滑）
# =====================================================================

from machine import Pin, PWM   # Pin：控制腳位高低電位；PWM：用快速開關模擬「調速」

# ---------------------------------------------------------------------
# 【觀念】你的板子（印著 3118-KL298）是兩顆 L298 晶片組成的「四路」驅動板：
#   通道 1：EN1 + IN1/IN2　　通道 2：EN2 + IN3/IN4
#   通道 3：EN3 + IN5/IN6　　通道 4：EN4 + IN7/IN8
#
#   EN1~EN4 上面插著「跳線帽」，把 EN 直接接到 5V = 四個通道永遠開著。
#   所以我們不接 EN，改成直接對 IN 腳送 PWM 來調速（只要 8 條線，比 12 條省）：
#     IN a = PWM、IN b = 0 → 正轉，PWM 越大越快
#     IN a = 0、IN b = PWM → 反轉
#     兩個都 0           → 停
#   ⚠️ 跳線帽不要拔！拔掉那個通道就不會動了。
# ---------------------------------------------------------------------

PWM_FREQ = 1000     # PWM 每秒開關 1000 次。TT 馬達用 1000 Hz 左右就好

# TT 馬達有「死區」：力道太小時只會嗡嗡叫、轉不起來。
# 所以速度 1 不是從 0% 開始，而是從 45% 起跳，速度 100 = 100%。
# 如果車子低速還是不動，就把這個數字調大（例如 0.55）。
MIN_DUTY = 0.45

# ===== 腳位設定 =====
# 格式：'名稱': (IN a 腳, IN b 腳, 是否反轉)
#   接線時：左邊兩顆接通道 1、2（左前 OUT1+2、左後 OUT3+4），右邊兩顆接通道 3、4（右前 OUT5+6、右後 OUT7+8）
#   - 哪顆輪子轉反了，把最後的 False 改成 True 就好，不用重新接線
#   - 哪顆位置不對（例如按左前卻是右後在轉），把兩行的腳位對調就好
MOTOR_PINS = {
    'FL': (25, 26, False),   # Front Left  左前 ← 通道 1：IN1=D25、IN2=D26，馬達接 OUT1+OUT2
    'RL': (27, 13, False),   # Rear Left   左後 ← 通道 2：IN3=D27、IN4=D13，馬達接 OUT3+OUT4
    'FR': (32, 33, False),   # Front Right 右前 ← 通道 3：IN5=D32、IN6=D33，馬達接 OUT5+OUT6
    'RR': (18, 19, False),   # Rear Right  右後 ← 通道 4：IN7=D18、IN8=D19，馬達接 OUT7+OUT8
}
# 為什麼選這些腳？ESP32 有些腳不能亂用：
#   6~11：接著板子內部的 flash 記憶體，碰了會當機
#   12  ：開機時如果被拉高，板子會開不了機
#   14、15、5：開機瞬間會自己輸出訊號，接馬達會「抽一下」
#   34~39：只能「讀」，不能輸出
#   0、1、3：開機鍵與 USB 序列埠（板子上印 RX0/TX0 的就是 3/1，不能接馬達）
#   16、17：有些板子沒拉出來（沒有 RX2/TX2），所以右後改用 18、19
# 還空著、留給加分功能（超音波、喇叭、車燈）的：4、21、22、23


class Motor:
    """代表「一顆」馬達。
    class（類別）就像一張設計圖，Motor(...) 會照設計圖做出一個實際的馬達物件。"""

    def __init__(self, in_a, in_b, invert=False):
        # __init__ 是建立物件時自動執行的「初始化」
        # self 代表「這顆馬達自己」，把東西存在 self.xxx 上，之後其他函式才拿得到
        # 兩支 IN 腳都設成 PWM，一開始都是 0（停）
        self.a = PWM(Pin(in_a), freq=PWM_FREQ, duty_u16=0)
        self.b = PWM(Pin(in_b), freq=PWM_FREQ, duty_u16=0)
        self.invert = invert

    def set(self, speed):
        """設定速度：-100（全速後退）~ 0（停）~ 100（全速前進）"""
        # 先把數字限制在 -100 ~ 100 之間，避免算錯的值讓馬達亂衝
        speed = max(-100, min(100, int(speed)))

        # 如果這顆馬達接線方向相反，就把正負號對調
        if self.invert:
            speed = -speed

        if speed == 0:
            # 停車：兩支腳都 0
            self.a.duty_u16(0)
            self.b.duty_u16(0)
            return

        # 把 1~100 換算成 MIN_DUTY ~ 100% 的力道
        # duty_u16 的範圍是 0 ~ 65535（16 位元），65535 = 100%
        duty = int((MIN_DUTY + (1 - MIN_DUTY) * abs(speed) / 100) * 65535)

        if speed > 0:              # 正轉：a 送 PWM、b 接 0
            self.b.duty_u16(0)
            self.a.duty_u16(duty)
        else:                      # 反轉：a 接 0、b 送 PWM
            self.a.duty_u16(0)
            self.b.duty_u16(duty)


class Car:
    """代表「整台車」，裡面有四顆 Motor。"""

    def __init__(self):
        # 照 MOTOR_PINS 的表，一顆一顆建立馬達，存進字典
        # 之後可以用 self.motors['FL'] 拿到左前輪
        self.motors = {}
        for name, (a, b, inv) in MOTOR_PINS.items():
            self.motors[name] = Motor(a, b, inv)

    def drive(self, vx, vy=0, w=0):
        """讓車子動。三個數字都是 -100 ~ 100：
        vx：前進(+) / 後退(-)
        vy：向右平移(+) / 向左平移(-)　← 只有麥克納姆輪有效，橡膠輪請給 0
        w ：右轉、順時針(+) / 左轉、逆時針(-)
        """
        # 【麥克納姆輪公式】（滾輪從上往下看排成 X 形）
        # 每顆輪子的速度 = 前進 ± 平移 ± 旋轉，正負號由輪子位置決定：
        #   - 旋轉：左邊兩輪 +w、右邊兩輪 -w（左邊往前、右邊往後 → 車子右轉）
        #   - 平移：對角線的兩顆同號（左前和右後 +vy、右前和左後 -vy）
        # 橡膠輪時 vy=0，公式就變成普通的「坦克式」左右差速。
        fl = vx + vy + w
        fr = vx - vy - w
        rl = vx - vy + w
        rr = vx + vy - w

        # 三個加起來可能超過 100（例如前進 80 + 右轉 50 = 130）。
        # 如果直接截斷成 100，各輪之間的比例會跑掉、方向會歪，
        # 所以找出最大的那個，全部「等比例」縮小。
        biggest = max(100, abs(fl), abs(fr), abs(rl), abs(rr))
        k = 100 / biggest
        self.motors['FL'].set(fl * k)
        self.motors['FR'].set(fr * k)
        self.motors['RL'].set(rl * k)
        self.motors['RR'].set(rr * k)

    def stop(self):
        """四顆馬達全部停"""
        for m in self.motors.values():
            m.set(0)
