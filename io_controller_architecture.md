# ADR-001: General-Purpose J1939 I/O Controller

**Status:** Proposed (Decisions 1–6 locked; see below)
**Date:** 2026-07-11
**Deciders:** Hardware lead, firmware lead, whoever owns the vehicle integration / harness
**Context toolchain:** code-first schematic + PCB (`pcb-toolchain`, SKiDL 2.2.3 / KiCad 10)

**Locked this round:**
- I/O count = **8 general-purpose channels** (drives Decision 4).
- **Safety target: PLr = d per ISO 19014** (earth-moving machinery functional safety,
  PL-methodology aligned with ISO 13849-1) — supersedes the earlier "not safety-certified"
  non-goal. Drives Decisions 1, 2, and new Decision 6.
- MCU = **NXP S32K344** (dual-core lockstep Cortex-M7, ASIL-D/SIL-3 rated) — Decision 1.
- Power + CAN + supervisor = **NXP FS26 Safety SBC** (replaces the non-safety UJA1169) — Decision 2.

---

## Context

We need a **general-purpose I/O controller** — a rugged, configurable node that lives on
a heavy-duty vehicle / off-highway machine (truck, ag, construction, marine) and exposes a
mix of digital and analog I/O to the rest of the machine over **SAE J1939 CAN**.

"General purpose" and "configurable" are the load-bearing words. The same board should be
deployable as a body controller, a sensor concentrator, an auxiliary lighting/solenoid
driver, or a retrofit gateway — differentiated mostly by firmware and by which front-end
options are populated, not by a new layout each time.

### Forces at play (the operating environment drives most decisions)

| Force | Consequence for the design |
|---|---|
| **12 V / 24 V vehicle rails, 9–32 V continuous** | Wide-Vin front end; can't assume a clean 5 V. |
| **Load dump, reverse polarity, jump-start, cranking dips** (ISO 7637-2 / ISO 16750) | Reverse-polarity block, TVS clamping, buck that rides through 40+ V transients and 6 V cranking brownouts. |
| **J1939 physical layer** = ISO 11898-2 high-speed CAN, 250 kbps (classic) / 500 kbps, **29-bit** extended IDs | Need real CAN hardware + proper transceiver, TVS, common-mode choke, optional split termination. |
| **Electrically noisy, EMC-tested** | Filtering on every I/O; ground strategy matters; smart drivers over bare MOSFETs. |
| **Harsh mechanical / sealed** | Automotive sealed connector (Deutsch DT/DTM), conformal-coat friendly layout. |
| **Field-configurable I/O** | Each channel's *personality* (input vs output, range, pull direction, wetting current) should be software- or population-selectable. |
| **Field-updatable** | Firmware update over CAN (J1939-73 / UDS-on-CAN) — no pulling boards. |
| **PLr = d (ISO 19014)** | Category 3-class architecture: single-fault tolerance + diagnostic coverage, high MTTFd, CCF ≥ 65 — needs a lockstep/safety-rated MCU, a safety companion IC, and an explicit fault-detection strategy per channel (see Decision 6). |

### Non-goals (scope fences)

- **Not targeting PLe** or a fully redundant dual-controller architecture — PLr = d is the
  ceiling for this design; a higher target would likely force a second, diverse MCU channel.
- Not CAN-FD-mandatory — J1939 classic is the baseline; CAN FD is a *free option* since the
  selected MCU/transceiver support it.
- Not isolated by default (isolation is an option, called out below).
- The MCU/SBC choice here is *necessary but not sufficient* for a PLr = d claim — MTTFd/DCavg/CCF
  calculations, a documented safety concept, and (typically) third-party functional-safety
  assessment are still required and are out of scope for this ADR.

---

## Decision (summary)

Build a **single 4-layer board** around four blocks, each chosen to be reconfigurable in
firmware and to fail safe:

