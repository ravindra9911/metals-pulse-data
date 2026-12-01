import json
import os
import re
from datetime import datetime, timezone
import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
}
TIMEOUT = (5, 10)  # 5s connect, 10s read — prevents hanging forever

def load_data():
    if os.path.exists("data.json"):
        with open("data.json", "r", encoding="utf-8") as f:
            return json.load(f)
    return {"copper": {}, "silver": {}}

def fetch_cftc_cot(data):
    print("Fetching CFTC COT data...", flush=True)
    url = "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"
    for metal, code in [("copper", "085692"), ("silver", "084691")]:
        try:
            r = requests.get(
                url,
                params={"cftc_contract_market_code": code, "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": 1},
                headers=HEADERS,
                timeout=TIMEOUT,
            )
            r.raise_for_status()
            rows = r.json()
            if rows:
                row = rows[0]
                mm_long = int(float(row.get("m_money_positions_long_all", 0)))
                mm_short = int(float(row.get("m_money_positions_short_all", 0)))
                net = mm_long - mm_short
                data.setdefault(metal, {})["cotManagedMoneyNet"] = net
                data[metal]["cotReportDate"] = row.get("report_date_as_yyyy_mm_dd", "")[:10]
                print(f"  [OK] {metal.title()} COT Net: {net}", flush=True)
        except Exception as e:
            print(f"  [SKIP] {metal.title()} COT failed: {e}", flush=True)

def fetch_westmetall_lme(data):
    print("Fetching Westmetall LME Copper...", flush=True)
    try:
        r = requests.get(
            "https://www.westmetall.com/en/markdaten.php?action=table&field=LME_Cu_cash",
            headers=HEADERS,
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        rows = soup.select("table tr")
        for tr in rows[1:5]:
            cols = [c.get_text(strip=True).replace(",", "") for c in tr.find_all("td")]
            if len(cols) >= 4 and re.match(r"^\d+(\.\d+)?$", cols[1]):
                cash = float(cols[1])
                three_m = float(cols[2])
                stock = int(float(cols[3]))
                data.setdefault("copper", {})["lmeCash"] = cash
                data["copper"]["lme3Month"] = three_m
                data["copper"]["lmeSpread"] = round(cash - three_m, 2)
                data["copper"]["lmeStock"] = stock
                print(f"  [OK] LME Cash: {cash}, 3M: {three_m}, Stock: {stock}", flush=True)
                break
    except Exception as e:
        print(f"  [SKIP] Westmetall failed: {e}", flush=True)

def fetch_comex_silver(data):
    print("Fetching COMEX Silver stocks...", flush=True)
    try:
        r = requests.get(
            "https://www.cmegroup.com/delivery_reports/Silver_stocks.xls",
            headers=HEADERS,
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        print(f"  [OK] Downloaded Silver_stocks.xls ({len(r.content)} bytes)", flush=True)
        # Note: CME often blocks cloud IPs; if downloaded, parse with pandas/xlrd if needed
    except Exception as e:
        print(f"  [SKIP] CME Silver failed (often blocks cloud IPs): {e}", flush=True)

def main():
    data = load_data()
    fetch_cftc_cot(data)
    fetch_westmetall_lme(data)
    fetch_comex_silver(data)

    data["lastUpdated"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    print("Saved data.json successfully.", flush=True)

if __name__ == "__main__":
    main()
