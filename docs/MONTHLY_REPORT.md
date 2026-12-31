# Monthly report percentages

Run `python -m curren.monthly_report --db /path/to/read-model.db --month YYYY-MM`.
Add `--discord` to render bounded, no-mention pages without sending them. Neither mode
writes to the database, accesses a broker, or creates a Discord thread.

The close month, directional outcome rows, exclusions, scored denominator and
realized R are unchanged. The JSON `price_evidence` block separates three questions:

- **What price moves were recorded?** From exactly one priced `entry_hit`, compare
  subsequent priced target, stop and manual-close events through the terminal
  timestamp. The favorable maximum includes zero, as does the adverse minimum.
  Tied timestamps do not prove event order; close-time observations require a unique priced terminal event that matches the immutable exit reason. Signs are long/short directional;
  the denominator is the observed signal entry price. These are sparse trigger
  observations, **not** fills, continuous extremes or return on invested capital.
- **What were the full-period favorable and adverse excursions?** An optional,
  independently accepted local OHLC export can substantiate these unlevered
  signal-price percentages. Without one, both remain null/N/A; the result
  explicitly reports the number of covered closed signals. Aggregate extremes
  apply only to covered signals. Losses without market coverage still count in R.
- **What did the position or account earn?** Not established. A partial target,
  net R, an unlevered price path or a closed-signal sequence cannot establish
  net realized position return, peak cumulative equity return, maximum equity
  drawdown or net portfolio return. No position sizes, fee schedule, leverage,
  overlap policy or independently observed equity series are assumed.

## Optional full market-path export

Use `--market-paths FILE --market-paths-sha256 SHA256`. Obtain the expected
digest from the trusted producer through a separate verified handoff. A digest
pins bytes, **not** authenticity, instrument choice, or completeness of upstream
market history. Do not construct a receipt from planned targets, R, a chart,
resampled partial candles, or synthetic observations. The authorized producer
must reconcile the venue/instrument, the actual initial signal entry (not a later
revisit), the immutable outcome and the complete causal OHLC source. This report
does not contact that producer, call an exchange, or certify a source by itself.

The JSON object uses schema `curren-report-market-paths.v1` and a `signals`
array. Each entry supplies `signal_id`, `symbol`, `side`, `venue`,
`plan_sha256` and `outcome_sha256` (immutable public verification digests),
`entry_at`, `entry_price`, `closed_at`, `bar_seconds`, and chronological
`bars` containing `open_time`, `close_time`, `open`, `high`, `low`,
`close` from the accepted source. Use timezone-aware timestamps and normalized
contiguous intervals [open, close). Represent the final observed endpoint with
the last close. Only exact, complete 1-second, 1/5/15/30-minute, 1/4-hour or
daily intervals qualify. If the market path starts or ends inside an available
bar, leave it uncovered instead of using that bar's high or low.

The report checks the bound immutable records, entry/terminal observations, bar
geometry, duration and contiguous coverage. The first open and last close must
match the independently recorded endpoint prices. The immutable exit reason
must be `tp3`, `stop_loss`, `stop_after_tp` or `manual_close` and uniquely match
its `tp3_hit`, `sl_hit` or `manual_close` lifecycle observation. A tied
alternate terminal-capable milestone is ambiguous; other nonterminal
milestones tied at close do not establish order. Ambiguous, incomplete
or unavailable paths remain N/A. The JSON includes the accepted export SHA-256
for later byte-for-byte reconciliation. Signal verification links establish
the publication and outcome record only, not the accuracy of an external
market tape. No market-path export is bundled, and raw prices
or private account information are never included in the rendered report.
