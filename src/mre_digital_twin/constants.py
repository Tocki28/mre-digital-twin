"""Shared physical constants for the MRE digital twin."""
from mre_digital_twin.randles_model import MOE_RS_BASELINE, MOE_RCT_NEW

# Per-phase thermodynamic decomposition potentials (V) from JANAF tables at ~1853 K
E_DECOMP: dict[str, float] = {
    "Fe":       0.86,
    "Si":       1.60,
    "Al_Ti":    1.85,
    "complete": 2.00,
}

# Combined anode + cathode overpotential at nominal current
ETA_KINETIC = 0.40  # V

# Nominal ohmic resistance at fresh electrode (Rs + Rct_new)
R_NOMINAL = MOE_RS_BASELINE + MOE_RCT_NEW  # ≈ 0.070 Ω
