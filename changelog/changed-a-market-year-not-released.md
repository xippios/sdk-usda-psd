- The note of `get_data` and `get_world_data` on PSD's empty 404 no longer says that a market
  year PSD has not released answers alike: such a year, 2027 on 2026-12-04, was recorded
  answering the empty list on every data form, which takes no note, and the time series
  passes it over as answered without a record. `docs/upstream/OBSERVED.md` notes it, that a
  data record names the release the release list names for it, held by replay tests, and that
  no page states the day or time of a PSD release, so `meta.published_at` stays empty.
  (https://github.com/xippios/sdk-usda-psd/issues/25,
  https://github.com/xippios/sdk-usda-psd/issues/24,
  https://github.com/xippios/sdk-usda-psd/issues/29)
