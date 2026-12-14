# Kimchi Board

The kimchi premium on gno.land: how much more Bitcoin, Ether, XRP and Solana cost in Korean won on Upbit and Bithumb than abroad in dollars. Three reporter keys fetch the prices from their own sources, a realm takes the median of every field, confirms a round once two keys have reported in it, draws the history in gnoweb, and lets any other realm read the confirmed numbers.

| | |
|---|---|
| Board (testnet) | https://onyx.testnets.gno.land/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchiboard/v2 |
| Board (mainnet) | not deployed yet; this line gets the gnoweb link when it is |
| Demo video | https://youtu.be/QDH9bX611V4 (filmed on a local gnodev chain; a testnet and mainnet cut follows) |
| Reference consumer | Kimchi Call, a points-only game judged on ended rounds |

## Why this exists

Korean exchanges quote coins in won, and Korean residents cannot move money in and out freely, so won prices drift away from prices abroad. Traders, researchers and Korean crypto media watch that gap every day. It has two parts that are easy to mix up: the dollar itself costs more in Korea (USDT on Upbit sits above the bank rate), and the coin may cost more again on top of that. The overview shows both for the newest round, and each coin's page shows the total and the dollar premium for its newest 48 confirmed rounds.

Without a board like this, a realm that wants the number has to trust a single key that writes it. Kimchi Board makes the trust explicit: who reported, from which sources, what each key sent, which values were more than 2% from the median, and which rounds reached quorum.

## What is on chain

| Path | Kind | What it does | Tests |
|---|---|---|---|
| `gno.land/p/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchi/v2` | pure package | integer math: 128-bit `MulDiv`, `Median`, `ImpliedKRW`, `PremiumPPM`, `KimchiPPM`, `DeviationPPM`, `Fresh`, `FormatFixed`, `FormatPPM`, `Sparkline` | 10 |
| `gno.land/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchiboard/v2` | realm | reporter set, `Submit`, round medians and quorum, read functions, gnoweb pages and SVG chart | 13 |
| `gno.land/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchicall/v2` | realm | Kimchi Call: imports the board and the package, opens calls only on a fresh board, takes its base from the round that just ended, judges a call only after its target round has ended, scores wins minus losses | 4 |

gnoweb pages of the board: `""` overview with table and chart, `:asset/BTC` history of one coin, `:round/<id>` every raw report of a recent round next to the median, with values more than 2% from it starred, `:reporters` the keys, their sources and how often they were starred.

## How a round works

1. Each reporter key fetches won prices from Upbit and Bithumb (the venues being measured), a dollar price from its own exchange abroad, and a USD/KRW rate from its own source:

   | Key | Dollar price | USD/KRW rate |
   |---|---|---|
   | reporter-1 | Coinbase Exchange | ECB reference rate via frankfurter.dev |
   | reporter-2 | Kraken | open.er-api.com |
   | reporter-3 | Bitstamp | fawazahmed0 currency-api on jsDelivr |

2. It calls `Submit(payload)` once per round. The realm refuses the report unless the caller is an active registered reporter calling directly (`IsUserCall`), the observation stamp is within 120 seconds of block time, all four coins are present, the payload is at most 1,024 bytes, every value is a positive integer below 10^15, and the key has not already reported in this round.
3. The round id is block time divided by 600 seconds. After each report the realm recomputes the median of every field (rate, USDT price, and each coin's Upbit, Bithumb and dollar price) across the round's reports, then the premiums from those medians. With three reports one wrong value cannot pull the median outside the other two; with two reports the median is their midpoint, so one wrong value moves it by half its error. Today the three keys read the won prices and the USDT price from the same public Upbit and Bithumb endpoints, so the median guards those fields against one key's fetch or signing error, not against the exchange itself; the dollar prices and the rates come from three different sources.
4. The round is confirmed once it has 2 reports (the quorum, set by the admin; a new quorum applies to rounds that receive a report after the change, and a confirmed round stays confirmed). A confirmed round can still change until it ends, because a third report moves its medians. Values more than 2% from the round median are starred on the round page and counted on the reporters page; they still count.
5. Storage stays small and bounded, because every stored byte on gno.land locks a deposit. Only the round in progress is kept as a struct. When the first report of the next round arrives, the finished round is folded into one line of integers (its medians and premiums) and its reports into their original payload lines. The round in progress and the 12 finished rounds before it keep their raw reports, and at most the newest 144 rounds that received a report are kept at all; the admin can keep fewer (`SetKeepRounds`, 12 to 144) to lock a smaller deposit.
6. The price and premium read functions (`Premium`, `PremiumAt`, `CoinPremiumAt`, `Prices`, `USDTPremium`) and `LatestRound` only return confirmed rounds, and return plain values, never pointers into the board's state. A consumer that needs a final value waits until block time reaches `RoundTime(round+1)`.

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
	board "gno.land/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchiboard/v2"
)

