# =====================================================================
# mpu6050.py —— 讀 MPU6050 六軸感測器（存到 ESP32-S3 手套上）
#
# MPU6050 裡有兩種感測器：
#   加速度計（accelerometer）：量 x、y、z 三個方向受到的力，單位 g（重力）
#       手不動時只有重力，所以可以用它算出「手傾斜幾度」 → 拿來開車
#   陀螺儀（gyroscope）：量繞 x、y、z 轉多快，單位 度/秒
#       之後 AI 辨識畫圈、甩手時會用到
#
# 它用 I2C 跟 ESP32 溝通：只要 2 條線（SDA 資料、SCL 時脈），
# 每個裝置有自己的地址，MPU6050 是 0x68。
# =====================================================================

import struct    # 把收到的 bytes 拆成數字用

# 「暫存器」= 感測器裡的小格子，每格有編號，寫入設定或讀出數值都靠它
PWR_MGMT_1   = 0x6B   # 電源管理：開機預設在睡覺，要寫 0 叫醒它
CONFIG       = 0x1A   # 內建低通濾波（讓數值不要抖那麼厲害）
GYRO_CONFIG  = 0x1B   # 陀螺儀量程
ACCEL_CONFIG = 0x1C   # 加速度計量程
ACCEL_XOUT_H = 0x3B   # 從這格開始連續 14 格是：加速度xyz、溫度、陀螺儀xyz


class MPU6050:
    def __init__(self, i2c, addr=0x68):
        self.i2c = i2c
        self.addr = addr
        i2c.writeto_mem(addr, PWR_MGMT_1, b'\x00')    # 叫醒
        i2c.writeto_mem(addr, ACCEL_CONFIG, b'\x00')  # 量程 ±2g（最靈敏）
        i2c.writeto_mem(addr, GYRO_CONFIG, b'\x00')   # 量程 ±250 度/秒
        i2c.writeto_mem(addr, CONFIG, b'\x03')        # 濾波約 44 Hz

    def read(self):
        """回傳 (ax, ay, az, gx, gy, gz)
        ax~az 單位 g；gx~gz 單位 度/秒"""
        # 一次讀 14 個 bytes，比一個一個讀快
        data = self.i2c.readfrom_mem(self.addr, ACCEL_XOUT_H, 14)
        # '>hhhhhhh'：> = 高位元組在前，h = 有正負號的 16 位元整數，共 7 個
        ax, ay, az, temp, gx, gy, gz = struct.unpack('>hhhhhhh', data)
        # 換算單位：±2g 時 16384 = 1g；±250 度/秒 時 131 = 1 度/秒
        return (ax / 16384, ay / 16384, az / 16384,
                gx / 131, gy / 131, gz / 131)
