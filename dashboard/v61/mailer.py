import getpass
import os
import smtplib
import ssl
import sys
import time
from email.message import EmailMessage
from pathlib import Path

import studio_config as config

DIR = Path(__file__).resolve().parent
ACCOUNT = config.EMAIL
URL = "https://" + config.HOST + "/?monitor"
FILE = DIR / "smtp.secret"


def send(subject, body, password=None, photo=None, event=None):
    msg = EmailMessage()
    msg["From"] = ACCOUNT
    msg["To"] = ACCOUNT
    msg["Subject"] = "Slice Studio | " + subject
    msg.set_content(body + "\n\nOpen the monitor on your LAN: " + URL + "\n")
    if event:
        import html

        link = URL.split("/?")[0] + "/alerts/" + event
        picture = (
            '<img src="cid:plus4-frame" alt="Printer snapshot" style="max-width:100%;width:640px">'
            if photo
            else ""
        )
        details = html.escape(body).replace("\n", "<br>")
        msg.add_alternative(
            f'<div style="font:16px/1.5 Arial;color:#183344;max-width:640px"><h2>{html.escape(subject)}</h2>{picture}<p>{details}</p><a href="{link}">View alert on your LAN</a></div>',
            subtype="html",
        )
        if photo:
            msg.get_payload()[-1].add_related(
                photo,
                maintype="image",
                subtype="jpeg",
                cid="<plus4-frame>",
                disposition="inline",
                filename="plus4.jpg",
            )
    with smtplib.SMTP_SSL(
        "smtp.gmail.com", 465, timeout=14, context=ssl.create_default_context()
    ) as c:
        c.login(ACCOUNT, password or FILE.read_text().strip())
        c.send_message(msg)


if __name__ == "__main__":
    os.umask(0o077)
    if not sys.stdin.isatty():
        sys.exit("Interactive terminal required")
    if FILE.exists():
        sys.exit("Already configured. No additional test sent.")
    print("Slice Studio alerts: " + ACCOUNT)
    print("Use only a dedicated Google app password. Enter nothing to exit.")
    while True:
        pw = "".join(getpass.getpass("Google app password (hidden): ").split())
        if not pw:
            sys.exit("Setup skipped.")
        if len(pw) != 16 or not pw.isascii() or not pw.isalnum():
            print("Expected a 16-character app password.")
            continue
        try:
            send(
                "Test notification",
                "V6.1 test from Slice Studio. No print was started, paused or cancelled.",
                pw,
            )
        except smtplib.SMTPAuthenticationError:
            print("Google rejected the app password. Verify the account and try again.")
            continue
        except Exception as e:
            sys.exit("Delivery uncertain: " + type(e).__name__ + ". Check inbox before retrying.")
        with FILE.open("x") as f:
            f.write(pw)
        print("Gmail accepted the test email. Setup complete.")
        (DIR / "smtp-tested").write_text(str(int(time.time())))
        break