1. **MCU: NXP S32K344** — dual-core lockstep Arm Cortex-M7, ASIL-D/SIL-3 safety manual,
   3× FlexCAN/CAN-FD. Selected to meet the **PLr = d (ISO 19014)** safety target; it's a
   drop-in upgrade from the earlier S32K144 candidate — same vendor toolchain, same SBC-pairing
   pattern. **STM32G4** is retained as the non-safety, cost-reduced variant option (Decision 1)
   for roles that don't need the safety rating.
2. **Power + CAN + supervision collapsed into a Safety System Basis Chip (Safety SBC)** —
   **NXP FS26**: integrates the CAN transceiver, wide-Vin buck/LDO for 5 V/3.3 V, an
   ASIL-D windowed watchdog, independent ADC/voltage monitoring, and dual-channel safety-enable
   paths — the safety-rated sibling of the UJA1169 originally proposed. This is the key part
   that turns "watchdog + diagnostics" into an actual PLr = d diagnostic-coverage contributor.
   A **non-safety discrete fallback** (TCAN1051 + buck + LDO + external watchdog) remains
   documented for the cost-reduced variant.
3. **8 identical Universal GP Channels** — at this scale (8, not 20+), a dedicated
   switch-matrix IC (MSDI) is unnecessary overhead; instead every channel is the *same*
   reusable sub-circuit wired to one MCU pin (GPIO/ADC/TIM-capable) with DNP-populated
   legs that select its personality per board build:
   - **Output leg:** shared across channel pairs via Infineon **PROFET BTS7008-2EPA**
     (dual, current-sense, short/OT/OC protected) — 4× ICs cover all 8 channels as
     protected high-side outputs; DNP low-side leg (logic MOSFET) as a cheaper alternative.
   - **Digital-input leg:** DNP pull-up/pull-down network selects switch-to-ground vs
     switch-to-battery sensing, with clamp/TVS protection.
   - **Analog-input leg:** DNP divider (0–5 V / 0–10 V), DNP sense resistor (4–20 mA loop),
     or DNP pull-up (NTC) feeding the MCU's native ADC.
   - **Frequency/capture leg:** same pad routes to a timer-capture-capable MCU pin for
     PWM/frequency inputs when needed — no extra hardware.
   This is the exact same "one parameterized function, called N times" shape as
   `non_inverting_stage()` in `circuits/opamp_gain_stages.py` — each channel becomes one
   SKiDL function call.
4. **Auxiliary block:** I²C **EEPROM** for config/NodeID, diagnostic LEDs, SWD debug,
   optional VR-sensor conditioner (MAX9926) for frequency/speed inputs, optional isolation,
   Deutsch sealed connector, and a CAN-bootloader-capable memory map.

---

## Reference architecture (block diagram)

```
          Deutsch DT sealed connector(s)
   ┌───────────────────────────────────────────────────────────────┐
   │  VBAT(9–32V)   GND   CAN_H  CAN_L   CH1..CH8 (universal)        │
   └───┬─────────────┬──────┬──────┬───────────┬────────────────────┘
       │             │      │      │           │
  ┌────▼─────┐       │  ┌───▼──────▼───┐       │
  │ Reverse- │       │  │  CAN TVS +   │       │   ┌───────────────────────────┐
  │ polarity │       │  │ common-mode  │       │   │  CH1..CH8                  │
  │  P-FET   │       │  │   choke      │       ├──▶│  UNIVERSAL GP CHANNEL ×8   │
  └────┬─────┘       │  └───┬──────────┘       │   │  each = 1 MCU pin +        │
       │ VBAT_prot   │      │ CANH/L           │   │   • output leg: PROFET     │
  ┌────▼─────────────▼──────▼───────────────┐  │   │     BTS7008-2EPA (4 IC ÷8) │
  │   SAFETY SYSTEM BASIS CHIP (FS26)       │  │   │     DNP low-side alt       │
  │  wide-Vin buck → 5V  ┐                  │  │   │   • digital-in leg: DNP    │
  │  LDO → 3.3V          ├─ rails           │  │   │     pull-up/dn, sw-GND/BAT │
  │  CAN transceiver ────┼─ to MCU FDCAN    │  │   │   • analog-in leg: DNP     │
  │  ASIL-D windowed WDG ┤                  │  │   │     divider/4-20mA/NTC     │
  │  indep. ADC/V monitor┤                  │  │   │   • freq/capture: to TIM   │
  │  dual-ch safety-enable┘                 │  │   └───────────────────────────┘
  └───────────────┬─────────────────────────┘  │
                  │ 3.3V, WDG, FDCAN, safety-en │
          ┌───────▼─────────────────────────┐   │
          │      MCU — NXP S32K344          │───┘
          │  Lockstep dual Cortex-M7        │
          │  FDCAN×3 · ADC ×8 · TIM · SWD   │
          │  ASIL-D / SIL-3 safety manual   │
          └───────┬──────────┬──────────────┘
                  │ I2C       │ SWD
            ┌─────▼────┐  ┌───▼────┐
            │ EEPROM   │  │ SWD hdr│      + status LEDs, temp sense,
            │ 24LC256  │  └────────┘        DNP isolation (opt)
            └──────────┘
```

