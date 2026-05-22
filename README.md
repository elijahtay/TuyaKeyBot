# HOGC FM — Tuya OTP Telegram Bot

Generates a daily one-time door lock PIN from Tuya Cloud API and sends it to a Telegram group every morning at 8am SGT.

---

## Project Structure

```
tuya-otp-bot/
├── main.py           # Main script
├── requirements.txt  # Python dependencies
├── Procfile          # Tells Railway how to run the script
├── .env.example      # Environment variable template
├── .gitignore
└── README.md
```

---

## Prerequisites

Before deploying, you need:

1. **Tuya Developer Account** — [iot.tuya.com](https://iot.tuya.com)
   - A Cloud Project (Smart Home type)
   - Your `Access ID` and `Access Secret` (from project Overview tab)
   - Your smart lock's `Device ID` (from project Devices tab)
   - Smart Lock API authorized in your project

2. **Telegram Bot**
   - Create a bot via [@BotFather](https://t.me/BotFather) → `/newbot`
   - Copy the bot token
   - Add the bot to your group chat
   - Get the chat ID by adding [@userinfobot](https://t.me/userinfobot) to the group

3. **GitHub account** — to host the code

4. **Railway account** — [railway.com](https://railway.com), sign up with GitHub

---

## Step 1 — Push to GitHub

```bash
git init
git add .
git commit -m "Initial commit"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/tuya-otp-bot.git
git push -u origin main
```

---

## Step 2 — Deploy on Railway

1. Go to [railway.com](https://railway.com) → **New Project** → **Deploy from GitHub repo**
2. Select your `tuya-otp-bot` repository
3. Railway will detect the Python app and build it automatically

---

## Step 3 — Add Environment Variables on Railway

In your Railway service → **Variables** tab, add each of these:

| Variable | Value |
|---|---|
| `TUYA_ACCESS_ID` | From iot.tuya.com project Overview |
| `TUYA_ACCESS_SECRET` | From iot.tuya.com project Overview |
| `TUYA_DEVICE_ID` | From iot.tuya.com project Devices tab |
| `TUYA_BASE_URL` | `https://openapi.tuyain.com` (India, closest to SG) |
| `TELEGRAM_TOKEN` | From @BotFather |
| `TELEGRAM_CHAT_ID` | Your group chat ID (negative number) |
| `MESSAGE_PREFIX` | `🔐 *HOGC FM \| Daily Door PIN*` (optional) |

---

## Step 4 — Set the Cron Schedule on Railway

1. In Railway, go to your service → **Settings** tab
2. Scroll to **Cron Schedule**
3. Enter: `0 0 * * *`

   > Railway runs on **UTC**. Singapore is UTC+8, so 8am SGT = midnight UTC.
   > Cron expression `0 0 * * *` = every day at 00:00 UTC = 08:00 SGT.

4. Save — Railway will now run the script daily at 8am SGT and shut it down when done.

---

## Testing Locally

```bash
# Install dependencies
pip install -r requirements.txt

# Copy and fill in your credentials
cp .env.example .env
# Edit .env with your actual values

# Run with environment variables loaded
export $(cat .env | grep -v '#' | xargs)
python main.py
```

---

## How It Works

1. Railway wakes the service at the scheduled time
2. `main.py` runs:
   - Authenticates with Tuya Cloud API using HMAC-SHA256
   - Calls the offline temporary password API (type: ONCE / one-time use)
   - PIN is valid for 6 hours from the current hour
3. Sends the PIN to your Telegram group with date/time info
4. Script exits — Railway shuts the service down until next schedule

---

## Telegram Message Format

```
🔐 HOGC FM | Daily Door PIN

📅 Monday, 3 June 2024
🕗 Valid from 08:00 AM SGT

PIN: 0282554135

This is a one-time PIN. Please do not share outside this group.
```

---

## Troubleshooting

| Issue | Check |
|---|---|
| `sign invalid` Tuya error | Verify Access ID and Secret are correct; check TUYA_BASE_URL matches your project's data centre |
| `no permission` Tuya error | Authorize Smart Lock API in your iot.tuya.com project |
| Telegram `chat not found` | Make sure the bot is added to the group before running |
| Chat ID | Must include the `-` prefix for groups, e.g. `-1001234567890` |
| Wrong timezone | Railway cron is UTC — 8am SGT = `0 0 * * *` |
| Lock type not supported | Offline password API requires your lock to support offline passwords — check in the Tuya app |
