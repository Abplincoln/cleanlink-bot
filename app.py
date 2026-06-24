from flask import Flask, request
from twilio.twiml.messaging_response import MessagingResponse
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from datetime import datetime
import requests as req
from openai import OpenAI
from dotenv import load_dotenv
import os

import utils.transport
import utils.session
# ── Load environment variables ──────────────────
load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
SPREADSHEET_ID = os.getenv("SPREADSHEET_ID")

# ── Flask app ───────────────────────────────────
app = Flask(__name__)

# ── OpenAI setup ────────────────────────────────
openai_client = OpenAI(api_key=OPENAI_API_KEY)

# ── Google Sheets setup ─────────────────────────
scope = [
    "https://spreadsheets.google.com/feeds",
    "https://www.googleapis.com/auth/drive"
]
creds  = ServiceAccountCredentials.from_json_keyfile_name("credentials.json", scope)
client = gspread.authorize(creds)
sheet  = client.open_by_key(SPREADSHEET_ID).sheet1

# ── In-memory complaint store ───────────────────
complaints        = {}
complaint_counter = [0]

def generate_id():
    complaint_counter[0] += 1
    return f"CL-{str(complaint_counter[0]).zfill(4)}"

def analyze_image(image_url):
    try:
        response = openai_client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": """You are a waste detection AI for CleanLink, a waste management system in Ogbomoso, Nigeria.

Analyze this image carefully and respond ONLY in this exact format — no extra text:

IS_WASTE: YES or NO
WASTE_TYPE: (one of: Overflowing bin, Illegal dumping, Blocked drainage, Plastic waste, Organic waste, Construction debris, General litter, Not waste)
PRIORITY: HIGH, MEDIUM, or LOW
REASON: (one short sentence explaining what you see)

