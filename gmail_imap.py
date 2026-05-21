# gmail_imap.py
import imaplib, email, os, pathlib, base64
from email.header import decode_header
from dotenv import load_dotenv
load_dotenv()

MAILBOX = "INBOX"
ATTACHMENT_DIR = pathlib.Path("./raw_attachments")
ATTACHMENT_DIR.mkdir(exist_ok=True)

def _decode_mime_words(s):
    decoded = decode_header(s)
    return "".join([str(t[0], t[1] or "utf-8") if isinstance(t[0], bytes) else t[0] for t in decoded])

def fetch_unseen():
    user = os.getenv("GMAIL_USER")
    pwd = os.getenv("GMAIL_APP_PASSWORD")
    imap = imaplib.IMAP4_SSL("imap.gmail.com")
    imap.login(user, pwd)
    imap.select(MAILBOX)

    typ, data = imap.search(None, '(UNSEEN)')
    for num in data[0].split():
        typ, msg_data = imap.fetch(num, "(RFC822)")
        raw_email = msg_data[0][1]
        msg = email.message_from_bytes(raw_email)

        subject = _decode_mime_words(msg["Subject"])
        print(f"📧 New mail: {subject}")

        for part in msg.walk():
            if part.get_content_maintype() == "multipart":
                continue
            if part.get("Content-Disposition") is None:
                continue

            filename = part.get_filename()
            if filename:
                filename = _decode_mime_words(filename)
                payload = part.get_payload(decode=True)
                path = ATTACHMENT_DIR / filename
                with open(path, "wb") as f:
                    f.write(payload)
                print(f"   📎 Saved attachment → {path}")

        # mark as seen
        imap.store(num, '+FLAGS', '\\Seen')
    imap.logout()