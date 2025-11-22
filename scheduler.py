# scheduler.py
from dotenv import load_dotenv
load_dotenv()

import time
import random
from sender_engine import process_leads_once
from imap_reply_check import check_replies
from imap_bounce_check import check_bounces

DELAY_BETWEEN_LOOPS_MIN = 60      # 1 min
DELAY_BETWEEN_LOOPS_MAX = 180     # up to 3 mins

def main():
    print("🚀 Scheduler started (sending + reply checking + bounce checking)...")
    while True:
        try:
            print("\n🔄 Running lead processing cycle...")
            process_leads_once()
            print("🔍 Checking for replies...")
            check_replies()
            print("🧹 Checking for bounces...")
            check_bounces()
        except Exception as e:
            print(f"⚠️ Scheduler error: {e}")
        delay = random.uniform(DELAY_BETWEEN_LOOPS_MIN, DELAY_BETWEEN_LOOPS_MAX)
        print(f"⏳ Sleeping {int(delay)} seconds...")
        time.sleep(delay)


if __name__ == "__main__":
    main()
