# Security model

What can go wrong with a price that several keys write, what the realm does about it, and the test that shows it. Test names refer to `r/kimchiboard/board_test.gno` and `r/kimchicall/call_test.gno`; run them with `gno test ./...`.

| Attack or failure | What the realm does | Test |
|---|---|---|
| One key sends a wild price | The value used is the median of each field, so with three reports one wrong value cannot move it outside the other two; the wrong value is starred on the round page | `TestRoundLifecycle`, `TestOrderDoesNotMatter` |
| One key keeps sending wrong prices | Starred in 3 consecutive judged rounds: benched, its reports are recorded but left out of the medians and the quorum; back after 3 clean rounds in a row, judged against two agreeing reports when only two are used; every bench and return is kept on the reporters page | `TestBenchAndRestore`, `TestBenchedKeyComesBackWithThreeKeys`, `TestBenchHistoryIsKept` |
| A bad key and an honest key are the only two reports | A round with two reports confirms only if every value is within 2% of their midpoint and the premiums each report implies are within 0.5 points; otherwise it waits for a third report | `TestTwoReportsMustAgree`, `TestPremiumsMustAgree` |
| Small errors in several fields that add up | The second check above compares the implied premiums, not only each field | `TestPremiumsMustAgree` |
| The order reports arrive in | Medians do not depend on order | `TestOrderDoesNotMatter` |
| A key reports twice in a round | Refused: one report per key per round | `TestRoundLifecycle` |
| An old or future-dated observation | Refused unless its stamp is within 120 seconds of block time | `TestStaleAndBadPayloads` |
| Malformed, negative or huge values | Refused unless every value is a positive integer below 10^15, all four coins are present and the payload is at most 1,024 bytes | `TestStaleAndBadPayloads` |
| A product too big for 64 bits | `MulDiv` keeps it in 128 bits | `TestMulDiv`, `TestImpliedKRW` |
| An unregistered or removed key | `Submit` takes only active registered keys | `TestRoundLifecycle`, `TestRemovedReporterCannotReport` |
| A realm calling `Submit` on a key's behalf | `Submit` requires a direct call from the key (`IsUserCall`) | `TestReportsMustComeFromTheKeyItself` |
| The admin slips in a reporter, or lowers the quorum, between two rounds | Both wait one hour in a public queue shown on `:reporters`; anyone can apply a due change | `TestRemovedReporterCannotReport`, `TestAdminLimits` |
| A queued change undoes a later removal or raise | Removing a key drops its queued changes and stops its report from counting in a round that is in progress and not yet confirmed; raising the quorum drops a queued lower one | `TestRemoveDropsQueuedChanges` |
| The admin rewrites a round that is already decided | Whether a report counts is fixed when it is submitted, or when its key is removed while the round is still open and unconfirmed; a confirmed or ended round is never moved by an admin action, also when later reports arrive in it | `TestRemovalDoesNotRewriteAConfirmedRound` |
| The admin key is lost or moves | Two steps: `ProposeAdmin`, then `AcceptAdmin` from the new address | `TestAdminLimits` |
| A consumer acts on a number that can still change | Read functions return confirmed rounds only; `FinalPremium` returns the newest one that has ended; Kimchi Call is judged only on ended rounds | `TestCallLifecycle`, `TestStaleBoardAndVoid` |
| Storage grows until the deposit or gas is too much | At most 144 rounds are kept and only the newest 12 keep their raw reports | `TestFullHistoryRenders`, `TestRawWindowKeepsSummaries` |
| A page too expensive to render | Each page on a full history stays far under the query gas limit | `TestGasProbeHome`, `...Asset`, `...Reporters`, `...Round` |
| A key's report runs out of gas as history grows | This happened on testnet on 12-15: a fixed 30M limit ran out at round 2995540 and reports failed for about three hours. Each reporter now simulates its report, sends it with the measured gas plus 40%, and resends once with twice the gas it used if another report landed first and it still ran out (`reporter/reporter.py`) | `TestGasProbeSubmit`, the Actions job logs |

## What this does not protect against

- The three keys are held by one person (as repository secrets). The sources and routes are independent; the operators are not. Outside operators can be added through the public queue.
- All keys read the won prices from the same two exchanges, the venues being measured. A wrong price published by Upbit or Bithumb themselves would be reported by every key.
- The USD/KRW sources publish daily reference rates, so the dollar premium follows USDT on Upbit during the day.
- A key that stops reporting does not bench itself; the round simply has fewer reports, and with fewer than two it is not confirmed.
- Kimchi Call is points only. A call starts from the round that just ended while live exchange prices are public, so a player who watches them has an information edge; the game shows that the board can be read by a realm, it is not a fair market.

## Reporting a problem

Open an issue on this repository.
