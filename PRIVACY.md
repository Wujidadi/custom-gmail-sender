# 隱私權政策（Privacy Policy）

Custom Gmail Sender 是在使用者自己的電腦上執行的命令列工具。

- 本工具僅在使用者本機執行，沒有任何伺服器端元件。
- 使用者的 OAuth 憑證與權杖（`credentials.json`、`token.json`）只儲存於使用者自己的電腦，不會傳送給開發者或任何第三方。
- 本工具透過 Gmail API 的 `gmail.send` 權限，僅執行使用者主動下達的寄信操作；不讀取、不儲存、不分析使用者的任何郵件或個人資料。
- 本工具不收集任何遙測或使用資料。

Custom Gmail Sender is a command-line tool that runs entirely on the user's own machine.

- No server-side component exists.
- OAuth credentials and tokens (`credentials.json`, `token.json`) are stored only on the user's own machine and are never transmitted to the developer or any third party.
- The tool uses the Gmail API `gmail.send` scope solely to send messages explicitly composed by the user; it does not read, store, or analyze any of the user's mail or personal data.
- No telemetry or usage data is collected.
