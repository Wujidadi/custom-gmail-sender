# Custom Gmail Sender

以 Gmail API 寄信的 CLI 工具。

突破 Gmail 網頁介面的限制：可對單封信自訂寄件者顯示名稱，並以 Markdown 或 HTML 完全自訂信件樣式。

## 一次性設定

1. 到 [Google Cloud Console](https://console.cloud.google.com/) 建立專案（或用現有專案）
2. 在「API 和服務」啟用 **Gmail API**
3. 進入「**Google Auth Platform**」（搜尋列輸入即可找到），按「開始」跑設定精靈：
   - 應用程式資訊：名稱隨意，使用者支援電子郵件選自己的帳號
   - 目標對象：選「**外部**」（建立後預設即為「測試中」狀態，不需另外設定）
   - 聯絡資訊：填自己的 email，勾選同意後按「建立」
   - 「資料存取權」（scopes 宣告）可跳過，程式執行時會直接請求所需範圍
4. 左側選單「**目標對象**」→「測試使用者」→「+ Add users」，加入自己的 Gmail 帳號
5. 左側選單「**用戶端**」→ 建立用戶端，類型選「**電腦版應用程式**」
6. 下載 JSON，存為本目錄的 `credentials.json`
7. 首次寄信會開啟瀏覽器要求授權，完成後權杖存於 `token.json`，之後不需再登入

要求的權限只有 `gmail.send`（寄信）與 `userinfo.email`（辨識登入帳號），不含讀信權限。

## 使用

首次執行會自動建立 `.venv` 並安裝 `requirements.txt`，clone 後零設定；
也可自行先手動建好：

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

symlink 到 `PATH` 即成全域指令（腳本會自行切換至 `.venv` 直譯器）：

```sh
ln -s /path/to/gmail-custom/gmail_send.py ~/.local/bin/gmail-send
```

```sh
gmail-send \
    --to someone@example.com \
    --subject "Subject here" \
    --from-name "John Wu" \
    --body letter.md
```

| 參數            | 說明                                                                   |
| --------------- | ---------------------------------------------------------------------- |
| `--to`          | 收件人，可重複指定                                                     |
| `--cc`／`--bcc` | 副本／密件副本，可重複指定                                             |
| `--subject`     | 主旨                                                                   |
| `--body`        | 內文檔：`.md` 轉 HTML 寄出、`.html` 直接使用、其他副檔名視為純文字     |
| `--text`        | 純文字版內文檔，作為 HTML 的 fallback 部件（`.md` 未指定時以原文充當） |
| `--from-name`   | 本封信的寄件者顯示名稱，僅影響這一封，不動帳號設定                     |
| `--from`        | 寄件位址，須為帳號本身或 Gmail 已驗證的寄件別名；預設為登入帳號        |
| `--reply-to`    | 回覆位址                                                               |
| `--attach`      | 附件，可重複指定                                                       |
| `--css`         | 自訂樣式表，取代 `style/default.css`（僅對 `.md` 內文生效）            |
| `--dry-run`     | 不寄出，輸出信件摘要並將渲染後的 HTML 存為 `preview.html`              |

## 樣式機制

- Markdown 內文先經 `markdown` 轉為 HTML，啟用擴充：
  - `extra`：表格、圍欄程式碼區塊等
  - `nl2br`：單一換行即為硬換行（`<br>`），寫信時換行所見即所得
- 再以 `style/default.css`（或 `--css` 指定的樣式表）經 `css-inline` 內聯到各元素，確保各家信件用戶端都能正確顯示
- `style/default.css` 的基準比照 Gmail 預設呈現（13px Arial、不限內文寬度、原生引用與連結樣式），擴充樣式往其上疊加\
  依據：
  - [Simplify Gmail issue #73——Gmail 內文與撰寫區為 13px](https://github.com/leggett/simplify/issues/73)
  - [CSS Support｜Gmail｜Google for Developers](https://developers.google.com/workspace/gmail/design/css)
- `.html` 內文檔則將檔內 `<style>` 內聯後直接寄出

## 注意事項

- Gmail 會強制把 From 的信箱位址改回登入帳號（或已驗證別名），但顯示名稱照 `--from-name` 使用
- `credentials.json`、`token.json`、`profile.json` 為機密檔案，已列入 `.gitignore`，不可外流
- OAuth 應用程式維持「測試中」狀態時，refresh token 有效期為 7 天，過期後重新跑一次授權即可；
  不想每週重新授權可將應用程式發布為「正式版」（僅自用不需通過驗證，授權時多按一次「進階」確認）
- 權杖失效時，刪除 `token.json` 後重新執行寄信、跑一次授權即可，常見情境：
  - 應用程式從測試版切換為正式版後——測試期核發的權杖仍帶七天期限，不因發布而延長
  - 授權錯誤——如變更 Google 帳號密碼可能撤銷含 Gmail 權限的權杖
- 未驗證的正式版應用程式，Google 會不定期寄「應用程式未驗證」提醒信到開發人員聯絡信箱，自用可忽略，不影響運作
