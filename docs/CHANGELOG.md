# Changelog

## 2026-12-14
- Scaffolded the package, the TOML config, the disk cache and the DONKI client.
- Found the API constraints: requests capped at 60 days, `DEMO_KEY` capped at 10 requests per
  hour, and FLR returning 404. Changed the client to request 60-day windows, send the key as a
  header, stop on 429 or low quota, and skip unavailable endpoints (D-002 to D-005).
- Started the documentation: decision log, data-access policy and case study.
