# =====================================================================
# wifi_config.example.py —— 設定檔「範本」（這個檔案會上傳到 GitHub）
#
# 使用方式：
#   1. 複製一份，改名成 wifi_config.py
#   2. 填入真的 Wi-Fi 密碼、Broker 帳密、學號
#   3. 把 wifi_config.py 存到「手套」和「車子」兩塊板子上
#
# ⚠️ wifi_config.py 已列在 .gitignore，不會被上傳（老師規定密碼不能放上 GitHub）
# =====================================================================

WIFI_SSID = '你的熱點名稱'
WIFI_PASSWORD = '你的熱點密碼'

MQTT_BROKER = 'mqtt.clearsky.idv.tw'   # 老師的伺服器；改用筆電 Mosquitto 就填筆電 IP
MQTT_PORT = 1883
MQTT_USER = 'aita'
MQTT_PASSWORD = '老師給的密碼'

STUDENT_ID = 'D1234567'                # 你的學號：同時當 client_id 和 topic 開頭
