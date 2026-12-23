import json
from datetime import datetime


TILT_WARNING_DEG = 45.0
REQUIRED_KEYS = ("pitch", "roll", "vx", "w")


def parse_payload(raw):
    """把 MQTT 收到的 JSON 轉成 dict，格式錯誤時回傳 None。"""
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
    """依傾斜角度判斷狀態，回傳「停止」、「行駛」或「傾斜過大」。"""
    biggest = max(abs(pitch), abs(roll))
    if biggest >= warning_deg:
        return "傾斜過大"
    elif biggest < 12:
        return "停止"
    else:
        return "行駛"


def summarize(readings):
    """計算一組資料的筆數、平均速度、最大傾角等統計值，回傳 dict。"""
    if not readings:
        return {"count": 0}
    speeds = []
    tilts = []
    moving = 0
    warnings = 0
    distances = []
    for r in readings:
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
    """把資料依日期分組，回傳「日期對應資料 list」的 dict。"""
    days = {}
    for r in readings:
        day = str(r["time"])[:10]
        days.setdefault(day, []).append(r)
    return days


def format_summary(title, summary):
    """把統計結果排成容易閱讀的文字並回傳。"""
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
