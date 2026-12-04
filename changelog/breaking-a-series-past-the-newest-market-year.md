- `get_time_series` reads the commodity's release list before its first data request and
  refuses a range that ends past the list's newest market year with `NotFoundError` naming
  that year, and every range where the list names none, where it answered the range before
  with the unreleased years passed over. PSD answers a market year it has not released with
  the empty list, as it answers one without data, so a series cannot tell the two apart. One
  call now sends one request more, at most 101, and 25 over MCP. (sdk-core ADR-0041,
  https://github.com/xippios/sdk-usda-psd/issues/25)
