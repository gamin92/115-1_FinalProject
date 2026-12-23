# 手勢控制車

戴上手套、傾斜手掌就能開車；前方太近自動禁止前進並嗶嗶警告，手套斷線時車子自動停下，Dashboard 即時顯示狀態、可遠端緊急停止，電腦把每次操作存成紀錄並做統計。

> 115-1 基礎程式設計（一）期末專題　學號：D1546896　姓名：李嘉敏

## 1. 解決的情境（使用者故事）

> 身為**雙手不方便按遙控器的人**（例如手受傷、或手上拿著東西），我希望**戴著手套傾斜手就能讓小車移動，並在手機 Dashboard 看到車子狀態，斷線或快撞到時車子自動停下並通知我**，因為**一般遙控器要兩手按小按鈕，而且無線斷掉時車子會繼續衝出去撞到東西**。

- **現在怎麼處理**：手機 App 或按鍵遙控器，要兩手、要低頭看螢幕。
- **為什麼不夠好**：手不方便就無法操作；斷線沒有提示、車子可能暴衝；沒有紀錄可以回頭看。
- **MVP（這次一定做）**：手勢傾斜開車、失聯自動停車、MQTT 遙測與遠端指令、Node-RED Dashboard、電腦端紀錄與統計。
- **加分**：超音波防撞（太近禁止前進）、蜂鳴器警告與喇叭、車燈。
- **未來工作**：AI 手勢辨識（畫圈、甩手等特殊手勢）、麥克納姆輪平移。理由見第 7 節。

## 2. 硬體清單（BOM）與接線表

| 元件 | 型號 | 數量 | 用途 |
| --- | --- | --- | --- |
| ESP32 開發板（手套） | ESP32-S3-N16R8 | 1 | 讀 MPU6050、ESP-NOW 控制、MQTT |
| ESP32 開發板（車子） | HW-394（ESP32-WROOM-32D） | 1 | 收 ESP-NOW、控制馬達 |
| 六軸感測器 | MPU6050（GY-521） | 1 | 偵測手的傾斜 |
| 馬達驅動板 | 3118-KL298 四路（兩顆 L298） | 1 | 驅動四顆馬達 |
| 減速馬達 + 輪子 | TT 馬達 | 4 | 車輪 |
| 全彩 LED | S3 板載 WS2812（GPIO 48） | 1 | 顯示狀態 |
| 超音波感測器 | HC-SR04 | 1 | 量前方距離、防撞 |
| 蜂鳴器 | MH-FMD 無源蜂鳴器模組（低電平觸發） | 1 | 障礙物警告、喇叭（PWM 2 kHz 驅動） |
| 車燈 | 5mm 四腳 RGB LED（只用一個顏色）+ 220Ω | 1 | 倒車、遇障礙物時閃爍警示 |
| 分壓電阻 | 1kΩ × 3 | 1 組 | ECHO 5V 降到約 3.3V |
| 麵包板 | 400 孔（車上，拼接） | 2 | 插 ESP32、分壓電阻、蜂鳴器、車燈 |
| 電池 | 18650 × 2 + 雙槽電池盒 | 1 組 | 車子電源 |
| 行動電源 | USB 5V 輸出 | 1 | 手套電源（USB） |
| 車體 | 雙層壓克力四輪底盤 | 1 | 固定件 |
| 杜邦線 | 母對母、公對母 | 若干 | 接線 |

### 手套：ESP32-S3 ↔ MPU6050

| 元件 | 元件腳位 | ESP32 腳位 | 電壓 | 備註 |
| --- | --- | --- | --- | --- |
| MPU6050 | VCC | 3V3 | 3.3V | |
| MPU6050 | GND | GND | — | |
| MPU6050 | SDA | GPIO 8 | 3.3V | I2C 資料，地址 0x68 |
| MPU6050 | SCL | GPIO 9 | 3.3V | I2C 時脈 |
| 全彩 LED | DIN | GPIO 48（板載） | 3.3V | 不亮改 38 |

### 車子：HW-394 ↔ 四路驅動板

| 元件 | 元件腳位 | ESP32 腳位 | 電壓 | 備註 |
| --- | --- | --- | --- | --- |
| 驅動板 | IN1 / IN2 | GPIO 25 / 26 | 3.3V 訊號 | 左前輪（OUT1+2） |
| 驅動板 | IN3 / IN4 | GPIO 27 / 13 | 3.3V 訊號 | 左後輪（OUT3+4） |
| 驅動板 | IN5 / IN6 | GPIO 32 / 33 | 3.3V 訊號 | 右前輪（OUT5+6） |
| 驅動板 | IN7 / IN8 | GPIO 18 / 19 | 3.3V 訊號 | 右後輪（OUT7+8） |
| 驅動板 | 5V 輸出 | VIN | 5V | 驅動板供電給 ESP32 |
| 驅動板 | GND | GND | — | 電池、驅動板、ESP32 共地 |
| 電池盒 | + / − | 驅動板電源輸入 | 7.4V | 馬達電源 |
| HC-SR04 | VCC | 驅動板 5V | 5V | |
| HC-SR04 | GND | GND | — | |
| HC-SR04 | TRIG | GPIO 4 | 3.3V | |
| HC-SR04 | ECHO | GPIO 21（經分壓） | 5V → 3.3V | ECHO →1kΩ→ GPIO 21；GPIO 21 →1kΩ→1kΩ→ GND（5V×2/3≈3.3V） |
| 蜂鳴器模組 | VCC | 3V3 | 3.3V | ⚠️ 不能接 5V，否則 I/O 給 1 也關不掉 |
| 蜂鳴器模組 | I/O | GPIO 22 | 3.3V | 無源：PWM 2000 Hz 方波才會響；不響時輸出 1（低電平觸發） |
| 蜂鳴器模組 | GND | GND | — | |
| RGB LED | 其中一個顏色腳 | GPIO 23（串 220Ω） | 3.3V | |
| RGB LED | 最長腳（共同腳） | GND（共陰）或 3V3（共陽） | — | 共陽要把 `LIGHT_ACTIVE_LOW` 改 True |

