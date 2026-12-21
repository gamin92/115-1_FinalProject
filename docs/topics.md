# MQTT Topic 規劃表

Broker：`mqtt.clearsky.idv.tw:1883`（老師伺服器，TCP 不加密）。
伺服器規定 topic 必須是 `學號/aita/esp32/名稱`，不符合的訊息會被伺服器丟掉。下表以 `D1234567` 代表學號。

| Topic | 方向 | Payload 範例 | QoS | Retain | 說明 |
| --- | --- | --- | --- | --- | --- |
| `D1234567/aita/esp32/imu` | 手套 → Broker | `{"pitch":12.3,"roll":-4.1,"vx":40,"vy":0,"w":0,"estop":false,"limit":100,"car_ok":true,"dist":35,"blocked":false}` | 0 | 否 | 每 0.5 秒一筆遙測 |
| `D1234567/aita/esp32/status` | 手套 → Broker | `online` / `offline` | 1 | 是 | 連上時發 online；`offline` 設為 LWT（遺囑） |
| `D1234567/aita/esp32/event` | 手套 → Broker | `{"type":"estop"}` | 1 | 否 | estop、resume、limit、sensor_error、sensor_ok、car_lost、car_ok、obstacle、obstacle_clear |
| `D1234567/aita/esp32/cmd` | Dashboard／電腦 → 手套 | `stop`、`go`、`limit:60`、`horn` | 1 | 否 | 遠端緊急停止、解除、限速、喇叭 |

距離由車子量測，每 0.2 秒用 ESP-NOW 傳回手套（`CS,距離,是否擋住`），再由手套放進 imu 上傳；車子本身不連 MQTT，所以只需要一個裝置用學號當 client ID。

Node-RED 另外用 `D1234567/aita/esp32/#` 萬用字元訂閱全部，方便除錯。

## 選擇理由

- **imu 用 QoS 0、不 retain**：每 0.5 秒就有新的一筆，掉一筆馬上被下一筆補上；QoS 1 要等 ACK，會拖慢手套主迴圈。舊的傾角沒有意義，所以不 retain。
- **status 用 QoS 1、retain**：Dashboard 晚開也能馬上知道手套在不在線；配合 LWT，手套突然斷電時 Broker 會代發 `offline`。
- **event 用 QoS 1**：緊急停止、感測器錯誤這類事件只發一次，不能漏。不 retain，避免 Dashboard 重開時又跳出舊通知。
- **cmd 用 QoS 1、不 retain**：指令一定要送到；但不能 retain，否則手套重新連線時會收到舊的指令（例如舊的 `go`），車子可能在沒人注意時動起來。

## 斷線時會發生什麼

| 情況 | 結果 |
| --- | --- |
| 手套 Wi-Fi／Broker 斷線 | 照樣用 ESP-NOW 開車，只是不上傳；每 5 秒重連一次，事件最多暫存 20 筆 |
| 手套斷電或當機 | 車子 0.5 秒沒收到 ESP-NOW 就自動停車；Broker 發出 LWT `offline`，Dashboard 顯示離線並跳通知 |
| MPU6050 讀不到（`OSError`） | 手套改送停車指令、LED 轉紅、發 `sensor_error` 事件，不會當機 |
| 電腦端連不上 Broker | 遞迴退避重試 5 次（1、2、4、8、16 秒），失敗就進入離線模式，仍可看舊紀錄統計 |
| 收到格式錯誤的資料 | 電腦端 `parse_payload` 回傳 `None` 並略過；Node-RED function 節點不往下傳 |
