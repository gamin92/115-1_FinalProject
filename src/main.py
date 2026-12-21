"""main.py —— 電腦端主程式：紀錄手套資料、看統計、從命令列控制車子。

執行：uv run src/main.py
程式一連上 Broker 就會在背景把每筆讀數存到 logs/readings/日期.csv，
選單用來即時監看、看統計、送指令。連不上 Broker 也能進入「離線模式」看舊紀錄。
"""

import time

import storage
from stats import classify_tilt, format_summary, group_by_day, parse_payload, summarize

MENU = """
========== 手勢控制車 監控台 ==========
 1. 即時監看（看手套傳來的數字）
 2. 看統計（今天／全部／每日）
 3. 設定限速
 4. 緊急停止
 5. 解除緊急停止
 6. 畫每日統計圖
 7. 按喇叭
 0. 離開
======================================="""

# 跨函式共用的狀態（MQTT 的 callback 在另一個執行緒，會更新這裡）
state = {"live": False, "online": "未知", "count": 0}


def ask_int(prompt, low, high):
    """一直問到使用者輸入 low~high 之間的整數為止，回傳那個整數。"""
    while True:
        text = input(f"{prompt}（{low}~{high}）：").strip()
        try:
            value = int(text)
        except ValueError:
            print(f"「{text}」不是整數，請再輸入一次")
            continue
        if low <= value <= high:
            return value
        print(f"{value} 超出範圍，請輸入 {low}~{high}")


def on_imu(payload):
    """收到手套遙測：解析 → 存檔 → 即時監看模式下印出來。"""
    reading = parse_payload(payload)
    if reading is None:
        print(f"⚠️ 收到看不懂的資料：{payload[:60]!r}")
        return
    storage.save_reading(reading)
    state["count"] += 1
    if state["live"]:
        status = classify_tilt(reading["pitch"], reading["roll"])
        print(f"pitch {reading['pitch']:6.1f}°  roll {reading['roll']:6.1f}°  "
              f"vx {reading['vx']:4d}  w {reading['w']:4d}  "
              f"限速 {reading['limit']:3d}%  {status}"
              + (f"  前方 {reading['distance']:.0f} cm" if reading["distance"] is not None else "")
              + ("  [緊急停止中]" if reading["estop"] else ""))


def on_status(payload):
    """收到 online / offline（offline 可能是 LWT：手套突然斷線時 Broker 代發的）。"""
    text = payload.decode(errors="replace")
    if text != state["online"]:
        print(f"\n📡 手套狀態：{text}")
        storage.save_event("status", text)
    state["online"] = text


def on_event(payload):
    """收到手套事件（緊急停止、感測器錯誤、車子失聯…），印出並記錄。"""
    text = payload.decode(errors="replace")
    print(f"\n🔔 事件：{text}")
    storage.save_event("event", text)


def live_view(seconds):
    """即時監看指定秒數；按 Ctrl+C 可以提早回選單。"""
    print(f"即時監看 {seconds} 秒（Ctrl+C 提早結束）…")
    state["live"] = True
    try:
        time.sleep(seconds)
    except KeyboardInterrupt:
        pass
    finally:
        state["live"] = False


def show_stats():
    """印出今天、全部和每一天的統計。"""
    readings = storage.load_all_readings()
    today = time.strftime("%Y-%m-%d")
    days = group_by_day(readings)
    print(format_summary(f"今天 {today}", summarize(days.get(today, []))))
    print(format_summary("全部紀錄", summarize(readings)))
    for day, day_readings in sorted(days.items()):
        s = summarize(day_readings)
        print(f"  {day}：{s['count']:5d} 筆  平均速度 {s['avg_speed']:5.1f}%  "
              f"最大傾角 {s['max_tilt']:5.1f}°")


def plot_daily():
    """把每日平均速度與最大傾角畫成圖，存到 logs/daily_stats.png，回傳路徑或 None。"""
    try:
        import matplotlib
        matplotlib.use("Agg")                   # 不開視窗，直接存檔
        import matplotlib.pyplot as plt
    except ImportError:
        print("沒有安裝 matplotlib，請先 uv sync")
        return None

    days = group_by_day(storage.load_all_readings())
    if not days:
        print("還沒有資料可以畫")
        return None
    labels = sorted(days)
    summaries = [summarize(days[d]) for d in labels]

    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(labels, [s["avg_speed"] for s in summaries], marker="o", label="avg speed (%)")
    ax.plot(labels, [s["max_tilt"] for s in summaries], marker="s", label="max tilt (deg)")
    ax.set_xlabel("date")
    ax.set_title("Gesture car daily summary")
    ax.legend()
    fig.tight_layout()
    path = storage.LOG_DIR / "daily_stats.png"
    try:
        storage.LOG_DIR.mkdir(parents=True, exist_ok=True)
        fig.savefig(path)
    except OSError as err:
        print(f"存圖失敗：{err}")
        return None
    finally:
        plt.close(fig)
    print(f"已存成 {path}")
    return path


def connect():
    """讀設定檔並連上 Broker，回傳 (client, topics)；失敗回傳 (None, topics 或 None)。"""
    try:
        import mqtt_config as cfg
    except ImportError:
        print("找不到 src/mqtt_config.py（請複製 mqtt_config.example.py），改用離線模式")
        return None, None

    from mqtt_client import build_topics, connect_with_backoff, create_client
    topics = build_topics(cfg.STUDENT_ID)
    client = create_client(cfg.CLIENT_ID, cfg.USER, cfg.PASSWORD, topics,
                           on_imu, on_status, on_event)
    if not connect_with_backoff(client, cfg.BROKER, cfg.PORT):
        return None, topics
    client.loop_start()                          # 在背景執行緒收訊息
    return client, topics


def main():
    """主程式：連線後顯示選單，依使用者選擇做事。"""
    from mqtt_client import send_command

    client, topics = connect()
    if client is None:
        print("※ 離線模式：只能看舊紀錄的統計和圖")

    try:
        while True:
            print(MENU)
            print(f"手套：{state['online']}　本次已記錄 {state['count']} 筆")
            choice = ask_int("請選擇", 0, 7)
            if choice == 0:
                break
            elif choice == 1:
                live_view(ask_int("監看幾秒", 5, 120))
            elif choice == 2:
                show_stats()
            elif choice == 3:
                limit = ask_int("限速百分比", 0, 100)
                if send_command(client, topics, f"limit:{limit}"):
                    print(f"已送出限速 {limit}%")
            elif choice == 4:
                if send_command(client, topics, "stop"):
                    print("已送出緊急停止")
            elif choice == 5:
                if send_command(client, topics, "go"):
                    print("已解除緊急停止")
            elif choice == 6:
                plot_daily()
            elif choice == 7:
                if send_command(client, topics, "horn"):
                    print("叭！")
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        if client:
            client.loop_stop()
            client.disconnect()
        print("bye")


if __name__ == "__main__":
    main()
