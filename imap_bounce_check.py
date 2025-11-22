from dotenv import load_dotenv
load_dotenv()

import imaplib
import email as email_parser
import os
import csv
from datetime import datetime
from db import SessionLocal, Lead

BOUNCE_SENDERS = [
    "mailer-daemon",        # generic
    "mail delivery subsystem",
    "postmaster",
    "no-reply@google.com"
]

BOUNCE_KEYWORDS = [
    "delivery status notification",
    "undeliverable",
    "address not found",
    "permanent error",
    "delivery has failed",
    "could not be delivered"
]

BOUNCED_CSV = "bounced.csv"


def check_bounces():
    user = os.getenv("GMAIL_USER")
    pwd = os.getenv("GMAIL_APP_PASSWORD")

    if not user or not pwd:
        print("❌ Missing IMAP credentials for bounce check")
        return

    try:
        imap = imaplib.IMAP4_SSL("imap.gmail.com")
        imap.login(user, pwd)
    except Exception as e:
        print("❌ IMAP login error (bounces):", e)
        return

    imap.select("INBOX")
    # we can scan all unseen emails; you can change to ALL if needed
    status, messages = imap.search(None, '(UNSEEN)')
    if status != "OK":
        print("⚠️ Could not search INBOX for bounces")
        imap.logout()
        return

    email_ids = messages[0].split()
    if not email_ids:
        print("📭 No new bounce messages")
        imap.logout()
        return

    db = SessionLocal()
    bounced_now = set()

    for msg_id in email_ids:
        _, msg_data = imap.fetch(msg_id, "(RFC822)")
        msg = email_parser.message_from_bytes(msg_data[0][1])

        from_addr = email_parser.utils.parseaddr(msg.get("From", ""))[1].lower()
        subject = (msg.get("Subject", "") or "").lower()

        # is this likely a bounce?
        is_bounce = any(s in from_addr for s in BOUNCE_SENDERS) or \
                    any(k in subject for k in BOUNCE_KEYWORDS)

        if not is_bounce:
            continue

        # try to extract the failed recipient from body
        body = ""
        if msg.is_multipart():
            for part in msg.walk():
                ctype = part.get_content_type()
                if ctype == "text/plain":
                    try:
                        body += part.get_payload(decode=True).decode(errors="ignore")
                    except Exception:
                        pass
        else:
            try:
                body = msg.get_payload(decode=True).decode(errors="ignore")
            except Exception:
                pass

        failed_emails = set()

        for line in body.splitlines():
            line = line.strip()
            if "@" in line and "." in line:
                candidate = line.replace("<", "").replace(">", "")
                if "@" in candidate and " " not in candidate:
                    # crude filter, but good enough to catch bounced address
                    failed_emails.add(candidate.lower())

        if not failed_emails:
            # fallback: sometimes Gmail includes "for <email>" in subject or headers
            continue

        for fe in failed_emails:
            lead = db.query(Lead).filter(Lead.email.ilike(fe)).first()
            if lead:
                print(f"⚠️ Bounced email detected: {fe}")
                bounced_now.add(fe)

                # write to bounced.csv
                with open(BOUNCED_CSV, "a", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    # if file empty, write header
                    if f.tell() == 0:
                        writer.writerow(["email", "timestamp", "reason"])
                    writer.writerow([fe, datetime.utcnow().isoformat(), subject])

                # mark + remove from DB (Option B)
                lead.bounced = True
                lead.status = "bounced"
                db.delete(lead)

    db.commit()
    db.close()
    imap.close()
    imap.logout()

    if bounced_now:
        print(f"🚫 Total bounced removed this run: {len(bounced_now)}")
    else:
        print("✅ No matching bounce leads found")