---

## Options Considered

### Decision 1 — MCU / CAN controller ✅ **locked: S32K344, driven by PLr = d**

| Option | Complexity | Cost | J1939 fit | Safety fit (PLr = d) | Notes |
|---|---|---|---|---|---|
| **A. NXP S32K344** ✅ **locked** | Med-High | $$$ | 3× FlexCAN + CAN-FD, AEC-Q100 | **Lockstep dual Cortex-M7, ASIL-D/SIL-3 safety manual, FMEDA available** | Drop-in step up from the earlier S32K144 non-safety pick; same NXP toolchain, pairs directly with FS26 |
| B. Infineon AURIX TC3xx (e.g. TC375) | High | $$$ | Excellent | Excellent — safety island + lockstep, most field-proven in earth-moving/ag PLd-e controllers | Strong alternative if headroom toward PLe is wanted, or if the team already has AURIX tooling |
| C. TI Hercules TMS570/RM4x | Med-High | $$ | Good (needs external transceiver mgmt) | Very good — dual-core lockstep Cortex-R5, long IEC 61508 SIL3/ASIL-D pedigree | Thinner native automotive/J1939 ecosystem than A/B |
| D. STM32G4 (FDCAN) — non-safety variant | Low | $ | bxCAN/FDCAN, 250k/500k easy | **None** (single core, no lockstep) | Retained as the cost-reduced option for non-safety-rated roles only |
| E. STM32 + external MCP2515 SPI CAN | Med | $ | classic 2.0B only, SPI-throttled | None | Avoid — SPI CAN bottlenecks throughput; only if a mandated MCU has no CAN |

**Why A over B/C:** AURIX (B) has the strongest off-highway safety track record and is a
legitimate first choice if the team has TriCore experience; Hercules (C) is proven but has a
weaker native CAN/automotive ecosystem. S32K344 (A) wins here because it's the *minimal-disruption*
path from the architecture already in place — same vendor as the previously-selected S32K144,
same FS26 safety-SBC pairing pattern already documented for UJA1169 — while still meeting the
ASIL-D/SIL-3 bar that maps onto PLr = d.
**Why D is not eliminated:** a non-safety-rated cost-reduced SKU (body-lighting role, no PLr
target) can still ship on STM32G4; the safety architecture is additive, not universal.

### Decision 2 — Power + transceiver + supervisor ✅ **locked: FS26 Safety SBC**

