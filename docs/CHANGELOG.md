# Changelog

## 2026-12-14
- Scaffolded the package, the TOML config, the disk cache and the DONKI client.
- Found the API constraints: requests capped at 60 days, `DEMO_KEY` capped at 10 requests per
  hour, and FLR returning 404. Changed the client to request 60-day windows, send the key as a
  header, stop on 429 or low quota, and skip unavailable endpoints (D-002 to D-005).
- Started the documentation: decision log, data-access policy and case study.
- Saved the personal NASA key as a proxy-injected credential for the environment. The quota is
  confirmed at 2,500 requests per hour. Started the full 2010-2024 fetch.
- Added the health loader, daily solar features, lag alignment, SEA windows and every analysis
  module. 38 tests pass, including recovery of the injected lag and a null-world check (D-009).
