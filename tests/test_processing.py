import pandas as pd
import pytest

from solar_health.ingestion.donki_client import parse_gst
from solar_health.processing.merger import (
    align_timeseries,
    create_event_windows,
    decluster_events,
)
from solar_health.processing.solar_features import (
    build_daily_solar_index,
    kp_to_storm_category,
    storm_events,
)


@pytest.mark.parametrize("kp,cat", [(4.67, "G0"), (5.0, "G1"), (6.33, "G2"), (7.0, "G3"),
                                    (8.67, "G4"), (9.0, "G5")])
def test_storm_category(kp, cat):
    assert kp_to_storm_category(kp) == cat


def test_daily_index_from_kp_observations(gst_records):
    events = {"GST": parse_gst(gst_records)}
    daily = build_daily_solar_index(events, "2024-05-09", "2024-05-12", gst_raw=gst_records)
    assert daily.loc["2024-05-10", "gst_kp_max"] == 7.67
    assert daily.loc["2024-05-11", "gst_kp_max"] == 9.0
    assert daily.loc["2024-05-09", "storm_day"] == 0
    assert daily.loc["2024-05-10", "storm_onset"] == 1
    assert daily["flr_count"].sum() == 0  # no FLR data -> zero counts, not an error


def test_storm_events_drop_missing_kp(gst_records):
    ev = storm_events(parse_gst(gst_records))
    assert list(ev["category"]) == ["G5"]


def test_align_lag_shifts_health_forward():
    idx = pd.date_range("2024-01-01", periods=10, freq="D")
    solar = pd.DataFrame({"x": range(10)}, index=idx)
    health = pd.DataFrame({"y": range(100, 110)}, index=idx)
    m0 = align_timeseries(solar, health, 0)
    m3 = align_timeseries(solar, health, 3)
    assert (m0["y"] - m0["x"] == 100).all()
    assert (m3["y"] - m3["x"] == 103).all()
    assert len(m3) == 7  # last 3 days have no future health value


def test_event_windows_shape_and_boundaries():
    idx = pd.date_range("2024-01-01", periods=40, freq="D")
    daily = pd.DataFrame({"m": range(40)}, index=idx)
    days = [idx[2], idx[20], idx[38]]  # first and last run off the data
    w = create_event_windows(days, daily, 5, 10)
    assert w["event_id"].nunique() == 1
    assert sorted(w["epoch_day"].unique()) == list(range(-5, 11))
    assert w.loc[w["epoch_day"] == 0, "value"].item() == 20


def test_decluster():
    days = pd.to_datetime(["2024-01-01", "2024-01-03", "2024-01-20"])
    assert len(decluster_events(days, 10)) == 2
