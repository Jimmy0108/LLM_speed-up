# T35 區網資安與連線驗收

目前 T35 執行院內導航模擬。瀏覽器可驗證及套用模擬路線，LLM 只提供站點順序。資安分階段實施，先保護區網入口、限制資料與資源用量，再由雙端共同建立 ROS 2 身分驗證與主機網路隔離。[NIST SP 800-207](https://csrc.nist.gov/pubs/sp/800/207/final)

## 已啟用的連線

| 來源與入口 | 用途 | T35 已啟用的防護 |
|---|---|---|
| 同子網 → TCP 8765（HTTP） | 網頁、地圖、模擬與文字規劃 | 綁定位址及來源網段。POST 驗證 Host 和 Origin，套用請求限額。 |
| 同子網 → TCP 8443（HTTPS） | 網頁、文字規劃與語音 | TLS 1.2 以上、本機 CA、來源網段與同來源檢查。音訊由 T35 上的 Breeze ASR 在記憶體內處理。 |
| T35 loopback → TCP 8765 | 本機網頁、語音、DHU | DHU 狀態及啟停只接受 loopback。區網的兩個入口都拒絕 DHU API。 |
| T35 Humble ↔ 192.168.0.146 Jazzy | ROS 2 規劃 request/response | 沿用 `/ornith/nav/request` 和 `/ornith/nav/response`。回覆限制大小、站點數和欄位長度，沿用既有請求配對、站點及安全交接驗證。 |

區網網頁目前允許同一子網使用。來源網段、Host 和 Origin 是連線與瀏覽器限制，使用者與裝置身分仍需額外驗證。HTTPS 的憑證讓瀏覽器驗證 T35，也保護傳送中的語音及文字；HTTP 8765 上的文字未加密。

## 已部署的限制

- **網頁資源。** `start.py` 只提供 `PUBLIC_PATHS` 清單中的應用檔案。拒絕資料夾瀏覽和指向網站目錄外的資源。CSP 限制同來源程式、資料連線和工作執行緒，區網頁面拒絕被嵌入其他頁面。麥克風只開放 HTTPS 或本機；攝影機及定位停用。API 回覆標示 `no-store`。
- **資源用量。** 每個區網監聽入口最多 32 個同時連線，讀取與 TLS 握手的 socket 等待時間上限為 10 秒。各入口每來源每分鐘最多 20 次文字規劃和 90 次語音操作，包含模型準備及暫定辨識。超過 API 額度回傳 HTTP 429。Breeze ASR 仍共用一個模型程序，ROS 2 純文字模式仍每次只處理一筆未完成請求。
- **協定驗證。** 拒絕格式不符、超限或不完整的 JSON/WAV 請求。ROS 2 回覆先驗證最多 16,384 字元、最多 64 個站點、各站名最多 100 字元及識別碼長度，再由既有導航邏輯檢查地圖地點。這些檢查在 T35 本機完成，沒有增加一次網路呼叫。
- **服務程序。** T35 的使用者 systemd 單元已套用 `NoNewPrivileges=yes`、`UMask=0077`、`RestrictSUIDSGID=yes` 和 `LockPersonality=yes`。設定在該服務的 runtime drop-in，重新開機後須重新套用；前述應用程式防護隨專案啟動。

## 部署與維護紀錄

1. **初始狀態。** T35 啟動器原本監聽 `127.0.0.1:8765`，Android Auto、語音與文字規劃共用本機頁面。專案本身未配置主機防火牆。
2. **開放同區網。** 對 T35 的 `192.168.0.121/24` 新增 HTTP 監聽，並維持同埠本機監聽。網卡 IP 變更時請用 `ip -br -4 addr` 確認後更新 `--lan`，因為此設定綁定單一介面位址。
3. **開放區網語音。** 加入 TCP 8443 的 HTTPS 入口。T35 使用 OpenSSL 建立獨立 RSA 3072 位元本機 CA，並簽發 RSA 2048 位元、綁定 `IP:192.168.0.121` 的伺服器憑證。CA 有效期 1095 天，伺服器憑證有效期 365 天。用戶端信任公開的 `T35-LIMO-CA.cer` 後才開啟 HTTPS 錄音頁面。伺服器與 CA 私鑰均存於 T35 使用者的 `~/.config/limo/lan-tls/`，檔案權限為 600，目錄權限為 700。歸檔不含私鑰、憑證檔、部署金鑰、音訊和個人憑據。
4. **加固。** Web 靜態資源白名單、瀏覽器權限、安全標頭、HTTP JSON 輸入檢查、資源限額與 DDS 回覆檢查在程式內生效。T35 的 runtime drop-in `30-lan.conf` 提供網路與 TLS 啟動參數，`40-hardening.conf` 套用上述四項 systemd 限制。可用下方命令確認服務實際生效。

```bash
ss -ltn '( sport = :8765 or sport = :8443 )'
systemctl --user show limo-t35-ros2-preview.service \
  -p ActiveState -p DropInPaths -p UMask -p NoNewPrivileges \
  -p RestrictSUIDSGID -p LockPersonality
curl --cacert "$HOME/.config/limo/lan-tls/ca.crt" \
  https://192.168.0.121:8443/api/speech
```

重開機後可在專案目錄以相同的服務層限制開啟預覽。以下命令用於該服務尚未存在的情況：

```bash
systemd-run --user --unit=limo-t35-ros2-preview --working-directory="$PWD" \
  -p NoNewPrivileges=yes -p UMask=0077 -p RestrictSUIDSGID=yes -p LockPersonality=yes \
  /usr/bin/bash -c 'source /opt/ros/humble/setup.bash && exec bash start.sh "$@"' \
  limo-start --no-browser --lan 192.168.0.121/24 \
  --lan-tls-cert "$HOME/.config/limo/lan-tls/server.crt" \
  --lan-tls-key "$HOME/.config/limo/lan-tls/server.key"
```

若連線異常，分別嘗試 loopback 8765、區網 8765 和受信任的 8443，以分清伺服器、存取限制及憑證問題。ROS 2 與網頁的診斷從 HTTPS 頁按一次「送出規劃」，並取消「同一句文字沿用上次回覆」，確認新的 request ID 和 topic 往返時間。

## 主機隔離與 ROS 2 身分驗證

主機盤點看到 SSH、GNOME 遠端桌面與 RPC/NFS 在監聽，表示本機有服務掛在這些埠，實際由哪些外部網段可以連上仍取決於防火牆和網路。查閱或更改主機防火牆需管理員權限。本次設定保留這些既有服務的運作，待確認管理端及 NFS 用戶端後再按下列範圍收斂。

| 流量 | 主機預定規則 | 套用前驗證 |
|---|---|---|
| 使用者網段 | 允許到 T35 的 TCP 8765 和 8443。若日後所有用戶端都信任憑證，可以只保留 8443。 | 實際裝置開網頁、發送文字、錄音並收到文字。 |
| ROS 2 DDS | 建立固定對端發現與端口設定後，僅允許 LLM 主機及確認過的 DDS unicast 端口。現況保留原有 DDS discovery。 | 雙方重啟後確認 request/response 仍發現對端，再用無快取請求驗收。單純放行 TCP 9000 不會代替 ROS 2 DDS。 |
| SSH、遠端桌面和 NFS | 管理入口依來源限制至管理端。若確認 NFS 無使用者，停止服務與其 RPC 依賴，或只授權指定 NFS 用戶端。IPv4 與 IPv6 一併驗證。 | 先從本機桌面操作，確認既有管理連線與 NFS 用途，建立回復方式後逐項修改。 |
| 其他入站 | 主機管理者在確認上述流量後，套用預設拒絕，保留已建立連線與操作所需的服務。 | 從操作端、管理端與 ROS 2 對端分別驗收。 |

完整的 DDS 身分驗證需 T35 和 LLM 對端一起配置 SROS2。各節點使用獨立證書與權限，T35 只發布規劃請求、訂閱規劃回覆，對端授權方向相反。先在隔離環境驗證 Humble 與 Jazzy 的互通與延遲，再切正式連線。Web 端若需要裝置級存取控管，可在 HTTPS 入口加入每裝置身分、權限撤銷及稽核，與 Web 及語音用戶端同步驗收。

## 部署後驗收

| 驗收項目 | 結果 |
|---|---|
| 正常文字規劃 | HTTPS 兩次、HTTP 一次未使用快取，三次均得到正確站點。HTTP(S) 全程 726.7–735.7 ms，其中 DDS 往返 720.2–727.7 ms。加固前兩次 HTTPS 為 465.2–480.4 ms。樣本不足以判定整體延遲差異。 |
| 語音 | 以 Chrome 和合成麥克風從 HTTPS 頁面測試，暫定字幕、最終稿、地名校正和任務預覽均可用。未知地點維持原本的阻擋流程。 |
| 拒絕案例 | 區網 Android Auto 回傳 403，網站外檔案及資料夾回傳 404，限流、錯誤來源與不合法 JSON 由整合測試覆蓋。 |
| 跨瀏覽器修整後複測 | HTTPS 無快取文字規劃回傳「藥局 → 檢驗中心」，HTTP(S) 全程 515.0 ms，DDS 往返 508.5 ms。合成錄音從 HTTPS 送到辨識回覆為 3033.6 ms，其中模型推論 2856.5 ms，回覆包含分句與同音校正。 |
