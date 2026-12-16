# Kimchi Board

[![test](https://github.com/0xjuno/kimchi-board/actions/workflows/test.yml/badge.svg)](https://github.com/0xjuno/kimchi-board/actions/workflows/test.yml) [![reporters](https://github.com/0xjuno/kimchi-board/actions/workflows/reporters.yml/badge.svg)](https://github.com/0xjuno/kimchi-board/actions/workflows/reporters.yml)

The kimchi premium on gno.land: how much more Bitcoin, Ether, XRP and Solana cost in Korean won on Upbit and Bithumb than abroad in dollars, split into the part that is the dollar itself and the part that is the coin. Reporter keys with their own sources send prices every 10 minutes; a realm takes the median of every field, confirms a round with three or more reports or with two that agree, benches a key that keeps being wrong, draws it all in gnoweb, and lets any other realm read the confirmed numbers.

| | |
|---|---|
| Board (mainnet) | not deployed yet; this line gets the gnoweb link when it is |
| Board (testnet) | https://onyx.testnets.gno.land/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchiboard/v13 |
| Kimchi Call (testnet) | https://onyx.testnets.gno.land/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchicall/v13 |
| Reporters' public logs | [GitHub Actions, workflow reporters](https://github.com/0xjuno/kimchi-board/actions/workflows/reporters.yml), one job per key |
| Demo video | https://youtu.be/QDH9bX611V4 (filmed on a local gnodev chain; a cut filmed on the live deployment follows) |

## Check it in a minute

1. Open the board. The top shows Bitcoin's premium, its change since the previous round, and the inputs it came from; the table has every coin and USDT.
2. Click the round number in the rules table (`:round/<id>`): every value each key sent, the median, any starred value, and the premium worked out from the medians.
3. Open `:reporters`: each key's sources and route, its last report, how often it was starred, the bench history, the admin and the change queue.
4. Open the [reporters workflow](https://github.com/0xjuno/kimchi-board/actions/workflows/reporters.yml): one job per key, and its log line for every report.
5. Open Kimchi Call: open a call from the table (gnoweb's action form signs it with your wallet); it is judged on a round that has already ended.
6. Run the tests: `gno test ./...` (41), or see the [test workflow](https://github.com/0xjuno/kimchi-board/actions/workflows/test.yml).

## Why this exists

Korean exchanges quote coins in won, and Korean residents cannot move money in and out freely, so won prices drift away from prices abroad. Traders, researchers and Korean crypto media watch that gap every day. It has two parts that are easy to mix up: the dollar itself costs more in Korea (USDT on Upbit sits above the bank rate), and the coin may cost more again on top of that. The board shows Bitcoin's premium with both parts under it, and the table shows each coin's own part next to the total.

On chain, a realm that wants this number usually has to trust whoever writes it. Kimchi Board writes the trust out: who reported, from which sources and through which route, what each key sent, which values were off the median, which rounds reached quorum, which keys were benched, and every pending change to the reporter set.

## What is on chain

| Path | Kind | What it does | Tests |
|---|---|---|---|
| `gno.land/p/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchi/v2` | pure package | integer math: 128-bit `MulDiv`, `Median`, `ImpliedKRW`, `PremiumPPM`, `KimchiPPM`, `DeviationPPM`, `Fresh`, `FormatFixed`, `FormatPPM`, `Sparkline` | 10 |
| `gno.land/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchiboard/v13` | realm | reporter set and change queue, `Submit`, medians, agreement and quorum, the bench, read functions, gnoweb pages with SVG cards and chart | 27 |
| `gno.land/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchicall/v13` | realm | Kimchi Call, a points-only game that reads the board: call higher or lower, judged on a round that has ended | 4 |

gnoweb pages of the board: `""` the overview (Bitcoin's premium with its change since the previous round and the inputs behind it, the split into the dollar and the coin, a table with USDT and every coin, how the last 48 rounds went, the chart, the rules, how to use it), `:asset/BTC` one coin's newest 48 confirmed rounds, `:round/<id>` every raw report of a recent round next to the median, values more than 2% off starred, benched keys marked, why a round is not confirmed yet, and the premium worked out from the medians so it can be checked by hand; the page also works every median out again in the VM as it is drawn and says whether it matches the stored round, `:reporters` the keys, their sources and routes, each key's last report, how often they were starred, whether they are benched, the admin and the change queue.

The package is the same `kimchi/v2` the first version used; the realms are `v13` on both networks, with the same code, because a published path on gno.land cannot change. The deployed packages leave out the `_test.gno` files, which keeps the storage deposit down; the tests are in this repository and run in CI. Testnet also keeps the earlier realms.

## How a round works

1. Each reporter key fetches won prices from Upbit and Bithumb (the venues being measured), a dollar price from its own exchange abroad, and a USD/KRW rate from its own source. It also reads Upbit and Bithumb through its own route, so a broken endpoint or parser hits one key, not all three:

   | Key | Dollar price | USD/KRW rate | Upbit and Bithumb read through |
   |---|---|---|---|
   | reporter-1 | Coinbase Exchange | ECB reference rate via frankfurter.dev | ticker (`/v1/ticker`) |
   | reporter-2 | Kraken | open.er-api.com | trade list (`/v1/trades/ticks`) |
   | reporter-3 | Bitstamp | fawazahmed0 currency-api on jsDelivr | order book middle (`/v1/orderbook`) |

2. It calls `Submit(payload)` once per round. The realm refuses the report unless the caller is an active registered reporter calling directly (`IsUserCall`), the observation stamp is within 120 seconds of block time, all four coins are present, the payload is at most 1,024 bytes, every value is a positive integer below 10^15, and the key has not already reported in this round.
3. The round id is block time divided by 600 seconds. After each report the realm takes the median of every field (rate, USDT price, and each coin's Upbit, Bithumb and dollar price) across the round's reports from active keys that are not benched, then computes the premiums from those medians. With three reports one wrong value cannot pull the median outside the other two.
4. A round is confirmed once those reports reach the quorum (2) and agree. With three or more reports the median settles disagreements. With two, the median is their midpoint, so the round waits for a third report unless every value of both is within 2% of the midpoint and the premiums each report implies on its own are within 0.5 percentage points of each other. The second check matters because small errors in a won price, a dollar price and the rate multiply. A confirmed round stays confirmed, and can still move until it ends.
5. When a round ends, in rounds with at least three used reports, each key's report is starred (a value more than 2% from the median) or clean. A key starred in 3 consecutive rounds is benched: its reports are still recorded and shown, marked on the round page, but left out of the medians and the quorum. A benched key is still judged in rounds that two agreeing reports confirmed, so with three keys in all it comes back after 3 consecutive clean rounds; re-adding a removed key also clears its bench, while a rename or new sources for an active key keep it. Every bench and return is kept on the reporters page with the round and the values, after the round's raw reports are gone. On testnet a drill key reports Bitcoin's dollar price 5% high on purpose; there is no drill key on mainnet.
6. Storage stays small and bounded, because every stored byte on gno.land locks a deposit. Only the round in progress is kept as a struct. When the next round starts, the finished round is folded into one line of integers (medians and premiums) and its reports into their original payload lines. The round in progress and the 12 finished rounds before it keep raw reports, and at most the newest 144 rounds are kept at all (`SetKeepRounds`, 12 to 144).
7. The read functions (`Premium`, `FinalPremium`, `PremiumAt`, `CoinPremiumAt`, `Prices`, `USDTPremium`, `LatestRound`) only return confirmed rounds, as plain values, never pointers into the board's state.

## The admin, limited

- Adding a reporter, renaming one, or lowering the quorum waits one hour in a public queue shown on `:reporters`. Anyone can apply a change once it is due (`ApplyChanges`), and every report applies due changes first. While the board has never accepted a report, changes apply at once, so it can be set up in one sitting.
- Removing a reporter and raising the quorum apply at once. A removal also drops any queued change for that key, and stops its report from counting in the round in progress if that round is not yet confirmed and has not ended. Whether a report counts is fixed when it is submitted or at that removal, so a confirmed or ended round is never moved by an admin action, not even when later reports arrive in it (`TestRemovalDoesNotRewriteAConfirmedRound`). A raise drops any queued lower quorum. A removal does hand the median of later rounds to the keys that remain, so it is logged as an event like every other admin action.
- The admin key moves in two steps: `ProposeAdmin(next)`, then `AcceptAdmin()` from `next`.

## The math

Every number is an `int64` with a fixed scale, never a float:

| Value | Unit |
|---|---|
| won prices | hundredths of a won |
| dollar prices | millionths of a dollar |
| USD/KRW rate | ten-thousandths of a won |
| premiums | parts per million (10,000 = 1%) |

`premium = won price / (dollar price x rate) - 1`. In these units the product of a dollar price and a rate fits `int64` only up to about $650,000 per coin at 1,400 won per dollar, so `MulDiv` holds it in 128 bits (`math/bits.Mul64` and `Div64`) and removes that ceiling. Premiums round toward zero. The dollar premium is the Upbit USDT price against the same median rate. The coin's own part (`CoinPremiumAt`) prices the dollar at the Upbit USDT price instead of the rate, so it leaves the dollar premium out.

## Use it from your realm

```go
package mygame

import (
	"time"

	"gno.land/p/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchi/v2"
	board "gno.land/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchiboard/v13"
)

// btcPremium returns BTC's kimchi premium on Upbit in ppm (10_000 = 1%)
// from the newest confirmed round that has ended, so no later report can
// change it, or panics if the board has nothing fresh.
func btcPremium() (int64, int64) {
	ppm, round, updated, ok := board.FinalPremium("BTC", "upbit")
	if !ok || !kimchi.Fresh(updated, time.Now().Unix(), 3*board.RoundSeconds) {
		panic("no fresh kimchi premium")
	}
	return ppm, round
}
```

`Premium` returns the newest confirmed round, which can still move until it ends; use it for display and `FinalPremium` when the value decides something.

Kimchi Call (`r/.../kimchicall/v13`) is the first realm that uses the board. `Open(asset, venue, up)` records a call that the premium will be higher or lower than in the round that just ended, judged on the round 3 after the current one, which starts 20 to 30 minutes later. Both rounds are read only after they have ended, so no later report can change either value; if the round that just ended has no confirmed premium, `Open` refuses. It refuses coins sent with the call, an unknown coin or exchange, a second open call on the same coin, and more than 3 open calls. A win is +1 point and a loss -1. Anyone can `Settle(id)` once the target round has ended, and every `Open` and `Settle` also settles up to 5 ended calls of anyone, oldest first. A target round that ended without quorum voids the call. Each coin and exchange has a button that opens the call in gnoweb's action form.

## Trust model and limits

Each attack or failure, the rule that stops it and the test that shows it: [SECURITY.md](SECURITY.md).


- Each key runs as its own job on GitHub's machines from `.github/workflows/reporters.yml` in this repository, so the code that sends the reports is the code you read here, and every report each key sent is in the job's log, which anyone signed in to GitHub can read. Each run starts the next one when it ends. The keys' sources and routes are independent; the keys are still held by one person (as repository secrets), and the admin key stays offline. Outside operators can join through the public queue.
- The three USD/KRW sources publish daily reference rates, not live quotes, so the dollar premium moves with USDT on Upbit during the day and with the rate once a day.
- Prices are last trades or the order book middle from public endpoints, not depth. A thin book can trade away from the rest of the market.
- If the reporters stop, the overview's green dot turns amber, a warning gives the time of the newest confirmed round, and Kimchi Call stops opening calls.

## Run it

Needs the gno toolchain (`gno`, `gnokey`, `gnodev`; CI tests the code with v1.9.0 and the standard library of the line mainnet runs; the reporters sign with gnokey) and Python 3 for the reporter, no API keys. `gno test` needs nothing else. To run the reporter against your own chain, create gnokey keys `kbrep1`, `kbrep2`, `kbrep3` and `kbplayer` with one password, put it in a file named by `KB_PW_FILE`, set `admin` in `r/kimchiboard/admin.gno` to your own address, and register the keys with `AddReporter` before the first report.

```sh
gno test ./...                       # 41 tests
gnodev local ./p/kimchi ./r/kimchiboard ./r/kimchicall
python3 reporter/sources.py          # fetch every source and route once and print it
KB_REALM=gno.land/r/<your address>/kimchiboard/v13 python3 reporter/loop.py --net local --once
```

`reporter/reporter.py` signs with `gnokey` and appends every attempt to `evidence/reports-<net>.jsonl`. `reporter/chain_evidence.py <net> <board path> --readme` writes the section below from the network's tx-indexer, not from that log.

On a full history (144 rounds of 3 reports, built by `TestFullHistoryRenders`), the `TestGasProbe*` tests each render one page or send one report; `gno test -v` printed about 251M gas for the overview, 297M for a coin page, 357M for the reporters page, 42M for a round page and 11M for the first report of a new round (`evidence/gno-test-v.txt`). On testnet a report has used between 15M and 30M gas, more than in the test VM because of storage writes, and it grew with the history: on 12-15 a fixed 30M limit ran out at round 2995540 and reports failed for about three hours. Since then each reporter simulates its report and sends it with the measured gas plus 40%, and once more with twice the gas if it still runs out: a report costs more when another key's report lands in the round first (on 12-15 one was simulated at 13.5M and used 15.9M).

## On-chain evidence

<!-- chain:mainnet:start -->
Mainnet: not deployed yet.
<!-- chain:mainnet:end -->

<!-- chain:testnet:start -->
Counted from the testnet tx-indexer by `reporter/chain_evidence.py` (successful transactions only).

| | |
|---|---|
| Board | https://onyx.testnets.gno.land/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchiboard/v13 |
| Reports accepted | 8 (drill 2, reporter-1 2, reporter-2 2, reporter-3 2) |
| Blocks | 1896654 to 1896815 |
| Kimchi Call | 0 calls opened, 0 settle transactions, 0 players |

Newest reports:

| Block | Key | Transaction |
|--:|---|---|
| 1896655 | reporter-2 | [PrStMOHQ78iW...](https://gnoscan.io/transactions/details?txhash=PrStMOHQ78iWXrPAl%2F%2FzSceG1%2FasX%2Fumnc41SFrdxqI%3D&chainId=onyx-1) |
| 1896814 | drill | [IblPJfDwZBMQ...](https://gnoscan.io/transactions/details?txhash=IblPJfDwZBMQsq8zvU%2Fw3SgVJN2OnY2qt%2BbI2uMJ7qI%3D&chainId=onyx-1) |
| 1896814 | reporter-3 | [+U8H6QtcEN1q...](https://gnoscan.io/transactions/details?txhash=%2BU8H6QtcEN1q3V2dwAP9pq8CWdRir0M3mtsSxoSr3hM%3D&chainId=onyx-1) |
| 1896814 | reporter-1 | [2RgsB4t1uwbk...](https://gnoscan.io/transactions/details?txhash=2RgsB4t1uwbkHRHVf%2Bwda4QMXpaZNaOM8uRSfzEGFfg%3D&chainId=onyx-1) |
| 1896815 | reporter-2 | [L01/PwjP5vFP...](https://gnoscan.io/transactions/details?txhash=L01%2FPwjP5vFPfZkQLdp0zQgEw%2BUOkJX9E%2FTJ71WfcHE%3D&chainId=onyx-1) |
<!-- chain:testnet:end -->

The earlier testnet realms stay on testnet: `kimchiboard/v2` from the first submission, `kimchiboard/v3` where the drill key was first benched (round 2995492), `v4` and `v6` to `v12`; `v5` was refused at enable because it named a local variable `cur`, which the current gno line reserves. `reporter/chain_evidence.py testnet <path>` counts any of them.

## Tests

| Test | Shows |
|---|---|
| `TestMulDiv`, `TestImpliedKRW` | a product past the `int64` ceiling stays exact, refusal of zero and overflow |
| `TestPremiumPPM`, `TestKimchiPPM` | +2.00% and -2.00% on hand-computed prices, rounding toward zero |
| `TestMedian` | odd and even counts, overflow-safe midpoint, input left unchanged, one outlier of three ignored |
| `TestDeviationPPM`, `TestFresh` | the 2% star and the staleness window, including stamps 2^63 seconds away |
| `TestFormatFixed`, `TestFormatPPM`, `TestSparkline` | display formatting, including the minimum `int64` |
| `TestOnlyAdminManagesReporters` | outsiders cannot add reporters, change the quorum or the history length |
| `TestRoundLifecycle` | unregistered key refused, one report not readable, double report refused, quorum confirms, a wild third report is ignored by the median, the coin's own part, the round page stars the wild value |
| `TestStaleAndBadPayloads` | stale stamp, missing coin, negative price, unknown coin, missing fields |
| `TestRemovedReporterCannotReport` | removal is immediate; re-adding waits in the public queue for an hour, then applies |
| `TestAdminLimits` | lowering the quorum waits, raising is immediate, a cancelled change never applies, the admin role moves only to the proposed address |
| `TestRenderPages` | overview, coin, reporters and unknown pages render, starred count shows |
| `TestRawWindowKeepsSummaries` | after 12 rounds a round drops its raw reports but keeps its count and premiums |
| `TestChartStaysSmallOnWildValues` | an absurd premium still draws with a few gridlines |
| `TestQuorumRaiseKeepsConfirmedRounds` | raising the quorum does not unconfirm a round |
| `TestFullHistoryRenders` | 150 rounds of 3 reports: history capped at 144, every page renders |
| `TestGasProbeHome`, `...Asset`, `...Reporters`, `...Round`, `...Submit` | one page each, and the first report of a new round, on that full history, for the gas figures above |
| `TestTwoReportsMustAgree` | two reports 5% apart do not confirm; a third settles it at the honest median |
| `TestBenchAndRestore` | a drill key 5% off for 3 rounds is benched and left out (4 reports, 3 used), and comes back after 3 clean rounds |
| `TestPremiumsMustAgree` | two reports whose fields are each within 2% but whose premiums are 6 points apart do not confirm |
| `TestOrderDoesNotMatter` | the same three reports in another order give the same medians and premium; the wild value never becomes the median; the round page works the premium out from the medians |
| `TestBenchedKeyComesBackWithThreeKeys` | with three keys in all, a benched key is judged against the two agreeing reports and comes back after three clean rounds |
| `TestRemovalDoesNotRewriteAConfirmedRound` | removing a key does not move a round that is already confirmed |
| `TestReportsMustComeFromTheKeyItself` | a realm calling `Submit` on a key's behalf is refused |
| `TestBenchHistoryIsKept` | the reporters page lists bench and return events |
| `TestRoundPageRechecksItself` | the round page works the medians and premiums out again from the raw reports and says they match; a stored median that no longer follows from the reports is caught |
| `TestOverviewCountsFromTheFirstReport` | the overview never counts rounds from before the first report as rounds with no report |
| `TestPagesListKeysByName` | the round and reporters pages list keys by name, whatever order the reports arrived in |
| `TestRemoveDropsQueuedChanges` | a queued rename cannot revive a removed key, a raise drops a queued lower quorum, a removed key's report stops counting in the round in progress |
| `TestCallLifecycle` | no call before a confirmed round, unknown coin or exchange refused, no second call on the same coin, coins refused, settle refused until the target round ends, won +1 and lost -1 |
| `TestStaleBoardAndVoid` | no call, and no call links on the page, when the round that just ended is unconfirmed; void when the target round ends without quorum |
| `TestMaxOpenAndAutoSettle` | at most 3 open calls; ended calls settle on the next `Open` |
| `TestSweepSettlesAnyonesEndedCalls` | another player's `Open` settles an ended call its owner left open |

## License

MIT, see `LICENSE`.
