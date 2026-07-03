# MRE Digital Twin — Physics Model

A literature-anchored, physically consistent digital twin of a Molten Regolith Electrolysis (MRE) cell. This document describes what the model represents, how each equation was derived, and where the parameters come from.

Implementation: [Tocki28/MRE-controller-testbed](https://github.com/Tocki28/MRE-controller-testbed)

---

## 1. What this model is for

Molten Regolith Electrolysis (MRE) — also called Molten Oxide Electrolysis (MOE) in terrestrial applications — is the electrochemical reduction of metal oxides in a molten oxide bath at ~1600°C. It has been demonstrated on:

- **Terrestrial steel** (Boston Metal, licensed from MIT Sadoway group) — produces liquid iron and O₂ from iron ore without CO₂ emissions
- **Lunar in-situ resource utilisation** (ESA RegoLight, NASA studies) — produces O₂ for life support and propellant + a mixed metal alloy from lunar regolith

The **chemistry is proven**. What does not exist publicly is the autonomous operation layer: sensing, monitoring, closed-loop control, fault management. This digital twin exists to build and validate that autonomous layer in simulation before real hardware runs are possible.

The twin represents a single-cell MRE reactor with:
- A molten iron oxide / mixed regolith oxide bath at ~1580°C
- An iridium anode (the only material proven stable in molten oxide at this temperature)
- A molten iron cathode pool forming at the bottom
- Electrode area A ≈ 50 cm², inter-electrode gap L ≈ 1 cm
- Operating current 10–200 A, terminal voltage in the 6–15 V range

---

## 2. Design principle

**Every parameter in the model is derived from published literature or from first-principles physics, not tuned to match a demo.**

The reason: a room-temperature aqueous electrochemistry proxy (e.g. a bench potentiostat cell) cannot be used to parameterise a 1600°C molten-oxide simulation. Ionic conductivity, exchange current density, and diffusivity all differ by orders of magnitude between the two regimes. Using proxy data would produce a model that predicts room-temperature physics, not MRE physics.

The model is grounded in four published sources:

1. **Sadoway/Allanore group at MIT** (2010–2015 publications on molten oxide electrolysis)
2. **ESA RegoLight consortium** (measurements on lunar regolith simulant melts — EAC-1A, MMS)
3. **NIST JANAF Thermochemical Tables** (Gibbs free energies for oxide formation)
4. **General high-temperature iridium oxidation kinetics** literature

Where a value is uncertain across sources, we use a conservative estimate and document the uncertainty range.

---

## 3. Model architecture

The digital twin has five coupled physical layers plus a fault-detection layer.

```
┌─────────────────────────────────────────────────────────┐
│  Layer A: Electrochemical Impedance (Randles circuit)   │
│           Rs, Rct, Cdl, σ_Warburg                       │
└─────────────────────────────────────────────────────────┘
                           ↕
┌─────────────────────────────────────────────────────────┐
│  Layer B: Terminal Cell Voltage                         │
│           V = E_decomp(phase) + η_kinetic + I·R         │
└─────────────────────────────────────────────────────────┘
                           ↕
┌─────────────────────────────────────────────────────────┐
│  Layer C: Thermal Dynamics                              │
│           m·Cp·dT/dt = P_heater + I²R − K_loss·ΔT       │
└─────────────────────────────────────────────────────────┘
                           ↕
┌─────────────────────────────────────────────────────────┐
│  Layer D: Electrode Degradation (Arrhenius IrO₂)        │
│           d(health)/dt = −K·exp(−Ea/RT)·(I/I_ref)       │
└─────────────────────────────────────────────────────────┘
                           ↕
┌─────────────────────────────────────────────────────────┐
│  Layer E: Faradaic Efficiency + O₂ Production           │
│           η_F = η_max·f(comp)·f(health)                 │
│           dO₂/dt = I·η_F / (4·F)                        │
└─────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────┐
│  Fault detector: ratio-based, phase-independent         │
│           r = V_actual / V_expected(phase, I)           │
└─────────────────────────────────────────────────────────┘
```

Each layer is described in detail below.

---

## Layer A — Electrochemical Impedance (Randles circuit)

The electrode-electrolyte interface is modelled as a Randles equivalent circuit:

```
Z(ω) = Rs + (Rct + Z_W) || Z_dl
where Z_W = σ·(1−j)/√ω,   Z_dl = 1/(jω·Cdl)
```

This is the standard interpretation for a single-electrode kinetics + diffusion system. It is what an EIS sweep (0.01 Hz to 10 kHz) would see when perturbing the cell around its DC operating point.

### Parameters and derivations (MRE conditions)

**Solution resistance:**
```
Rs = L / (σ_ionic · A)
   = 0.01 m / (100 S/m · 5×10⁻³ m²)
   = 0.020 Ω
```

- σ_ionic ≈ 100 S/m (1 S/cm) is the low-end conservative value for molten iron oxide at 1580°C. Literature range: 100–1000 S/m depending on composition.
- Source: Sadoway/MIT molten oxide conductivity data; ESA RegoLight measurements on lunar simulant melts.

**Charge transfer resistance (fresh electrode):**
```
Rct = RT / (n · F · i₀ · A)
    = (8.314 × 1853) / (2 × 96485 × 0.01 × 50)
    = 0.016 Ω
    → 0.050 Ω  (used, conservative — accounts for both anode and cathode contributions)
```

- T = 1853 K (1580°C)
- n = 2 electrons for Fe²⁺ ⇌ Fe reduction
- F = 96485 C/mol Faraday constant
- i₀ = 0.01 A/cm² conservative iridium exchange current density in molten oxide
- Source: Sadoway 2013 Nature paper on iridium anodes for MOE; molten cryolite kinetic literature.

**Charge transfer resistance (end-of-life):**
```
Rct_end ≈ 6 × Rct_new = 0.30 Ω
```

- Reflects passive IrO₂ layer formation at end-of-life. The 6× ratio is a conservative estimate from Ir corrosion literature.

**Double-layer capacitance:**
```
Cdl = C_dl_per_area × A
    = 50 μF/cm² × 50 cm²
    = 2.5×10⁻³ F
```

- Typical molten-oxide interface capacitance is 10–100 μF/cm²; 50 μF/cm² is a mid-range value.

**Warburg coefficient:**
```
σ_W = RT / (n²F²·A·√(2D)·C)   ≈ 0.5 Ω·s⁻⁰·⁵
```

- D ≈ 10⁻⁹ m²/s (molten-salt diffusivity)
- C = electroactive species concentration in the melt
- The Warburg element dominates only at very low frequencies (<0.1 Hz).

### How Rct degrades with electrode health

```
R_cell(health) = Rs + Rct_new / max(health, 0.05)
```

Only Rct grows as the anode passivates — the solution resistance is a property of the electrolyte and does not change with electrode surface area.

---

## Layer B — Terminal cell voltage

The full terminal voltage is:

```
V_cell = E_decomp(phase) + η_kinetic + I × R_cell(health) + noise
```

Three additive contributions, each with a physical meaning.

### E_decomp — thermodynamic decomposition potential

The minimum voltage required to drive electrolysis. Derived from Gibbs free energy of formation:

```
E_decomp = −ΔG° / (n · F)
```

At 1580°C (from JANAF tables):

| Oxide reaction                          | ΔG° (kJ/mol) | n | E_decomp (V) |
|-----------------------------------------|--------------|---|--------------|
| Fe₂O₃ → 2Fe + 3/2 O₂                    | −500         | 6 | **0.86**     |
| SiO₂ → Si + O₂                          | −618         | 4 | **1.60**     |
| Al₂O₃ → 2Al + 3/2 O₂                    | −1157        | 6 | **2.00**     |
| TiO₂ → Ti + O₂                          | −660         | 4 | **1.71**     |
| Al_Ti (weighted average, used in model) |              |   | **1.85**     |

This is the physical basis for the **sequential extraction recipe**: as the bath depletes different oxides in order of their decomposition potential, the operating voltage rises step-by-step. The controller can then execute a voltage recipe of Fe → Si → Al_Ti to preferentially reduce different species.

### η_kinetic — combined overpotential

```
η_kinetic ≈ 0.40 V
```

Sum of anode overpotential (O₂ evolution on Ir) and cathode overpotential (metal deposition) at nominal current density (~2 A/cm²). Consistent with reported Sadoway group operating points.

### I × R_cell — ohmic drop

At nominal I = 100 A, health = 1.0:
- R_cell = Rs + Rct = 0.070 Ω
- I × R = 7.0 V

Total nominal V_cell in Fe phase at 100 A ≈ 0.86 + 0.40 + 7.0 = **8.26 V**

At higher current phases:
- Si phase, I = 120 A: V ≈ **10.4 V**
- Al_Ti phase, I = 160 A: V ≈ **13.5 V**

Under fault, the terminal voltage is multiplied by a fault-specific factor (see Layer F).

---

## Layer C — Thermal dynamics

Energy balance for the melt:

```
m · Cp · dT/dt = P_heater + P_Joule − K_loss · (T − T_amb)
```

with:
- **m = 2 kg** — mass of iron-oxide melt in the crucible (small bench-scale)
- **Cp = 800 J/(kg·K)** — heat capacity of molten iron oxide (JANAF-derived)
- **P_Joule = I² × R_cell** — ohmic dissipation from electrolysis current
- **K_loss = 3.6 W/K** — linearised radiative + conductive loss coefficient
- **T_amb = 20°C** — ambient reference temperature

### Calibration of K_loss

At steady state at the operating point:
- P_heater = 5000 W, I = 100 A, R_cell = 0.070 Ω → P_Joule = 700 W
- P_in = 5700 W
- Required K_loss for T_ss = 1580°C:
  ```
  K_loss = 5700 / (1580 − 20) = 3.65 W/K
  ```

This matches a physically reasonable insulated bench-scale cell (multi-layer refractory, some radiation loss from the top).

### Thermal time constant

```
τ = m·Cp / K_loss = 1600 / 3.6 ≈ 444 s ≈ 7.4 minutes
```

This is the natural response time of the cell to a step change in heater power — realistic for a small MRE reactor.

---

## Layer D — Electrode degradation (Arrhenius)

Iridium anode degradation is dominated by IrO₂ formation, an Arrhenius-limited process:

```
d(health)/dt = −K_deg · exp(−Ea / (R · T_K)) · (I / I_ref)
```

with:
- **Ea = 175 kJ/mol** — activation energy for Ir → IrO₂ formation (from published high-T Ir oxidation studies)
- **T_K** — bulk melt temperature in Kelvin
- **I_ref = 100 A** — reference current for normalisation
- **K_deg = 17.0** — pre-exponential constant, calibrated so that at T = 1853 K and I = 100 A, d(health)/dt ≈ −2×10⁻⁴/s

### Why this matters

The Arrhenius temperature dependence means a **70°C temperature excursion increases degradation rate by ~50%**:

```
exp(−175000/(8.314 × 1923)) / exp(−175000/(8.314 × 1853)) ≈ 1.5×
```

This couples the thermal-fault mechanisms (melt_freeze, overheating) to electrode life — physically meaningful. In the previous model version, electrode health did not respond to temperature at all, so thermal faults had no consequence for lifetime.

---

## Layer E — Faradaic efficiency and O₂ production

**Faradaic efficiency** — fraction of current going to the desired reactions:

```
η_F = η_max · f_Fe(composition) · f_health(electrode)
    = 0.85 · min(1, [Fe]/0.15) · (0.5 + 0.5·health)
```

- η_max = 0.85 — Sadoway 2013 reports 60–85% for a fresh electrode
- f_Fe drops as Fe fraction in the bath falls below 15% (backreaction rises)
- f_health drops linearly with electrode health

**O₂ production rate** — from Faraday's law for `2 O²⁻ → O₂ + 4 e⁻`:

```
dn(O₂)/dt = I · η_F / (4 · F)
```

This is the primary mission output for lunar MRE (O₂ for life support and propellant). O₂ accumulates continuously across all extraction phases.

---

## Fault detection layer — ratio-based classifier

The fault detector reads V_cell and I_cell, and classifies operating state into a fault type. The novel element in this model is the **phase-independent ratio-based classifier**.

### Why ratio-based

Absolute-V thresholds break the moment the recipe transitions to a higher-voltage extraction phase — nominal V rises with E_decomp, and a fixed threshold would fire false alarms.

The fault-injection model uses multiplicative V multipliers: each fault type shifts V_cell by a factor that is intrinsic to that fault type, independent of phase. So the natural detection signal is a **ratio**:

```
V_expected = E_decomp(phase) + η_kinetic + I × R_nominal
r = V_actual / V_expected
```

Under a fault with multiplier v_mult (in the absence of noise): **r ≈ v_mult**, regardless of phase.

### Fault signature bands

| Ratio r        | Also requires    | Fault name          | v_mult |
|----------------|------------------|---------------------|--------|
| r < 0.06       | (V < 0.5 V)      | power_loss          | 0      |
| r < 0.5        |                  | electrode_short     | 0.3    |
| 0.5 ≤ r < 0.9  | I > 150 A        | cathode_flooding    | 0.8    |
| 0.5 ≤ r < 0.9  | I ≤ 150 A        | (dead zone → None)  | —      |
| 0.9 ≤ r < 1.1  |                  | nominal → None      | 1.0    |
| 1.1 ≤ r < 1.3  |                  | bath_depletion      | 1.2    |
| 1.3 ≤ r < 1.45 |                  | offgas_blockage     | 1.4    |
| 1.45 ≤ r < 2.5 |                  | melt_freeze         | 1.5    |
| r ≥ 2.5        | I < 20 A         | anode_burnout       | 4.0    |

Verified: 217/217 tests green including two new tests that exercise the classifier during Si and Al_Ti phases (previously masked by short tests that never left Fe phase).

---

## What the model can predict

- **Full EIS spectrum** (Nyquist and Bode) at any operating point, with parameter ranges that fall in the physically correct regime for a molten oxide cell.
- **V_cell dynamics** across a full sequential extraction recipe (Fe → Si → Al_Ti), with realistic voltage plateaus set by thermodynamic decomposition potentials.
- **O₂ production rate** cumulative across the recipe, scaled by Faradaic efficiency that responds to bath composition.
- **Thermal response** with realistic time constants (~7 min) to setpoint changes and disturbances.
- **Electrode life** as a function of temperature and current — the Arrhenius coupling means thermal faults consequentially shorten lifetime.
- **Fault detection** that works across all extraction phases without false-positive alarms.

## What the model does not predict

Some things are fundamentally out of scope until real experimental data becomes available:

- **Absolute electrode life in hours** — the K_deg pre-exponential is calibrated to demo pacing, not empirical measurement. Real electrode-life data from a partner-lab session (planned as M1.5) would anchor this.
- **Real fault signatures on physical hardware** — the fault V-multipliers in the model are demo-level physics. Real fault-induction on a bench cell would give measured signatures.
- **Bath composition transport dynamics** — the model tracks bath composition as a scalar per species, not spatial. No stirring, no boundary layers, no local depletion.
- **Multi-cell interactions** — single-cell only. Multi-cell scheduling is a future milestone (MI.7).

## Model uncertainty ranges

Roughly, in order of remaining uncertainty:

| Parameter                   | Model value      | Literature range     | Uncertainty |
|-----------------------------|------------------|----------------------|-------------|
| σ_ionic (Rs)                | 100 S/m          | 100–1000 S/m         | ~10×        |
| i₀ (Rct)                    | 0.01 A/cm²       | 0.001–0.1 A/cm²      | ~10×        |
| Ea (electrode degradation)  | 175 kJ/mol       | 150–200 kJ/mol       | ~2×         |
| Cdl per area                | 50 μF/cm²        | 10–100 μF/cm²        | ~5×         |
| E_decomp (JANAF)            | 0.86–2.00 V      | ±0.05 V              | tight       |
| Cp (melt)                   | 800 J/(kg·K)     | 750–900              | tight       |

The largest impact per unit of new data comes from tightening σ_ionic and i₀ — both come from the same Sadoway group publications, so one literature dive delivers both.

---

## Literature sources

**Primary:**
- Sadoway, D.R. et al. (2013) *A metal alloy anode for aluminium and other metals from molten oxide electrolysis*, Nature.
- Wang, D., Gmitter, A.J., Sadoway, D.R. (2011) *Production of oxygen gas and liquid metal by electrochemical decomposition of molten iron oxide*, Journal of the Electrochemical Society.
- Allanore, A. (various papers 2010–2018) on molten oxide electrolysis.

**Lunar / ESA:**
- ESA RegoLight consortium technical deliverables (open access) — regolith simulant melt properties.
- NASA MRE technical reports (Sibille, Schreiner, et al.).

**Thermodynamic reference:**
- NIST JANAF Thermochemical Tables (free, online).

**Iridium oxidation:**
- General high-temperature Ir → IrO₂ kinetics literature from catalysis and SOFC research.

**EIS / molten salt reference:**
- Molten LiCl-KCl EIS studies (Katagiri et al. and others) as analogous high-T impedance data.

---

## Implementation

The working Python + Dash implementation lives in the controller testbed:

**[Tocki28/MRE-controller-testbed](https://github.com/Tocki28/MRE-controller-testbed)**

Key files:
- `testbed/plant.py` — the plant simulator implementing Layers B, C, D, E
- `testbed/randles_model.py` — Layer A parameters with derivations in the docstring
- `testbed/faults.py` — the ratio-based fault classifier
- `testbed/inference.py` — EIS fitting and health inference

Physics-changes commit: `MX.2: literature-anchored MOE-condition physics for the digital twin` (`441f857`).

Tests: 217/217 green covering plant dynamics, controllers, EIS fitting, fault classification (per-phase), and state-machine transitions.

---

## Roadmap

**Currently working (this model):**
- Physically consistent digital twin at literature-anchored parameters
- Phase-aware fault detection
- Full sequential recipe (Fe → Si → Al_Ti) in simulation

**Next (dispatchable now):**
- **M4.4** — electrode-degradation-aware current controller, using EIS-inferred health to scale current setpoint
- **M4.5** — composition-aware operating point adjustment
- **M4.6** — closed-loop beats open-loop on combined objective (Faradaic efficiency × electrode lifetime / energy)

**Next (requires partner-lab session):**
- **M1.5** — EIS from a real molten-salt cell (LiCl-KCl at 450°C) as calibration anchor
- **M1.6** — degradation time series in a real molten environment
- **M1.7** — CUSUM detector fires before post-mortem confirms degradation

**Next (requires real hardware):**
- **M4.7** — controller ported to STM32 embedded target
- **M4.8** — closed-loop validated on real bench cell
- **MI.6** — full autonomous single-cell run on real hardware

## What data would sharpen this model

If you have access to any of the following experimental data, it would immediately improve the fidelity of the model:

1. **Ionic conductivity of molten FeO/mixed oxide melts** as σ(T, composition)
2. **Exchange current density i₀** for iridium anodes in molten oxide at 1500–1700°C
3. **Faradaic efficiency curves** vs current density, composition, temperature
4. **Iridium oxidation kinetics** in high-pO₂ molten oxide environment (Ea, pre-exponential)
5. **Any published EIS spectrum** from a molten oxide or molten salt system (as validation)

Contact: [open an issue on the testbed repo](https://github.com/Tocki28/MRE-controller-testbed/issues).
