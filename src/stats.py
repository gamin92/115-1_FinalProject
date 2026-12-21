"""stats.py —— 解析手套資料、判斷門檻、做統計（純計算，不碰網路和檔案，方便測試）。"""

import json
from datetime import datetime

# 傾斜超過這個角度就算「傾斜過大」（手可能不舒服，或快要失控）
TILT_WARNING_DEG = 45.0

# 一筆讀數一定要有的欄位
REQUIRED_KEYS = ("pitch", "roll", "vx", "w")


def parse_payload(raw):
    """把手套送來的 MQTT payload 轉成一筆讀數（dict）。

    參數：
        raw: bytes 或 str，例如 b'{"pitch":12.3,"roll":-4.1,"vx":40,"vy":0,"w":0}'
    回傳：
        dict，含 time、pitch、roll、vx、vy、w、estop、limit、distance（量不到為 None）；
        格式不對（不是 JSON、少欄位、不是數字）就回傳 None，不讓程式崩潰。
    """
    try:
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        data = json.loads(raw)
        reading = {
            "time": datetime.now().isoformat(timespec="seconds"),
            "pitch": float(data["pitch"]),
            "roll": float(data["roll"]),
            "vx": int(data["vx"]),
            "vy": int(data.get("vy", 0)),
            "w": int(data["w"]),
            "estop": bool(data.get("estop", False)),
            "limit": int(data.get("limit", 100)),
            "distance": None if data.get("dist") is None else float(data["dist"]),
        }
        return reading
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None


def classify_tilt(pitch, roll, warning_deg=TILT_WARNING_DEG):
    """依傾斜角判斷狀態。

    參數：
        pitch、roll: 前後、左右傾斜角（度）
        warning_deg: 警告門檻（度）
    回傳：
        "停止"（幾乎放平）、"行駛"、"傾斜過大" 三種字串之一
    """
    biggest = max(abs(pitch), abs(roll))
    if biggest >= warning_deg:
        return "傾斜過大"
    elif biggest < 12:          # 跟手套程式的 DEAD_ANGLE 一樣
        return "停止"
    else:
        return "行駛"


def summarize(readings):
    """把一串讀數算成統計數字。

    參數：
        readings: list[dict]，每個 dict 是一筆讀數（parse_payload 的格式）
    回傳：
        dict：count 筆數、avg_speed 平均速度、max_speed 最高速度、
        max_tilt 最大傾角、moving_ratio 行駛時間比例、warnings 傾斜過大次數、
        min_distance 最近的障礙物距離（沒有距離資料為 None）。
        沒有資料時回傳 {"count": 0}。
    """
    if not readings:
        return {"count": 0}

    speeds = []
    tilts = []
    moving = 0
    warnings = 0
    distances = []
    for r in readings:                       # 迴圈處理批次資料
        speed = max(abs(r["vx"]), abs(r.get("vy", 0)), abs(r["w"]))
        speeds.append(speed)
        tilts.append(max(abs(r["pitch"]), abs(r["roll"])))
        if speed > 0:
            moving += 1
        if classify_tilt(r["pitch"], r["roll"]) == "傾斜過大":
            warnings += 1
        if r.get("distance") is not None:
            distances.append(r["distance"])

    return {
        "count": len(readings),
        "avg_speed": sum(speeds) / len(speeds),
        "max_speed": max(speeds),
        "min_speed": min(speeds),
        "max_tilt": max(tilts),
        "moving_ratio": moving / len(readings),
        "warnings": warnings,
        "min_distance": min(distances) if distances else None,
    }


def group_by_day(readings):
    """把讀數依日期分組，回傳 {"2026-12-20": [讀數, ...], ...}（給日統計用）。"""
    days = {}
    for r in readings:
        day = str(r["time"])[:10]           # ISO 時間的前 10 個字就是日期
        days.setdefault(day, []).append(r)
    return days


def format_summary(title, summary):
    """把 summarize() 的結果排成好讀的文字（f-string 控制小數位數）。"""
    if summary.get("count", 0) == 0:
        return f"{title}：還沒有資料"
    return (
        f"{title}：共 {summary['count']} 筆\n"
        f"  平均速度 {summary['avg_speed']:6.1f} %   最高 {summary['max_speed']:3d} %\n"
        f"  最大傾角 {summary['max_tilt']:6.1f} 度  傾斜過大 {summary['warnings']} 次\n"
        f"  行駛時間比例 {summary['moving_ratio']:.1%}"
        + (f"\n  最近障礙物 {summary['min_distance']:.0f} 公分"
           if summary.get("min_distance") is not None else "")
    )
