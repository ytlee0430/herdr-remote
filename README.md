# Herdr Remote

從手機或桌面瀏覽器，閱讀並操作既有的 [herdr](https://herdr.dev/) pane、
Codex、Claude Code 與 Devin CLI。介面以繁體中文為主。

```text
瀏覽器 ── HTTP(S) / WebSocket ── Relay
                                 ↑
                     Python bridge 主動連出
                                 ↓
                       已運行的 herdr session
```

Relay 不需要 SSH 進入 agent 主機。此專案可供個人或可信任團隊自行架設；
目前不是多租戶服務，沒有使用者／workspace 層級的權限隔離。

## 功能

- Pane 搜尋、最近輸出／等待回覆／名稱排序，Workspace／Git Worktree 篩選。
- 對話模式（預設）、智慧重排、保留分行、原始行寬；滿版閱讀與 8–24px 字體。
- 對指定 pane 傳送 prompt、Enter、Esc、Tab、方向鍵及 Ctrl+C。
  輸入框 Enter 換行，Shift+Enter 直接送出。
- **Agent 提問**：pane 等待回覆時，在網頁直接顯示 agent 的問題與選項並作答。
- **Context 用量**：每 30 秒更新各 agent pane 的 context 用量（見下方說明）。
- **Clear／Migration**：確認後清空 agent context，或先寫交接檔再清空並讀回。
- **Model**：開啟 agent 的原生 `/model` 選單，從網頁選擇模型與 effort。
  也可在網站直接輸入 `/model`。會檢查原生輸入區，避免把既有草稿一起送出。
- **＋新視窗／啟動 Agent**：選來源 workspace／worktree 與 pane，沿用工作目錄。
- **關閉 Pane**：確認後結束該 pane 的程式；不刪除 Git worktree 檔案。
- xterm.js 完整終端；至少 120 欄，手機可橫向捲動。
- 瀏覽器重新整理保留裝置、pane 與排版；未送出草稿只保留在當前頁面記憶體。

## 需求

| 位置 | 需求 |
|---|---|
| Relay 主機 | Node.js 20+、npm；支援 HTTP(S) 與 WebSocket 的網路 |
| Agent 主機 | Python 3.9+、macOS／Linux／WSL、已安裝且運行中的 herdr |
| Agent | 自行安裝、登入 Codex／Claude Code／Devin CLI；本專案不提供帳號或模型 |
| 瀏覽器 | 支援 WebSocket 的現代瀏覽器 |
| 執行完整測試 | Google Chrome、Git、C 編譯器，以及 herdr 執行檔 |

已使用 herdr 0.9.5 驗證。原生 Windows client 尚未支援；可使用 WSL。
Python bridge 只使用標準函式庫，不需要 pip 套件。

## herdr-core backend（基本操作）

預設仍是原本 Herdr TUI backend；既有啟動指令不需改動。使用 herdr-core 時，
在 **agent 實際運行的 VDI／主機** 安裝 hc，啟動需要操作的 terminal，再執行：

```sh
python3 client.py --backend herdr-core --hc /path/to/hc \
  --server https://relay.example.com --id vdi-core --label 'VDI Core' \
  --token-file /private/path/client.token
```

`--session NAME` 選擇 core session；省略時使用 `HC_SESSION` 或 `default`。
TUI 與 core 可以各用一個 bridge 同時連線，但必須使用不同的 `--id`。
請同步更新 relay、手機網頁及 `client.py`。單檔下載的 `client.py` 仍可直接使用。

此模式保留 **VDI 主動連出 HTTP(S) relay** 的方式，不需手機 SSH 進入 VDI，
也不對外開放 hc API。Bridge 僅在本機透過 `hc connect` 的 JSON-RPC 操作 core。

第一階段支援：

- 列出本機 live terminals、讀取最近文字、傳送 prompt 及控制按鍵。
- 沿用來源 terminal 工作目錄建立 shell、從現有「啟動 Agent」選單送啟動命令。
- 確認後關閉指定 terminal；名稱透過 label 保存。
- 手機切換為「保留分行」，支援智慧重排與原始行寬。
- core API 斷線後，下一次操作可重建連線；失敗的操作不自動重送。
- bridge 同一程序連回 relay 時立即換發連線世代，丟棄舊排隊輸入。
  手機遇到暫時斷線會重新連回原裝置並刷新清單；保留草稿但不自動送出。

瀏覽器 ID 綁定 core ID、terminal address、建立時間與程序 ID。重連後同一個 terminal
可重新選回；core 被替換或 terminal 恢復成另一個程序時，舊目標會被拒絕，需重新選取。
傳送、建立或關閉後若沒有收到確認，仍可能已執行；請先查看清單與輸出，不要直接重試。
這是避免自動重送的設計，不是跨程序故障的 exactly-once 保證。

Core mobile-v5 支援映射式結構化對話、context 用量、Clear／Migration（見 CONVERSATION.md）。
目前 core 模式不提供完整 xterm attach、Model，
也不提供 TUI 的 workspace／worktree 對應；相關控制會停用。`--remote`／`--machine`
仍只適用 TUI backend。要操作另一台主機，請在那台主機執行另一個 outbound bridge。
core 沒有 terminal 時先在該主機執行 `hc run --bg`；網頁建立操作需選擇既有來源 terminal。
被 agent 標記 blocked 時，core 可能拒絕普通 prompt；可查看即時畫面並使用按鍵回覆。
本版不會把舊 TUI 的 pane 搬進 core，也不會在斷線時停止 agent。

## 快速開始：同一台主機

取得專案後，在專案根目錄執行：

```sh
npm ci
HOST=127.0.0.1 PORT=3000 npm start
```

開啟 `http://127.0.0.1:3000`。第一次啟動會建立權限為 `0600` 的
`.credentials.json`。在本機用編輯器查看，不要提交、貼到聊天或放進網址：

- `browserPassword`：網站登入密碼。
- `clientToken`：bridge 的連線憑證，與登入密碼不同。

在另一個終端啟動 bridge；使用與 herdr 相同的 OS 使用者：

```sh
python3 client.py --server http://127.0.0.1:3000 --id local --label '本機'
```

於 `Client token (hidden):` 輸入 `clientToken`，再於網站選擇裝置並連線。
需要指定既有 session 時，加上 `--session YOUR_SESSION`；`--herdr /path/to/herdr`
可指定執行檔。bridge 不會替一般使用者自動建立新的 herdr session。
若尚無 session，請先在另一個本機終端啟動 herdr。

若只是要測試整套功能，可使用會建立獨立測試 session 的
[本機測試 launcher](LOCAL-TEST.md)。

**首次使用若看到「尚未設定對話來源」**：先選「保留分行」操作；
結構化對話會自動依 agent session 對應來源；無法辨識時可設定即時重讀的 [transcript map](CONVERSATION.md)。

## 從另一台主機／手機連線

Relay 的 `HOST`、`PORT`、`CREDENTIALS_FILE` 可透過環境變數指定。
為相容既有部署，未設定時是 `0.0.0.0:443`；這仍是 **HTTP，不是 HTTPS**。
上面的快速開始刻意使用本機回環位址與非特權 port。

跨網路使用前，請在 relay 前方配置 HTTPS 反向代理，並支援 `/terminal`
的 WebSocket 升級及保留 Host header。Relay 本身不建立 TLS 憑證。
設定 `PUBLIC_ORIGIN=https://YOUR_ADDRESS`，讓登入 cookie 使用 Secure 並固定瀏覽器來源。
將以下 `relay.example.com` 替換為自己的 HTTPS 網址：

```sh
curl --fail --show-error https://relay.example.com/client.py -o herdr-remote-client.py
python3 herdr-remote-client.py \
  --server https://relay.example.com --id workstation --label '工作站' \
  --session YOUR_SESSION
```

client 只需主動連出，沒有 inbound VDI port 要開。
HTTP(S) proxy 依 Python urllib 的環境變數處理。
此服務使用共用密碼及共用 client token，請只提供給可信任的操作者。

### 使用 Caddy 啟用 HTTPS（網域或公網 IP）

提供 [Caddy 設定範本](deploy/Caddyfile.example)。需要新版 Caddy（已驗證 2.11.2）、
由外部可連到此主機的 TCP 443，以及穩定的公網 IP 或已指向該 IP 的網域。
設定範本使用 Let's Encrypt `shortlived` 憑證與 TLS-ALPN 驗證，不需開放 port 80。
IP 憑證有效期約六天，必須保持 Caddy 運行，讓它自動續期。

先將原本佔用 443 的 relay 移至回環介面，並設定網站的精確 HTTPS origin：

```sh
HOST=127.0.0.1 PORT=3000 PUBLIC_ORIGIN=https://YOUR_ADDRESS npm start
```

另一個終端啟動代理（將 YOUR_ADDRESS 替換成公網 IP 或網域，不含 scheme／port）：

```sh
HERDR_PUBLIC_ADDRESS=YOUR_ADDRESS caddy run --config deploy/Caddyfile.example --adapter caddyfile
```

Caddy 會自動簽發及更新憑證；IP 部署的 `default_sni` 讓不送 SNI 的瀏覽器
也能在 NAT 後取得正確憑證。PUBLIC_ORIGIN 讓 relay 發出 Secure 登入 cookie，
並只接受該 origin 的登入與 WebSocket，無須信任任意 forwarded headers。
不要把後端 port 3000 對外轉送，也不要提供可直接繞過代理的 HTTP relay。

將所有遠端 bridge 的 `--server` 改成 `https://YOUR_ADDRESS`，沿用原本
client ID、session、token-file 與 transcript-map；只重啟 bridge，不重啟 agent。
與 relay 同機的 bridge 可使用 `http://127.0.0.1:3000`，流量不離開主機。
網站書籤也要改為 HTTPS，舊 HTTP 443 網址不會自動轉址；切換後需重新登入。
不要用略過憑證驗證的選項，也不需要在手機手動安裝自簽根憑證。

正式常駐時，請用 OS 服務管理器維持 relay、Caddy 與 bridge 運行，
保留 Caddy 的私密資料目錄供續期；憑證私鑰、ACME 帳號及私人部署設定不要提交 Git。
若公網 IP 改變，須更新網址、Caddy 設定與 bridge server，並重新簽發憑證。
HTTPS 保護傳輸；可另啟用下方的「受信任瀏覽器核准」，預設仍沿用原本的密碼登入。

### 既有 SSH／saved machine

若 bridge 本機的 herdr session 與目標主機不同：

```sh
python3 client.py --server https://relay.example.com --id remote --remote lab-server
# 或使用已有的 herdr saved machine：
python3 client.py --server https://relay.example.com --id remote --machine YOUR_MACHINE
```

`--remote` 使用既有非互動 SSH 驗證，不安裝 herdr 或修改 SSH 設定。
`--machine` 不可同時搭配 `--remote` 或 `--session`。
這兩種模式僅提供 pane 操作，停用完整終端與本機 transcript 讀取。
需要結構化對話時，將 bridge 放在 agent 真正運行的主機。

## 日常使用

### Workspace／Worktree 與新 pane

清單的篩選器可選全部、一般 workspace、Git worktree 或指定 workspace。
分支與 checkout 路徑來自 herdr，最多每 30 秒更新；不因分支名稱而假定它是 worktree。

「＋新視窗」及「啟動 Agent」可選來源 workspace，再選要沿用工作目錄的 pane。
實際建立的是該 workspace 的新 tab/root pane，不會建立新的 Git worktree，
也不會強制切換原生終端的焦點。

目前啟動選單的命令如下；其中 Codex 會略過 approvals 與 sandbox，
僅應在你願意授予該權限的環境使用：

| 選項 | 命令 |
|---|---|
| Shell | 只建立 shell |
| Devin | `devin` |
| Codex | `codex --dangerously-bypass-approvals-and-sandbox` |
| Claude | `claude --allow-dangerously-skip-permissions` |

新 agent 先使用終端文字模式；對話來源須另行映射。
關閉 pane 會結束其中的 shell／agent，確認視窗會列出目標，送出前也會核對 terminal ID。
關閉、啟動或傳送逾時時不要直接重試，先更新清單與檢查原始畫面。

### 對話與 Model

[對話設定](CONVERSATION.md)說明 Codex／Claude JSONL 與 Devin SQLite 的映射。
對話紀錄是歷史投影；輸入及控制按鍵仍作用於目前的 live pane。
授權要求請查看「保留分行」或完整終端，歷史工具紀錄不能當作目前的授權介面。

Model 使用即時終端選單，不內建模型清單。點選項目後按「確認」，
方向鍵可切換更多選項與 effort；Codex 第二層選單會留在相同視窗。
CLI 介面格式改版可能需要更新 parser。遇到不熟悉的格式，請改用原始終端。

### Agent 提問與授權

Pane 狀態為「等待回覆」時，網頁每 1.5 秒讀一次即時畫面，辨識 agent
目前顯示的編號選項（Claude／Codex 的授權確認、AskUserQuestion 等），
在輸入框上方顯示問題、選項與畫面原文。點選項目只會移動游標，
按「送出選擇」才會送 Enter；「取消（Esc）」送 Esc。每次操作前都會重讀畫面，
選單已改變就停止。需要文字回覆時，選對應選項後再用下方輸入框傳送。

清單與頁面標題會顯示等待回覆的 pane 數量。只在 herdr 判定為等待回覆時才解析，
不從對話紀錄或歷史文字猜測；無法辨識選項時只顯示畫面原文，請改用「保留分行」
或完整終端。不需要更新 bridge。

### Context 用量、Clear 與 Migration

Context 用量每 30 秒由 bridge 讀取一次（需 `mobile-v4` client），顯示在
pane 卡片與標題下方：

- 有對話映射時讀 JSONL 最後一筆用量。Codex 用 `token_count` 的
  `last_token_usage` 與 `model_context_window`；Claude 用最後一則 assistant
  訊息的 `input + cache_creation + cache_read` tokens。Claude 上限依紀錄中的模型判斷：
  Fable／Mythos、5.x 以後、Opus／Sonnet 4.6 以後為 1M；Haiku 4.5 與更舊模型為 200k
  （用量超過 200k 仍視為 1M）。可在映射加 `"contextWindow": 1000000` 指定。
- 無映射時只解析畫面上 agent 自己顯示的百分比（Codex `NN% context left`、
  Claude `Context left until auto-compact: NN%`），找不到就顯示「未知」，不猜測。
- 映射不跟隨 `/clear`；清空後舊映射的用量會過時，需重新設定映射。

**Clear** 只在 agent 待命且原生輸入區為空時送出：Claude／Devin 送 `/clear`，
Codex 送 `/new`。**Migration** 依序執行：

1. 請 agent 把交接內容寫入其工作目錄的 `.herdr/handover.md`（覆寫）。
2. 等 pane 狀態從 working 回到待命（最多 10 分鐘；出現 blocked 即中止）。
3. 送出 Clear 命令，再請新 context 讀取 `.herdr/handover.md` 接續工作。

任何一步失敗都會停下並顯示原因，不自動重試；交接檔不會被刪除。
`.herdr/` 建議加入目標專案的 `.gitignore`。只是想延續同一任務時，
agent 內建的 `/compact` 通常已足夠；Migration 適合想自行掌控保留內容、
或需要可檢視的交接檔時使用。

### 更新與重啟

1. 停止 Python bridge，保留 herdr 與 agent。
2. 更新專案／下載新的 `client.py`。
3. 用原本的 session、client ID、token 與 transcript map 重啟 bridge。
4. 等待重連並重新整理網站；原註冊過期可能需最多 45 秒。

需要新 relay 功能時也須重啟 `npm start`。登入狀態只存在 relay 記憶體中，
relay 重啟後需重新登入。沒有安裝開機自啟服務。
可用 `--token-file /private/path/client.token` 避免互動輸入，並將該檔案權限設為 `0600`。
新版關閉 pane 功能要求 `mobile-v3` client；Context 用量、Clear 與 Migration 要求 `mobile-v4`。

## 限制與排查

- 一台 client 同時間只允許一個網站控制端；不會默默踢掉另一個使用者。
- 網站的 pane 選取與 herdr 完整終端焦點是分開的。看不到新 pane 時，
  確認裝置／session／workspace／tab 是否相同。
- 終端文字讀取不是完整歷史：每次最多約 300 行／24,000 字元。
- 對話映射不會自動追蹤 `/clear`、重啟後的新 session 或 pane 移動。
- 智慧重排在 working 時顯示 Working；保留分行可看即時終端輸出。
- macOS／Linux 已驗證；不同 herdr／agent 版本與遠端 SSH 環境仍需實測。
- 本機測試 session 只是設定隔離，不是 OS 安全沙箱。
- 登入密碼能控制連線 client 的終端，沒有檔案系統或命令層級隔離。
- 本專案尚未指定 LICENSE；對外發布前請由維護者決定授權方式。

## 受信任瀏覽器核准（選用）

設定 `DEVICE_APPROVAL=1` 後，知道網站密碼的新瀏覽器只能提出申請，
**核准前不能取得 client 清單、對話或終端連線**。必須已完成 HTTPS，
並設定精確的 `PUBLIC_ORIGIN`；未設定 HTTPS origin 時會拒絕啟動此功能。
這項功能預設關閉，不會因更新程式而直接改變既有部署。

### 首次設定與三台裝置配對

1. 在 relay 主機選擇固定的私密狀態目錄，並沿用原本的憑證檔：

   ```sh
   HOST=127.0.0.1 PORT=3000 PUBLIC_ORIGIN=https://YOUR_ADDRESS \
   DEVICE_APPROVAL=1 DEVICE_AUTH_DIR=/private/relay/device-auth \
   CREDENTIALS_FILE=/private/relay/credentials.json npm start
   ```

2. 在同一台主機的本機終端產生第一個瀏覽器的配對碼：

   ```sh
   DEVICE_AUTH_DIR=/private/relay/device-auth \
   node scripts/device-admin.mjs bootstrap '我的 iMac'
   ```

   配對碼只有一次有效，10 分鐘到期。請在自己的 HTTPS 網站輸入原本密碼，
   展開「首次設定／本機復原」並輸入配對碼。配對名稱由本機指令指定。
   配對碼不能代替網站密碼，也不要貼到聊天或 Git。

3. 在手機與另一台電腦開啟同一 HTTPS 網址，各自輸入密碼及瀏覽器名稱。
   網站顯示六位配對碼並等待核准；回到 iMac 的「裝置信任」，核對名稱與配對碼，
   再按「同意此瀏覽器」。每份申請 5 分鐘到期。

舊版的登入 session 不會直接轉為信任資格；最初的三台瀏覽器各須明確配對一次。
沒有「第一個登入者自動成為管理員」的流程，也不會因為來源是本機 IP 就免除核准。
未核准瀏覽器不能核准自己的申請，六位顯示碼本身也不能用來登入。

### 日常使用與撤銷

- 信任單位是瀏覽器設定檔；專屬憑證放在 Secure、HttpOnly、SameSite=Strict Cookie，
  不放在 localStorage、網址或可供 JavaScript 讀取的欄位。
- 瀏覽器持有有效信任憑證時可自動登入，無需每次重輸密碼。信任固定有效 90 天，
  並建立最長 12 小時的登入 session；信任到期後需重新核准。
- 換網路／IP 不影響信任；換瀏覽器、無痕模式或清除 Cookie 後視為新裝置。
- 已信任瀏覽器都能核准其他瀏覽器，也能撤銷任何裝置；核准等同授予主機操作權限。
  舊裝置需開啟網站，才能看到等待核准提示；目前沒有離線推播。
- 「撤銷信任」會立即撤銷該瀏覽器的登入 session、關閉其 WebSocket，
  並禁止以舊 Cookie 自動登入。其他裝置不受影響。
- 「登出並忘記此瀏覽器」會撤銷目前瀏覽器的信任，避免登出後又自動登入。
  下次須重新核准；只是關閉分頁則保留信任。
- 等待中的申請可以取消或拒絕；relay 重啟會清除待核准申請，但保留已核准瀏覽器。

### 儲存與復原

`DEVICE_AUTH_DIR` 未指定時使用專案根目錄的 `.device-auth/`（已忽略 Git）。
目錄要求 `0700`，檔案要求 `0600`；拒絕符號連結或寬鬆權限，格式損壞時停止授權，
不會退回僅密碼登入。伺服器只永久保存憑證的 SHA-256 雜湊與裝置資料，
不永久保存瀏覽器憑證或本機配對碼原文。檔案以原子替換方式更新。
同一份狀態目錄供一個 relay 程序使用，CLI 只建立獨立的一次性配對檔。

所有裝置遺失或 Cookie 清除後，只能回到 relay 主機執行相同的 bootstrap 指令，
重新配對自己的瀏覽器，再撤銷遺失裝置；網站密碼本身不能繞過核准。
不要刪除狀態目錄當作一般重啟步驟，也不要公開備份裝置資料或配對檔。
備份／更換工作目錄時應明確指定同一個私密 DEVICE_AUTH_DIR。

此機制保護的是瀏覽器登入；bridge 仍使用原本 clientToken，無須逐一重新核准。
持有有效瀏覽器 Cookie 的人仍能冒用該裝置，因此 HTTPS 與裝置本身的保護仍必要。

## 開發與驗證

```sh
npm ci
npm test
TEST_HERDR_BINARY=/absolute/path/to/herdr npm test
python3 -m unittest discover -s test -p '*_test.py'
TEST_HC_BINARY=/absolute/path/to/hc python3 -m unittest discover -s test -p core_backend_test.py
```

不設定 `TEST_HERDR_BINARY` 時，真實 herdr 整合測試會略過。
測試使用合成對話、暫存憑證與獨立設定；包括目標 pane 傳送、Model UI、
workspace/worktree 建立來源、關閉確認、唯讀 transcript 與終端轉送。
hc 測試包括真實子程序的協定模擬、HTTP 回覆遺失後的 outbound 重連與不重送，
另有需要 Chrome 的手機重連／草稿保留測試。設定 `TEST_HC_BINARY` 才會執行隔離的真實 hc 測試。

| 檔案 | 用途 |
|---|---|
| `relay.mjs` | HTTP、登入、WebSocket 與 client long polling |
| `client.py` | herdr bridge、pane 操作及對話 reader |
| `public/mobile.*`、`controls.css`、`text-layout.js` | 現行手機介面 |
| `scripts/local-test.py` | 獨立本機測試 launcher |
| `server.mjs`、`public/index.html/app.js/style.css` | 舊實驗入口，`npm start` 不使用 |

## 分享前檢查

不要分享 `.credentials.json`、token、真實對話、資料庫、日誌、transcript map
或 `.local-test/`。這些檔案已列入 `.gitignore`，但忽略規則不會移除已存在的 Git 歷史。
推送前仍應檢查要推送的分支及 commit 作者資料，勿將本機私人歷史一起推送。
