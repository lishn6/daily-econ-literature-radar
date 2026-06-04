#!/usr/bin/env python3
"""Send a rendered Daily Literature Radar Markdown digest by SMTP."""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import smtplib
from email.message import EmailMessage
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Send a literature radar digest.")
    parser.add_argument("digest", help="Markdown digest path.")
    parser.add_argument("--config", default="daily-econ-literature-radar.config.json", help="Config JSON path.")
    parser.add_argument("--subject", help="Email subject.")
    parser.add_argument("--dry-run", action="store_true", help="Validate config and print summary without sending.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    email_config = config.get("email") or {}
    if not email_config.get("enabled"):
        raise SystemExit("Email is disabled in config.")

    digest_path = Path(args.digest)
    body = digest_path.read_text(encoding="utf-8")
    subject = args.subject or f"Daily Economics Literature Radar - {digest_path.stem}"
    message = build_message(email_config, subject, body, markdown_to_html(body))

    if args.dry_run:
        print(f"Ready to send: {message['From']} -> {message['To']}")
        print(f"Subject: {message['Subject']}")
        print(f"SMTP: {email_config.get('smtp_host')}:{email_config.get('smtp_port')}")
        print(f"Password env: {email_config.get('smtp_password_env')}")
        print(f"Password file: {email_config.get('smtp_password_file', '')}")
        return

    password = load_smtp_password(email_config, Path(args.config).parent)

    send_message(email_config, message, password)
    print(f"Sent: {message['To']}")


def build_message(email_config: dict[str, Any], subject: str, body: str, html_body: str) -> EmailMessage:
    sender = email_config.get("from") or email_config.get("smtp_username")
    recipient = email_config.get("to")
    if not sender:
        raise SystemExit("Missing email.from or email.smtp_username in config.")
    if not recipient:
        raise SystemExit("Missing email.to in config.")

    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)
    message.add_alternative(html_body, subtype="html")
    return message


def markdown_to_html(markdown: str) -> str:
    lines = markdown.splitlines()
    html_lines = [email_html_header()]
    in_list = False
    in_abstract = False
    paper_open = False

    for raw_line in lines:
        line = raw_line.rstrip()
        if not line:
            if in_abstract:
                html_lines.append("")
            continue

        if line.startswith("# "):
            close_list(html_lines, in_list)
            in_list = False
            html_lines.append(f"<h1>{inline_html(line[2:])}</h1>")
        elif line.startswith("## "):
            close_list(html_lines, in_list)
            in_list = False
            in_abstract = False
            html_lines.append(f"<h2>{inline_html(line[3:])}</h2>")
        elif line.startswith("### "):
            close_list(html_lines, in_list)
            in_list = False
            in_abstract = False
            if paper_open:
                html_lines.append("</section>")
            paper_open = True
            html_lines.append('<section class="paper">')
            html_lines.append(f"<h3>{inline_html(line[4:])}</h3>")
        elif line.startswith("- "):
            if not in_list:
                html_lines.append("<ul>")
                in_list = True
            html_lines.append(f"<li>{inline_html(line[2:])}</li>")
        elif re.match(r"^\d+\. ", line):
            close_list(html_lines, in_list)
            in_list = False
            html_lines.append(f'<p class="top-pick">{inline_html(line)}</p>')
        elif line == "**Abstract:**":
            close_list(html_lines, in_list)
            in_list = False
            in_abstract = True
            html_lines.append('<div class="label">Abstract</div>')
        elif line == "**Note:**":
            close_list(html_lines, in_list)
            in_list = False
            in_abstract = False
            html_lines.append('<div class="label note-label">Note</div>')
        else:
            close_list(html_lines, in_list)
            in_list = False
            css_class = "abstract" if in_abstract else "meta"
            html_lines.append(f'<p class="{css_class}">{inline_html(line)}</p>')

    close_list(html_lines, in_list)
    if paper_open:
        html_lines.append("</section>")
    html_lines.append("</main></body></html>")
    return "\n".join(html_lines)


def close_list(html_lines: list[str], in_list: bool) -> None:
    if in_list:
        html_lines.append("</ul>")


def inline_html(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"`(.+?)`", r"<code>\1</code>", escaped)
    escaped = re.sub(
        r"(https?://[^\s<]+)",
        r'<a href="\1">\1</a>',
        escaped,
    )
    return escaped


def email_html_header() -> str:
    return """<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    body {
      margin: 0;
      padding: 0;
      background: #f6f7f9;
      color: #202124;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif;
      line-height: 1.5;
    }
    main {
      max-width: 760px;
      margin: 0 auto;
      padding: 28px 18px 40px;
    }
    h1 {
      margin: 0 0 8px;
      font-size: 26px;
      line-height: 1.2;
      color: #111827;
    }
    h2 {
      margin: 28px 0 10px;
      padding-bottom: 6px;
      border-bottom: 1px solid #d9dee7;
      font-size: 18px;
      color: #1f2937;
    }
    .paper {
      margin: 18px 0;
      padding: 18px 20px;
      background: #ffffff;
      border: 1px solid #e1e5ec;
      border-radius: 8px;
    }
    h3 {
      margin: 0 0 12px;
      font-size: 18px;
      line-height: 1.3;
      color: #0f172a;
    }
    ul {
      margin: 8px 0 14px;
      padding-left: 20px;
    }
    li {
      margin: 4px 0;
    }
    p {
      margin: 8px 0;
    }
    .meta {
      color: #4b5563;
    }
    .top-pick {
      margin: 5px 0;
      font-weight: 600;
    }
    .label {
      margin-top: 14px;
      font-weight: 700;
      color: #111827;
    }
    .note-label {
      color: #92400e;
    }
    .abstract {
      margin-top: 6px;
      color: #263238;
      text-align: left;
    }
    a {
      color: #0b57d0;
      text-decoration: none;
    }
    code {
      padding: 1px 4px;
      background: #eef2f7;
      border-radius: 4px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 0.92em;
    }
  </style>
</head>
<body>
<main>"""


def send_message(email_config: dict[str, Any], message: EmailMessage, password: str) -> None:
    host = email_config.get("smtp_host")
    port = int(email_config.get("smtp_port", 587))
    username = email_config.get("smtp_username")
    if not host or not username:
        raise SystemExit("Missing smtp_host or smtp_username in config.")

    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.ehlo()
        if email_config.get("use_starttls", True):
            smtp.starttls()
            smtp.ehlo()
        smtp.login(username, password)
        smtp.send_message(message)


def load_smtp_password(email_config: dict[str, Any], config_dir: Path) -> str:
    password_env = email_config.get("smtp_password_env", "")
    if password_env:
        password = os.environ.get(password_env)
        if password:
            return password.strip()

    password_file = email_config.get("smtp_password_file", "")
    if password_file:
        path = Path(password_file)
        if not path.is_absolute():
            path = config_dir / path
        if path.exists():
            password = path.read_text(encoding="utf-8").strip()
            if password:
                if password == "REPLACE_WITH_GMAIL_APP_PASSWORD":
                    raise SystemExit(f"Replace placeholder password in {path}.")
                return password

    hints = []
    if password_env:
        hints.append(f"environment variable {password_env}")
    if password_file:
        hints.append(f"password file {password_file}")
    raise SystemExit("Missing SMTP password; set " + " or ".join(hints) + ".")


if __name__ == "__main__":
    main()
