"""Price sources for Kimchi Board reporters. Standard library only, no API keys.

Every function returns integers in the board's units:
  won prices      hundredths of a won      (KRW_SCALE = 100)
  dollar prices   millionths of a dollar   (USD_SCALE = 1_000_000)
  USD/KRW rates   ten-thousandths of a won (FX_SCALE  = 10_000)
Decimal strings from the APIs are converted with Decimal, never float.
"""
import json
import urllib.request
from decimal import Decimal, ROUND_HALF_EVEN

KRW_SCALE = 100
USD_SCALE = 1_000_000
FX_SCALE = 10_000
ASSETS = ["BTC", "ETH", "XRP", "SOL"]
UA = {"User-Agent": "kimchi-board-reporter/1.0", "Accept": "application/json"}


def get(url, timeout=15):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def scaled(x, scale):
    return int((Decimal(str(x)) * scale).to_integral_value(ROUND_HALF_EVEN))


# --- Korean venues: won prices -------------------------------------------

def upbit_krw(symbols):
    """Last trade price on Upbit for KRW-<sym>. Returns {sym: krw_e2}."""
    markets = ",".join("KRW-" + s for s in symbols)
    rows = get("https://api.upbit.com/v1/ticker?markets=" + markets)
    return {r["market"][4:]: scaled(r["trade_price"], KRW_SCALE) for r in rows}


def bithumb_krw(symbols):
    """Last trade price on Bithumb for KRW-<sym>. Returns {sym: krw_e2}."""
    markets = ",".join("KRW-" + s for s in symbols)
    rows = get("https://api.bithumb.com/v1/ticker?markets=" + markets)
    return {r["market"][4:]: scaled(r["trade_price"], KRW_SCALE) for r in rows}


# --- dollar prices abroad -------------------------------------------------

def coinbase_usd(symbols):
    out = {}
    for s in symbols:
        r = get("https://api.exchange.coinbase.com/products/%s-USD/ticker" % s)
        out[s] = scaled(r["price"], USD_SCALE)
    return out


# request name -> the name Kraken uses in its answer
KRAKEN_PAIRS = {
    "BTC": ("XBTUSD", "XXBTZUSD"),
    "ETH": ("ETHUSD", "XETHZUSD"),
    "XRP": ("XRPUSD", "XXRPZUSD"),
    "SOL": ("SOLUSD", "SOLUSD"),
}


def kraken_usd(symbols):
    pairs = ",".join(KRAKEN_PAIRS[s][0] for s in symbols)
    res = get("https://api.kraken.com/0/public/Ticker?pair=" + pairs)
    if res.get("error"):
        raise RuntimeError("kraken: %s" % res["error"])
    # "c" is the last trade [price, volume]
    return {s: scaled(res["result"][KRAKEN_PAIRS[s][1]]["c"][0], USD_SCALE) for s in symbols}


def bitstamp_usd(symbols):
    out = {}
    for s in symbols:
        r = get("https://www.bitstamp.net/api/v2/ticker/%susd/" % s.lower())
        out[s] = scaled(r["last"], USD_SCALE)
    return out


# --- USD/KRW reference rates ----------------------------------------------

def fx_frankfurter():
    """European Central Bank reference rate via Frankfurter (daily)."""
    r = get("https://api.frankfurter.dev/v1/latest?base=USD&symbols=KRW")
    return scaled(r["rates"]["KRW"], FX_SCALE), "ECB via frankfurter.dev, " + r["date"]


def fx_open_er():
    """open.er-api.com free tier (daily)."""
    r = get("https://open.er-api.com/v6/latest/USD")
    return scaled(r["rates"]["KRW"], FX_SCALE), "open.er-api.com, " + r.get("time_last_update_utc", "")


def fx_currency_api():
    """fawazahmed0 currency-api on jsDelivr (daily)."""
    r = get("https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.json")
    return scaled(r["usd"]["krw"], FX_SCALE), "currency-api, " + r["date"]


USD_SOURCES = {"coinbase": coinbase_usd, "kraken": kraken_usd, "bitstamp": bitstamp_usd}
FX_SOURCES = {"frankfurter": fx_frankfurter, "open-er": fx_open_er, "currency-api": fx_currency_api}


if __name__ == "__main__":
    # probe every source once and print what it returns
    print("upbit", upbit_krw(ASSETS + ["USDT"]))
    print("bithumb", bithumb_krw(ASSETS))
    for name, f in USD_SOURCES.items():
        print(name, f(ASSETS))
    for name, f in FX_SOURCES.items():
        print(name, f())
