# 專案交接

這份文件描述目前程式；新的 session 不應宣稱擁有舊聊天的完整記憶。
安裝與使用見 [README](README.md)、[本機測試](LOCAL-TEST.md)及
[對話映射](CONVERSATION.md)。私人部署筆記不屬於可分享的版本。

## 目前網站功能

- `npm start` 執行 `relay.mjs`，搭配 Python `client.py` 主動連線至 relay。
- 預設對話模式可輸入；另有智慧重排、保留分行及原始行寬。
- 滿版閱讀、8–24px 字體、完整 xterm 終端、控制按鍵與 prompt 傳送。
- Model 按鈕操作即時 CLI 選單，支援原生選項與 effort。
- 可依 workspace／worktree 篩選；建立 pane 可指定來源 workspace 與 pane。
- 啟動 Devin、Codex、Claude；精確命令列於 README。
- 關閉 pane 有確認視窗及 terminal ID 核對；不刪除 worktree 檔案。
- 等待回覆的 pane 會在網頁顯示即時問題與選項（游標移動與 Enter 分開確認）。
- Shift+Enter 送出 prompt；每 30 秒顯示 agent context 用量。
- Clear（/clear 或 Codex /new）與 Migration（寫 `.herdr/handover.md`→clear→讀回）皆需確認。

## 對話來源與限制

對話功能已移除 PoC 標示。Codex／Claude 使用明確映射的 JSONL，
Devin 使用本機 SQLite 主對話鏈。映射由 bridge 主機設定，網站不能提供路徑。
來源讀取是唯讀，但輸入操作目標是目前 live pane。
Codex／Claude 依 herdr 回報的 session ID 自動對應；Linux Devin 依程序與 session lock 自動跟隨。
人工映射每次讀取重載；缺少 session 回報時仍須手動更新，閱讀器會標示限制。
授權畫面須查看原始終端。
沒有來源時顯示設定說明，不猜測其他使用者或其他 session 的紀錄。
CLI 原生選單與資料格式升級後可能需要調整 parser。

## 工程注意事項

- `--backend herdr-core --hc /path/to/hc` 啟用 `CoreBackend`；預設 `herdr` 繼續走原本程式。
  adapter 放在 `client.py` 以維持單檔下載；使用 hc JSON-RPC 的基本 terminal 操作。
  core 宣告 mobile-v5；支援映射式對話、context 與 Clear／Migration，完整 attach 與 Model 未遷移。
- Bridge 每次程序啟動產生私密 instance nonce，同程序重連可立即重新註冊；每次註冊仍換 generation、清空舊輸入。
  不能把 instance 放到瀏覽器清單，不能在連線中斷時自動重送 mutation。
- core 的 UI pane ID 是 core／address／created_ms／pid 的雜湊，必須先列出再操作，且每次操作前重查身分。
  不要改成僅憑名稱或 t1 直接操作；名稱和重建後的 address 都可能對應其他程式。

- `server.mjs` 與舊桌面入口是歷史實驗；目前入口是 relay 與 mobile UI。
- Bridge 功能版本為 `mobile-v4`；更新 Python bridge 不需重啟 agent。
- 建立 pane 使用指定 workspace 的 tab/root pane，不強制切換原生焦點。
- Workspace metadata 有短期快取；worktree 以 herdr 回傳資料判斷。
- 保護原生輸入草稿，避免呼叫 `/model` 時一起送出。
- 一個 client 同時間只接受一個網站控制端；relay 重啟會清除登入狀態。
- 未設定 HOST／PORT 時仍使用相容預設 `0.0.0.0:443`（HTTP）。
  本機測試請使用 `HOST=127.0.0.1 PORT=3000`；跨網路需 HTTPS 代理。
- HTTPS 部署使用 Caddy 範本；relay 設定 PUBLIC_ORIGIN 以啟用 Secure cookie 與固定瀏覽器來源。
  後端必須只監聽回環介面；詳細部署與 IP 憑證續期見 README。
- 不讀出或提交憑證、真實對話、映射及本機部署日誌。
- 不任意停止、重啟或操作不屬於測試的既有 agent／pane。

## 部署驗證

- herdr-core 以獨立 bridge 與原本 TUI 並行；現有 pane 不會自動遷移。
- 部署前驗證真實 hc 的讀寫、建立、關閉與重連，以及 Chrome 網頁控制流程。
- WebSocket 相依套件使用 ws 8.23.1，修補自動 pong 回應造成的記憶體耗盡問題（GHSA-37g9-w4hg-h9qr）。

## 測試

```sh
npm ci
TEST_HERDR_BINARY=/absolute/path/to/herdr npm test
python3 -m unittest discover -s test -p '*_test.py'
git diff --check
```

未設定 TEST_HERDR_BINARY 時會略過真實 herdr 整合測試。
完整流程與如何進入同一個本機測試 session 見 LOCAL-TEST.md。

## 受信任瀏覽器（選用）

`DEVICE_APPROVAL=1` 啟用新瀏覽器核准；要求 HTTPS PUBLIC_ORIGIN。
`device-auth.mjs` 保存 90 天裝置信任雜湊、處理 5 分鐘申請；
`scripts/device-admin.mjs bootstrap` 只在本機建立 10 分鐘一次性配對碼。
首次配對不繼承舊 session，也不因本機 IP 自動授權。
詳見 README：部署時須沿用憑證與固定私密 DEVICE_AUTH_DIR，不可將真實資料放進 Git。
功能在獨立 worktree 開發，預設未啟用，不應直接套用到既有服務。

## 分享與歷史

忽略規則只保護未追蹤檔案，不會清除歷史。
分享前檢查分支內容及作者資訊，避免連同私人歷史或本機備份推送。
專案尚未指定 LICENSE，對外授權方式須由維護者決定。

## Core context 控制

Core 使用 mobile-v5：對話採明確映射，用量每 30 秒更新；Migration 由 bridge 驗證
交接檔、程序與待命輸入後分階段清除及讀回。Core 不回報 session ID，不宣稱自動跟隨。
