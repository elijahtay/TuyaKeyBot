"""
HOGC FM - Tuya OTP Telegram Bot
Generates a one-time door lock PIN from Tuya Cloud API
and sends it to a Telegram group every morning at 8am SGT.
"""

import hashlib
import hmac
import time
import uuid
import json
import logging
import os
import requests
from datetime import datetime, timezone, timedelta

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
log = logging.getLogger(__name__)

# ── Config from environment variables ────────────────────────────────────────
TUYA_ACCESS_ID     = os.environ["TUYA_ACCESS_ID"]
TUYA_ACCESS_SECRET = os.environ["TUYA_ACCESS_SECRET"]
TUYA_DEVICE_ID     = os.environ["TUYA_DEVICE_ID"]
TUYA_BASE_URL      = os.environ.get("TUYA_BASE_URL", "https://openapi.tuyain.com")

TELEGRAM_TOKEN     = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID   = os.environ["TELEGRAM_CHAT_ID"]

# Optional: custom message prefix
MESSAGE_PREFIX     = os.environ.get("MESSAGE_PREFIX", "🔐 *HOGC FM | Daily Door PIN*")

# ── Singapore timezone (UTC+8) ────────────────────────────────────────────────
SGT = timezone(timedelta(hours=8))


# ═════════════════════════════════════════════════════════════════════════════
# TUYA AUTH
# ═════════════════════════════════════════════════════════════════════════════

def _sign(method: str, path: str, body: str = "", access_token: str = "") -> tuple[str, str, str]:
    """
    Build Tuya HMAC-SHA256 signature.
    Returns (timestamp_ms, nonce, signature).
    """
    t     = str(int(time.time() * 1000))   # 13-digit millisecond timestamp
    nonce = str(uuid.uuid4())

    # SHA256 hash of request body (empty body still produces a hash)
    body_hash = hashlib.sha256(body.encode("utf-8")).hexdigest()

    # stringToSign = METHOD \n body_hash \n headers \n url
    string_to_sign = "\n".join([method, body_hash, "", path])

    # For token requests: client_id + t + nonce + stringToSign
    # For all other requests: client_id + access_token + t + nonce + stringToSign
    if access_token:
        message = TUYA_ACCESS_ID + access_token + t + nonce + string_to_sign
    else:
        message = TUYA_ACCESS_ID + t + nonce + string_to_sign

    signature = hmac.new(
        TUYA_ACCESS_SECRET.encode("utf-8"),
        message.encode("utf-8"),
        hashlib.sha256
    ).hexdigest().upper()

    return t, nonce, signature


def get_access_token() -> str:
    """Fetch a fresh Tuya access token (valid ~2 hours)."""
    path = "/v1.0/token?grant_type=1"
    t, nonce, sign = _sign("GET", path)

    headers = {
        "client_id":   TUYA_ACCESS_ID,
        "sign":        sign,
        "t":           t,
        "nonce":       nonce,
        "sign_method": "HMAC-SHA256",
    }

    resp = requests.get(TUYA_BASE_URL + path, headers=headers, timeout=10)
    resp.raise_for_status()
    data = resp.json()

    if not data.get("success"):
        raise RuntimeError(f"Tuya token error: {data}")

    token = data["result"]["access_token"]
    log.info("Tuya access token obtained successfully.")
    return token


def _tuya_request(method: str, path: str, body: dict = None) -> dict:
    """Make an authenticated Tuya Cloud API call."""
    token    = get_access_token()
    body_str = json.dumps(body) if body else ""
    t, nonce, sign = _sign(method, path, body_str, token)

    headers = {
        "client_id":    TUYA_ACCESS_ID,
        "access_token": token,
        "sign":         sign,
        "t":            t,
        "nonce":        nonce,
        "sign_method":  "HMAC-SHA256",
        "Content-Type": "application/json",
    }

    url = TUYA_BASE_URL + path
    if method == "GET":
        resp = requests.get(url, headers=headers, timeout=10)
    elif method == "POST":
        resp = requests.post(url, headers=headers, data=body_str, timeout=10)
    else:
        raise ValueError(f"Unsupported HTTP method: {method}")

    resp.raise_for_status()
    return resp.json()


