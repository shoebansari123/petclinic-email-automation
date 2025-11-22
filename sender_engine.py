# sender_engine.py
from dotenv import load_dotenv
load_dotenv()

import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta
import os
import uuid as uuidlib
import random
from urllib.parse import quote_plus

from db import Lead, SessionLocal

DOMAIN_NAME = os.getenv("DOMAIN_NAME", "PetClinic.xyz")
TRACKING_BASE_URL = os.getenv("TRACKING_BASE_URL", "http://127.0.0.1:8000")

SENDER_EMAIL = os.getenv("GMAIL_USER")
SENDER_PASS = os.getenv("GMAIL_APP_PASSWORD")

INDUSTRIES = [
    "Veterinary Hospitals",
    "Pet Health Apps / TeleVet Clinics",
    "Pet Care Brands / Animal Wellness"
]

SUBJECTS = [
    "Quick Question About Your Brand ({domain_name})",
    "Is This Domain Relevant to {company}?",
    "Potential Branding Opportunity ({domain_name})"
]

MAX_FOLLOWUPS = 4
MAX_RESEND_NO_OPEN = 10

HTML_TEMPLATE = """
<div style="font-family: Arial, sans-serif; font-size:15px; line-height:1.6; color:#333;">
    Hi {name},<br><br>

    I'm reaching out because I own the domain:<br><br>

    <b style="font-size:18px; color:#000;">👉 {domain_name}</b><br><br>

    It's a clean, short, aged keyword domain registered in 20+ extensions.<br>
    It fits perfectly for brands in the pet and veterinary space, including:
    <ul>
        <li>{industry_1}</li>
        <li>{industry_2}</li>
        <li>{industry_3}</li>
    </ul>

    Since your company <b>{company}</b> operates in this industry,
    I thought this could be a strong long-term asset for branding or SEO.
    <br><br>

    If you'd like, I can share pricing or hold the domain for you.
    <br><br>

    Best regards,<br>
    <b>Shoaib</b><br>
    Domain Investor
    <br><br>

    <span style="font-size:11px; color:#888;">
        If you'd prefer not to receive similar emails, reply "unsubscribe".
    </span>

    <!-- tracking pixel -->
    <img src="{tracking_pixel}" width="2" height="2"
         style="opacity:0.01; display:block; margin:0; padding:0; border:0;">
</div>
"""

PLAIN_TEMPLATE = """
Hi {name},

I own the domain {domain_name}.
It may be relevant for your company {company} in the pet/veterinary space.

If you'd like details, feel free to reply.

– Shoaib (Domain Investor)
"""


def _build_message(lead: Lead, is_followup: bool) -> MIMEMultipart:
    name = lead.name or "there"
    company = lead.company or "your brand"

    subject_template = random.choice(SUBJECTS)
    subject = subject_template.format(domain_name=DOMAIN_NAME, company=company)

    # ensure uuid exists
    if not lead.uuid:
        lead.uuid = str(uuidlib.uuid4())

    # bust caching by adding random query param
    cache_buster = random.randint(100000, 999999)
    tracking_pixel = f"{TRACKING_BASE_URL}/open/{lead.uuid}.png?r={cache_buster}"

    # track click as well (fallback for open)
    target_url = "https://petclinic.xyz"
    tracked_link = f"{TRACKING_BASE_URL}/click/{lead.uuid}?url={quote_plus(target_url)}"

    plain_text = PLAIN_TEMPLATE.format(
        name=name,
        domain_name=DOMAIN_NAME,
        company=company
    )

    html_text = HTML_TEMPLATE.format(
        name=name,
        company=company,
        domain_name=DOMAIN_NAME,
        industry_1=INDUSTRIES[0],
        industry_2=INDUSTRIES[1],
        industry_3=INDUSTRIES[2],
        tracking_pixel=tracking_pixel
    )

    # If you have any visible link, point it to tracked_link instead of raw URL
    html_text = html_text.replace("https://petclinic.xyz", tracked_link)

    msg = MIMEMultipart("alternative")
    msg["From"] = f"Shoaib <{SENDER_EMAIL}>"
    msg["To"] = lead.email
    msg["Subject"] = subject

    # custom Message-ID for reply matching
    if not lead.message_id:
        lead.message_id = f"<{lead.uuid}@{DOMAIN_NAME.lower()}>"
    msg["Message-ID"] = lead.message_id

    msg.attach(MIMEText(plain_text, "plain"))
    msg.attach(MIMEText(html_text, "html"))
    return msg


def send_email_smtp(lead: Lead, is_followup: bool = False) -> bool:
    if not SENDER_EMAIL or not SENDER_PASS:
        print("❌ Missing Gmail credentials")
        return False

    msg = _build_message(lead, is_followup=is_followup)

    try:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as server:
            server.login(SENDER_EMAIL, SENDER_PASS)
            server.sendmail(SENDER_EMAIL, lead.email, msg.as_string())
        return True
    except Exception as e:
        print(f"⚠️ SMTP error for {lead.email}: {e}")
        return False


def process_leads_once():
    """Core brain: decide who gets initial, resend, or follow-up."""
    db = SessionLocal()
    now = datetime.utcnow()
    leads = db.query(Lead).all()

    for lead in leads:
        if lead.bounced or lead.replied:
            continue

        # INITIAL SEND
        if not lead.initial_sent_at:
            if send_email_smtp(lead, is_followup=False):
                lead.initial_sent_at = now
                lead.last_sent_at = now
                lead.next_action_at = now + timedelta(hours=24)
                lead.resend_no_open_count = 0
                lead.followup_count = 0
                lead.status = "sent"
                print(f"✅ Initial email sent to {lead.email}")
            db.commit()
            continue

        # CASE: Not opened → resend initial every 24h (max 10)
        if not lead.opened and lead.resend_no_open_count < MAX_RESEND_NO_OPEN:
            if lead.next_action_at and now >= lead.next_action_at:
                if send_email_smtp(lead, is_followup=False):
                    lead.resend_no_open_count += 1
                    lead.last_sent_at = now
                    lead.next_action_at = now + timedelta(hours=24)
                    lead.status = "resent_no_open"
                    print(f"🔁 Resent (no-open) to {lead.email} "
                          f"({lead.resend_no_open_count})")
                db.commit()
            continue

        # CASE: Opened + no reply → follow-ups every 3 days (max 4)
        if lead.opened and (not lead.replied) and lead.followup_count < MAX_FOLLOWUPS:
            if lead.next_action_at is None:
                lead.next_action_at = now + timedelta(days=3)
                db.commit()
            if now >= lead.next_action_at:
                if send_email_smtp(lead, is_followup=True):
                    lead.followup_count += 1
                    lead.last_sent_at = now
                    lead.next_action_at = now + timedelta(days=3)
                    lead.status = "followup"
                    print(f"📨 Follow-up #{lead.followup_count} sent to {lead.email}")
                db.commit()
            continue

        # Done after max followups
        if lead.followup_count >= MAX_FOLLOWUPS and not lead.replied:
            lead.status = "completed"
            db.commit()

    db.close()
