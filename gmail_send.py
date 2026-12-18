#!/usr/bin/env python3
"""以 Gmail API 寄信的 CLI 工具，支援單封信自訂寄件者顯示名稱與 Markdown／HTML／純文字內文"""

import argparse
import base64
import importlib.util
import json
import mimetypes
import os
import re
import subprocess
import sys
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
VENV_DIR = BASE_DIR / ".venv"
VENV_PYTHON = VENV_DIR / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

REQUIRED_MODULES = ("googleapiclient", "google_auth_oauthlib", "markdown", "css_inline")

# 自我引導：當前直譯器缺相依套件時，自動建立 .venv（不存在才建）並安裝
# requirements.txt，再以 .venv 直譯器重跑自身，使本檔可被任何系統 Python
# 啟動（clone 後零設定）；套件齊全的直譯器（如 conda 環境）則直接沿用
if any(importlib.util.find_spec(m) is None for m in REQUIRED_MODULES):
    if os.environ.get("GMAIL_SEND_BOOTSTRAPPED"):
        sys.exit(".venv 相依套件不完整，請刪除 .venv 重跑，或手動安裝 requirements.txt")
    try:
        if not VENV_PYTHON.exists():
            print("初次執行：建立 .venv 並安裝相依套件……", file=sys.stderr)
            subprocess.run([sys.executable, "-m", "venv", str(VENV_DIR)], check=True)
            subprocess.run(
                [str(VENV_PYTHON), "-m", "pip", "install", "--quiet",
                 "-r", str(BASE_DIR / "requirements.txt")],
                check=True,
            )
        sys.exit(subprocess.call(
            [str(VENV_PYTHON), str(BASE_DIR / "gmail_send.py"), *sys.argv[1:]],
            env={**os.environ, "GMAIL_SEND_BOOTSTRAPPED": "1"},
        ))
    except KeyboardInterrupt:
        # 中斷訊息由子行程輸出，外層僅回傳慣例結束碼
        sys.exit(130)
    except subprocess.CalledProcessError as err:
        sys.exit(f"自動建立 .venv 失敗：{err}；請手動建立並安裝 requirements.txt")

import css_inline
import markdown
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
]

CREDENTIALS_FILE = BASE_DIR / "credentials.json"
TOKEN_FILE = BASE_DIR / "token.json"
PROFILE_FILE = BASE_DIR / "profile.json"
DEFAULT_CSS_FILE = BASE_DIR / "style" / "default.css"
PREVIEW_FILE = BASE_DIR / "preview.html"


def decode_id_token_email(creds):
    # id_token 是 JWT，取中段 payload 解出登入帳號的 email，免去額外的 API 呼叫與讀信權限
    if not getattr(creds, "id_token", None):
        return None
    try:
        payload = creds.id_token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(payload))
        return data.get("email")
    except (ValueError, IndexError):
        return None


def load_credentials():
    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CREDENTIALS_FILE.exists():
                sys.exit(
                    f"找不到 {CREDENTIALS_FILE.name}：請先到 Google Cloud Console 建立"
                    "「電腦版應用程式」OAuth 用戶端，下載 JSON 後存為此檔名放在專案目錄"
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_FILE), SCOPES)
            try:
                creds = flow.run_local_server(port=0)
            except Warning as warn:
                # 部分同意時 oauthlib 以 Warning 例外中止（核發範圍少於請求範圍）
                if "Scope has changed" in str(warn):
                    sys.exit(
                        "授權未完成：Google 同意畫面上的「寄送電子郵件」權限未勾選，"
                        "請重新執行並勾選全部權限"
                    )
                raise
            email = decode_id_token_email(creds)
            if email:
                PROFILE_FILE.write_text(json.dumps({"email": email}), encoding="utf-8")
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return creds


def account_email():
    if PROFILE_FILE.exists():
        return json.loads(PROFILE_FILE.read_text(encoding="utf-8")).get("email")
    return None


LIST_ITEM_RE = re.compile(r"^( *)([-*+]|\d+[.)])( +|$)")
FENCE_RE = re.compile(r"^ *(```|~~~)")


def preprocess_markdown(md_text):
    """補足 Python-Markdown 與一般 Markdown 習慣的落差：

    - 巢狀清單依 CommonMark 規則以父項目內文起始欄判定層級，再改寫成 Python-Markdown 要求的每層 4 格縮排
    - 頂層連續 n（≥ 2）個空行插入上邊距 n em 的空 div，與段落的 1em 下邊距摺疊後，段距隨空行數遞增
    """
    out = []
    stack = []  # 各層清單項目的內文起始欄（原始縮排）
    kinds = []  # 各層清單的類型：ul 或 ol
    shift = 0  # 圍欄程式碼區塊整段沿用開頭行的縮排位移
    in_fence = False
    blanks = 0

    for line in md_text.splitlines():
        if in_fence:
            if FENCE_RE.match(line):
                in_fence = False
            body = line.lstrip(" ")
            out.append(" " * max(0, len(line) - len(body) + shift) + body if body else line)
            continue

        if not line.strip():
            blanks += 1
            out.append(line)
            continue

        indent = len(line) - len(line.lstrip(" "))
        if blanks >= 2 and indent == 0 and out[:-blanks]:
            out.append(f'<div style="margin-top:{blanks}em"></div>')
            out.append("")
        blanks = 0

        item = LIST_ITEM_RE.match(line)
        while stack and indent < stack[-1]:
            stack.pop()
        if item:
            kind = "ol" if item.group(2)[0].isdigit() else "ul"
            depth = len(stack)
            # 同層切換清單類型時，Python-Markdown 會把新項目吞成上一項的續行，須以空行隔開
            if depth < len(kinds) and kinds[depth] != kind and out and out[-1].strip():
                out.append("")
            del kinds[depth:]
            kinds.append(kind)
            new_indent = 4 * depth
            stack.append(indent + len(item.group(2)) + max(1, len(item.group(3))))
        elif stack:
            new_indent = 4 * len(stack) + indent - stack[-1]
        else:
            kinds.clear()
            new_indent = indent

        shift = new_indent - indent
        if FENCE_RE.match(line):
            in_fence = True
        out.append(" " * new_indent + line.lstrip(" "))

    return "\n".join(out) + "\n"