# ═════════════════════════════════════════════════════════════════════════════
# OTP GENERATION
# ═════════════════════════════════════════════════════════════════════════════

def _hour_floor_sgt(dt: datetime) -> int:
    """
    Tuya requires effective/invalid times floored to the hour.
    Returns Unix timestamp (seconds) of the hour-floor in SGT.
    """
    floored = dt.replace(minute=0, second=0, microsecond=0)
    return int(floored.timestamp())


def generate_otp() -> str:
    """
    Call Tuya API to generate a one-time offline door lock password.
    Returns the PIN as a string.

    Password type ONCE (1):
      effective_time = current hour (SGT)
      invalid_time   = effective_time + 6 hours  (Tuya rule for ONCE type)
    """
    now_sgt      = datetime.now(SGT)
    eff_time     = _hour_floor_sgt(now_sgt)
    invalid_time = eff_time + (6 * 3600)

    path = f"/v1.1/devices/{TUYA_DEVICE_ID}/door-lock/offline-temp-password"
    body = {
        "pwd_type_code": 1,          # 1 = ONCE (one-time use)
        "effective_time": eff_time,
        "invalid_time":   invalid_time,
        "name": f"FM_OTP_{now_sgt.strftime('%Y%m%d_%H%M')}",
    }

    log.info("Requesting OTP from Tuya (effective: %s, expires: %s)",
             datetime.fromtimestamp(eff_time, SGT).strftime("%H:%M"),
             datetime.fromtimestamp(invalid_time, SGT).strftime("%H:%M"))

    result = _tuya_request("POST", path, body)

    if not result.get("success"):
        raise RuntimeError(f"Tuya OTP generation failed: {result}")

    pin = result["result"]["offline_temp_password"]
    log.info("OTP generated successfully.")
    return pin


# ═════════════════════════════════════════════════════════════════════════════
# TELEGRAM
# ═════════════════════════════════════════════════════════════════════════════

def send_telegram(pin: str) -> None:
    """Send the PIN to the configured Telegram group chat."""
    now_sgt  = datetime.now(SGT)
    date_str = now_sgt.strftime("%A, %-d %B %Y")   # e.g. "Monday, 3 June 2024"
    time_str = now_sgt.strftime("%I:%M %p")         # e.g. "08:00 AM"

    message = (
        f"{MESSAGE_PREFIX}\n\n"
        f"📅 {date_str}\n"
        f"🕗 Valid from {time_str} SGT\n\n"
        f"PIN: `{pin}`\n\n"
        f"_This is a one-time PIN. Please do not share outside this group._"
    )

    url  = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id":    TELEGRAM_CHAT_ID,
        "text":       message,
        "parse_mode": "Markdown",
    }

    resp = requests.post(url, json=payload, timeout=10)
    resp.raise_for_status()
    data = resp.json()

    if not data.get("ok"):
        raise RuntimeError(f"Telegram send failed: {data}")

    log.info("PIN sent to Telegram chat %s.", TELEGRAM_CHAT_ID)


# ═════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ═════════════════════════════════════════════════════════════════════════════

def run():
    """Main job: generate OTP and send to Telegram."""
    log.info("=== HOGC FM OTP Bot starting ===")
    try:
        pin = generate_otp()
        send_telegram(pin)
        log.info("=== Job completed successfully ===")
    except Exception as e:
        log.error("Job failed: %s", e, exc_info=True)
        # Notify Telegram that something went wrong
        try:
            url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
            requests.post(url, json={
                "chat_id":  TELEGRAM_CHAT_ID,
                "text":     f"⚠️ HOGC FM OTP Bot error:\n`{e}`",
                "parse_mode": "Markdown",
            }, timeout=10)
        except Exception:
            pass
        raise


if __name__ == "__main__":
    run()
