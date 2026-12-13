# Kimchi Board

The kimchi premium on gno.land: how much more Bitcoin, Ether, XRP and Solana cost in Korean won on Upbit and Bithumb than abroad in dollars. Three reporter keys fetch the prices on their own, a realm takes the median of every field, confirms the round once two of the three have reported, draws the history in gnoweb, and lets any other realm read the confirmed numbers.

| | |
|---|---|
| Board (testnet) | [TESTNET_BOARD_URL] |
| Board (mainnet) | [MAINNET_BOARD_URL] |
| Demo video | [VIDEO_URL] |
| Reference consumer | Kimchi Call, a points-only game that settles on confirmed rounds |

## Why this exists

Korean exchanges quote coins in won, and Korean residents cannot move money in and out freely, so won prices drift away from prices abroad. Traders, researchers and Korean crypto media watch that gap every day. It has two parts that are easy to mix up: the dollar itself costs more in Korea (USDT on Upbit sits above the bank rate), and the coin may cost more again on top of that. Kimchi Board shows both on every round.

Without a board like this, a realm that wants the number has to trust a single key that writes it. Kimchi Board makes the trust explicit: who reported, from which sources, what each key sent, how far each value was from the median, and which rounds reached quorum.

## What is on chain

| Path | Kind | What it does | Tests |
|---|---|---|---|
| `gno.land/p/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchi/v1` | pure package | integer math: 128-bit `MulDiv`, `Median`, `ImpliedKRW`, `PremiumPPM`, `KimchiPPM`, `DeviationPPM`, `Fresh`, `FormatFixed`, `FormatPPM`, `Sparkline` | 10 |
| `gno.land/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchiboard/v1` | realm | reporter set, `Submit`, round medians and quorum, read functions, gnoweb pages and SVG chart | 5 |
| `gno.land/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchicall/v1` | realm | Kimchi Call: imports the board and the package, opens calls only on a fresh board, settles only on confirmed rounds | 3 |

gnoweb pages of the board: `""` overview with table and chart, `:asset/BTC` history of one coin, `:round/<id>` every raw report of a round with far values starred, `:reporters` the keys, their sources and how often they were starred.

## How a round works

1. Each reporter key fetches won prices from Upbit and Bithumb (the venues being measured), a dollar price from its own exchange abroad, and a USD/KRW rate from its own source:

   | Key | Dollar price | USD/KRW rate |
   |---|---|---|
   | reporter-1 | Coinbase Exchange | ECB reference rate via frankfurter.dev |
   | reporter-2 | Kraken | open.er-api.com |
   | reporter-3 | Bitstamp | fawazahmed0 currency-api on jsDelivr |

