"""mqtt_config.example.py —— 電腦端設定範本。

複製一份改名成 mqtt_config.py（已列入 .gitignore，不會上傳），再填入真的帳密。
"""

BROKER = "mqtt.clearsky.idv.tw"   # 改用筆電 Mosquitto 就填 "localhost"
PORT = 1883
USER = "aita"
PASSWORD = "老師給的密碼"

STUDENT_ID = "D1234567"
CLIENT_ID = STUDENT_ID + "-pc"    # 不能跟手套（學號）或 Node-RED 一樣
