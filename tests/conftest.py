import numpy as np
import pandas as pd
import pytest

from solar_health.config import Config


@pytest.fixture
def cfg(tmp_path):
    return Config(start_date="2020-01-01", end_date="2023-12-31", root=tmp_path,
                  cache_dir="cache", n_subjects=20, n_bootstrap=200)


@pytest.fixture
def solar_daily():
    """Four years of days with ~40 synthetic storms of varying Kp."""
    idx = pd.date_range("2020-01-01", "2023-12-31", freq="D", name="date")
    rng = np.random.default_rng(1)
    kp = np.zeros(len(idx))
    onsets = np.sort(rng.choice(np.arange(10, len(idx) - 20), size=40, replace=False))
    kp[onsets] = rng.choice([5.0, 5.67, 6.33, 7.0, 8.0], size=len(onsets))
    df = pd.DataFrame({"gst_kp_max": kp}, index=idx)
    df["storm_day"] = (df["gst_kp_max"] >= 5).astype(int)
    return df


@pytest.fixture
def gst_records():
    return [
        {"gstID": "2024-05-10T15:00:00-GST-001", "startTime": "2024-05-10T15:00Z",
         "allKpIndex": [{"kpIndex": 7.67, "observedTime": "2024-05-10T18:00Z"},
                        {"kpIndex": 9.0, "observedTime": "2024-05-11T00:00Z"}]},
        {"gstID": "2024-06-01T00:00:00-GST-001", "startTime": "2024-06-01T00:00Z",
         "allKpIndex": None},
    ]
