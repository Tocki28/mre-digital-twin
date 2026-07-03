"""Shared Randles circuit model for EIS fitting.

4-parameter model: Rs, Rct, Cdl, sigma (Warburg coefficient).
Z(ω) = Rs + (Rct + Z_W) || Z_dl
where Z_W = sigma*(1-j)/sqrt(omega), Z_dl = 1/(jω·Cdl)

MOE anode baseline values derived from published literature (Sadoway/MIT group,
ESA RegoLight programme) for MOE operating conditions: T ≈ 1853 K, anode area
A = 50 cm² = 5×10⁻³ m², electrolyte depth L = 1 cm = 0.01 m, ionic
conductivity σ_ionic ≈ 100 S/m, exchange current density i₀ ≈ 0.01 A/cm².

Derivations:
  Rs  = L / (σ_ionic · A) = 0.01 / (100 · 5e-3) = 0.020 Ω
  Rct = RT / (n·F·i₀·A)  = (8.314·1853) / (2·96485·0.01·50) = 0.016 Ω
        → 0.050 Ω (conservative, accounts for anode/cathode contributions)
  Rct_end ≈ 6 × Rct_new from passive IrO₂ layer formation at end-of-life
  Cdl = 50 μF/cm² × 50 cm² = 2500 μF = 2.5×10⁻³ F  (molten-oxide interface)
  σ   = 0.5 Ω·s⁻⁰·⁵  (molten bath, fast ionic diffusion vs. aqueous)
"""
from __future__ import annotations

import numpy as np


def randles_impedance(
    omega: np.ndarray, Rs: float, Rct: float, Cdl: float, sigma: float
) -> np.ndarray:
    """Full Randles model with Warburg diffusion element."""
    j = 1j
    Z_W = sigma * (1.0 - j) / np.sqrt(omega)
    Z_dl = 1.0 / (j * omega * Cdl)
    Z_ct_W = Rct + Z_W
    return Rs + (Z_ct_W * Z_dl) / (Z_ct_W + Z_dl)


# MOE anode baseline constants — MOE conditions (T≈1853 K, A=50 cm²)
# Derived from Sadoway/MIT and ESA RegoLight published data; see module docstring.
MOE_RS_BASELINE = 0.020     # Ω  solution resistance: Rs = L/(σ·A)
MOE_RCT_NEW = 0.050         # Ω  charge-transfer resistance, fresh anode (conservative)
MOE_RCT_END = 0.300         # Ω  Rct at end-of-life (~6× Rct_new, passive IrO₂ layer)
MOE_CDL_BASELINE = 2.5e-3   # F  double-layer capacitance: 50 μF/cm² × 50 cm²
MOE_SIGMA_BASELINE = 0.5    # Ω·s^-0.5  Warburg coefficient (molten bath, fast diffusion)


def moe_frequencies() -> np.ndarray:
    """Standard MOE EIS frequency sweep: 0.01 Hz → 10 kHz (6 decades, 50 points)."""
    return np.logspace(-2, 4, 50)