Rules:
- If the image does not contain waste, garbage, litter, or environmental pollution, IS_WASTE must be NO
- If IS_WASTE is NO, WASTE_TYPE must be "Not waste" and PRIORITY must be NONE
- Be strict — a clean street, a building, a person, food on a plate, or any non-waste scene must return IS_WASTE: NO
- Only return IS_WASTE: YES if there is clearly visible waste, garbage, litter, pollution, or blocked drainage in the image"""
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": image_url,
                                "detail": "low"
                            }
                        }
                    ]
                }
            ],
            max_tokens=150
        )

        result = response.choices[0].message.content.strip()
        lines  = result.split("\n")
        parsed = {}
        for line in lines:
            if ":" in line:
                key, value = line.split(":", 1)
                parsed[key.strip()] = value.strip()

        is_waste   = parsed.get("IS_WASTE", "NO").upper() == "YES"
        waste_type = parsed.get("WASTE_TYPE", "General waste")
        priority   = parsed.get("PRIORITY", "MEDIUM").upper()
        reason     = parsed.get("REASON", "Waste detected in image")

        if priority == "HIGH":
            emoji = "🔴"
        elif priority == "MEDIUM":
            emoji = "🟡"
        else:
            emoji = "🟢"

        description = f"{emoji} {waste_type} — {priority.title()} Priority\n💬 {reason}"
        return is_waste, waste_type, priority, description

    except Exception as e:
        print(f"OpenAI error: {e}")
        return True, "General waste", "MEDIUM", "🟡 General waste — Medium Priority\n💬 Unable to analyze image fully."

def log_to_sheet(complaint_id, sender, location, photo_url, status, waste_type, priority):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sheet.append_row([
        complaint_id, sender, location,
        photo_url, status, timestamp,
        waste_type, priority
    ])

def update_sheet_status(complaint_id, new_status):
    cell = sheet.find(complaint_id)
    if cell:
        sheet.update_cell(cell.row, 5, new_status)

@app.route("/webhook", methods=["POST"])
def webhook():
    incoming_msg = request.form.get("Body", "").strip()
    sender       = request.form.get("From", "")
    num_media    = int(request.form.get("NumMedia", 0))
    latitude     = request.form.get("Latitude", None)
    longitude    = request.form.get("Longitude", None)
    media_url    = request.form.get("MediaUrl0", None)
    upper_msg    = incoming_msg.upper()

    resp = MessagingResponse()
    msg  = resp.message()

    # ── REPORT ──────────────────────────────────
    if upper_msg == "REPORT":
        complaints[sender] = {
            "stage":      "awaiting_media",
            "photo":      None,
            "location":   None,
            "waste_type": None,
            "priority":   None
        }
        msg.body(
            "👋 Welcome to CleanLink!\n\n"
            "To report waste, please send:\n"
            "📷 A photo of the waste\n"
            "📍 Your location pin\n\n"
            "No location pin? Simply type your location.\n"
            "Example: CBT Centre, LAUTECH"
        )

    # ── STATUS ──────────────────────────────────
    elif upper_msg.startswith("STATUS"):
        parts = upper_msg.split()
        if len(parts) < 2:
            msg.body("Please include your complaint ID.\n\nExample: STATUS CL-0001")
        else:
            query_id = parts[1]
            found    = None
            for c in complaints.values():
                if c.get("id") == query_id:
                    found = c
                    break

            if not found:
                try:
                    cell = sheet.find(query_id)
                    if cell:
                        row      = sheet.row_values(cell.row)
                        location = row[2] if len(row) > 2 else "N/A"
                        status   = row[4] if len(row) > 4 else "Pending"
                        waste    = row[6] if len(row) > 6 else "N/A"
                        priority = row[7] if len(row) > 7 else "N/A"
                        msg.body(
                            f"📋 Complaint {query_id}\n\n"
                            f"📍 Location: {location}\n"
                            f"🗂 Waste type: {waste}\n"
                            f"⚠️ Priority: {priority}\n"
                            f"✅ Status: {status}\n\n"
                            "We'll notify you when your complaint is resolved."
                        )
                    else:
                        msg.body(f"❌ No complaint found with ID {query_id}.\n\nPlease check the ID and try again.")
                except Exception:
                    msg.body("⚠️ Could not retrieve complaint. Please try again shortly.")
            else:
                msg.body(
                    f"📋 Complaint {query_id}\n\n"
                    f"📍 Location: {found.get('location', 'N/A')}\n"
                    f"🗂 Waste type: {found.get('waste_type', 'N/A')}\n"
                    f"⚠️ Priority: {found.get('priority', 'N/A')}\n"
                    f"✅ Status: {found.get('status', 'Pending')}\n\n"
                    "We'll notify you when your complaint is resolved."
                )

    # ── Awaiting media ───────────────────────────
    elif sender in complaints and complaints[sender]["stage"] == "awaiting_media":

        if media_url:
            complaints[sender]["photo"] = media_url
        if latitude and longitude:
            complaints[sender]["location"] = f"{latitude}, {longitude}"
        elif incoming_msg and not media_url and not latitude:
            complaints[sender]["location"] = incoming_msg

        has_photo    = complaints[sender]["photo"] is not None
        has_location = complaints[sender]["location"] is not None

        if has_photo and has_location:
            is_waste, waste_type, priority, ai_description = analyze_image(
                complaints[sender]["photo"]
            )

            if not is_waste:
                complaints[sender].update({
                    "stage": "awaiting_media",
                    "photo": None
                })
                msg.body(
                    "❌ Our AI could not detect waste in that photo.\n\n"
                    "Please send a clear photo of the waste issue.\n\n"
                    "📷 Make sure the waste is visible in the image."
                )
            else:
                complaints[sender]["waste_type"] = waste_type
                complaints[sender]["priority"]   = priority
                complaint_id                     = generate_id()
                complaints[sender]["id"]         = complaint_id
                complaints[sender]["status"]     = "Pending"
                complaints[sender]["stage"]      = "logged"

                try:
                    log_to_sheet(
                        complaint_id, sender,
                        complaints[sender]["location"],
                        complaints[sender]["photo"],
                        "Pending", waste_type, priority
                    )
                    sheet_status = "✅ Logged to authority dashboard."
                except Exception:
                    sheet_status = "⚠️ Dashboard sync pending."

                msg.body(
                    f"✅ Complaint {complaint_id} logged!\n\n"
                    f"🔍 AI Analysis:\n{ai_description}\n\n"
                    f"📍 Location: {complaints[sender]['location']}\n"
                    f"📷 Photo: Received\n"
                    f"🗂 Status: Pending\n"
                    f"{sheet_status}\n\n"
                    f"Your complaint has been sent to the Oyo State "
                    f"Waste Management Authority — Ogbomoso desk.\n\n"
                    f"We'll update you within 48hrs.\n"
                    f"Text STATUS {complaint_id} anytime to check."
                )

        elif has_photo and not has_location:
            msg.body(
                "📷 Photo received!\n\n"
                "Now send your 📍 location pin\n"
                "or type your location.\n\n"
                "Example: CBT Centre, LAUTECH"
            )
        elif has_location and not has_photo:
            msg.body(
                "📍 Location received!\n\n"
                "Now send a 📷 photo of the waste."
            )
        else:
            msg.body(
                "Please send your 📷 photo and 📍 location\n"
                "so we can log your complaint."
            )

    # ── Default ──────────────────────────────────
    else:
        msg.body(
            "👋 Welcome to CleanLink!\n\n"
            "Here's what you can do:\n\n"
            "📢 Text REPORT to report a waste issue\n"
            "🔍 Text STATUS CL-0001 to track your complaint\n\n"
            "Cleaner Communities Made Easy 🌿"
        )

    return str(resp)

if __name__ == "__main__":
    app.run(debug=True, port=5000)