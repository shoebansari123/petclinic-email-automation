# app.py
from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from db import init_db, SessionLocal, Lead
from datetime import datetime

app = FastAPI()
init_db()

# 2x2 transparent PNG (less suspicious than 1x1 + still tiny)
TRANSPARENT_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x02"
    b"\x00\x00\x00\x02\x08\x06\x00\x00\x00\xf4x\xd4\xfa"
    b"\x00\x00\x00\x0cIDATx\x9ccddbf\xa0\x040Q\xa4\x01\x00"
    b"\x07\x9b\x01\x9d\x9c\xcf3\xf5\x00\x00\x00\x00IEND\xaeB`\x82"
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/open/{lead_uuid}.png")
def track_open(lead_uuid: str):
    db: Session = SessionLocal()
    lead = db.query(Lead).filter(Lead.uuid == lead_uuid).first()
    if lead:
        if not lead.opened:
            lead.opened = True
            lead.status = "opened"
            lead.next_action_at = datetime.utcnow()  # scheduler will decide followups
            db.commit()
            print(f"📬 Open detected for {lead.email}")
    db.close()
    # tiny visible but almost invisible pixel (opacity controlled by email HTML)
    return Response(content=TRANSPARENT_PNG, media_type="image/png")


@app.get("/click/{lead_uuid}")
def track_click(lead_uuid: str, url: str = "https://petclinic.xyz"):
    db: Session = SessionLocal()
    lead = db.query(Lead).filter(Lead.uuid == lead_uuid).first()
    if lead:
        # click implies open
        if not lead.opened:
            lead.opened = True
            lead.status = "opened"
        lead.clicked = True
        lead.next_action_at = datetime.utcnow()  # followup timer starts from click
        db.commit()
        print(f"🖱 Click detected for {lead.email}")
    db.close()
    return RedirectResponse(url=url)


@app.get("/leads")
def list_leads():
    db: Session = SessionLocal()
    leads = db.query(Lead).all()
    out = []
    for l in leads:
        out.append({
            "email": l.email,
            "name": l.name,
            "company": l.company,
            "opened": l.opened,
            "clicked": l.clicked,
            "replied": l.replied,
            "followup_count": l.followup_count,
            "resend_no_open_count": l.resend_no_open_count,
            "status": l.status,
            "last_sent_at": l.last_sent_at.isoformat() if l.last_sent_at else None,
            "next_action_at": l.next_action_at.isoformat() if l.next_action_at else None,
            "message_id": l.message_id,
        })
    db.close()
    return out
