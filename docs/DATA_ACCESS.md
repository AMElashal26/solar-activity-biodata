# Data access policy

Solar data comes from NASA's **DONKI** (Space Weather Database Of Notifications, Knowledge,
Information), maintained by the Community Coordinated Modeling Center (CCMC) at NASA Goddard and
served through the public gateway **https://api.nasa.gov/DONKI/**.

This project works *within* the API's published and observed limits. It never tries to get
around them: no key rotation, no parallel requests, no mirror hosts, and no scraping.

## Endpoints used

| Type | Endpoint | What it gives us |
|------|----------|------------------|
| GST | `/DONKI/GST` | Geomagnetic storms with 3-hourly Kp values *during the storm* |
| CME | `/DONKI/CME` | Coronal mass ejections and analyses (speed, half-angle) |
| FLR | `/DONKI/FLR` | Solar flares (GOES class) |
| SEP | `/DONKI/SEP` | Solar energetic particle events |
| HSS | `/DONKI/HSS` | High-speed solar wind streams |
| IPS | `/DONKI/IPS` | Interplanetary shocks |

## Limits

**Observed directly from api.nasa.gov responses.** These are authoritative for our key:

| Limit | Evidence | How the code respects it |
|-------|----------|--------------------------|
| A request may span at most 60 days | HTTP 400 `Date range cannot exceed 60 days. You requested 364 days.` | `chunk_days = 60`: each request covers a window of 60 days or fewer |
| `DEMO_KEY` hourly quota (`X-RateLimit-Limit: 10` when tested on 2026-12-14) | Response headers | Fetch a small demo range only; use a personal key for multi-year fetches |
| A quota counter on every response | `X-RateLimit-Remaining` | The client stops when 5 or fewer requests remain |
| Personal key quota: `X-RateLimit-Limit: 2500` per hour (verified 2026-12-14 with the project key) | Response headers | A full fetch of about 550 requests uses about 22% of one hour's quota |

**NASA's documented policy.** The api.nasa.gov page is rendered with JavaScript, so it could
not be fetched automatically. Confirm these figures on the page:
- A personal key allows about 1,000 requests per hour, on a rolling window.
- `DEMO_KEY` is meant for exploring the API, not for bulk retrieval.
- Exceeding the limit returns HTTP 429, and the key is temporarily blocked.

## Rules the client enforces (`src/solar_health/ingestion/donki_client.py`)

1. **One key, the user's own.** The key is sent in the `X-Api-Key` header. In the cloud
   session the egress proxy injects the real key, so it is never in code, config, git or chat.
   Locally, set the `NASA_API_KEY` environment variable.
2. **Sequential and polite.** The client sends one request at a time, with a 1 s pause between
   requests.
3. **Stop, don't hammer.** On HTTP 429 the run stops immediately. It also stops before the
   quota runs out (5 or fewer requests remaining). Only network errors and 5xx responses are
   retried, with exponential backoff and at most 4 attempts.
4. **Unavailable endpoint means skip.** A 404 marks that event type as unavailable for the run;
   the client does not keep retrying it.
5. **Cache everything.** Every response is written to `data/raw/donki/<TYPE>/<start>_<end>.json`.
   Reruns read the cache and never request the same window twice.

## Request budget

2010-2024 is about 92 sixty-day windows. Six event types gives about 550 requests, which fits
inside one hour of a personal key. With `DEMO_KEY`, fetch a short range only, for example:
`--start 2024-04-01 --end 2024-06-30 --types GST`.

## Getting a key

Use "Generate API Key" at https://api.nasa.gov. It is free and the key arrives by email. One key
covers every DONKI endpoint.

## Attribution

Space-weather data: NASA / CCMC DONKI (https://kauai.ccmc.gsfc.nasa.gov/DONKI/), accessed via
https://api.nasa.gov.
