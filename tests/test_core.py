"""test_core.py —— 用 assert 對關鍵函式做驗證（加分項：自動化測試）。

執行：uv run tests/test_core.py
"""

import sys
import tempfile
from pathlib import Path

# 讓這支測試找得到 src/ 裡的模組
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import storage  # noqa: E402
from mqtt_client import build_topics, connect_with_backoff  # noqa: E402
from stats import classify_tilt, group_by_day, parse_payload, summarize  # noqa: E402


def test_parse_payload():
    """正常 JSON 要解析成功；壞資料要回傳 None 而不是當機。"""
    r = parse_payload(b'{"pitch":12.3,"roll":-4.1,"vx":40,"vy":0,"w":-7}')
    assert r["pitch"] == 12.3 and r["vx"] == 40 and r["w"] == -7
    assert r["distance"] is None                           # 沒接超音波
    assert parse_payload(b'{"pitch":0,"roll":0,"vx":0,"w":0,"dist":35}')["distance"] == 35.0
    assert parse_payload(b"not json") is None
    assert parse_payload(b'{"pitch":1}') is None           # 少欄位
    assert parse_payload(b'{"pitch":"abc","roll":0,"vx":0,"w":0}') is None
    assert parse_payload(b"\xff\xfe") is None              # 亂碼


def test_classify_tilt():
    """門檻邏輯：<12 停止、12~45 行駛、>=45 傾斜過大。"""
    assert classify_tilt(0, 5) == "停止"
    assert classify_tilt(20, -3) == "行駛"
    assert classify_tilt(-50, 0) == "傾斜過大"
    assert classify_tilt(10, 45) == "傾斜過大"


def test_summarize():
    """統計結果要對；沒有資料要回傳 count 0。"""
    readings = [
        {"time": "2026-12-20T10:00:00", "pitch": 0, "roll": 0, "vx": 0, "vy": 0, "w": 0},
        {"time": "2026-12-20T10:00:01", "pitch": 30, "roll": 0, "vx": 60, "vy": 0, "w": 0},
        {"time": "2026-12-21T09:00:00", "pitch": -50, "roll": 0, "vx": -100, "vy": 0, "w": 0,
         "distance": 18.0},
    ]
    s = summarize(readings)
    assert s["count"] == 3
    assert abs(s["avg_speed"] - 160 / 3) < 1e-9
    assert s["max_speed"] == 100 and s["min_speed"] == 0
    assert s["max_tilt"] == 50
    assert s["warnings"] == 1
    assert abs(s["moving_ratio"] - 2 / 3) < 1e-9
    assert s["min_distance"] == 18.0
    assert summarize(readings[:2])["min_distance"] is None
    assert summarize([]) == {"count": 0}
    assert sorted(group_by_day(readings)) == ["2026-12-20", "2026-12-21"]


def test_storage_roundtrip_and_recursion():
    """存檔再讀回來要一樣；遞迴要找到子資料夾裡的 csv；不存在的檔案不能當機。"""
    with tempfile.TemporaryDirectory() as tmp:
        reading = parse_payload(b'{"pitch":5.5,"roll":1,"vx":10,"vy":0,"w":0}')
        path = storage.save_reading(reading, tmp)
        storage.save_reading(reading, tmp)
        assert path is not None and path.exists()
        back = storage.load_readings(path)
        assert len(back) == 2 and back[0]["pitch"] == 5.5

        nested = Path(tmp) / "readings" / "old" / "2025"
        nested.mkdir(parents=True)
        (nested / "a.csv").write_text("time,pitch\n", encoding="utf-8")
        (nested / "note.txt").write_text("x", encoding="utf-8")
        files = storage.find_csv_files(tmp)
        assert len(files) == 2                       # 當天的 csv + 子資料夾的 a.csv
        assert storage.find_csv_files(Path(tmp) / "nope") == []
        assert storage.load_readings(Path(tmp) / "nope.csv") == []


def test_build_topics():
    """topic 要符合老師伺服器的「學號/aita/esp32/名稱」規則。"""
    t = build_topics("D1234567")
    assert t["imu"] == "D1234567/aita/esp32/imu"
    assert t["cmd"] == "D1234567/aita/esp32/cmd"


def test_connect_with_backoff():
    """遞迴重試：前兩次失敗、第三次成功；等待時間要 1、2 秒加倍；一直失敗要停在上限。"""

    class FakeClient:
        def __init__(self, fail_times):
            self.fail_times = fail_times
            self.calls = 0

        def connect(self, host, port, keepalive=60):
            self.calls += 1
            if self.calls <= self.fail_times:
                raise OSError("connection refused")

    waits = []
    client = FakeClient(fail_times=2)
    assert connect_with_backoff(client, "h", 1883, sleep=waits.append) is True
    assert client.calls == 3 and waits == [1.0, 2.0]

    waits = []
    client = FakeClient(fail_times=99)
    assert connect_with_backoff(client, "h", 1883, max_attempts=4, sleep=waits.append) is False
    assert client.calls == 4 and waits == [1.0, 2.0, 4.0, 8.0]


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for test in tests:
        test()
        print(f"✓ {test.__name__}")
    print(f"全部 {len(tests)} 個測試通過")
