import re

import numpy as np
import pytest
import responses

from solar_health.ingestion.donki_client import (
    DonkiClient,
    RateLimitExhausted,
    flare_class_to_flux,
    parse_cme,
    parse_gst,
)
from solar_health.utils.dates import chunk_date_range

URL = re.compile(r"https://api\.nasa\.gov/DONKI/.*")


def make_client(cfg):
    return DonkiClient(cfg, sleep=lambda s: None)


def test_chunks_are_contiguous_and_within_60_days():
    chunks = chunk_date_range("2010-01-01", "2024-12-31", 60)
    assert chunks[0][0] == "2010-01-01" and chunks[-1][1] == "2024-12-31"
    import datetime as dt
    for (s, e), (s2, _) in zip(chunks, chunks[1:]):
        assert dt.date.fromisoformat(s2) - dt.date.fromisoformat(e) == dt.timedelta(days=1)
    for s, e in chunks:
        assert (dt.date.fromisoformat(e) - dt.date.fromisoformat(s)).days < 60


@responses.activate
def test_key_sent_in_header_not_url(cfg, gst_records):
    responses.add(responses.GET, URL, json=gst_records,
                  headers={"X-RateLimit-Remaining": "100"})
    client = make_client(cfg)
    client.fetch_events("GST", "2024-05-01", "2024-05-31")
    req = responses.calls[0].request
    assert "api_key" not in req.url
    assert req.headers["X-Api-Key"] == cfg.donki_api_key
    assert client.rate_limit_remaining == 100


@responses.activate
def test_cache_hit_skips_http(cfg, gst_records):
    responses.add(responses.GET, URL, json=gst_records)
    client = make_client(cfg)
    client.fetch_events("GST", "2024-05-01", "2024-05-31")
    client.fetch_events("GST", "2024-05-01", "2024-05-31")
    assert len(responses.calls) == 1


@responses.activate
def test_empty_body_means_no_events(cfg):
    responses.add(responses.GET, URL, body="")
    assert make_client(cfg).fetch_events("HSS", "2024-05-01", "2024-05-31") == []


@responses.activate
def test_429_stops_without_retrying(cfg):
    responses.add(responses.GET, URL, status=429)
    with pytest.raises(RateLimitExhausted):
        make_client(cfg).fetch_events("GST", "2024-05-01", "2024-05-31")
    assert len(responses.calls) == 1


@responses.activate
def test_stops_before_quota_runs_out(cfg):
    responses.add(responses.GET, URL, json=[], headers={"X-RateLimit-Remaining": "5"})
    client = make_client(cfg)
    with pytest.raises(RateLimitExhausted):
        client.fetch_events("GST", "2024-01-01", "2024-12-31")
    assert len(responses.calls) == 1


@responses.activate
def test_404_endpoint_is_skipped_and_reported(cfg, gst_records):
    responses.add(responses.GET, re.compile(r".*/FLR.*"), status=404)
    responses.add(responses.GET, re.compile(r".*/GST.*"), json=gst_records)
    client = make_client(cfg)
    raw = client.fetch_all_events("2024-05-01", "2024-05-31", ["FLR", "GST"])
    assert raw["FLR"] == [] and len(raw["GST"]) == 2
    assert client.unavailable == ["FLR"]


@responses.activate
def test_5xx_is_retried(cfg):
    responses.add(responses.GET, URL, status=503)
    responses.add(responses.GET, URL, json=[])
    assert make_client(cfg).fetch_events("IPS", "2024-05-01", "2024-05-31") == []
    assert len(responses.calls) == 2


def test_parse_gst_handles_missing_kp(gst_records):
    df = parse_gst(gst_records)
    assert df.loc[0, "kp_max"] == 9.0
    assert np.isnan(df.loc[1, "kp_max"])
    assert str(df["event_time"].dt.tz) == "UTC"


def test_parse_cme_prefers_most_accurate_analysis():
    recs = [{"activityID": "a", "startTime": "2024-05-08T05:36Z", "cmeAnalyses": [
        {"speed": 500, "isMostAccurate": False},
        {"speed": 900, "isMostAccurate": True}]},
        {"activityID": "b", "startTime": "2024-05-09T00:00Z", "cmeAnalyses": None}]
    df = parse_cme(recs)
    assert df.loc[0, "speed_kms"] == 900 and np.isnan(df.loc[1, "speed_kms"])


@pytest.mark.parametrize("cls,flux", [("X1.0", 1e-4), ("M5.1", 5.1e-5), ("C2", 2e-6)])
def test_flare_class_to_flux(cls, flux):
    assert flare_class_to_flux(cls) == pytest.approx(flux)


def test_flare_class_bad_input():
    assert np.isnan(flare_class_to_flux(None)) and np.isnan(flare_class_to_flux("Z9"))