EN1～EN4 保留跳線帽（接 5V），在 IN 腳送 PWM 調速。

## 3. 系統架構圖與裝置爆炸圖

![系統架構圖](docs/architecture.png)

*圖 1 系統與網路架構圖*

![裝置爆炸圖](docs/exploded_view.png)

*圖 2 手套與車子裝置爆炸圖*

資料流：
- **控制（不經網路）**：手套 MPU6050 量測 → ESP32-S3 算出傾角與車速 → **ESP-NOW** 直接傳給車子；車子每 0.2 秒用 ESP-NOW 把超音波距離回傳手套。
- **監控（MQTT）**：手套 → Wi-Fi（家用路由器 2.4 GHz）→ TCP/1883 → 筆電上的 **aedes MQTT Broker**（Node-RED 節點）→ Node-RED Dashboard（1880）→ 瀏覽器／手機。
- **紀錄**：Broker → 電腦 `src/main.py` → `logs/*.csv` → 統計與每日圖表。
- **遠端控制**：Dashboard 按鈕或 `main.py` 選單 → `cmd` topic → 手套 → ESP-NOW → 車子停下／限速／喇叭。

### 為什麼自架 Broker（不用老師的伺服器）

一開始三個 client 都連老師的 `mqtt.clearsky.idv.tw`：手套用學號當 client ID 可以正常收發，但電腦（`D1546896-pc`）和 Node-RED（`D1546896-nodered`）**送出的指令會被伺服器丟掉**（連線、訂閱都正常，只有 publish 沒有被轉發）。同一個 client ID 又不能讓三個裝置同時用（會互相踢下線）。
所以改在筆電上自架 Broker：Mosquitto 安裝檔被 Windows「智慧型應用程式控制」封鎖，最後改用 Node-RED 的 `node-red-contrib-aedes` 節點當 Broker。Topic、QoS、LWT 的設計完全不變，只改了連線位址。

## 4. MQTT Topic 規劃表

| Topic | 方向 | Payload 範例 | QoS | Retain |
| --- | --- | --- | --- | --- |
| `D1546896/aita/esp32/imu` | 手套 → Broker | `{"pitch":12.3,"roll":-4.1,"vx":40,...}` | 0 | 否 |
| `D1546896/aita/esp32/status` | 手套 → Broker | `online` / `offline`（LWT） | 1 | 是 |
| `D1546896/aita/esp32/event` | 手套 → Broker | `{"type":"estop"}` | 1 | 否 |
| `D1546896/aita/esp32/cmd` | Dashboard → 手套 | `stop` / `go` / `limit:60` / `horn` | 1 | 否 |

QoS、retain 的選擇理由與斷線處理見 [docs/topics.md](docs/topics.md)；測試案例見投影片第九章（[slides/final_project.pdf](slides/final_project.pdf)）。

## 5. 程式架構

| 位置 | 檔案 | 內容 |
| --- | --- | --- |
| `esp32/glove/` | `glove_main.py` | 手套主程式：傾角 → 車速 → ESP-NOW；MQTT 遙測、LWT、收指令 |
| | `mpu6050.py` | 讀 MPU6050（I2C） |
| | `glove_keyboard.py` | 沒有 MPU6050 時用鍵盤遙控測試 |
| `esp32/car/` | `car_main.py` | 車子主程式：收 ESP-NOW、開車、失聯 0.5 秒停車、防撞、回傳距離 |
| | `extras.py` | 超音波、蜂鳴器、車燈（不卡住主迴圈的寫法） |
| | `motors.py` / `motor_test.py` | 四輪馬達控制與單獨測試 |
| `esp32/` | `get_mac.py`、`wifi_config.example.py` | 查 MAC、設定檔範本 |
| `src/` | `main.py` | CLI 選單：即時監看、統計、限速、緊急停止、畫圖 |
| | `mqtt_client.py` | 連線（**遞迴退避重試** `connect_with_backoff`）、訂閱、送指令 |
| | `storage.py` | 寫入／讀回 CSV、**遞迴掃描資料夾** `find_csv_files` |
| | `stats.py` | 解析 payload、門檻判斷、統計 |
| | `simulate_glove.py` | 假手套，沒有硬體也能測 Dashboard |
| `tests/` | `test_core.py` | assert 測試 6 組 |
| `node-red/` | `flow.json` | Node-RED Dashboard 2.0 flow |

