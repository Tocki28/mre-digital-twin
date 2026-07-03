"""MOE cell plant simulator. Thread-safe via a lock on every state mutation."""

from __future__ import annotations

import copy
import threading
from dataclasses import dataclass, field

import numpy as np

from mre_digital_twin.randles_model import MOE_RS_BASELINE, MOE_RCT_NEW
from mre_digital_twin.constants import E_DECOMP, ETA_KINETIC

# Faraday constant (C/mol)
_FARADAY = 96_485.0

# Internal bath depletion model - tracks how oxide fractions evolve as
# different oxides are preferentially reduced.  These phases are physics-
# internal only: the cathode output is always an alloy, not sequential
# pure metals.  Externally we surface O₂ production (the anode output),
# which IS pure and mission-critical.
DEPLETION_THRESHOLDS = {
    "Fe": 0.04,
    "Si": 0.06,
    "Al_Ti": 0.04,
}

_DEPLETION_RATE = {
    "Fe":  0.00165,
    "Si":  0.00210,
    "Al":  0.00135,
    "Ti":  0.00090,
}


@dataclass
class PlantState:
    T_bulk: float = 1580.0           # °C  bulk melt temperature
    I_cell: float = 100.0            # A   electrolysis current
    V_cell: float = 3.2              # V   terminal voltage
    electrode_health: float = 1.0   # 0–1, 1.0 = new
    heater_power: float = 5000.0    # W
    composition: dict = field(
        default_factory=lambda: {
            "Fe": 0.20, "Si": 0.30, "Al": 0.22, "Ti": 0.15, "Other": 0.13
        }
    )
    faradaic_efficiency: float = 0.80
    uptime_s: float = 0.0
    fault_active: str | None = None   # e.g. "anode_effect"

    # O₂ production - the primary mission output (anode side).
    # Computed from Faraday's law: 2O²⁻ → O₂ + 4e⁻
    O2_produced_mol: float = 0.0     # mol, cumulative

    # Current extraction phase - which oxide is being preferentially reduced.
    # Drives the voltage recipe: Fe (low V) → Si (medium V) → Al_Ti (high V).
    bath_phase: str = "Fe"

    # EIS data for the last sweep (stored here so the UI can read it)
    eis_freq: list = field(default_factory=list)
    eis_Z_re: list = field(default_factory=list)
    eis_Z_im: list = field(default_factory=list)


