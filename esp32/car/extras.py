# =====================================================================
# extras.py —— 車子的加分配件：超音波測距、蜂鳴器、車燈（存到 HW-394 上）
#
# 三個都「沒接也不會當機」：
#   超音波沒接 → 量不到距離（回傳 None），車子照常開，只是沒有防撞
#   蜂鳴器、車燈沒接 → 腳位照樣輸出，只是沒聲音、不會亮
#
# 蜂鳴器和車燈都用「不卡住」的寫法：不用 time.sleep 等待，
# 而是每圈主迴圈呼叫一次 update(now)，自己看時間決定要開還是關，
# 這樣嗶嗶叫的同時，車子還是能即時收手套的指令。
# =====================================================================

import time
from machine import Pin, time_pulse_us


class Ultrasonic:
    """HC-SR04 超音波測距。
    原理：TRIG 送 10 微秒的脈衝 → 模組發出超音波 → ECHO 變高電位，
    直到收到回音才變低。高電位持續的時間 = 聲音來回的時間。
    聲速約 343 公尺/秒 → 每 1 公分來回約 58 微秒，所以 距離(cm) = 時間(us) / 58。"""

    def __init__(self, trig_pin, echo_pin, timeout_us=25000):
        self.trig = Pin(trig_pin, Pin.OUT, value=0)
        # ECHO 是 5V 訊號，一定要經過分壓電阻再接到 ESP32（見 README 接線表）
        self.echo = Pin(echo_pin, Pin.IN, Pin.PULL_DOWN)
        self.timeout_us = timeout_us      # 25 毫秒 ≈ 4 公尺，超過就當作量不到

    def read_cm(self):
        """回傳距離（公分，float）；沒接、太遠、沒回音就回傳 None。"""
        self.trig.value(0)
        time.sleep_us(2)
        self.trig.value(1)
        time.sleep_us(10)                 # 10 微秒的觸發脈衝
        self.trig.value(0)
        try:
            us = time_pulse_us(self.echo, 1, self.timeout_us)
        except OSError:
            return None
        if us < 0:                        # -1、-2 = 逾時（沒接或太遠）
            return None
        cm = us / 58
        if cm < 2 or cm > 400:            # HC-SR04 的量測範圍約 2～400 公分
            return None
        return cm


class Buzzer:
    """主動式蜂鳴器模組（不用自己產生頻率，通電就響）。
    模式：'off' 安靜、'slow' 慢速嗶嗶、'fast' 快速嗶嗶；
    另外 horn(ms) 可以響一段時間（Dashboard 的喇叭按鈕）。

    active_low=True：「低電平觸發」的模組（例如 MH-FMD，板子上印「低电平触发」），
    I/O 腳給 0 才會響、給 1 是安靜。程式裡統一用 _set(True/False) 表示響/不響，
    由這個設定決定實際要輸出 0 還是 1。"""

    PERIODS = {'slow': 400, 'fast': 120}  # 每個「響＋停」的一半時間（毫秒）

    def __init__(self, pin, active_low=True):
        self.active_low = active_low
        # 一開機就先輸出「安靜」的電位，避免開機瞬間亂叫
        self.pin = Pin(pin, Pin.OUT, value=1 if active_low else 0)
        self.mode = 'off'
        self.horn_until = time.ticks_ms()

    def _set(self, on):
        """on=True 響、False 安靜（自動處理低電平觸發）。"""
        self.pin.value((not on) if self.active_low else on)

    def set_mode(self, mode):
        """設定嗶嗶模式：'off'、'slow'、'fast'。"""
        self.mode = mode

    def horn(self, ms=400):
        """喇叭：從現在開始連續響 ms 毫秒。"""
        self.horn_until = time.ticks_add(time.ticks_ms(), ms)

    def update(self, now):
        """每圈主迴圈呼叫一次，依模式和時間決定響或不響。"""
        if time.ticks_diff(self.horn_until, now) > 0:
            self._set(True)
        elif self.mode in self.PERIODS:
            half = self.PERIODS[self.mode]
            self._set((now // half) % 2 == 1)   # 時間每過 half 毫秒就切換一次
        else:
            self._set(False)

    def off(self):
        """立刻關掉。"""
        self.mode = 'off'
        self.horn_until = time.ticks_ms()
        self._set(False)


class Light:
    """車燈（RGB LED 只用其中一個顏色的腳，經 220Ω 電阻接到 GPIO）。
    模式：'off'、'on'、'blink'（警示閃爍）。

    active_low：
      共陰極 RGB LED（最長腳接 GND）→ False：GPIO 給 1 亮
      共陽極 RGB LED（最長腳接 3V3）→ True ：GPIO 給 0 亮"""

    def __init__(self, pin, active_low=False):
        self.active_low = active_low
        self.pin = Pin(pin, Pin.OUT, value=1 if active_low else 0)
        self.mode = 'off'

    def _set(self, on):
        """on=True 亮、False 暗（自動處理共陽極）。"""
        self.pin.value((not on) if self.active_low else on)

    def set_mode(self, mode):
        """設定車燈模式：'off'、'on'、'blink'。"""
        self.mode = mode

    def update(self, now):
        """每圈主迴圈呼叫一次。"""
        if self.mode == 'on':
            self._set(True)
        elif self.mode == 'blink':
            self._set((now // 250) % 2 == 1)
        else:
            self._set(False)