| Dimension | A. Safety SBC (NXP FS26) ✅ **locked** | B. Non-safety SBC (UJA1169/TLE9263) | C. Discrete (TCAN1051 + buck + LDO + TPS3813 WDG) |
|---|---|---|---|
| Part count | **Low** (one IC does 4+ jobs) | Low | High |
| BOM cost | $$$ | $$ | $ per part, more parts + passives |
| Wide-Vin / transient handling | **Built-in, automotive-qualified** | Built-in | You design & validate it |
| Watchdog / safe-state | **ASIL-D windowed WDG, independent ADC/voltage monitor, dual-channel safety-enable** | Windowed WDG (non-safety-rated) | Separate supervisor to place & prove |
| Diagnostic coverage contribution (ISO 19014) | **Directly supports Category-3 DCavg via monitored rails + safety outputs** | None claimed | None claimed |
| CAN wake / low-power (sleep on bus) | Yes | Yes | Extra logic |
| Flexibility / no vendor lock | Lower | Lower | **Higher** |

**Recommendation:** FS26 (Option A) — required once the PLr = d target is locked, since it's
the part that turns the SBC's watchdog from "good practice" into a documented, ASIL-D-rated
diagnostic-coverage contributor for the ISO 19014 safety case. **UJA1169 (B)** remains the
pick for the non-safety cost-reduced STM32G4 variant. The fully discrete path (C) stays
documented for supply-chain flexibility but isn't the primary path for either variant now.

### Decision 3 — Output stage

| Option | Protection / diagnostics | Best for |
|---|---|---|
| **Smart high-side (PROFET BTS7008-2EPA)** ✅ | Over-current, over-temp, short, **current-sense feedback** | Lamps, solenoids, relay coils, anything to +V |
| Low-side driver array (TPL7407L / ULN2003) | Freewheel diodes, no per-ch sense | Relays, low-cost loads switched to GND |
| Bare logic-level MOSFET + gate R | None (you add TVS/flyback) | Cost-critical, low-stakes loads only |
| Half-bridge (DRV8xxx) | Full, bidirectional | Motors/actuators (add only if needed) |

**Recommendation:** Smart high-side as the default output personality (diagnostics matter on
a vehicle), with a couple of **jumper/DNP low-side channels** for cheap relay switching.
Every output pad also routes to an MCU pin so firmware sees load current / fault flags.

### Decision 4 — Configurable I/O strategy at 8 channels ✅ **locked**

| Option | Fit at 8 channels | Notes |
|---|---|---|
| **Universal per-channel front end on native MCU pins** ✅ | **Best fit** | 8 pins is well inside one MCU's GPIO/ADC/TIM budget; DNP legs give full personality control per channel without a dedicated switch IC |
| MC33972A MSDI (SPI, 22ch) | Overkill | Its value is amortizing SPI/wetting-current logic across *many* (12+) inputs; at 8 channels it adds an IC, SPI wiring, and cost for no benefit — **dropped from the default BOM**, kept as a scale-up path (see Appendix) |
| I/O expander (MCP23017 / PCA9555) | Unnecessary | MCU already has enough native pins for 8 channels |
| External ADC (ADS1115 / MCP3208) | Optional only | MCU's native ADC covers 8 analog channels; add only if a specific channel needs better resolution/PGA than the MCU offers |

**Recommendation:** one **Universal GP Channel** sub-circuit, instantiated 8×, each tied to
one MCU pin capable of GPIO + ADC + timer-capture. Personality (output / digital-in /
analog-in / frequency-in) is selected by which DNP legs are stuffed, matching whatever role
the board ships in. This keeps the schematic to a single reusable block instead of three
separate input/output subsystems, and maps directly onto SKiDL as one parameterized function
called 8 times.

### Decision 5 — Connector & isolation

- **Connector:** Deutsch **DT** series (sealed, 12 A, common in the J1939 world); expose the
  CAN backbone on the standard J1939 9-pin Deutsch if this node sits on the main bus.
- **Isolation:** *option, not default.* Add an **ISO1042** isolated transceiver + isolated
  DC-DC footprint (DNP) for cases where ground offset / surge isolation is required. Most
  J1939 nodes are non-isolated; keep it a stuff option to avoid cost/latency on every unit.

### Decision 6 — Category architecture for PLr = d (ISO 19014) ✅ **locked**

