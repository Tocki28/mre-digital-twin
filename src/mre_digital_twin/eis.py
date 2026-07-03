"""EIS data sources and Randles fitting for the MRE digital twin.

SyntheticEISSource: generates synthetic Randles impedance from plant state.
fit_randles_scipy: least-squares Randles model fitting via scipy TRF.
EIS_INTERVAL_S: time between EIS sweeps in simulation seconds.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import least_squares

from mre_digital_twin.plant import PlantState
from mre_digital_twin.randles_model import (
    MOE_CDL_BASELINE,
    MOE_RCT_END,
    MOE_RCT_NEW,
    MOE_RS_BASELINE,
    MOE_SIGMA_BASELINE,
    moe_frequencies,
    randles_impedance,
)

EIS_INTERVAL_S = 60.0   # sim-seconds between sweeps


# ---------------------------------------------------------------------------
# EIS data sources
# ---------------------------------------------------------------------------

class SyntheticEISSource:
    """Generates synthetic Randles impedance from plant state (in-process).

    Plain class — runtime uses duck typing; no ABC inheritance required.
    """

    def __init__(self) -> None:
        self._rng = np.random.default_rng(seed=42)

    def acquire_spectrum(self, state: PlantState) -> tuple[np.ndarray, np.ndarray]:
        """Return (omega [rad/s], Z_complex [Ω]) for one synthetic sweep."""
        freq = moe_frequencies()
        omega = 2.0 * np.pi * freq

        Rs_true = MOE_RS_BASELINE
        Rct_true = MOE_RCT_NEW + (1.0 - state.electrode_health) * (
            MOE_RCT_END - MOE_RCT_NEW
        )
        Cdl_true = MOE_CDL_BASELINE
        sigma_true = MOE_SIGMA_BASELINE

        Z_true = randles_impedance(omega, Rs_true, Rct_true, Cdl_true, sigma_true)
        noise = (
            self._rng.normal(0, 0.03, size=len(omega))
            + 1j * self._rng.normal(0, 0.03, size=len(omega))
        )
        Z_meas = Z_true + noise
        return omega, Z_meas


# ---------------------------------------------------------------------------
# Randles fitting
# ---------------------------------------------------------------------------

def fit_randles_scipy(
    omega: np.ndarray, Z_meas: np.ndarray
) -> tuple[float, float, float, float]:
    """Fit 4-parameter Randles model to measured impedance via scipy TRF.

    Returns (Rs, Rct, Cdl, sigma).
    """
    x0 = [MOE_RS_BASELINE, MOE_RCT_NEW * 1.5, MOE_CDL_BASELINE, MOE_SIGMA_BASELINE]
    # Bounds calibrated to MOE-condition parameter scale (Sadoway/MIT, ESA RegoLight)
    lower = [0.001, 0.005, 1e-4, 0.01]
    upper = [0.5,   2.0,   0.1,  5.0]

    def residuals(x: list[float]) -> np.ndarray:
        Z_fit = randles_impedance(omega, x[0], x[1], x[2], x[3])
        diff = Z_fit - Z_meas
        return np.concatenate([diff.real, diff.imag])

    result = least_squares(residuals, x0, bounds=(lower, upper), method="trf")
    Rs, Rct, Cdl, sigma = result.x
    return float(Rs), float(Rct), float(Cdl), float(sigma)
