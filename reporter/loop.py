"""Run the three reporters once per board round.

  python3 loop.py --net testnet [--rounds N] [--once]

Each reporter key keeps its own sources (REPORTERS below). The loop wakes a
little after each round starts so block time and the observation stamp land
in the same round, then runs the reporters one after another.
"""
import argparse
import subprocess
import sys
import time
import os

ROUND = 600
OFFSET = int(os.environ.get("KB_OFFSET", "60"))  # seconds after the round starts
HERE = os.path.dirname(os.path.abspath(__file__))
# key, dollar source, USD/KRW source, route into Upbit and Bithumb
REPORTERS = [
    ("kbrep1", "coinbase", "frankfurter", "ticker"),
    ("kbrep2", "kraken", "open-er", "trades"),
    ("kbrep3", "bitstamp", "currency-api", "book"),
]


def bump_local_block():
    """gnodev only makes a block when a transaction arrives, so an idle local
    chain keeps an old block time and the board refuses reports as stale.
    A 1ugnot self-transfer produces a fresh block first. Local only."""
    pw = open(os.environ["KB_PW_FILE"]).read().strip()
    cmd = [os.environ.get("GNOKEY", "gnokey"), "maketx", "send", "-send", "1ugnot", "-to",
           "g1w5l73muezfjy22sg76j7vgq5xrl6z8eqj70p3p", "-gas-fee", "4000ugnot", "-gas-wanted", "2000000",
           "-chainid", "dev", "-remote", "http://127.0.0.1:26657", "-broadcast", "-insecure-password-stdin"]
    if os.environ.get("GNOHOME"):
        cmd += ["-home", os.environ["GNOHOME"]]
    subprocess.run(cmd + ["kbplayer"], input=pw + "\n", capture_output=True, text=True, timeout=60)


def run_round(net, extra, keys, drill):
    if net == "local":
        bump_local_block()
    plan = [r for r in REPORTERS if not keys or r[0] in keys]
    if drill:
        # a drill key: BTC's dollar price reported too high on purpose
        plan.append((drill[0], "coinbase", "frankfurter", "ticker"))
    for key, usd, fx, won in plan:
        cmd = [sys.executable, os.path.join(HERE, "reporter.py"), "--key", key,
               "--usd", usd, "--fx", fx, "--won", won, "--net", net] + extra
        if drill and key == drill[0]:
            cmd += ["--drill-btc-usd-pct", str(drill[1])]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            print(p.stdout.strip() or p.stderr.strip()[-300:], flush=True)
        except subprocess.TimeoutExpired:
            print('{"key": "%s", "ok": false, "error": "timeout"}' % key, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--net", default="local")
    ap.add_argument("--rounds", type=int, default=0, help="0 = forever")
    ap.add_argument("--once", action="store_true", help="run one round now, no waiting")
    ap.add_argument("--gas-wanted", default="")
    ap.add_argument("--keys", default="", help="comma separated subset of the reporter keys")
    ap.add_argument("--drill", default="", help="KEY:PCT, a drill key reporting BTC's dollar price PCT percent high (test networks only)")
    a = ap.parse_args()
    keys = [k for k in a.keys.split(",") if k]
    drill = None
    if a.drill:
        k, pct = a.drill.split(":")
        drill = (k, int(pct))
    extra = ["--gas-wanted", a.gas_wanted] if a.gas_wanted else []
    if a.once:
        run_round(a.net, extra, keys, drill)
        return
    n = 0
    while a.rounds == 0 or n < a.rounds:
        now = time.time()
        start = (int(now) // ROUND) * ROUND + OFFSET
        if start <= now:
            start += ROUND
        time.sleep(start - now)
        print("== round %d at %s" % (int(start) // ROUND, time.strftime("%H:%M:%S", time.gmtime())), flush=True)
        run_round(a.net, extra, keys, drill)
        n += 1


if __name__ == "__main__":
    main()
