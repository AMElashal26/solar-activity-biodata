"""Fetch DONKI events from the public NASA API and cache them under data/raw/donki."""

from __future__ import annotations

import argparse
import logging

from solar_health.config import load_config
from solar_health.ingestion.donki_client import DonkiClient, RateLimitExhausted


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=None)
    ap.add_argument("--start", default=None)
    ap.add_argument("--end", default=None)
    ap.add_argument("--types", nargs="*", default=None, help="subset, e.g. GST FLR")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    cfg = load_config(args.config)
    client = DonkiClient(cfg)
    try:
        raw = client.fetch_all_events(args.start, args.end, args.types)
    except RateLimitExhausted as exc:
        logging.error("%s", exc)
        return 2
    for t, recs in raw.items():
        note = "  (endpoint unavailable, skipped)" if t in client.unavailable else ""
        print(f"{t}: {len(recs)} records{note}")
    print(f"HTTP requests made this run: {client.requests_made}")
    if client.rate_limit_remaining is not None:
        print(f"api.nasa.gov requests remaining this hour: {client.rate_limit_remaining}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
