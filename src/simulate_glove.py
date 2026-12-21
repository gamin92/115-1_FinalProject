"""simulate_glove.py —— 假手套：沒有硬體時，用來測試 main.py 和 Node-RED Dashboard。

執行：uv run src/simulate_glove.py
它會像真的手套一樣：發 online（含 LWT）、每 0.5 秒發一筆 imu、聽 cmd 指令。
按 Ctrl+C 結束時「不」好好說再見，讓你看到 LWT 讓 Dashboard 變離線。
"""

import json
import math
import time

import paho.mqtt.client as mqtt

from mqtt_client import build_topics


def fake_reading(t, estop, limit):
    """用正弦波產生一筆假的傾角與車速，回傳 dict（格式跟真手套一樣）。"""
    pitch = 35 * math.sin(t / 3)
    roll = 25 * math.sin(t / 5)

    def to_speed(angle):
        a = abs(angle)
        s = 0 if a < 12 else min(100, int((a - 12) / 28 * 100))
        return s if angle > 0 else -s

    vx = 0 if estop else to_speed(pitch) * limit // 100
    w = 0 if estop else int(to_speed(roll) * 0.7) * limit // 100
    distance = round(110 + 95 * math.sin(t / 4))      # 假的前方距離 15～205 公分
    blocked = distance < 20 and vx > 0
    if blocked:
        vx = 0
    return {"pitch": round(pitch, 1), "roll": round(roll, 1), "vx": vx, "vy": 0,
            "w": w, "estop": estop, "limit": limit, "car_ok": True,
            "dist": distance, "blocked": blocked}


def main():
    """連上 Broker 並持續送假資料。"""
    import mqtt_config as cfg
    topics = build_topics(cfg.STUDENT_ID)
    control = {"estop": False, "limit": 100}

    def on_message(client, userdata, msg):
        text = msg.payload.decode().strip().lower()
        if text == "stop":
            control["estop"] = True
            client.publish(topics["event"], json.dumps({"type": "estop"}), qos=1)
        elif text == "go":
            control["estop"] = False
            client.publish(topics["event"], json.dumps({"type": "resume"}), qos=1)
        elif text == "horn":
            print("叭！（假車子按喇叭）")
        elif text.startswith("limit:"):
            try:
                control["limit"] = max(0, min(100, int(text[6:])))
            except ValueError:
                pass
        print(f"收到指令 {text} → {control}")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                         client_id=cfg.STUDENT_ID + "-sim")
    if cfg.USER:
        client.username_pw_set(cfg.USER, cfg.PASSWORD)
    client.will_set(topics["status"], "offline", qos=1, retain=True)
    client.on_message = on_message
    client.connect(cfg.BROKER, cfg.PORT, keepalive=5)
    client.subscribe(topics["cmd"], qos=1)
    client.publish(topics["status"], "online", qos=1, retain=True)
    client.loop_start()

    start = time.time()
    print("假手套開始送資料（Ctrl+C 結束）")
    try:
        while True:
            reading = fake_reading(time.time() - start, control["estop"], control["limit"])
            client.publish(topics["imu"], json.dumps(reading))
            time.sleep(0.5)
    except KeyboardInterrupt:
        # 直接切斷 socket（不送 DISCONNECT），Broker 才會發出 LWT
        client.loop_stop()
        client.socket().close()
        print("已中斷，約 5～8 秒後 Broker 會發出 offline（LWT）")


if __name__ == "__main__":
    main()