PLr = d is a system claim, not a chip claim. The S32K344 + FS26 pairing is necessary but not
sufficient — the *architecture* around them has to reach Category 3-equivalent single-fault
tolerance with adequate diagnostic coverage.

| Option | Fault tolerance | Cost/complexity | Notes |
|---|---|---|---|
| **A. Lockstep MCU + Safety SBC, single physical channel** ✅ recommended starting point | Internal: lockstep cores cross-check every instruction (catches core/logic faults); FS26 independently monitors rails, watchdog, and can force a safe state | Lowest added cost — no duplicate I/O hardware | Covers the *processing* channel well; does **not** by itself cover a fault in a shared sensor/actuator path (e.g., a stuck output leg) — that's covered per-channel by the PROFET current-sense/fault-flag readback already in Decision 3, read independently by the MCU and cross-checked against commanded state |
| B. Diverse dual-channel (add a small second MCU as an independent monitor) | Strongest — true Category 3 diverse redundancy, protects against common-mode MCU silicon defects | Higher — second MCU, second firmware image, more board area | Reserve for channels/functions where a single-channel argument (A) can't reach the required DCavg, or if a future PLe variant is needed |
| C. Category 2 (periodic self-test only, no continuous monitoring) | Weakest | Lowest | **Rejected** — PLr = d is a stretch for Category 2 on most machine-control functions; the lockstep MCU + safety SBC route (A) is barely more expensive and reaches Category 3-class coverage |

**Recommendation:** Option A — lockstep S32K344 + FS26 as the single physical channel, with
**every output channel's fault/current-sense readback treated as the diagnostic path**
(commanded state vs. PROFET fault flag vs. current-sense ADC reading, cross-checked in
firmware) and **every safety-relevant input** using the FS26's independent ADC/voltage
monitor as a second measurement path where the function warrants it. This is the standard,
proven way vendors like NXP structure ASIL-D/PLd single-channel arguments, and it's the
lowest-disruption option relative to the architecture already locked in Decisions 1–4.
**Escalate to Option B** only for a specific function that can't reach adequate DCavg this way,
or if a later variant needs to target PLe.

---

## Trade-off Analysis (the decisions that actually shape the board)

1. **SBC vs discrete is the pivotal call.** The SBC buys qualified transient handling,
   integrated watchdog, and CAN wake at the cost of vendor lock and a pricier single IC.
   For a *general-purpose* board meant to be trusted in many machines, the reliability and
   bring-up simplicity win — but we mitigate lock-in by keeping a validated discrete BOM.

2. **"Configurable GPIO" is a layout problem, not a firmware-only problem.** True flexibility
   comes from a *universal analog/digital front end* per channel (DNP-selectable dividers,
   sense resistors, pull networks) plus smart drivers, not from toggling MCU pin modes. At
   8 channels this stays a single reusable sub-circuit (no dedicated switch-matrix IC needed);
   we pay in a slightly busier per-channel schematic and gain one SKU that covers many roles.
   If a future variant needs to scale well past ~12 inputs, revisit the MC33972A MSDI path
   (Appendix) rather than growing native GPIO further.

3. **CAN FD is a cheap hedge.** Choosing an FDCAN MCU + FD-capable transceiver costs nothing
   extra today and future-proofs against J1939-on-CAN-FD without a respin. We default to
   classic J1939 (250 k) in firmware.

4. **Diagnostics-by-default.** Smart high-side drivers and the MSDI cost more than bare
   MOSFETs/resistors, but on a vehicle the current-sense + fault-flag telemetry is what makes
   the node observable over J1939. This is a deliberate cost-for-observability trade.

5. **External watchdog is non-negotiable** even though it feels redundant with the MCU. The
   SBC's windowed watchdog + safe-state is the cheapest path to it.