class PlantSimulator:
    """Low-fidelity Euler-integrated MOE cell simulator.

    Thread-safe: all reads/writes go through ``_lock``.
    """

    # Thermal model constants: m·Cp·dT/dt = P_heater + P_joule − K_loss·(T − T_amb)
    # m = 2 kg iron-oxide melt, Cp = 800 J/(kg·K)
    # K_loss calibrated so T_ss = 20 + (5000 + 700) / 3.6 ≈ 1605°C at nominal
    _M_MELT = 2.0       # kg
    _CP_MELT = 800.0    # J/(kg·K)
    _K_LOSS = 3.6       # W/K  combined radiative + conductive loss coefficient
    _T_AMB = 20.0       # °C  ambient temperature

    # Arrhenius electrode degradation: IrO₂ formation rate k ∝ exp(-Ea/RT)
    # Ea = 175 kJ/mol; K_DEG calibrated so d_health ≈ -2e-4/s at T=1853 K, I=100 A
    _E_A_IRIDIUM = 175_000.0    # J/mol
    _R_GAS = 8.314              # J/(mol·K)
    _K_DEG = 17.0               # pre-exponential degradation rate constant

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state = PlantState()
        self._bath_phase: str = "Fe"
        self._rng = np.random.default_rng(seed=42)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def step(self, dt: float, setpoints: dict) -> PlantState:
        """Advance simulation by *dt* seconds. Returns a snapshot copy."""
        with self._lock:
            s = self._state
            rng = self._rng

            # Apply setpoints (clamped)
            s.heater_power = float(np.clip(setpoints.get("heater_power", s.heater_power), 0, 10_000))
            I_sp = float(np.clip(setpoints.get("I_cell_setpoint", s.I_cell), 10, 200))

            # During fault the current controller fights the fault injector
            fault = s.fault_active
            i_mult = self._FAULT_I_MULT.get(fault, 1.0) if fault else 1.0
            if fault in ("anode_burnout", "anode_effect", "power_loss"):
                # Unrecoverable / power-off: ramp current to minimum quickly
                s.I_cell = max(10.0, s.I_cell - 20.0 * dt)
            elif i_mult != 1.0:
                # Named faults with an I multiplier (e.g. cathode_flooding)
                s.I_cell = float(np.clip(s.I_cell * i_mult, 10, 200))
            else:
                # Slew-rate-limited current tracking (20 A/s)
                delta = float(np.clip(I_sp - s.I_cell, -20 * dt, 20 * dt))
                s.I_cell = float(np.clip(s.I_cell + delta, 10, 200))

            # Fix A: cell resistance — Rs is constant; only Rct degrades with health
            R_cell = MOE_RS_BASELINE + MOE_RCT_NEW / max(s.electrode_health, 0.05)

            # Fix C: temperature dynamics — real thermal mass (m·Cp·dT/dt = P_in − P_loss)
            P_loss = self._K_LOSS * (s.T_bulk - self._T_AMB)
            P_joule = s.I_cell ** 2 * R_cell
            dT = (s.heater_power + P_joule - P_loss) / (self._M_MELT * self._CP_MELT) * dt
            dT += rng.normal(0, 0.3)
            s.T_bulk = float(np.clip(s.T_bulk + dT, 800.0, 2200.0))

            # Fix D: electrode health — Arrhenius temperature dependence
            T_K = s.T_bulk + 273.15
            arrhenius = np.exp(-self._E_A_IRIDIUM / (self._R_GAS * T_K))
            d_health = -self._K_DEG * arrhenius * (s.I_cell / 100.0) * dt
            s.electrode_health = float(np.clip(s.electrode_health + d_health, 0.01, 1.0))

            # Fix B: terminal voltage — add thermodynamic decomposition potential
            V_decomp = E_DECOMP.get(self._bath_phase, 1.85)
            V_nominal = V_decomp + ETA_KINETIC + s.I_cell * R_cell + rng.normal(0, 0.05)
            if s.fault_active and s.fault_active != "sensor_dropout":
                v_mult = getattr(self, "_fault_multiplier", 1.0)
                if v_mult == 0.0:
                    s.V_cell = 0.0
                else:
                    s.V_cell = float(np.clip(V_nominal * v_mult + rng.normal(0, 0.3), 0.0, 50.0))
            else:
                s.V_cell = float(np.clip(V_nominal, 0.5, 30.0))

            # Fix E: faradaic efficiency — composition and health dependent
            fe_factor = float(np.clip(s.composition["Fe"] / 0.15, 0.0, 1.0))
            health_factor = 0.5 + 0.5 * s.electrode_health
            s.faradaic_efficiency = float(np.clip(
                0.85 * fe_factor * health_factor + rng.normal(0, 0.02),
                0.1, 0.98
            ))

            # O₂ production at anode - Faraday's law: 2O²⁻ → O₂ + 4e⁻
            # n(O₂) = I · η · dt / (4 · F)
            dO2 = s.I_cell * s.faradaic_efficiency * dt / (4.0 * _FARADAY)
            s.O2_produced_mol += dO2

            # Bath oxide composition drift - oxides are preferentially reduced
            # in order of decomposition potential (Fe₂O₃ first, then SiO₂, etc.).
            # The cathode output is always a mixed alloy; this tracks what's
            # left in the bath, not what's been purely extracted.
            comp = dict(s.composition)
            phase = self._bath_phase
            I_norm = s.I_cell / 150.0

            if phase == "Fe":
                rate = _DEPLETION_RATE["Fe"] * I_norm * s.faradaic_efficiency
                comp["Fe"] = max(0.005, comp["Fe"] - rate * dt + rng.normal(0, 0.0002) * dt)
                if comp["Fe"] < DEPLETION_THRESHOLDS["Fe"]:
                    self._bath_phase = "Si"
            elif phase == "Si":
                rate = _DEPLETION_RATE["Si"] * I_norm * s.faradaic_efficiency
                comp["Si"] = max(0.005, comp["Si"] - rate * dt + rng.normal(0, 0.0002) * dt)
                if comp["Si"] < DEPLETION_THRESHOLDS["Si"]:
                    self._bath_phase = "Al_Ti"
            elif phase == "Al_Ti":
                rate_al = _DEPLETION_RATE["Al"] * I_norm * s.faradaic_efficiency
                rate_ti = _DEPLETION_RATE["Ti"] * I_norm * s.faradaic_efficiency
                comp["Al"] = max(0.005, comp["Al"] - rate_al * dt + rng.normal(0, 0.0001) * dt)
                comp["Ti"] = max(0.005, comp["Ti"] - rate_ti * dt + rng.normal(0, 0.0001) * dt)
                if comp["Al"] < DEPLETION_THRESHOLDS["Al_Ti"] and comp["Ti"] < DEPLETION_THRESHOLDS["Al_Ti"]:
                    self._bath_phase = "complete"
            else:
                for k in comp:
                    comp[k] = max(0.005, comp[k] + rng.normal(0, 0.0002) * dt)

            for k in ("Other",):
                comp[k] = max(0.005, comp[k] + rng.normal(0, 0.0001) * dt)
            total = sum(comp.values())
            s.composition = {k: v / total for k, v in comp.items()}
            s.bath_phase = self._bath_phase

            s.uptime_s += dt
            return copy.deepcopy(s)

    def get_state(self) -> PlantState:
        """Return a snapshot of the current state (no step)."""
        with self._lock:
            return copy.deepcopy(self._state)

    # Per-fault V_cell multipliers applied in step().
    # Values are demo-level physics: visible effect, not accurate simulation.
    _FAULT_V_MULT: dict[str, float] = {
        "anode_burnout":    4.0,   # electrode gone → very high V
        "anode_effect":     3.5,   # legacy alias
        "power_loss":       0.0,   # power off → V collapses
        "melt_freeze":      1.5,   # partial freeze → elevated V
        "electrode_short":  0.3,   # short → V drops
        "bath_depletion":   1.2,   # depleted → slightly elevated V
        "sensor_dropout":   1.0,   # sensor fault only, plant unchanged
        "cathode_flooding": 0.8,   # flooding → lower V, higher I
        "offgas_blockage":  1.4,   # backpressure → elevated V
        # legacy detector name
        "electrode_degradation": 1.0,
    }

    # Per-fault I_cell multipliers (multiplicative on the slew-limited target)
    _FAULT_I_MULT: dict[str, float] = {
        "power_loss":       0.0,
        "cathode_flooding": 1.3,
    }

    def apply_fault(self, fault_name: str, multiplier: float = 3.5) -> None:
        """Externally apply a fault (called by FaultInjector).

        ``multiplier`` is kept for backwards-compatible callers but is
        overridden by ``_FAULT_V_MULT`` when a named entry exists.
        """
        with self._lock:
            self._state.fault_active = fault_name
            self._fault_multiplier = self._FAULT_V_MULT.get(fault_name, multiplier)

    def clear_fault(self) -> None:
        with self._lock:
            self._state.fault_active = None
            self._fault_multiplier = 1.0

    def reset_for_new_batch(self) -> None:
        """Reset per-batch state: fresh electrode + fresh feedstock.
        uptime_s and O2_produced_mol are cumulative — not reset."""
        with self._lock:
            self._state.electrode_health = 1.0
            self._state.composition = {
                "Fe": 0.20, "Si": 0.30, "Al": 0.22, "Ti": 0.15, "Other": 0.13
            }
            self._bath_phase = "Fe"
            self._state.bath_phase = "Fe"
            self._state.fault_active = None
            self._state.eis_freq = []
            self._state.eis_Z_re = []
            self._state.eis_Z_im = []

    def set_eis_data(self, freq: list, Z_re: list, Z_im: list) -> None:
        with self._lock:
            self._state.eis_freq = freq
            self._state.eis_Z_re = Z_re
            self._state.eis_Z_im = Z_im
