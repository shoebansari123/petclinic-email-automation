# imap_reply_check.py
from dotenv import load_dotenv
load_dotenv()

import imaplib
import email as email_parser
import os
from db import SessionLocal, Lead

def check_replies():
    user = os.getenv("GMAIL_USER")
    pwd = os.getenv("GMAIL_APP_PASSWORD")

    if not user or not pwd:
        print("❌ Missing IMAP credentials")
        return

    try:
        imap = imaplib.IMAP4_SSL("imap.gmail.com")
        imap.login(user, pwd)
    except Exception as e:
        print("❌ IMAP login error:", e)
        return

    imap.select("INBOX")
    status, messages = imap.search(None, '(UNSEEN)')
    if status != "OK":
        print("⚠️ Could not search INBOX")
        imap.logout()
        return

    email_ids = messages[0].split()
    if not email_ids:
        print("📭 No new replies")
        imap.logout()
        return

    db = SessionLocal()
    leads = db.query(Lead).all()
    leads_by_email = {l.email.lower(): l for l in leads if l.email}
    leads_by_msgid = {l.message_id: l for l in leads if l.message_id}

    for msg_id in email_ids:
        _, msg_data = imap.fetch(msg_id, "(RFC822)")
        msg = email_parser.message_from_bytes(msg_data[0][1])

        from_addr = email_parser.utils.parseaddr(msg.get("From", ""))[1].lower()
        subject = msg.get("Subject", "").lower()
        in_reply_to = msg.get("In-Reply-To", "")
        references = msg.get("References", "")

        # skip system bounces
        if "mailer-daemon" in from_addr or "postmaster" in from_addr:
            continue

        lead = None

        # RULE 1: direct from address match
        if from_addr in leads_by_email:
            lead = leads_by_email[from_addr]

        # RULE 2: In-Reply-To / References include our Message-ID
        if not lead:
            for mid, l in leads_by_msgid.items():
                if mid and (mid in in_reply_to or mid in references):
                    lead = l
                    break

        # RULE 3: Re: subject with domain name, fallback
        if not lead:
            dn = os.getenv("DOMAIN_NAME", "").lower()
            if subject.startswith("re:") and dn in subject:
                # ambiguous; skip mapping to specific lead
                pass

        if lead and not lead.replied:
            lead.replied = True
            lead.status = "replied"
            print(f"💬 Reply detected from {lead.email}")

    db.commit()
    db.close()
    imap.close()
    imap.logout()