6. **PLr = d reshapes the MCU/SBC choice but not the I/O architecture.** Locking S32K344 +
   FS26 (Decisions 1–2) and the single-channel-with-diagnostics approach (Decision 6) satisfies
   the safety target while leaving the Universal GP Channel design (Decision 4) and output
   diagnostics (Decision 3) unchanged — they were already built to expose fault/current-sense
   data, which turns out to *be* the diagnostic-coverage story for Category 3. The safety pivot
   cost is concentrated almost entirely in the MCU/SBC line items ($ increase) and firmware
   (cross-checking commanded vs. sensed state), not in a redesign of the I/O front end.

---

## Consequences

**What becomes easier**
- One SKU covers many machine roles; product variants become a BOM/firmware choice.
- Bring-up is simpler (SBC = one power/CAN/WDG block to debug).
- Every I/O channel is observable over J1939 (load current, fault flags, input states).
- Field firmware update over CAN; config (NodeID, ranges) in EEPROM, no reflash to reconfigure.

**What becomes harder**
- Schematic and BOM are larger/busier because of the universal front ends and DNP options.
- SBC introduces vendor dependency (mitigated by the documented discrete fallback).
- More thorough EMC/transient validation is required than for a benign 5 V board.
- Firmware must own a real configuration layer (per-channel personality, J1939 PGN/SPN map).
- BOM cost rises meaningfully (S32K344 + FS26 vs. STM32G4 + UJA1169) and firmware must
  implement the diagnostic cross-checks (commanded vs. sensed state) the PLr = d claim relies on.
- A documented safety case (MTTFd/DCavg/CCF calculations, safety concept, likely third-party
  assessment) is now required and is real, ongoing scope beyond this ADR.

**What we'll need to revisit**
- Channel count vs board size once the target machine's I/O census is known.
- Whether isolation graduates from DNP option to default for specific deployments.
- Thermal budget if many high-side outputs run near their current limit simultaneously.
- Whether any specific function needs to escalate from Decision 6's Option A (single lockstep
  channel) to Option B (diverse dual-channel) once per-function DCavg is actually calculated.
- Whether a future variant needs to target PLe (would very likely force Option B).

---

## Recommended concrete BOM (first spin)

| Block | Part | Qty | Why |
|---|---|---|---|
| MCU | **NXP S32K344** — locked (safety variant) *(alt: STM32G431/473 for non-safety SKU)* | 1 | Lockstep dual Cortex-M7, ASIL-D/SIL-3, meets PLr = d target |
| Safety SBC (power+CAN+WDG+monitor) | **NXP FS26** — locked (safety variant) *(alt: UJA1169TK/F for non-safety SKU)* | 1 | transceiver + 5 V/3.3 V + ASIL-D watchdog + independent ADC/voltage monitor + safety-enable |
| GP channel — output leg | Infineon BTS7008-2EPA (dual) | 4 | covers all 8 channels as protected high-side; DNP low-side leg (logic MOSFET) per channel as cheaper alt |
| GP channel — input legs | passives only (DNP-populated per channel) | ×8 sets | digital pull-up/dn, 0–5V/0–10V divider, 4-20mA sense R, NTC pull-up — set per build |
| Freq/VR input (opt) | MAX9926 | 0–1 | only if a channel needs wheel/engine speed sensing |
| External precision ADC (opt) | ADS1115 | 0–1 | only if native MCU ADC resolution is insufficient |
| Config storage | 24LC256 (I²C EEPROM) | 1 | NodeID + per-channel personality config |
| Reverse polarity | P-FET (e.g. SQ4953) + gate zener | 1 | low-loss vs diode |
| CAN protection | PESD1CAN TVS + common-mode choke + split term | 1 set | robust bus |
| Isolation (opt, DNP) | ISO1042 + isolated DC-DC | 0–1 | ground-offset deployments |
| Connector | Deutsch DT series (+ J1939 9-pin) | — | sealed, standard |
| Debug | SWD 10-pin | 1 | programming/bring-up |

*(MC33972A MSDI intentionally excluded from the default BOM — see Decision 4 and Appendix.)*

---

## Action Items

