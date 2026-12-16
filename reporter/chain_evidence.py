"""Count Kimchi Board activity straight from a gno.land tx-indexer, not from our own logs.

  python3 reporter/chain_evidence.py <testnet|mainnet> <board realm path> [--readme]

It asks the network's tx-indexer (GraphQL) for every transaction that called
the board's Submit and Kimchi Call's Open and Settle, and prints per-key counts,
the first and last block, and the newest transaction hashes. With --readme it
writes that summary between the markers <!-- chain:<net>:start --> and
<!-- chain:<net>:end --> in README.md. Standard library only.
"""
import collections
import json
import os
import sys
import urllib.parse
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEXER = {
    "testnet": "https://indexer.onyx.testnets.gno.land/graphql/query",
    "mainnet": "https://indexer.gno.land/graphql/query",
}
EXPLORER = {
    "testnet": "https://gnoscan.io/transactions/details?txhash=%s&chainId=onyx-1",
    "mainnet": "https://gnoscan.io/transactions/details?txhash=%s",
}
GNOWEB = {"testnet": "https://onyx.testnets.gno.land", "mainnet": "https://gno.land"}


# the mainnet indexer times out on a query over all blocks; start where Kimchi Board was deployed
# (KB_FROM_HEIGHT overrides)
FROM = {"testnet": 0, "mainnet": 2323500}


def since(net):
    return int(os.environ.get("KB_FROM_HEIGHT", FROM[net]))


def query(net, q):
    req = urllib.request.Request(INDEXER[net], data=json.dumps({"query": q}).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "kimchi-board-evidence/1.0"})
    with urllib.request.urlopen(req, timeout=90) as r:
        d = json.load(r)
    if d.get("errors"):
        raise SystemExit("indexer: %s" % json.dumps(d["errors"])[:500])
    return d["data"]


def calls(net, pkg, func):
    q = """{ getTransactions(where: {success: {eq: true}, block_height: {gt: %d}, messages: {value: {MsgCall: {pkg_path: {eq: "%s"}, func: {eq: "%s"}}}}}) {
      hash block_height messages { value { ... on MsgCall { caller pkg_path func } } } } }""" % (since(net), pkg, func)
    out = []
    for t in query(net, q)["getTransactions"] or []:
        # the server-side filter is loose, so every message is checked here
        for m in t["messages"]:
            v = m.get("value") or {}
            if v.get("pkg_path") == pkg and v.get("func") == func:
                out.append({"hash": t["hash"], "height": t["block_height"], "caller": v.get("caller", "")})
                break
    out.sort(key=lambda r: r["height"])
    return out


def names(net, board):
    """Reporter names from the board's reporters page source of truth: the AddReporter calls."""
    q = """{ getTransactions(where: {success: {eq: true}, block_height: {gt: %d}, messages: {value: {MsgCall: {pkg_path: {eq: "%s"}, func: {eq: "AddReporter"}}}}}) {
      messages { value { ... on MsgCall { pkg_path func args } } } } }""" % (since(net), board)
    m = {}
    for t in query(net, q)["getTransactions"] or []:
        for msg in t["messages"]:
            v = msg.get("value") or {}
            a = v.get("args") or []
            if v.get("pkg_path") == board and v.get("func") == "AddReporter" and len(a) >= 2:
                m[a[0]] = a[1]
    return m


def main():
    net, board = sys.argv[1], sys.argv[2]
    call = board.replace("/kimchiboard/", "/kimchicall/")
    subs = calls(net, board, "Submit")
    opens = calls(net, call, "Open")
    settles = calls(net, call, "Settle")
    who = names(net, board)
    per = collections.Counter(who.get(r["caller"], r["caller"][:10]) for r in subs)
    lines = [
        "<!-- chain:%s:start -->" % net,
        "Counted from the %s tx-indexer by `reporter/chain_evidence.py` (successful transactions only)." % net,
        "",
        "| | |",
        "|---|---|",
        "| Board | %s/%s |" % (GNOWEB[net], board.replace("gno.land/", "")),
        "| Reports accepted | %d (%s) |" % (len(subs), ", ".join("%s %d" % kv for kv in sorted(per.items()))),
        "| Blocks | %s to %s |" % ((subs[0]["height"], subs[-1]["height"]) if subs else ("none", "none")),
        "| Kimchi Call | %d calls opened, %d settle transactions, %d players |" % (len(opens), len(settles), len({r["caller"] for r in opens})),
    ]
    if subs:
        lines += ["", "Newest reports:", "", "| Block | Key | Transaction |", "|--:|---|---|"]
        for r in subs[-5:]:
            lines.append("| %d | %s | [%s](%s) |" % (r["height"], who.get(r["caller"], r["caller"]), r["hash"][:12] + "...",
                                                   EXPLORER[net] % urllib.parse.quote(r["hash"], safe="")))
    lines.append("<!-- chain:%s:end -->" % net)
    text = "\n".join(lines)
    print(text)
    if "--readme" in sys.argv:
        path = os.path.join(REPO, "README.md")
        doc = open(path, encoding="utf-8").read()
        a, b = doc.find("<!-- chain:%s:start -->" % net), doc.find("<!-- chain:%s:end -->" % net)
        if a < 0 or b < 0:
            raise SystemExit("markers for %s not found in README.md" % net)
        doc = doc[:a] + text + doc[b + len("<!-- chain:%s:end -->" % net):]
        open(path, "w", encoding="utf-8", newline="\n").write(doc)


if __name__ == "__main__":
    main()
