# CleanLink 🌿

**Cleaner Communities Made Easy**

A WhatsApp-based AI waste complaint system connecting LAUTECH students 
directly to the Oyo State Waste Management Authority (OSWMA).

## What It Does

- Students report waste by sending a photo + location on WhatsApp
- AI (GPT-4o) analyzes the photo and classifies waste type and priority
- Complaint is logged to a Google Sheets dashboard for OSWMA
- Students track complaints with a unique ID
- Airtime reward sent automatically on resolution

## Tech Stack

| Layer | Tool |
|---|---|
| Bot interface | Twilio WhatsApp API |
| Backend | Python + Flask |
| AI image analysis | OpenAI GPT-4o Vision |
| Data storage | Google Sheets |
| Reward delivery | Africa's Talking Airtime API |

## Setup Instructions

### 1. Clone the repository
git clone https://github.com/YOUR_USERNAME/cleanlink-bot.git
cd cleanlink-bot

### 2. Create virtual environment
python -m venv venv
venv\Scripts\activate

### 3. Install dependencies
pip install -r requirements.txt

### 4. Add your credentials
Create a `.env` file:
OPENAI_API_KEY=your_openai_key_here
SPREADSHEET_ID=your_google_sheet_id_here

Add your `credentials.json` from Google Cloud Service Account.

### 5. Run the bot
python app.py

### 6. Expose with ngrok
ngrok http 5000

Paste the ngrok URL into Twilio sandbox webhook settings.

## Bot Commands

| Command | Action |
|---|---|
| REPORT | Start a waste complaint |
| STATUS CL-0001 | Track a complaint by ID |

## Built By

Abraham Blessing — Hackathon(OORC IDEATION) 2025, Ogbomoso, Oyo State