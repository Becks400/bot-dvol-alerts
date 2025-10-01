import os
import time
import requests
from datetime import datetime, timedelta

# Retrieve Telegram credentials from environment variables
TOKEN = os.getenv("TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
if not TOKEN or not CHAT_ID:
    raise RuntimeError("Environment variables TOKEN and CHAT_ID must be set.")

# DVOL thresholds for ETH and BTC
SEUILS = {"eth": 67.0, "btc": 42.0}

# Flags to track threshold crossing (to alert only once per crossing)
threshold_crossed = {"eth": False, "btc": False}

# Keep track of last alert times and values for % and periodic alerts
LAST_ALERT = {"eth": datetime.min, "btc": datetime.min}
LAST_VALUE = {"eth": None,       "btc": None      }

# Alert settings
ALERT_INTERVAL = timedelta(hours=1)
PCT_THRESHOLD  = 1.0  # % change threshold

# REST endpoint for DVOL index data
DVOL_URL = "https://www.deribit.com/api/v2/public/get_volatility_index_data"

def fetch_dvol(currency):
    now_ms = int(time.time() * 1000)
    params = {
        "currency": currency.upper(),
        "resolution": 1,  # 1-minute bars
        "start_timestamp": now_ms - 60_000,
        "end_timestamp": now_ms,
    }
    resp = requests.get(DVOL_URL, params=params, timeout=10).json()
    if resp.get("error"):
        raise RuntimeError(f"API error: {resp['error']}")
    result = resp.get("result")
    # result may be dict with 'data' key or list directly
    if isinstance(result, dict) and "data" in result:
        data = result["data"]
    elif isinstance(result, list):
        data = result
    else:
        raise RuntimeError(f"Unexpected result: {resp}")
    if not data:
        raise RuntimeError(f"No data returned: {resp}")
    # data entries are [timestamp, volatility_index]
    return float(data[-1][1])

def send_telegram(msg):
    requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={"chat_id": CHAT_ID, "text": msg}
    )

def log(msg):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open("alerts_log.txt", "a") as f:
        f.write(f"[{now}] {msg}\n")

def check_and_alert(market, value):
    global threshold_crossed

    now   = datetime.now()
    last  = LAST_VALUE[market]
    send  = False
    text  = None

    # Percentage change alert (>= 1%)
    if last is not None:
        pct = abs(value - last) / last * 100
        if pct >= PCT_THRESHOLD:
            send = True
            text = f"📈 DVOL {market.upper()} changed by {pct:.2f}% → {value:.2f}"

    # Periodic alert (every hour)
    if now - LAST_ALERT[market] >= ALERT_INTERVAL:
        send = True
        text = f"🕒 DVOL {market.upper()} update: {value:.2f}"

    # Threshold crossing alerts (once per crossing)
    seuil = SEUILS[market]
    if not threshold_crossed[market] and value > seuil:
        send = True
        text = f"🚨 DVOL {market.upper()} ABOVE threshold {seuil}: {value:.2f}"
        threshold_crossed[market] = True
    elif threshold_crossed[market] and value <= seuil:
        send = True
        text = f"🔔 DVOL {market.upper()} back below threshold {seuil}: {value:.2f}"
        threshold_crossed[market] = False

    if send and text:
        send_telegram(text)
        log(text)
        LAST_ALERT[market] = now
        LAST_VALUE[market] = value
    else:
        print(f"[{now.strftime('%H:%M:%S')}] DVOL {market.upper()}: {value:.2f}")

if __name__ == "__main__":
    while True:
        for m in ("eth", "btc"):
            try:
                v = fetch_dvol(m)
                check_and_alert(m, v)
            except Exception as e:
                err = f"[ERROR] fetch {m} failed: {e}"
                print(err)
                log(err)
        time.sleep(60)
