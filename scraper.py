import json, datetime, requests, pandas as pd
from bs4 import BeautifulSoup

# Load existing baseline or create fresh structure
DATA_FILE = "data.json"
try:
    with open(DATA_FILE, "r") as f:
        data = json.load(f)
except FileNotFoundError:
    data = {"copper": {}, "silver": {}}

# 1. Fetch CFTC Disaggregated COT (Copper & Silver)
try:
    cftc_url = (
        "https://publicreporting.cftc.gov/resource/kh3c-gbw2.json"
        "?$where=commodity_name in('COPPER','SILVER')"
        "&$order=report_date_as_yyyy_mm_dd DESC&$limit=10"
    )
    rows = requests.get(cftc_url, timeout=20).json()
    for metal, key in [("COPPER", "copper"), ("SILVER", "silver")]:
        match = next((r for r in rows if r.get("commodity_name") == metal), None)
        if match:
            net = int(match["m_money_positions_long_all"]) - int(match["m_money_positions_short_all"])
            data[key]["cftcManagedMoneyNet"] = net
            data[key]["cftcDate"] = match["report_date_as_yyyy_mm_dd"][:10]
except Exception as e:
    print("CFTC fetch error:", e)

# 2. Fetch COMEX Silver Registered & Eligible (CME .xls)
try:
    xls_url = "https://www.cmegroup.com/delivery_reports/Silver_stocks.xls"
    df = pd.read_excel(xls_url)
    # Locate TOTAL REGISTERED and TOTAL ELIGIBLE rows
    reg = df[df.iloc[:, 0].astype(str).str.contains("TOTAL REGISTERED", case=False, na=False)]
    elig = df[df.iloc[:, 0].astype(str).str.contains("TOTAL ELIGIBLE", case=False, na=False)]
    if not reg.empty and not elig.empty:
        data["silver"]["comexRegistered"] = round(float(reg.iloc[0, -1]) / 1e6, 2)
        data["silver"]["comexEligible"] = round(float(elig.iloc[0, -1]) / 1e6, 2)
except Exception as e:
    print("CME Silver fetch error:", e)

# 3. Scrape Westmetall LME Copper Stocks & Cash-to-3M Spread
try:
    html = requests.get("https://www.westmetall.com/en/markdaten.php", timeout=20).text
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table")
    if table:
        cols = [td.get_text(strip=True).replace(",", "") for td in table.find_all("tr")[1].find_all("td")]
        if len(cols) >= 4:
            cash, three_m, stock = float(cols[1]), float(cols[2]), int(cols[3])
            data["copper"]["lmePrevStocks"] = data["copper"].get("lmeStocks", stock)
            data["copper"]["lmeStocks"] = stock
            data["copper"]["lmeSpread"] = round(cash - three_m, 1)
except Exception as e:
    print("Westmetall fetch error:", e)

data["lastUpdated"] = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
with open(DATA_FILE, "w") as f:
    json.dump(data, f, indent=2)
print("Updated data.json successfully.")
