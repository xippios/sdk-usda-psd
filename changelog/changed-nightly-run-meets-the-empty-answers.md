- The nightly live run asks `get_data` for wheat where PSD answers empty, in market year 1900,
  for Bermuda in 2023 and in the market year after the release list's newest, and for every
  country in 2023, so a change of an empty answer fails it and the run sends 16 requests where it
  sent 12. `CLAUDE.md` states what PSD answers for a market year it has not released, the series'
  release list and its counts, `since`, the release's day and the names cut at 30 characters.
  (https://github.com/xippios/sdk-usda-psd/issues/25)
