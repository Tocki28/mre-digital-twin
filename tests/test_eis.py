"""Tests for EIS fitting and SyntheticEISSource in the MRE digital twin.

Covers:
- fit_randles_scipy: parameter recovery on clean and noisy synthetic data
- SyntheticEISSource.acquire_spectrum: output shape, dtype, sign
"""

from __future__ import annotations

import numpy as np
import pytest

from mre_digital_twin.eis import SyntheticEISSource, fit_randles_scipy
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


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_state(electrode_health: float = 1.0, uptime_s: float = 0.0) -> PlantState:
    """Return a PlantState with the given health and uptime."""
    s = PlantState()
    s.electrode_health = electrode_health
    s.uptime_s = uptime_s
    return s


# ---------------------------------------------------------------------------
# 1. fit_randles_scipy
# ---------------------------------------------------------------------------

class TestFitRandlesScipy:
    """Tests for the scipy TRF Randles fitter."""

    def _clean_spectrum(
        self,
        Rs: float = MOE_RS_BASELINE,
        Rct: float = MOE_RCT_NEW,
        Cdl: float = MOE_CDL_BASELINE,
        sigma: float = MOE_SIGMA_BASELINE,
    ) -> tuple[np.ndarray, np.ndarray]:
        freq = moe_frequencies()
        omega = 2.0 * np.pi * freq
        Z = randles_impedance(omega, Rs, Rct, Cdl, sigma)
        return omega, Z

    def test_rct_recovery_within_10pct_on_clean_data(self) -> None:
        """Fitter recovers true Rct within 10% on noise-free synthetic data."""
        Rct_true = MOE_RCT_NEW   # 8.0 Ω — fresh electrode
        omega, Z = self._clean_spectrum(Rct=Rct_true)
        _, Rct_fit, _, _ = fit_randles_scipy(omega, Z)
        assert abs(Rct_fit - Rct_true) / Rct_true < 0.10, (
            f"Rct_fit={Rct_fit:.3f} is more than 10% off true {Rct_true}"
        )

    def test_rct_recovery_degraded_electrode_within_10pct(self) -> None:
        """Fitter recovers Rct for a degraded (high Rct) electrode within 10%."""
        # Halfway to end-of-life: health=0.5 → Rct = 8 + 0.5*(50-8) = 29 Ω
        Rct_true = MOE_RCT_NEW + 0.5 * (MOE_RCT_END - MOE_RCT_NEW)
        omega, Z = self._clean_spectrum(Rct=Rct_true)
        _, Rct_fit, _, _ = fit_randles_scipy(omega, Z)
        assert abs(Rct_fit - Rct_true) / Rct_true < 0.10, (
            f"Rct_fit={Rct_fit:.3f} is more than 10% off true {Rct_true}"
        )

    def test_rct_recovery_with_gaussian_noise_within_20pct(self) -> None:
        """With Gaussian noise std=1% of Rct, Rct stays within 20% of true value.

        Noise is scaled to ~1% of MOE_RCT_NEW so the SNR matches the original
        test intent (0.1 Ω on 8.0 Ω ≈ 1.25% at old scale → 0.0005 Ω on 0.05 Ω
        at MOE-condition scale).  Adding 0.1 Ω noise to a 0.05 Ω signal would be
        200% noise — physically impossible to fit to 20%.
        """
        rng = np.random.default_rng(seed=99)
        Rct_true = MOE_RCT_NEW
        noise_std = 0.01 * Rct_true   # ~1% of true Rct — same SNR as original test
        omega, Z_clean = self._clean_spectrum(Rct=Rct_true)
        noise = (
            rng.normal(0, noise_std, size=len(omega))
            + 1j * rng.normal(0, noise_std, size=len(omega))
        )
        Z_noisy = Z_clean + noise
        _, Rct_fit, _, _ = fit_randles_scipy(omega, Z_noisy)
        assert abs(Rct_fit - Rct_true) / Rct_true < 0.20, (
            f"Rct_fit={Rct_fit:.3f} is more than 20% off true {Rct_true} under noise"
        )

    def test_return_has_four_elements(self) -> None:
        """fit_randles_scipy returns exactly (Rs, Rct, Cdl, sigma)."""
        omega, Z = self._clean_spectrum()
        result = fit_randles_scipy(omega, Z)
        assert len(result) == 4

    def test_all_params_positive(self) -> None:
        """All four fitted parameters must be positive (physical constraint)."""
        omega, Z = self._clean_spectrum()
        Rs, Rct, Cdl, sigma = fit_randles_scipy(omega, Z)
        assert Rs > 0 and Rct > 0 and Cdl > 0 and sigma > 0


# ---------------------------------------------------------------------------
# 2. SyntheticEISSource.acquire_spectrum
# ---------------------------------------------------------------------------

class TestSyntheticEISSource:
    """Tests for SyntheticEISSource.acquire_spectrum output contract."""

    def setup_method(self) -> None:
        self.source = SyntheticEISSource()
        self.state = _make_state(electrode_health=1.0)

    def test_returns_two_arrays(self) -> None:
        result = self.source.acquire_spectrum(self.state)
        assert len(result) == 2

    def test_equal_length_arrays(self) -> None:
        omega, Z = self.source.acquire_spectrum(self.state)
        assert len(omega) == len(Z)

    def test_omega_all_positive(self) -> None:
        omega, _ = self.source.acquire_spectrum(self.state)
        assert np.all(omega > 0), "All omega values must be positive (rad/s)"

    def test_Z_is_complex(self) -> None:
        _, Z = self.source.acquire_spectrum(self.state)
        assert np.issubdtype(Z.dtype, np.complexfloating), (
            f"Z should be complex, got dtype={Z.dtype}"
        )

    def test_degraded_electrode_higher_Z_real_at_low_freq(self) -> None:
        """A degraded electrode (high Rct) should show larger real impedance."""
        state_fresh = _make_state(electrode_health=1.0)
        state_degraded = _make_state(electrode_health=0.1)

        # Use a fixed-seed source to compare without noise variance
        src = SyntheticEISSource()
        _, Z_fresh = src.acquire_spectrum(state_fresh)
        src2 = SyntheticEISSource()
        _, Z_degraded = src2.acquire_spectrum(state_degraded)

        # At lower frequencies the Rct contribution dominates; pick the max real part
        assert np.max(Z_degraded.real) > np.max(Z_fresh.real), (
            "Degraded electrode should have higher real impedance"
        )