## 6. 安裝與執行步驟

### 電腦端

```bash
uv sync                                       # 安裝 paho-mqtt、matplotlib
# Windows 若出現 os error 4551（智慧型應用程式控制擋下 uv 下載的 Python）：
# uv sync --python 3.12 --python-preference only-system
cp src/mqtt_config.example.py src/mqtt_config.py   # BROKER 填 "localhost"、填學號
uv run tests/test_core.py                     # 跑測試
uv run src/main.py                            # 開監控台
uv run src/simulate_glove.py                  # （選用）沒有硬體時用假手套
```

### Node-RED（同時當 MQTT Broker）

1. 安裝 Node-RED：`npm install -g --unsafe-perm node-red`，執行 `node-red`（視窗保持開著）
2. 開 `http://127.0.0.1:1880` → 右上選單 → 節點管理 → 安裝：`@flowfuse/node-red-dashboard`、`node-red-contrib-aedes`
3. 選單 → 匯入 → 選 `node-red/flow.json`（內含 aedes Broker，port 1883，不需帳密）
4. 部署 → 開 `http://127.0.0.1:1880/dashboard`
5. 用 `ipconfig` 查筆電在 Wi-Fi 上的 IPv4，填到手套的 `MQTT_BROKER`

### 板子（Thonny）

1. 複製 `esp32/wifi_config.example.py` 為 `wifi_config.py`，填 2.4 GHz Wi-Fi、`MQTT_BROKER` = 筆電 IP，存到**兩塊**板子
2. 車子：存 `motors.py`、`extras.py`、`car_main.py`（另存為 `main.py`）。沒接超音波也能跑，只是沒有防撞
3. 手套：存 `mpu6050.py`、`glove_main.py`（另存為 `main.py`），`CAR_MAC` 填車子的 MAC
4. 手套開機前 1 秒手放平（校正）

## 7. 已知問題與未來工作

- 手套連上 Wi-Fi 後，ESP-NOW 頻道會跟著 AP 走，所以車子也要連同一個 AP（`car_main.py` 會自動處理）。ESP32 只支援 2.4 GHz，筆電開的熱點如果只能 5 GHz 就連不上。
- 老師的 Broker 只轉發「client ID = 學號」的 publish → 改用 Node-RED aedes 自架 Broker；缺點是筆電的 Node-RED 必須開著，而且筆電 IP 變了要改手套的 `MQTT_BROKER`。
- MQTT 重新連線時會卡住手套約 1～2 秒，這段時間車子會因失聯保護而停下（安全，但會頓一下）。
- MH-FMD 其實是**無源**蜂鳴器，只給高低電位只會「喀」一聲，改用 PWM 2 kHz 才會響。
- 防撞只擋「前進」，不擋後退和轉彎（讓車子可以自己脫困）；15 公分停車、30 公分開始警告。全速時因為慣性與每 0.1 秒才量一次，可能停得比 15 公分近。
- 超音波對斜面、軟布（例如沙發）回音弱，可能量不到；量不到時不會禁止前進。
- **未來工作**：AI 手勢辨識（需要蒐集資料、訓練、部署，期末時程做不完，先確保必做項目）、麥克納姆輪平移（程式已支援 `MODE='mecanum'`，需要換輪與調校）、外殼。

## 8. 參考資料與 AI 使用聲明

- MicroPython ESP-NOW 文件：https://docs.micropython.org/en/latest/library/espnow.html
- MicroPython umqtt.simple：https://github.com/micropython/micropython-lib/tree/master/micropython/umqtt.simple
- Eclipse Paho Python：https://eclipse.dev/paho/files/paho.mqtt.python/html/
- Node-RED Dashboard 2.0：https://dashboard.flowfuse.com/
- node-red-contrib-aedes：https://flows.nodered.org/node/node-red-contrib-aedes
- HC-SR04 規格（ECHO 5V、量測範圍 2～400 cm）
- **AI 使用聲明**：
  - 工具：Claude（Anthropic）。
  - 用在哪裡：規劃系統架構與時程、產生 ESP32 與電腦端程式的初稿與中文註解、協助除錯（ESP-NOW 頻道、Smart App Control、伺服器丟指令、無源蜂鳴器）、整理 README／topics.md 與投影片草稿、繪製架構圖。
  - 我自己做的：零件採購、焊接 MPU6050、全部接線（含超音波分壓）、在實機上逐項測試並回報結果、依實測調整參數（`INVERT_PITCH`、右輪反轉、防撞距離 15／30 公分、車燈改成倒車閃爍）、修正打錯字、架設 Node-RED 與 aedes Broker、拍照錄影與口述。
  - 驗證方式：`tests/test_core.py` 6 組 assert 測試、測試案例表 T1～T13 驗證；每一行程式我都讀過並能說明用途。
