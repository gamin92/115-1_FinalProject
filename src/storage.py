import csv
from datetime import datetime
from pathlib import Path

LOG_DIR = Path("logs")
READING_FIELDS = ["time", "pitch", "roll", "vx", "vy", "w", "estop", "limit", "distance"]
EVENT_FIELDS = ["time", "type", "detail"]


def save_reading(reading, log_dir=LOG_DIR):
    """把一筆手套資料加到當天的 CSV，成功回傳路徑，失敗回傳 None。"""
    folder = Path(log_dir) / "readings"
    path = folder / f"{str(reading['time'])[:10]}.csv"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        is_new = not path.exists()
        with open(path, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=READING_FIELDS, extrasaction="ignore")
            if is_new:
                writer.writeheader()
            writer.writerow(reading)
        return path
    except OSError as err:
        print(f"⚠️ 寫入 {path} 失敗：{err}")
        return None


def save_event(event_type, detail="", log_dir=LOG_DIR):
    """把一筆事件加到 events.csv，回傳是否成功。"""
    path = Path(log_dir) / "events.csv"
    row = {"time": datetime.now().isoformat(timespec="seconds"),
           "type": event_type, "detail": detail}
    try:
        Path(log_dir).mkdir(parents=True, exist_ok=True)
        is_new = not path.exists()
        with open(path, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=EVENT_FIELDS)
            if is_new:
                writer.writeheader()
            writer.writerow(row)
        return True
    except OSError as err:
        print(f"⚠️ 寫入事件失敗：{err}")
        return False


def load_readings(path):
    """讀取一個 CSV 檔，回傳資料的 list；格式錯誤的列會跳過。"""
    readings = []
    try:
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                try:
                    readings.append({
                        "time": row["time"],
                        "pitch": float(row["pitch"]),
                        "roll": float(row["roll"]),
                        "vx": int(row["vx"]),
                        "vy": int(row["vy"]),
                        "w": int(row["w"]),
                        "estop": row["estop"] == "True",
                        "limit": int(row["limit"]),
                        "distance": float(row["distance"]) if row.get("distance") else None,
                    })
                except (KeyError, TypeError, ValueError):
                    continue
    except FileNotFoundError:
        return []
    except OSError as err:
        print(f"⚠️ 讀取 {path} 失敗：{err}")
    return readings


def find_csv_files(folder):
    """用遞迴找出資料夾和所有子資料夾裡的 CSV 檔，回傳路徑的 list。"""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    found = []
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        return []
    for entry in entries:
        if entry.is_dir():
            found.extend(find_csv_files(entry))
        elif entry.suffix == ".csv":
            found.append(entry)
    return found


def load_all_readings(log_dir=LOG_DIR):
    """讀取所有日期的 CSV，合併成一個 list 回傳。"""
    readings = []
    for path in find_csv_files(Path(log_dir) / "readings"):
        readings.extend(load_readings(path))
    return readings
