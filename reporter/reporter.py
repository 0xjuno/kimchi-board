"""One Kimchi Board reporter: fetch prices, build the payload, sign and send it.

  python3 reporter.py --key kbrep1 --usd coinbase --fx frankfurter --net testnet

Each reporter key uses its own dollar source and its own USD/KRW source;
Upbit and Bithumb are the same for all (they are the venues being measured).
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
REALM = "gno.land/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchiboard/v2"
NETS = {
    "local": ("dev", "http://127.0.0.1:26657"),
    "testnet": ("onyx-1", "https://rpc.onyx.testnets.gno.land:443"),
    "mainnet": ("gnoland-1", "https://rpc.gno.land:443"),
}
GNOKEY = os.environ.get("GNOKEY", "gnokey")
GNOHOME = os.environ.get("GNOHOME", "")
PW_FILE = os.environ.get("KB_PW_FILE", "")


def observe(usd_name, fx_name):
    """Fetch one observation. Returns (payload, details)."""
    t = int(time.time())
    up = sources.upbit_krw(sources.ASSETS + ["USDT"])
    bt = sources.bithumb_krw(sources.ASSETS)
    usd = sources.USD_SOURCES[usd_name](sources.ASSETS)
    fx, fx_note = sources.FX_SOURCES[fx_name]()
    parts = ["t=%d" % t, "fx=%d" % fx, "usdt=%d" % up["USDT"]]
    for s in sources.ASSETS:
        parts.append("%s=%d,%d,%d" % (s, up[s], bt[s], usd[s]))
    details = {"t": t, "fx": fx, "fx_source": fx_note, "usd_source": usd_name,
               "upbit": up, "bithumb": bt, "usd": usd}
    return ";".join(parts), details


def send(key, net, payload, gas_wanted, gas_fee):
    chain, rpc = NETS[net]
    cmd = [GNOKEY, "maketx", "call", "-pkgpath", REALM, "-func", "Submit", "-args", payload,
           "-gas-fee", "%dugnot" % gas_fee, "-gas-wanted", str(gas_wanted),
           "-chainid", chain, "-remote", rpc, "-broadcast", "-insecure-password-stdin"]
    if GNOHOME:
        cmd += ["-home", GNOHOME]
    cmd.append(key)
    with open(PW_FILE) as f:
        pw = f.read().strip()
    p = subprocess.run(cmd, input=pw + "\n", capture_output=True, text=True, timeout=120)
    out = p.stdout + p.stderr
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
    ap.add_argument("--net", choices=sorted(NETS), default="local")
    ap.add_argument("--gas-wanted", type=int, default=25_000_000)
    ap.add_argument("--gas-fee", type=int, default=0, help="ugnot; default 1.1 ugnot per 1000 gas wanted (gas price 1ugnot per 1000 gas)")
    ap.add_argument("--dry", action="store_true", help="print the payload, send nothing")
    a = ap.parse_args()
    fee = a.gas_fee or a.gas_wanted * 11 // 10_000
    payload, details = observe(a.usd, a.fx)
    if a.dry:
        print(payload)
        return 0
    res = send(a.key, a.net, payload, a.gas_wanted, fee)
    rec = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "net": a.net, "key": a.key,
           "payload": payload, "details": details, **res}
    os.makedirs(os.path.join(REPO, "evidence"), exist_ok=True)
    with open(os.path.join(REPO, "evidence", "reports-%s.jsonl" % a.net), "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(json.dumps({k: rec[k] for k in rec if k in ("at", "key", "ok", "round", "height", "gas_used", "tx", "error")}))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
