import struct


PWR_MGMT_1   = 0x6B
CONFIG       = 0x1A
GYRO_CONFIG  = 0x1B
ACCEL_CONFIG = 0x1C
ACCEL_XOUT_H = 0x3B


class MPU6050:
    def __init__(self, i2c, addr=0x68):
        self.i2c = i2c
        self.addr = addr
        i2c.writeto_mem(addr, PWR_MGMT_1, b'\x00')
        i2c.writeto_mem(addr, ACCEL_CONFIG, b'\x00')
        i2c.writeto_mem(addr, GYRO_CONFIG, b'\x00')
        i2c.writeto_mem(addr, CONFIG, b'\x03')
    def read(self):
        data = self.i2c.readfrom_mem(self.addr, ACCEL_XOUT_H, 14)
        ax, ay, az, temp, gx, gy, gz = struct.unpack('>hhhhhhh', data)
        return (ax / 16384, ay / 16384, az / 16384,
                gx / 131, gy / 131, gz / 131)
