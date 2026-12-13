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
OFFSET = 60  # seconds after the round starts
HERE = os.path.dirname(os.path.abspath(__file__))
REPORTERS = [
    ("kbrep1", "coinbase", "frankfurter"),
    ("kbrep2", "kraken", "open-er"),
    ("kbrep3", "bitstamp", "currency-api"),
]


def run_round(net, extra):
    for key, usd, fx in REPORTERS:
        cmd = [sys.executable, os.path.join(HERE, "reporter.py"), "--key", key,
               "--usd", usd, "--fx", fx, "--net", net] + extra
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
    a = ap.parse_args()
    extra = ["--gas-wanted", a.gas_wanted] if a.gas_wanted else []
    if a.once:
        run_round(a.net, extra)
        return
    n = 0
    while a.rounds == 0 or n < a.rounds:
        now = time.time()
        start = (int(now) // ROUND) * ROUND + OFFSET
        if start <= now:
            start += ROUND
        time.sleep(start - now)
        print("== round %d at %s" % (int(start) // ROUND, time.strftime("%H:%M:%S", time.gmtime())), flush=True)
        run_round(a.net, extra)
        n += 1


if __name__ == "__main__":
    main()
