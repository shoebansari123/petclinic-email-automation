# load_leads_once.py
import csv, uuid
from db import init_db, SessionLocal, Lead

init_db()
db = SessionLocal()

with open("leads.csv", newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for row in reader:
        lead = Lead(
            uuid=str(uuid.uuid4()),
            name=row["name"],
            email=row["email"],
            company=row["company"],
        )
        db.add(lead)

db.commit()
db.close()
print("✅ Leads imported")
