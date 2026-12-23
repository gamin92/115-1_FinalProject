import time

import paho.mqtt.client as mqtt


def build_topics(student_id):
    """依學號組出四個 MQTT Topic，回傳 dict。"""
    base = f"{student_id}/aita/esp32"
    return {
        "imu": f"{base}/imu",
        "status": f"{base}/status",
        "event": f"{base}/event",
        "cmd": f"{base}/cmd",
    }


def connect_with_backoff(client, host, port, attempt=0, max_attempts=5,
                         base_delay=1.0, sleep=time.sleep):
    """連線 Broker，失敗就用遞迴重試，每次等待時間加倍；回傳是否成功。"""
    if attempt >= max_attempts:
        print(f"✗ 已試 {max_attempts} 次仍連不上 {host}:{port}，改用離線模式")
        return False
    try:
        client.connect(host, port, keepalive=30)
        print(f"✓ 已連上 {host}:{port}（第 {attempt + 1} 次）")
        return True
    except (OSError, ValueError) as err:
        wait = base_delay * (2 ** attempt)
        print(f"連線失敗（{err}），{wait:.0f} 秒後重試…")
        sleep(wait)
        return connect_with_backoff(client, host, port, attempt + 1,
                                    max_attempts, base_delay, sleep)


def create_client(client_id, user, password, topics, on_imu, on_status, on_event):
    """建立 MQTT client，設定帳密與連線、收訊息、斷線時要做的事。"""
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
    if user:
        client.username_pw_set(user, password)
    handlers = {topics["imu"]: on_imu,
                topics["status"]: on_status,
                topics["event"]: on_event}
    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            print(f"✗ Broker 拒絕連線：{reason_code}")
            return
        for topic in handlers:
            client.subscribe(topic, qos=1)
    def on_message(client, userdata, msg):
        handler = handlers.get(msg.topic)
        if handler:
            try:
                handler(msg.payload)
            except Exception as err:
                print(f"⚠️ 處理 {msg.topic} 時出錯：{err}")
    def on_disconnect(client, userdata, flags, reason_code, properties):
        if reason_code != 0:
            print("⚠️ 跟 Broker 斷線，paho 會自動重連…")
    client.on_connect = on_connect
    client.on_message = on_message
    client.on_disconnect = on_disconnect
    return client


def send_command(client, topics, command):
    """把指令（stop、go、limit、horn）發布到 cmd Topic，回傳是否送出。"""
    if client is None:
        print("目前是離線模式，無法送指令")
        return False
    info = client.publish(topics["cmd"], command, qos=1, retain=False)
    return info.rc == mqtt.MQTT_ERR_SUCCESS
