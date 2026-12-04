- `get_data` takes `since`, a release month `"YYYY-MM"` as `meta.vintage` writes it, and keeps
  the records that a later release revised, so a caller who stored a vintage fetches what
  changed in one call. `meta.vintage` stays the newest release of the whole answer, also where
  `since` keeps no record, and a text of another form, `"2026-9"` say, is refused before the
  request. (sdk-core ADR-0052, sdk-core ADR-0061,
  https://github.com/xippios/sdk-usda-psd/issues/39)