1. [x] **I/O census** — 8 general-purpose channels (decided 2026-07-11).
2. [x] **Ratify Decision 2** (SBC vs discrete) — **Safety SBC, NXP FS26** for the safety
       variant (decided 2026-07-11, superseding the earlier UJA1169-only decision).
3. [x] **Lock MCU line** — **NXP S32K344** (lockstep, ASIL-D/SIL-3) for the safety variant,
       decided 2026-07-11 to meet **PLr = d per ISO 19014**; STM32G4 retained for a
       non-safety cost-reduced SKU.
4. [x] **Lock Category architecture for PLr = d** — Option A, single lockstep channel
       (S32K344 + FS26) with per-output fault/current-sense cross-checking as the diagnostic
       path (Decision 6), decided 2026-07-11.
5. [ ] **Design the Universal GP Channel** (one reusable sub-circuit, ×8) with DNP options
       for output (PROFET high-side / low-side), digital-in, 0–5 V / 0–10 V / 4–20 mA / NTC
       analog-in, and frequency-capture routing — incl. clamps and series protection.
6. [ ] **CAN physical layer:** TVS + common-mode choke + split (2×60 Ω + cap) termination,
       with termination as a DNP option (end-of-bus nodes only).
7. [ ] **Power budget & thermal:** worst-case simultaneous high-side load (up to 8 channels)
       → SBC buck rating, copper pour, and connector current per pin.
8. [ ] **Firmware architecture stub:** J1939 stack (address claim, PGN/SPN map), per-channel
       config model in EEPROM, CAN bootloader (J1939-73 / UDS) memory map, **plus the PLr = d
       diagnostic cross-checks** (commanded vs. PROFET fault flag vs. current-sense ADC per
       output channel; FS26 independent monitor readback).
9. [ ] **Safety case:** MTTFd, DCavg, and CCF calculations per ISO 19014/ISO 13849-1
       methodology using the NXP S32K344/FS26 safety manuals and FMEDA data; determine whether
       third-party functional-safety assessment is required.
10. [ ] **Scaffold in SKiDL:** create `circuits/io_controller.py` — power/SBC + MCU block,
       then a `universal_gp_channel()` function (mirroring `non_inverting_stage()` in
       `opamp_gain_stages.py`) called 8×.
11. [ ] **EMC/transient plan:** ISO 7637-2 pulses, ISO 16750 load dump, reverse-polarity and
       jump-start cases on the bench before committing to fab.

---

## Appendix — auxiliary functions considered (and where they landed)

| Aux function | Decision |
|---|---|
| Firmware update over CAN | **In** (bootloader, J1939-73/UDS memory map) |
| External watchdog / safe-state | **In** (via SBC) |
| CAN wake / sleep-on-bus low power | **In** (via SBC) |
| Non-volatile config (NodeID, ranges) | **In** (I²C EEPROM) |
| Output current-sense diagnostics | **In** (PROFET sense → ADC) |
| Frequency / VR speed input | **Option** (MAX9926, DNP) |
| Galvanic isolation | **Option** (ISO1042 + iso DC-DC, DNP) |
| Precision/extra analog | **Option** (ADS1115, DNP) |
| RTC / timestamping | **Deferred** (use J1939 time PGN or add DNP RTC) |
| On-board temp sense | **In** (cheap, aids thermal telemetry) |
| Status/diag LEDs | **In** |
| Second CAN channel / gateway role | **Revisit** (S32K has 3 FlexCAN if gateway needed) |
| MC33972A MSDI (>~12 digital inputs) | **Scale-up path, not default** — at 8 channels, native MCU pins + universal front end cover it; if a future variant needs a larger switch-input bank, reintroduce the MSDI as a separate input block rather than growing native GPIO count |
| PLr = d functional safety (ISO 19014) | **In** — lockstep S32K344 + FS26 Safety SBC, single-channel-with-diagnostics architecture (Decision 6) |
| Diverse dual-channel / PLe headroom | **Deferred** — escalation path documented in Decision 6, Option B, if a specific function's DCavg falls short or a future variant targets PLe |