2. It calls `Submit(payload)` once per round. The realm refuses the report unless the caller is an active registered reporter calling directly (`IsUserCall`), the observation stamp is within 120 seconds of block time, all four coins are present, every price is a positive integer below 10^15, and the key has not already reported in this round.
3. The round id is block time divided by 600 seconds. After each report the realm recomputes the median of every field (rate, USDT price, and each coin's Upbit, Bithumb and dollar price) across the round's reports, then the premiums from those medians. With three reports a single wrong value cannot move the median.
4. The round is confirmed once it has 2 reports (the quorum, set by the admin). Values more than 2% from the round median are starred on the round page and counted on the reporters page; they still count, the median is what protects the result.
5. The newest 144 rounds that received a report are kept, older ones are removed, so storage stays bounded.
6. Read functions (`Premium`, `PremiumAt`, `CoinPremiumAt`, `Prices`, `USDTPremium`, `LatestRound`) only return confirmed rounds, and return plain values, never pointers into the board's state.

## The math

Every number is an `int64` with a fixed scale, never a float:

| Value | Unit |
|---|---|
| won prices | hundredths of a won |
| dollar prices | millionths of a dollar |
| USD/KRW rate | ten-thousandths of a won |
| premiums | parts per million (10,000 = 1%) |

`premium = won price / (dollar price x rate) - 1`. The dollar price times the rate overflows `int64` for Bitcoin-sized prices, so `MulDiv` keeps the product in 128 bits (`math/bits.Mul64` and `Div64`). Premiums round toward zero. The USDT premium is the Upbit USDT price against the same median rate. The coin's own part (`CoinPremiumAt`) uses the Upbit USDT price in place of the rate, so it leaves the dollar premium out.

## Use it from your realm

```go
import (
	"gno.land/p/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchi/v1"
	board "gno.land/r/g1prz2qtaxepassstanjpefj6udlwd4tzthealkc/kimchiboard/v1"
)

ppm, round, updated, ok := board.Premium("BTC", "upbit") // 10_000 ppm = 1%
if !ok || !kimchi.Fresh(updated, time.Now().Unix(), 2*board.RoundSeconds) {
	panic("no fresh kimchi premium")
}
```

Kimchi Call (`r/.../kimchicall/v1`) does exactly this. `Open(asset, venue, up)` records a call that the premium will be higher or lower 3 rounds later; it refuses when the last report of the newest confirmed round is more than 20 minutes old. `Settle(id)` can be called by anyone once the target round is confirmed and scores a point for a correct call; if the target round never reaches quorum the call is voided from 6 rounds after the target. It holds no coins.

## Trust model and limits

- In this demo all three reporter keys are run by the author on one machine. The sources are independent, the operators are not. The admin key can add and remove reporters and change the quorum; adding outside operators is the next step.
- The three USD/KRW sources publish daily reference rates, not live quotes, so the dollar premium moves with USDT on Upbit during the day and with the rate once a day.
- Prices are last trades from public tickers, not order book depth. A thin book can trade away from the rest of the market.
- If the reporter loop stops, the board keeps showing its newest confirmed round with its time, and Kimchi Call refuses new calls once that round is more than 20 minutes old.

## Run it

Needs the gno toolchain (`gno`, `gnokey`, `gnodev`, v1.8.1) and Python 3 for the reporter, no API keys.

```sh
gno test ./...                       # 18 tests
gnodev local ./p/kimchi ./r/kimchiboard ./r/kimchicall
python3 reporter/sources.py          # fetch every source once and print it
python3 reporter/loop.py --net local --once
```

`reporter/reporter.py` signs with `gnokey` and appends every attempt (payload, result, transaction hash) to `evidence/reports-<net>.jsonl`.

## Tests

| Test | Shows |
|---|---|
| `TestMulDiv`, `TestImpliedKRW` | 128-bit product for Bitcoin-sized prices, refusal of zero and overflow |
| `TestPremiumPPM`, `TestKimchiPPM` | +2.00% and -2.00% on hand-computed prices, rounding toward zero |
| `TestMedian` | odd and even counts, overflow-safe midpoint, input left unchanged, one outlier of three ignored |
| `TestDeviationPPM`, `TestFresh` | the 2% star and the staleness window |
| `TestFormatFixed`, `TestFormatPPM`, `TestSparkline` | display formatting, including the minimum `int64` |
| `TestOnlyAdminManagesReporters` | outsiders cannot add reporters or change the quorum |
| `TestRoundLifecycle` | unregistered key refused, one report not readable, double report refused, quorum confirms, a wild third report does not move the median, the coin's own part against USDT, the round page stars it, next round starts at the next 600 seconds |
| `TestStaleAndBadPayloads` | stale stamp, missing coin, negative price, unknown coin, missing fields |
| `TestRemovedReporterCannotReport` | removal and re-adding |
| `TestRenderPages` | every page renders, unknown paths answer "Not found", starred count shows |
| `TestCallLifecycle` | no call before a confirmed round, settle refused before the target round, won and lost scored, double settle refused |
| `TestStaleBoardAndVoid` | no call on a stale board, void when the target round never confirms |
| `TestMaxOpen` | at most 3 open calls per address |