// btcPremium returns BTC's kimchi premium on Upbit in ppm (10_000 = 1%)
// and its round, or panics if the board has nothing fresh.
func btcPremium() (int64, int64) {
	ppm, round, updated, ok := board.Premium("BTC", "upbit")
	if !ok || !kimchi.Fresh(updated, time.Now().Unix(), board.RoundSeconds) {
		panic("no fresh kimchi premium")
	}
	return ppm, round
}
```

Kimchi Call (`r/.../kimchicall/v2`) is the first realm that uses the board. `Open(asset, venue, up)` records a call that the premium will be higher or lower than in the round that just ended, judged on the round 3 after the current one, which starts 20 to 30 minutes later. Both rounds are read only after they have ended, so no later report can change either value; if the round that just ended has no confirmed premium, `Open` refuses. It also refuses coins sent with the call. A player holds at most 3 open calls and at most one per coin (on either exchange, whose premiums move together), so higher and lower cannot be called together. A win is +1 point and a loss -1. `Settle(id)` can be called by anyone once the target round has ended; it settles that player's ended calls oldest first. Every `Open` and `Settle` also settles up to 5 ended calls of anyone, oldest first, so a losing call does not stay off the scoreboard for long. A target round that ended without quorum, or has left the board's history, voids the call. The page links Open, higher or lower, for each coin and exchange to gnoweb's action form, and Settle for each ended call among the open calls it lists; `:player/<address>` lists a player's newest 20 calls with their results.

## Trust model and limits

- In this demo all three reporter keys are run by the author on one machine, together with the admin key. The sources are independent, the operators are not. The admin key can add and remove reporters, change the quorum and the history length, and cannot be rotated; adding outside operators is the next step.
- The three USD/KRW sources publish daily reference rates, not live quotes, so the dollar premium moves with USDT on Upbit during the day and with the rate once a day.
- Prices are last trades from public tickers, not order book depth. A thin book can trade away from the rest of the market.
- If the reporter loop stops, the board keeps showing its newest confirmed round with its time, and Kimchi Call refuses new calls once the round that just ended has no confirmed premium.

## Run it

Needs the gno toolchain (`gno`, `gnokey`, `gnodev`, v1.8.1) and Python 3 for the reporter, no API keys. `gno test` needs nothing else. To run the reporter against your own chain, create gnokey keys `kbrep1`, `kbrep2`, `kbrep3` and `kbplayer` with one password, put it in a file named by `KB_PW_FILE`, set `admin` in `r/kimchiboard/board.gno` to your own address, and register the three keys with `AddReporter`.

```sh
gno test ./...                       # 27 tests
gnodev local ./p/kimchi ./r/kimchiboard ./r/kimchicall
python3 reporter/sources.py          # fetch every source once and print it
python3 reporter/loop.py --net local --once
```

`reporter/reporter.py` signs with `gnokey` and appends every attempt that finishes (payload, result, and the hash of accepted transactions) to `evidence/reports-<net>.jsonl`. `reporter/gen_evidence.py <net>` writes the section below from that log.

On a full history (144 rounds of 3 reports, built by `TestFullHistoryRenders`), the `TestGasProbe*` tests each render one page; `gno test -v` printed about 230M gas for the overview, 300M for a coin page, 350M for the reporters page and 40M for a round page (`evidence/gno-test-v.txt`), under the 3,000M gas a gno.land query may use.

## On-chain evidence

<!-- evidence:start -->
Generated by `reporter/gen_evidence.py testnet` from `evidence/reports-testnet.jsonl`.

| | |
|---|---|
| Reports sent and accepted | 24 |
| Reports refused or failed | 0 |
| Rounds with 2 or more reports (confirmed) | 8 |
| Rounds with all 3 reports | 8 |
| First and last accepted report (UTC) | 2026-12-13T22:11:04Z to 2026-12-14T13:31:18Z |

Newest accepted reports:

| Round | Key | Block | Transaction |
|--:|---|--:|---|
| 2995339 | kbrep1 | 1841243 | [KOp9zh8W7orn...](https://gnoscan.io/transactions/details?txhash=KOp9zh8W7ornt8POn%2Be%2FXyKJtMuY1YhLpKc3kT3HIds%3D&chainId=onyx-1) |
| 2995339 | kbrep2 | 1841245 | [MdLszjsJX7+D...](https://gnoscan.io/transactions/details?txhash=MdLszjsJX7%2BDrMmBPn0ow%2Bj7C4Nlfl2xTJPFaizeOkA%3D&chainId=onyx-1) |
| 2995339 | kbrep3 | 1841247 | [PQ12oYxy9rRW...](https://gnoscan.io/transactions/details?txhash=PQ12oYxy9rRWuxIreLL5GejunxXVnThmo0XXmTHYjtc%3D&chainId=onyx-1) |
| 2995425 | kbrep1 | 1855607 | [T0IuC1DqPtBN...](https://gnoscan.io/transactions/details?txhash=T0IuC1DqPtBNZg7Jzk59SJ957nSqKdnxwO6SXj102BI%3D&chainId=onyx-1) |
| 2995425 | kbrep2 | 1855609 | [R2MD3kPMZSHZ...](https://gnoscan.io/transactions/details?txhash=R2MD3kPMZSHZwF8o6m6%2BOSk8UH3SiNv51HG7k37Thec%3D&chainId=onyx-1) |
| 2995425 | kbrep3 | 1855611 | [eAANMoXQyaoz...](https://gnoscan.io/transactions/details?txhash=eAANMoXQyaoz4gRelddof4aGl%2BWbmoHC0qeAm%2F1e3wo%3D&chainId=onyx-1) |
<!-- evidence:end -->

## Tests

| Test | Shows |
|---|---|
| `TestMulDiv`, `TestImpliedKRW` | a product past the `int64` ceiling stays exact, refusal of zero and overflow |
| `TestPremiumPPM`, `TestKimchiPPM` | +2.00% and -2.00% on hand-computed prices, rounding toward zero |
| `TestMedian` | odd and even counts, overflow-safe midpoint, input left unchanged, one outlier of three ignored |
| `TestDeviationPPM`, `TestFresh` | the 2% star and the staleness window, including stamps 2^63 seconds away |
| `TestFormatFixed`, `TestFormatPPM`, `TestSparkline` | display formatting, including the minimum `int64` |
| `TestOnlyAdminManagesReporters` | outsiders cannot add reporters, change the quorum or the history length; the history length stays within 12 to 144 |
| `TestRoundLifecycle` | unregistered key refused, one report not readable, double report refused, quorum confirms, a wild third report is excluded and the median moves to the middle honest value, the coin's own part against USDT, the round page stars the wild value, the next round starts at the next 600 seconds |
| `TestStaleAndBadPayloads` | stale stamp, missing coin, negative price, unknown coin, missing fields |
| `TestRemovedReporterCannotReport` | removal and re-adding |
| `TestRenderPages` | overview, coin, reporters and unknown pages render, starred count shows |
| `TestQuorumRaiseKeepsConfirmedRounds` | raising the quorum does not unconfirm a round; history length above 144 refused |
| `TestFullHistoryRenders` | 150 rounds of 3 reports: history capped at 144, every page renders, the oldest round keeps its summary |
| `TestGasProbeHome`, `...Asset`, `...Reporters`, `...Round` | one page each on that full history, for the gas figures above |
| `TestRawWindowKeepsSummaries` | after 12 rounds a round drops its raw reports but keeps its count and premiums, the newest round keeps them, the overview draws the chart |
| `TestChartStaysSmallOnWildValues` | an absurd premium still draws with a few gridlines |
| `TestCallLifecycle` | no call before a confirmed round, no second call on the same coin on either exchange, coins refused, settle refused until the target round ends, won +1 and lost -1, double settle refused, action links on the page |
| `TestStaleBoardAndVoid` | no call when the round that just ended is unconfirmed, void when the target round ends without quorum |
| `TestMaxOpenAndAutoSettle` | at most 3 open calls; ended calls settle on the next `Open` |
| `TestSweepSettlesAnyonesEndedCalls` | another player's `Open` settles an ended call its owner left open; player page shows the result |
