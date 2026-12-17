# =====================================================================
# get_mac.py —— 印出這塊板子的 MAC 位址（車子、手套都可以跑）
# MAC 是每塊板子出廠就有的「門牌號碼」，ESP-NOW 靠它找到對方
# =====================================================================
import network
sta = network.WLAN(network.STA_IF)
sta.active(True)                       # 要先打開 Wi-Fi 硬體才讀得到
mac = sta.config('mac')                # 拿到 6 個 bytes
print(':'.join('%02x' % b for b in mac))   # %02x = 兩位數 16 進位，例如 0a
