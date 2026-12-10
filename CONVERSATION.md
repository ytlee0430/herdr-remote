# 對話模式

目標：既有 agent 不重啟、不另開 session，將 terminal 畫面之外的結構化
對話紀錄投影到手機閱讀器。這是自製輕量 JSONL reader，參考
[herdr-acp mirror 的架構與格式](https://github.com/penso/herdr-gpui/blob/main/crates/herdr-acp/README.md)，
**不是安裝 herdr-gpui、不是實作 ACP，也沒有接管既有 agent。**

## 已驗證／尚待驗證

- 合成 Claude/Codex JSONL：使用者訊息、agent 回覆、思考摘要、工具紀錄分類。
- Codex 只讀 response_item，避免 event_msg 重複；明確標成 commentary 的訊息折疊。
- Claude 略過 sidechain、依 uuid 去重；thinking/tool blocks 折疊。
- 手機瀏覽器：折疊／展開、滿版、8–24px 閱讀字體、保留草稿、傳送與控制按鍵、HTML 當純文字。
- 原有 relay/PTY 測試通過；未為此重啟任何真實 agent。
- 真實 CLI 格式會隨版本變更；更新後請重新驗證映射與顯示。

## Agent 主機設定

只支援直接在 agent 主機 本機跑的 bridge。`--remote` / `--machine` 不會讀取本機
其他 session 的檔案。

### 自動對應（預設啟用）

- Codex／Claude：每次讀取查詢 herdr 的 `agent_session`，依整合回報的確切 ID
  尋找本機 JSONL。Codex 使用 `$CODEX_HOME/sessions`（預設 `~/.codex/sessions`），
  Claude 使用 `~/.claude/projects`。已有相同 ID 的人工映射可指定自訂路徑。
- Devin（Linux）：由同一使用者程序的 `HERDR_PANE_ID`、`HERDR_SOCKET_PATH`
  與同一程序開啟的 `sessions.db`、`session_locks/*.lock` 確認來源。
  每次重新辨識，包含新 session 與 `/clear`；不需要先寫映射。
- 找不到唯一來源時顯示錯誤；不依 cwd、修改時間或 pane 標題猜測。
  已知 session 改變但新檔案尚未建立時，也不會顯示上一個 session。
- Codex／Claude 的自動跟隨依賴 herdr session 整合確實回報 ID。
  未回報時仍可使用人工映射，閱讀器會明示其限制；不保證這份映射是 live session。
- 對話與 Context 查詢共用同一來源解析流程。更新 bridge 不必重啟 agent。

### 人工映射與即時重讀

未提供 session ID 的整合、自訂紀錄位置或非 Linux Devin 可使用人工映射。
先確定 pane 的 session ID 與實際檔案，不要用最近修改時間猜 session。

用編輯器在 agent 主機 建立 `transcript-map.json`，替換下面三個 placeholder：

```json
{
  "YOUR_PANE_ID": {
    "agent": "codex",
    "sessionId": "EXACT_AGENT_SESSION_ID",
    "path": "/absolute/path/to/the/exact-session.jsonl"
  }
}
```

Claude 的 `agent` 填 `claude`。可選 `contextWindow`（tokens）指定 context 上限，
供 Context 用量顯示使用；未指定時 Claude 依紀錄中的模型判斷（新模型 1M，Haiku 4.5 與更舊為 200k），Codex 讀 log 內的值。無法自動辨識的 pane 才需要人工映射。設定檔只能由 VDI
端提供，瀏覽器不能傳入檔案路徑。不要把真實對話或映射提交 Git。

首次加入 `--transcript-map` 或更新 client 時，只重啟 Python bridge，不停止 herdr 或 agent。
之後每次讀取都會重讀映射檔；建議以暫存檔加原子 rename 更新，無須重啟 bridge。
無效 JSON 會顯示錯誤，不沿用舊內容。

更新並重開範例：

```sh
curl -fS https://relay.example.com/client.py -o herdr-remote-client.py
chmod 600 transcript-map.json
env -u HERDR_SESSION -u HERDR_SOCKET_PATH \
  python3 herdr-remote-client.py \
  --server https://relay.example.com --id workstation --label workstation \
  --transcript-map ./transcript-map.json
```

沿用原本 client token。新 client 上線後，網頁重新整理、選該 pane、將排版
切為「對話」。舊 client / 無法辨識來源的 pane 會顯示說明。

## 安全邊界與限制

- 讀取本機設定的單一檔案；拒絕末端符號連結與非一般檔案。
- 從有限大小的 header 驗證 session ID，讀取最近 2 MiB；未完成 JSON 行等待下次。
- 最多保留 100 個項目，回應項目約 60 KiB；過長文字截短。未知紀錄略過。
- 不抓取圖片／網址、不執行 HTML、不顯示加密的推理內容；只顯示 log 本來提供的文字摘要。
- 人工映射是歷史來源，**不會驗證 live PID／pane 現在是否仍是同一 session**。
  未取得整合回報時，pane 重用或 agent 換 session 仍需重新確認人工映射。
  Codex／Claude 整合回報也依賴 herdr 與 hook 的正確性；Devin 在 Linux 另驗證程序與 lock。對話模式可傳送、新視窗及控制按鍵，操作目標是目前選取的 live pane，並非歷史 session。
  授權狀態仍需切回「保留分行」查看即時畫面。
- 歷史工具紀錄不是可操作的授權要求。blocked 時網頁另外讀取即時畫面顯示提問面板，
  不使用對話紀錄判斷授權。
- Claude 的一般 assistant 文字不一定有 final/commentary 標記；不靠文字猜測刪掉回覆。
- Relay 本身提供 HTTP；跨網路部署請配置 HTTPS 反向代理，參考 README。

## 測試

```sh
npm test
python3 -m unittest discover -s test -p '*_test.py'
```

## Devin CLI

支援已驗證的 Devin CLI `3000.11.92` 本機 `sessions.db` 格式，以 SQLite
`mode=ro` 及唯讀交易取得明確指定 session 的主對話鏈。只沿 `main_chain_id`
追溯父節點，略過其他分支、system 訊息與 reasoning 欄位；工具紀錄維持折疊，
不執行資料庫中的 HTML 或命令。最多追溯 100 個節點、讀取 2 MiB 訊息，
回應仍受約 60 KiB 上限限制。這是版本相關的本機格式，不是 Devin 公開 API。

映射範例（實際映射留在 client 本機，不提交 Git）：

```json
{
  "YOUR_PANE_ID": {
    "agent": "devin",
    "sessionId": "EXACT_DEVIN_SESSION_ID",
    "path": "/home/USER/.local/share/devin/cli/sessions.db",
    "cwd": "/absolute/workspace/path"
  }
}
```

配置時以 Devin 程序的 `HERDR_PANE_ID` 與開啟的 `session_locks/*.lock`
交叉確認 session，不能只靠 cwd、最新修改時間或可能過期的 herdr session 標記。
Linux bridge 優先使用上述 live lock 自動對應，無法唯一確認時停止顯示舊映射。
其他平台使用人工映射時，切換後須更新映射檔（即時重讀）。
對話隨資料庫提交更新，不保證逐字串流。既有 session 不必開啟 `--export` 或重啟。

## herdr-core 對話與 Context

Core bridge 的 mobile-v5 支援對話、每 30 秒用量，以及 Clear／Migration。
hc 0.1.23 不提供 agent session ID，因此使用 `--transcript-map` 以網頁 pane ID
（`hc_` 開頭的完整身分）映射確切紀錄；不依 cwd、標題或最新檔案猜測。
設定格式與上方相同，映射每次重新讀取；可選 `foregroundPid` 限制目前前景程序。
缺少映射時對話顯示設定說明，用量只解析目前畫面，否則顯示未知。
透過網頁清空後，本次 bridge 會拒讀原 session，直到映射換成新 session。
手動在 agent 端清空或重啟 bridge 後，須自行確認映射仍對應目前 session。

Core Migration 會使用獨立 `.herdr/handover-<隨機識別碼>.md`，避免多個 agent 互相覆寫。
只在已知 agent 待命、原生輸入為空時啟動；檢查交接檔為非空一般檔案（最多 1 MiB）、
路徑不經符號連結、程序及工作目錄未變，才送 `/clear`（Codex 為 `/new`）。
等待新的空白輸入區，再請 agent 讀回交接檔；這不代表 agent 已完成後續任務。
任一步不明、斷線或逾時即停止，不自動重送；保留交接檔供人工復原。

Core 未回傳 foreground 時，bridge 以本機 `ps` 的前景程序群組及 macOS `lsof`（Linux `/proc`）確認工作目錄；無法確認則拒絕 Migration。
