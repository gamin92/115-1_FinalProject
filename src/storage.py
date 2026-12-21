"""storage.py —— 把讀數和事件存成 CSV、讀回來、掃描紀錄資料夾。"""

import csv
from datetime import datetime
from pathlib import Path

LOG_DIR = Path("logs")
READING_FIELDS = ["time", "pitch", "roll", "vx", "vy", "w", "estop", "limit", "distance"]
EVENT_FIELDS = ["time", "type", "detail"]


def save_reading(reading, log_dir=LOG_DIR):
    """把一筆讀數加到當天的 CSV（logs/readings/2026-12-20.csv）。

    參數：
        reading: dict，parse_payload() 的結果
        log_dir: 紀錄資料夾
    回傳：
        寫入的檔案路徑；寫入失敗回傳 None（例如磁碟滿、檔案被 Excel 鎖住）。
    """
    folder = Path(log_dir) / "readings"
    path = folder / f"{str(reading['time'])[:10]}.csv"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        is_new = not path.exists()
        with open(path, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=READING_FIELDS, extrasaction="ignore")
            if is_new:
                writer.writeheader()            # 新檔案先寫標題列
            writer.writerow(reading)
        return path
    except OSError as err:
        print(f"⚠️ 寫入 {path} 失敗：{err}")
        return None


def save_event(event_type, detail="", log_dir=LOG_DIR):
    """把一個事件（緊急停止、離線…）加到 logs/events.csv，回傳是否成功。"""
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
    """讀回一個 CSV，回傳 list[dict]。

    檔案不存在回傳空 list；某一列壞掉（例如寫到一半斷電）就跳過那一列。
    """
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
                        # 舊檔沒有 distance 欄、或量不到時是空字串 → None
                        "distance": float(row["distance"]) if row.get("distance") else None,
                    })
                except (KeyError, TypeError, ValueError):
                    continue                     # 壞掉的列跳過
    except FileNotFoundError:
        return []
    except OSError as err:
        print(f"⚠️ 讀取 {path} 失敗：{err}")
    return readings


def find_csv_files(folder):
    """【遞迴】找出 folder 底下（包含所有子資料夾）的 .csv 檔，依檔名排序。

    為什麼用遞迴：資料夾裡面還有資料夾，層數不固定，
    「處理一個資料夾 = 處理它的檔案 + 用同一招處理每個子資料夾」剛好是遞迴的形狀。
    終止條件：folder 不存在、或不是資料夾 → 回傳空 list（不再往下呼叫）。
    """
    folder = Path(folder)
    if not folder.is_dir():                      # 終止條件
        return []
    found = []
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        return []
    for entry in entries:
        if entry.is_dir():
            found.extend(find_csv_files(entry))  # 遞迴：交給自己處理子資料夾
        elif entry.suffix == ".csv":
            found.append(entry)
    return found


def load_all_readings(log_dir=LOG_DIR):
    """讀出 logs/readings 底下所有日期的讀數，合成一個 list。"""
    readings = []
    for path in find_csv_files(Path(log_dir) / "readings"):
        readings.extend(load_readings(path))
    return readings