def render_markdown(md_text, css_text):
    body = markdown.markdown(preprocess_markdown(md_text), extensions=["extra", "sane_lists", "nl2br"])
    doc = (
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\">"
        f"<style>{css_text}</style></head>"
        f"<body><div class=\"email-body\">{body}</div></body></html>"
    )
    return css_inline.inline(doc)


def build_content(args):
    """依內文檔的副檔名決定處理方式，回傳 (plain_text, html) 二元組"""
    path = Path(args.body)
    if not path.exists():
        sys.exit(f"找不到內文檔：{path}")
    raw = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()

    text = Path(args.text).read_text(encoding="utf-8") if args.text else None

    if suffix in (".md", ".markdown"):
        css_path = Path(args.css) if args.css else DEFAULT_CSS_FILE
        css_text = css_path.read_text(encoding="utf-8") if css_path.exists() else ""
        html = render_markdown(raw, css_text)
        # 未另附純文字版時，以 Markdown 原文充當 plain text 部件
        return text or raw, html
    if suffix in (".html", ".htm"):
        return text, css_inline.inline(raw)
    return raw, None


def build_message(args, sender_email):
    text, html = build_content(args)

    msg = EmailMessage()
    if html and text:
        msg.set_content(text)
        msg.add_alternative(html, subtype="html")
    elif html:
        msg.set_content(html, subtype="html")
    else:
        msg.set_content(text)

    msg["To"] = ", ".join(args.to)
    if args.cc:
        msg["Cc"] = ", ".join(args.cc)
    if args.bcc:
        msg["Bcc"] = ", ".join(args.bcc)
    msg["Subject"] = args.subject
    if args.reply_to:
        msg["Reply-To"] = args.reply_to

    from_email = args.from_addr or sender_email
    if args.from_name:
        if not from_email:
            if not args.dry_run:
                sys.exit("無法取得帳號 email，請以 --from 指定寄件位址")
            from_email = "login.account@pending"
        msg["From"] = formataddr((args.from_name, from_email))
    elif from_email:
        msg["From"] = from_email

    for item in args.attach or []:
        apath = Path(item)
        if not apath.exists():
            sys.exit(f"找不到附件：{apath}")
        ctype, _ = mimetypes.guess_type(apath.name)
        maintype, subtype = (ctype or "application/octet-stream").split("/", 1)
        msg.add_attachment(
            apath.read_bytes(), maintype=maintype, subtype=subtype, filename=apath.name
        )

    return msg, html


def parse_args():
    parser = argparse.ArgumentParser(
        prog="gmail-send",
        description="以 Gmail API 寄信，可單封自訂寄件者顯示名稱與 HTML 樣式",
    )
    parser.add_argument("--to", action="append", required=True, help="收件人，可重複指定")
    parser.add_argument("--cc", action="append", help="副本，可重複指定")
    parser.add_argument("--bcc", action="append", help="密件副本，可重複指定")
    parser.add_argument("--subject", required=True, help="主旨")
    parser.add_argument(
        "--body", required=True,
        help="內文檔路徑：.md 轉為 HTML 寄出、.html 直接使用、其他視為純文字",
    )
    parser.add_argument("--text", help="純文字版內文檔，作為 HTML 的 fallback 部件")
    parser.add_argument(
        "--from-name", help="本封信的寄件者顯示名稱（如英文名），不影響帳號設定"
    )
    parser.add_argument(
        "--from", dest="from_addr",
        help="寄件位址，須為帳號本身或已驗證的寄件別名；預設為登入帳號",
    )
    parser.add_argument("--reply-to", help="回覆位址")
    parser.add_argument("--attach", action="append", help="附件路徑，可重複指定")
    parser.add_argument("--css", help="自訂樣式表，取代預設的 style/default.css（僅對 .md 內文生效）")
    parser.add_argument(
        "--dry-run", action="store_true",
        help="不寄出，僅輸出信件摘要並將渲染後的 HTML 存為 preview.html",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    if args.dry_run:
        sender_email = account_email()
    else:
        creds = load_credentials()
        sender_email = account_email()

    msg, html = build_message(args, sender_email)

    if args.dry_run:
        print("―― 模擬寄出（--dry-run）――")
        for header in ("From", "To", "Cc", "Bcc", "Reply-To", "Subject"):
            if msg[header]:
                print(f"{header}: {msg[header]}")
        if html:
            PREVIEW_FILE.write_text(html, encoding="utf-8")
            print(f"HTML 預覽已存於：{PREVIEW_FILE}")
        return

    service = build("gmail", "v1", credentials=creds)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    try:
        result = service.users().messages().send(userId="me", body={"raw": raw}).execute()
    except HttpError as err:
        sys.exit(f"寄信失敗：{err}")
    print(f"已寄出，訊息 ID：{result['id']}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n已中斷", file=sys.stderr)
        sys.exit(130)
