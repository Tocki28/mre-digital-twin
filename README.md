# MRE Digital Twin

A literature-anchored, physically consistent digital twin of a Molten Regolith Electrolysis (MRE) cell — the autonomous brain layer for lunar and terrestrial molten-oxide electrolysis reactors.

**Full model description:** [MODEL.md](MODEL.md)

**Working implementation:** [Tocki28/MRE-controller-testbed](https://github.com/Tocki28/MRE-controller-testbed)

## What is this

MRE (Molten Regolith Electrolysis) — also called MOE (Molten Oxide Electrolysis) in terrestrial applications — electrochemically reduces metal oxides in a ~1600°C molten oxide bath. It produces:

- **O₂** at the anode (mission-critical for lunar life support and propellant)
- **Mixed metal alloy** at the cathode (iron + silicon + aluminium + titanium)

The chemistry is proven (MIT Sadoway group, Boston Metal, ESA RegoLight). The **autonomous operation layer** — the brain that runs the process without human operators — does not exist publicly. This project builds that brain, starting with a physically faithful simulation.

## Why a physics-based digital twin

Building a controller against a phenomenological model (curve-fitting to demo data) produces a controller that only works for the demo. Building a controller against a literature-anchored physics model produces one that transfers to real hardware.

Every parameter in this twin is derived from published literature: Sadoway/MIT publications, ESA RegoLight consortium data, NIST JANAF thermochemical tables, and general high-temperature iridium oxidation kinetics. No parameter is tuned to match a demo.

## Structure

- [MODEL.md](MODEL.md) — full physics description with derivations, literature sources, and uncertainty ranges
- Implementation lives in the separate [MRE-controller-testbed](https://github.com/Tocki28/MRE-controller-testbed) repository

## Status

- Physics-faithful single-cell model in simulation ✅
- Phase-aware fault detection ✅
- Closed-loop electrode-life-aware control — in progress
- Real molten-salt EIS calibration — pending partner-lab session
- Real-hardware validation — future milestone

See [MODEL.md § Roadmap](MODEL.md#roadmap) for the full milestone plan.
