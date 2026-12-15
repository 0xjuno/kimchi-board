"""One Kimchi Board reporter: fetch prices, build the payload, sign and send it.

  python3 reporter.py --key kbrep1 --won ticker --usd coinbase --fx frankfurter --net testnet

Each reporter key uses its own dollar source, its own USD/KRW source, and its
own route into Upbit and Bithumb (ticker, trade list or order book middle;
the exchanges themselves are the venues being measured). KB_REALM picks the
board realm path. --drill-btc-usd-pct makes a drill key that reports BTC's
dollar price that many percent too high on purpose, to show the median and
the bench at work; it is for test networks only.
Every attempt is appended to evidence/reports-<net>.jsonl with the payload,
the result and the transaction hash, so the README tables are generated
from the log rather than typed by hand.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sources  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REALM = os.environ.get("KB_REALM", "gno.land/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchiboard/v2")
NETS = {
    "local": ("dev", "http://127.0.0.1:26657"),
    "testnet": ("onyx-1", "https://rpc.onyx.testnets.gno.land:443"),
    "mainnet": ("gnoland-1", "https://rpc.gno.land:443"),
}
GNOKEY = os.environ.get("GNOKEY", "gnokey")
GNOHOME = os.environ.get("GNOHOME", "")
PW_FILE = os.environ.get("KB_PW_FILE", "")


def observe(usd_name, fx_name, won_route="ticker", drill_pct=0):
    """Fetch one observation. Returns (payload, details)."""
    t = int(time.time())
    up_f, bt_f = sources.WON_ROUTES[won_route]
    up = up_f(sources.ASSETS + ["USDT"])
    bt = bt_f(sources.ASSETS)
    usd = sources.USD_SOURCES[usd_name](sources.ASSETS)
    if drill_pct:
        usd["BTC"] = usd["BTC"] * (100 + drill_pct) // 100
    fx, fx_note = sources.FX_SOURCES[fx_name]()
    parts = ["t=%d" % t, "fx=%d" % fx, "usdt=%d" % up["USDT"]]
    for s in sources.ASSETS:
        parts.append("%s=%d,%d,%d" % (s, up[s], bt[s], usd[s]))
    details = {"t": t, "fx": fx, "fx_source": fx_note, "usd_source": usd_name, "won_route": won_route,
               "drill_btc_usd_pct": drill_pct,
               "upbit": up, "bithumb": bt, "usd": usd}
    return ";".join(parts), details


def gnokey_call(key, net, payload, gas_wanted, gas_fee, mode):
    chain, rpc = NETS[net]
    cmd = [GNOKEY, "maketx", "call", "-pkgpath", REALM, "-func", "Submit", "-args", payload,
           "-gas-fee", "%dugnot" % gas_fee, "-gas-wanted", str(gas_wanted),
           "-chainid", chain, "-remote", rpc, mode, "-insecure-password-stdin"]
    if mode == "-simulate":
        cmd[cmd.index("-simulate") + 1:cmd.index("-simulate") + 1] = ["only"]
    if GNOHOME:
        cmd += ["-home", GNOHOME]
    cmd.append(key)
    with open(PW_FILE) as f:
        pw = f.read().strip()
    # the key store is a single-writer database: if another gnokey holds it
    # (a second loop on another network), wait and try again
    for attempt in range(6):
        p = subprocess.run(cmd, input=pw + "\n", capture_output=True, text=True, timeout=120)
        out = p.stdout + p.stderr
        if "error initializing DB" not in out:
            break
        time.sleep(4 + 3 * attempt)
    return out


def send(key, net, payload, gas_cap, gas_fee):
    """Simulate first and send with the measured gas plus 40%, so a report never runs out of gas as the
    board's history grows, and the fee (gas wanted x price) is only what it needs. gas_cap bounds it.
    The simulation sees the round as it is now; when another key's report lands first, the same report
    costs more (12-15 on testnet: simulated 13.5M, used 15.9M). If it still runs out, it is sent once
    more with twice the gas it used."""
    sim = gnokey_call(key, net, payload, gas_cap, gas_cap * 11 // 10_000, "-simulate")
    m = re.search(r"^GAS USED:[ \t]*(\d+)", sim, re.M)
    wanted = min(gas_cap, int(int(m.group(1)) * 1.4) + 1_000_000) if m else gas_cap
    out = gnokey_call(key, net, payload, wanted, wanted * 11 // 10_000, "-broadcast")
    m = re.search(r"gas used \((\d+)\) exceeds tx's gas wanted", out)
    if "OK!" not in out and m and wanted < gas_cap:
        wanted = min(gas_cap, int(m.group(1)) * 2)
        out = gnokey_call(key, net, payload, wanted, wanted * 11 // 10_000, "-broadcast")
    res = {"ok": "OK!" in out}
    for name, pat in [("round", r"^\((\d+) int64\)"), ("gas_used", r"^GAS USED:[ \t]*(\d+)"),
                      ("height", r"^HEIGHT:[ \t]*(\d+)"), ("tx", r"^TX HASH:[ \t]*(\S+)")]:
        m = re.search(pat, out, re.M)
        if m:
            res[name] = int(m.group(1)) if name != "tx" else m.group(1)
    if not res["ok"]:
        # keep the first "Data:" line (the realm's panic message), not the stack
        m = re.search(r"^Data: (.*)$", out, re.M) or re.search(r"(panic: .*|.*Error.*)", out)
        res["error"] = (m.group(1) if m else out.strip()[:300])[:300]
        res.pop("tx", None)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", required=True)
    ap.add_argument("--usd", choices=sorted(sources.USD_SOURCES), required=True)
    ap.add_argument("--fx", choices=sorted(sources.FX_SOURCES), required=True)
    ap.add_argument("--won", choices=sorted(sources.WON_ROUTES), default="ticker")
    ap.add_argument("--drill-btc-usd-pct", type=int, default=0)
    ap.add_argument("--net", choices=sorted(NETS), default="local")
    ap.add_argument("--gas-wanted", type=int, default=90_000_000, help="upper bound; each report is simulated and sent with what it needs plus 40%")
    ap.add_argument("--gas-fee", type=int, default=0, help="ugnot; default 1.1 ugnot per 1000 gas wanted (gas price 1ugnot per 1000 gas)")
    ap.add_argument("--dry", action="store_true", help="print the payload, send nothing")
    a = ap.parse_args()
    fee = a.gas_fee or a.gas_wanted * 11 // 10_000
    if a.drill_btc_usd_pct and a.net == "mainnet":
        ap.error("drill reports are for test networks only")
    payload, details = observe(a.usd, a.fx, a.won, a.drill_btc_usd_pct)
    if a.dry:
        print(payload)
        return 0
    res = send(a.key, a.net, payload, a.gas_wanted, fee)
    rec = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "net": a.net, "realm": REALM, "key": a.key,
           "payload": payload, "details": details, **res}
    os.makedirs(os.path.join(REPO, "evidence"), exist_ok=True)
    with open(os.path.join(REPO, "evidence", "reports-%s.jsonl" % a.net), "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(json.dumps({k: rec[k] for k in rec if k in ("at", "key", "ok", "round", "height", "gas_used", "tx", "error")}))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
