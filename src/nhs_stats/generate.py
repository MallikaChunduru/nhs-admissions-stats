"""Seeded synthetic admissions generator.

Everything produced here is SIMULATED. The output is labeled as such via the
"simulation" flag in truth.json and in the project README. The generator
injects known effects so the statistical engine can be validated against
ground truth:

* a multiplicative upward volume trend for one provider,
* annual seasonality with a winter peak,
* a level-shift changepoint for one provider,
* one high readmission outlier plus one week-to-week jittered provider,
  which makes readmission rates overdispersed across providers,
* a weekend admission deficit for the weekday effects model.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Config
from .logging_conf import get_logger, log_event

logger = get_logger(__name__)

SPECIALTIES: dict[str, dict[str, float]] = {
    "general_medicine": {"share": 0.34, "emergency": 0.78, "los_mu": 1.35, "readmit": 1.25},
    "general_surgery": {"share": 0.22, "emergency": 0.45, "los_mu": 1.10, "readmit": 1.00},
    "trauma_orthopaedics": {"share": 0.16, "emergency": 0.55, "los_mu": 1.55, "readmit": 0.90},
    "cardiology": {"share": 0.15, "emergency": 0.65, "los_mu": 1.20, "readmit": 1.35},
    "paediatrics": {"share": 0.13, "emergency": 0.70, "los_mu": 0.35, "readmit": 0.80},
}

START_MONDAY = "2022-04-04"
WEEKDAY_WEIGHTS = np.array([0.165, 0.160, 0.155, 0.150, 0.145, 0.115, 0.110])
SEASONAL_AMPLITUDE = 0.12
TREND_WEEKLY_GROWTH = 0.004
CHANGEPOINT_UPLIFT = 1.35
BASE_READMIT = 0.11
OUTLIER_READMIT_MULT = 1.55
TARGET_OCCUPANCY = 0.85


def _provider_frame(rng: np.random.Generator, cfg: Config) -> pd.DataFrame:
    """Provider codes, base weekly volumes and role assignments."""
    if cfg.n_providers < 6:
        raise ValueError("need at least 6 providers to place all injected effects")
    codes = [f"P{i + 1:02d}" for i in range(cfg.n_providers)]
    base = rng.uniform(50, 150, cfg.n_providers) * cfg.scale
    return pd.DataFrame({"provider_code": codes, "base_weekly": base})


def generate_admissions(cfg: Config) -> tuple[pd.DataFrame, dict]:
    """Return a record-level admissions frame and the ground-truth labels."""
    rng = np.random.default_rng(cfg.seed)
    providers = _provider_frame(rng, cfg)
    n_p, n_w = cfg.n_providers, cfg.n_weeks
    weeks = pd.date_range(START_MONDAY, periods=n_w, freq="W-MON")

    trend_idx, cp_idx_provider = 2, 4
    outlier_idx, jitter_idx = n_p - 2, n_p - 1
    cp_week = int(round(n_w * 0.6))

    spec_names = list(SPECIALTIES)
    spec_share = np.array([SPECIALTIES[s]["share"] for s in spec_names])
    spec_emerg = np.array([SPECIALTIES[s]["emergency"] for s in spec_names])
    spec_los_mu = np.array([SPECIALTIES[s]["los_mu"] for s in spec_names])
    spec_readmit = np.array([SPECIALTIES[s]["readmit"] for s in spec_names])

    week_of_year = weeks.isocalendar().week.to_numpy().astype(float)
    season = 1.0 + SEASONAL_AMPLITUDE * np.cos(2 * np.pi * (week_of_year - 2) / 52.18)

    w_idx = np.arange(n_w, dtype=float)
    trend = np.ones((n_p, n_w))
    trend[trend_idx] = (1.0 + TREND_WEEKLY_GROWTH) ** w_idx
    shift = np.ones((n_p, n_w))
    shift[cp_idx_provider, cp_week:] = CHANGEPOINT_UPLIFT

    # expected admissions per provider x specialty x week cell
    lam = (
        providers["base_weekly"].to_numpy()[:, None, None]
        * spec_share[None, :, None]
        * season[None, None, :]
        * trend[:, None, :]
        * shift[:, None, :]
    )
    counts = rng.poisson(lam)
    total = int(counts.sum())

    p_ix, s_ix, wk_ix = np.indices(counts.shape)
    reps = counts.ravel()
    p_rep = np.repeat(p_ix.ravel(), reps)
    s_rep = np.repeat(s_ix.ravel(), reps)
    w_rep = np.repeat(wk_ix.ravel(), reps)

    day_offset = rng.choice(7, size=total, p=WEEKDAY_WEIGHTS)
    admission_date = weeks.to_numpy()[w_rep] + day_offset * np.timedelta64(1, "D")
    is_weekend = (day_offset >= 5).astype(int)

    emerg_p = np.clip(spec_emerg[s_rep] + rng.normal(0, 0.02, n_p)[p_rep], 0.05, 0.95)
    is_emergency = (rng.random(total) < emerg_p).astype(int)

    los = rng.lognormal(spec_los_mu[s_rep], 0.7) * np.where(is_emergency == 1, 1.25, 1.0)
    los_days = np.clip(np.round(los, 1), 0.1, 60.0)

    prov_readmit = rng.uniform(0.92, 1.08, n_p)
    prov_readmit[outlier_idx] = OUTLIER_READMIT_MULT
    weekly_jitter = np.ones((n_p, n_w))
    weekly_jitter[jitter_idx] = rng.gamma(4.0, 1.0 / 4.0, n_w)
    readmit_p = np.clip(
        BASE_READMIT * spec_readmit[s_rep] * prov_readmit[p_rep] * weekly_jitter[p_rep, w_rep],
        0.005,
        0.6,
    )
    readmitted_28d = (rng.random(total) < readmit_p).astype(int)

    mean_los = float(np.exp(spec_los_mu + 0.7**2 / 2).dot(spec_share))
    beds = np.ceil(
        providers["base_weekly"].to_numpy() * mean_los / (7.0 * TARGET_OCCUPANCY)
    ).astype(int)

    df = pd.DataFrame(
        {
            "admission_id": np.arange(total, dtype=np.int64),
            "admission_date": admission_date,
            "week_start": weeks.to_numpy()[w_rep],
            "provider_code": providers["provider_code"].to_numpy()[p_rep],
            "specialty": np.array(spec_names)[s_rep],
            "is_emergency": is_emergency,
            "is_weekend": is_weekend,
            "los_days": los_days,
            "readmitted_28d": readmitted_28d,
            "beds": beds[p_rep],
        }
    ).sort_values(["admission_date", "provider_code"], kind="stable", ignore_index=True)
    df["admission_id"] = np.arange(total, dtype=np.int64)

    truth = {
        "simulation": True,
        "seed": cfg.seed,
        "n_rows": total,
        "n_providers": n_p,
        "n_weeks": n_w,
        "scale": cfg.scale,
        "start_monday": START_MONDAY,
        "trend": {
            "provider": f"P{trend_idx + 1:02d}",
            "direction": "increasing",
            "weekly_growth": TREND_WEEKLY_GROWTH,
        },
        "changepoint": {
            "provider": f"P{cp_idx_provider + 1:02d}",
            "week_index": cp_week,
            "week_start": str(weeks[cp_week].date()),
            "uplift": CHANGEPOINT_UPLIFT,
        },
        "seasonality": {"peak_iso_week": 2, "amplitude": SEASONAL_AMPLITUDE},
        "readmission": {
            "base_rate": BASE_READMIT,
            "outlier_provider": f"P{outlier_idx + 1:02d}",
            "outlier_multiplier": OUTLIER_READMIT_MULT,
            "jittered_provider": f"P{jitter_idx + 1:02d}",
        },
        "weekend_share_target": float(WEEKDAY_WEIGHTS[5:].sum()),
    }
    log_event(logger, "generated_admissions", rows=total, providers=n_p, weeks=n_w,
              seed=cfg.seed, scale=cfg.scale)
    return df, truth
