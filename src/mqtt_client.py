"""mqtt_client.py —— 跟 MQTT Broker 連線、訂閱手套資料、送指令給手套。"""

import time

import paho.mqtt.client as mqtt


def build_topics(student_id):
    """依老師伺服器規則（學號/aita/esp32/名稱）產生這個專題用到的 topic。

    參數：
        student_id: 學號，例如 "D1234567"
    回傳：
        dict：imu、status、event、cmd 四個 topic 字串
    """
    base = f"{student_id}/aita/esp32"
    return {
        "imu": f"{base}/imu",        # 手套 → 電腦：傾角與車速
        "status": f"{base}/status",  # 手套 → 電腦：online / offline（LWT）
        "event": f"{base}/event",    # 手套 → 電腦：緊急停止、感測器錯誤…
        "cmd": f"{base}/cmd",        # 電腦 / Dashboard → 手套：stop、go、limit:60、horn
    }


def connect_with_backoff(client, host, port, attempt=0, max_attempts=5,
                         base_delay=1.0, sleep=time.sleep):
    """【遞迴】連線失敗就等一下再試，每次等待時間加倍（重試退避 retry backoff）。

    第 0 次失敗等 1 秒、第 1 次等 2 秒、第 2 次等 4 秒……避免一直狂連 Broker。
    終止條件：
        1. 連線成功 → 回傳 True
        2. attempt 達到 max_attempts → 回傳 False（放棄，讓程式改用離線模式）
    參數 sleep 可以換成假的函式，測試時就不用真的等。
    """
    if attempt >= max_attempts:                  # 終止條件 2
        print(f"✗ 已試 {max_attempts} 次仍連不上 {host}:{port}，改用離線模式")
        return False
    try:
        client.connect(host, port, keepalive=30)
        print(f"✓ 已連上 {host}:{port}（第 {attempt + 1} 次）")
        return True                              # 終止條件 1
    except (OSError, ValueError) as err:
        wait = base_delay * (2 ** attempt)
        print(f"連線失敗（{err}），{wait:.0f} 秒後重試…")
        sleep(wait)
        return connect_with_backoff(client, host, port, attempt + 1,
                                    max_attempts, base_delay, sleep)


def create_client(client_id, user, password, topics, on_imu, on_status, on_event):
    """建立 MQTT 用戶端並設定好收到訊息時要呼叫的函式。

    參數：
        client_id: 不能跟手套、Node-RED 一樣，否則會互相踢下線
        topics: build_topics() 的結果
        on_imu / on_status / on_event: 收到對應 topic 時呼叫，參數是 payload（bytes）
    回傳：
        paho 的 Client 物件（還沒連線）
    """
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
    if user:
        client.username_pw_set(user, password)

    handlers = {topics["imu"]: on_imu,
                topics["status"]: on_status,
                topics["event"]: on_event}

    def on_connect(client, userdata, flags, reason_code, properties):
        # 每次（重新）連上都要重新訂閱，不然斷線重連後會收不到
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
            except Exception as err:             # callback 出錯不能讓整個程式掛掉
                print(f"⚠️ 處理 {msg.topic} 時出錯：{err}")

    def on_disconnect(client, userdata, flags, reason_code, properties):
        if reason_code != 0:
            print("⚠️ 跟 Broker 斷線，paho 會自動重連…")

    client.on_connect = on_connect
    client.on_message = on_message
    client.on_disconnect = on_disconnect
    return client


def send_command(client, topics, command):
    """送指令給手套（stop / go / limit:60 / horn），回傳是否送出成功。

    QoS 1：指令一定要送到；retain=False：避免手套重新連線時收到舊指令讓車子突然動。
    """
    if client is None:
        print("目前是離線模式，無法送指令")
        return False
    info = client.publish(topics["cmd"], command, qos=1, retain=False)
    return info.rc == mqtt.MQTT_ERR_SUCCESS
