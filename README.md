# Hardware partitioning between 5G Vs 6G run on real deployment

[![CI: tests](https://github.com/rajibdash/HW-SW-partitioning-between-5G-and-6G-run/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/rajibdash/HW-SW-partitioning-between-5G-and-6G-run/actions/workflows/tests.yml)
[![Python 3.11 or later](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![C++17](https://img.shields.io/badge/C%2B%2B-17-00599C?logo=cplusplus&logoColor=white)](https://github.com/rajibdash/HW-SW-partitioning-between-5G-and-6G-run/tree/main/cpp)
[![Simulators need no packages](https://img.shields.io/badge/simulator_packages-none-2ea44f)](https://github.com/rajibdash/HW-SW-partitioning-between-5G-and-6G-run/tree/main/sim)
[![221 tests](https://img.shields.io/badge/tests-221-2ea44f)](https://github.com/rajibdash/HW-SW-partitioning-between-5G-and-6G-run/tree/main/tests)
[![RATs: 5G and 6G](https://img.shields.io/badge/RAT-5G_%2B_6G-1d4ed8)](https://github.com/rajibdash/HW-SW-partitioning-between-5G-and-6G-run/blob/main/README.md#12-hardware-partition-on-a-real-site)
[![Read the PDF](https://img.shields.io/badge/docs-PDF-B91C1C)](https://github.com/rajibdash/HW-SW-partitioning-between-5G-and-6G-run/blob/main/docs/5G_vs_6G_Hardware_Partitioning_Deployment.pdf)
[![Status: research](https://img.shields.io/badge/status-research-f59e0b)](https://github.com/rajibdash/HW-SW-partitioning-between-5G-and-6G-run/blob/main/README.md#132-roadmap)
[![License: MIT](https://img.shields.io/badge/license-MIT-64748b)](https://github.com/rajibdash/HW-SW-partitioning-between-5G-and-6G-run/blob/main/LICENSE)

**Author:** Rajib Dash

![Overview: a site whose radio, DSP cores and memory are shared by 5G and 6G, how the split moves in four stages, the main results, and the steps to a real site](./docs/images/overview.svg)

This document explains how the hardware of a mobile site can be divided between 5G and 6G when both run on it: antennas, radio units, DSP cores, memory, accelerators and power. It covers what each system gets, who decides, how the split changes as 6G traffic grows, and how to roll it out.

It also supports research on **hardware/software (HW/SW) co-design for baseband systems that run more than one radio access technology (RAT)**, with RAT workloads, a hardware model, worked cases and a simulator.

| If you want to... | Read |
| :--- | :--- |
| Get the final answer, and see what is still open | [Conclusion](#conclusion) |
| Know what the study is for | [Purpose, objectives and vision](#purpose-objectives-and-vision) |
| See how one site is divided between 5G and 6G | [Section 1.2](#12-hardware-partition-on-a-real-site) |
| Plan a rollout | [Section 7.5](#75-from-partition-to-real-deployment) |
| Understand the problem | Sections 1 to 3 |
| See the complete base station hardware | [Section 6.1](#61-complete-base-station-hardware) |
| Compare vendor platforms | [Section 6.3](#63-vendor-platforms) |
| See how Layer 1 is divided, also with Carrier Aggregation | [Section 7.6](#76-layer-1-between-5g-and-6g-with-carrier-aggregation) |
| Follow the design steps | [Section 6.4](#64-design-flow) |
| Set up a simulation | Sections 4 to 9 |
| Study the MRSS arbitrator | [Section 8](#8-mrss-arbitrator-design-for-an-ericsson-type-baseband) |
| See worked examples | [Section 10](#10-illustrative-cases) |
| Run a first calculation | [Section 11](#11-calculations-and-simulators) |
| Run the simulators | [Section 11.3](#113-slot-by-slot-simulator) for one carrier, [sections 11.4](#114-several-carriers-with-different-slot-lengths) and [11.5](#115-several-carriers-with-tdd) for several, [section 11.6](#116-uplink-power-limits) for uplink power, [section 11.7](#117-beams) for beams, [section 11.8](#118-neighbor-cells) for neighbor cells, [section 11.9](#119-control-regions) for control regions, [section 11.11](#1111-neighbor-cells-with-their-own-arbitrator) for several cells, [section 11.12](#1112-carrier-aggregation) for Carrier Aggregation, [section 11.13](#1113-sensing-and-edge-ai) for sensing and edge AI, [section 11.14](#1114-6g-carrier-of-200-mhz) for a 6G carrier of 200 MHz |
| Check how far the numbers can be trusted | [Section 12](#12-assumptions-and-open-points) |
| See what the study has found so far | [Section 1.5](#15-findings-so-far) |
| See what comes next | [Section 13](#13-future-improvements) |
| Look up power, cost or chip data | [Reference A](#reference-a-specification) and [Reference B](#reference-b-accelerators) |
| Look up an abbreviation | [Reference D](#reference-d-abbreviations) |

**Status:** this repository holds documentation, two small analytic scripts, a [Layer 1 calculator](#76-layer-1-between-5g-and-6g-with-carrier-aggregation), a [slot-by-slot simulator](#113-slot-by-slot-simulator) for the MRSS arbitrator and a [simulator for several carriers](#114-several-carriers-with-different-slot-lengths). A third simulator runs [several cells](#1111-neighbor-cells-with-their-own-arbitrator). The arbitrator also exists in [C++](#1110-arbitrator-in-c). The numbers are model results or design targets, except for the trial results cited in sections 1.2 and 3.2 and the decision times measured in section 11.10.

**Quick start:** you need Python 3.11 or later and nothing else. Only the C++ version in [section 11.10](#1110-arbitrator-in-c) also needs a compiler. `python3 --version` shows yours. The Python that comes with macOS is older, so install a newer one from [python.org](https://www.python.org/downloads/). Run these commands from the main folder of the repository. On macOS the command is usually `python3`, not `python`.

```bash
git clone https://github.com/rajibdash/HW-SW-partitioning-between-5G-and-6G-run.git
cd HW-SW-partitioning-between-5G-and-6G-run
python3 sim/mrss_sim.py                      # one simulation run
python3 sim/multi_carrier.py                 # several carriers on one DSP pool
python3 sim/multi_cell.py                    # seven neighbor cells
python3 sim/edge_ai.py --ai fit              # edge AI on the cores that the radio leaves free
python3 -m unittest discover -s tests        # check that everything works
```

## Contents

- [Purpose, objectives and vision](#purpose-objectives-and-vision)
- [1. Research scope](#1-research-scope)
- [2. Spectrum sharing between RATs](#2-spectrum-sharing-between-rats)
- [3. HW/SW co-design concepts](#3-hwsw-co-design-concepts)
- [4. RAT profiles](#4-rat-profiles)
- [5. Workload model](#5-workload-model)
- [6. Hardware platform](#6-hardware-platform)
- [7. Partition options](#7-partition-options)
- [8. MRSS arbitrator design for an Ericsson-type baseband](#8-mrss-arbitrator-design-for-an-ericsson-type-baseband)
- [9. Simulation plan](#9-simulation-plan)
- [10. Illustrative cases](#10-illustrative-cases)
- [11. Calculations and simulators](#11-calculations-and-simulators)
- [12. Assumptions and open points](#12-assumptions-and-open-points)
- [13. Future improvements](#13-future-improvements)
- [Reference A: specification](#reference-a-specification)
- [Reference B: accelerators](#reference-b-accelerators)
- [Reference C: standards timeline](#reference-c-standards-timeline)
- [Reference D: abbreviations](#reference-d-abbreviations)
- [Documents in this repository](#documents-in-this-repository)
- [References](#references)
- [License](#license)
- [Conclusion](#conclusion)

## Purpose, objectives and vision

**Purpose.** Operators will add 6G to sites that already run 5G. The 6G standard is not finished, so there is no field experience yet of how much hardware both systems can share. This study provides a method, open models and first numbers, so that the hardware split can be examined before equipment is chosen.

**Main objective.** Find the split of functions, DSP cores, memory and accelerators between 5G and 6G that meets every slot deadline with the least hardware and energy, and show how to introduce it on a real site.

| Objective | Measured by | Status | Where |
| :--- | :--- | :--- | :--- |
| **1. Size the shared hardware** | DSP cores and memory banks, compared with separate hardware | Answered by the simulators | Sections 7, 11.3 and 11.4 |
| **2. Design the arbitrator** that divides blocks, cores and memory in every slot | No late slot, guaranteed share for each RAT, nothing left unused | Design and simulator ready. The C++ version decides within the time budget on a laptop, not tested on baseband hardware | Sections 8 and 11 |
| **3. Place each function** in fixed hardware or in software | Time budget and energy per bit | Calculated, not simulated | Sections 7.1 and 10 |
| **4. Include real radio conditions** | Capacity and cores with TDD, uplink power, beams, neighbor cells and control regions | Simulated with simplified models | Sections 11.5 to 11.9 and 11.11 |
| **5. Plan the rollout** from 5G only to mostly 6G | Hardware needed at each stage | Four stages calculated | Sections 1.2 and 7.5 |
| **6. Confirm the numbers** with measurements | Difference between model and test system | Open | Sections 9.10 and 13 |

**Vision.** One radio site runs 5G and 6G on common hardware. Capacity moves between them in every slot as users move to 6G, and the shared carrier needs no new hardware on the way. Spare capacity serves sensing and edge AI, and the rules for sharing improve by software update.

**Who can use it**

- **Operators:** see what a site needs at each stage of the 6G rollout.
- **Equipment vendors:** compare partition options and test an arbitrator design.
- **Researchers:** repeat every simulator table with one command, change the assumptions and add new models.

**How the document is organized**

| Part | Question | Sections |
| :--- | :--- | :--- |
| **Problem** | What is shared, and why is it difficult? | Sections 1 to 3 |
| **Model** | How much work does each RAT create, and which hardware does it run on? | Sections 4 to 7 |
| **Design** | Who decides the split in every slot? | Section 8 |
| **Evidence** | What do calculations and simulations show? | Sections 9 to 11 |
| **Outlook** | What is uncertain, and what comes next? | Sections 12 and 13 |
| **Reference** | Data, abbreviations and sources | Reference A, Reference B, Reference C and Reference D |

## 1. Research scope

### 1.1 Overview

When deploying Multi-RAT Spectrum Sharing (MRSS) on 6G-capable RAN hardware at site, __hardware partitioning__ between 5G and 
6G splits physical compute and radio resources across shared baseband and radio units. Instead of requiring separate physical 
networks, modern RAN architectures partition resources dynamically across three primary layers.

| Layer | What 5G and 6G share | Details |
| :--- | :--- | :--- |
| **Baseband (DU)** | DSP cores, common memory, decoders | [Section 3.1](#31-du--baseband) |
| **Radio unit and RF front end** | Antennas, power amplifiers, digital front end | [Section 3.2](#32-radio-unit-and-rf-front-end) |
| **Software and hardware split** | Schedulers, accelerators and the interface between them | [Section 3.3](#33-softwarehardware-co-design) |

The radio spectrum itself is shared by the MRSS arbitrator, described in sections [2](#2-spectrum-sharing-between-rats) and [8](#8-mrss-arbitrator-design-for-an-ericsson-type-baseband).

### 1.2 Hardware partition on a real site

The example is a three-sector site with two carriers: a 100 MHz mid-band carrier that 5G and 6G share through MRSS, and a new 400 MHz carrier for 6G only (profile 6G-B in [section 4](#4-rat-profiles)).

```mermaid
flowchart LR
    subgraph RADIO["Radio units"]
        MB["Mid-band radio<br/>shared by 5G and 6G"]
        NB["New-band radio<br/>6G only"]
    end
    subgraph BB["Baseband node"]
        SH["Shared DSP pool and CM<br/>split in every slot"]
        SG["6G DSP cores and CM"]
        FEC["Decoders<br/>shared"]
        CPU["5G and 6G schedulers<br/>and arbitrator"]
    end
    MB <--> SH
    NB <--> SG
    SH <--> FEC
    SG <--> FEC
    CPU --> SH
    CPU --> SG
```

**Who gets which hardware**

| Hardware | 5G | 6G | How it is divided | Changes |
| :--- | :--- | :--- | :--- | :--- |
| **Mid-band antennas and amplifiers** | Shared | Shared | By resource blocks and transmit power | Every slot |
| **New-band antennas and amplifiers** | – | All | Not divided | – |
| **FFT and beamforming logic** | Mid-band radio | Both radios | Fixed hardware per carrier | – |
| **Fronthaul** | Mid-band link, 40 Gbps | Mid-band link and new-band link, 153 Gbps | By carrier | On reconfiguration |
| **DSP cores for the shared carrier** | 1 to 10 of 11 per sector | 1 to 10 of 11 per sector | Follows the resource block split | Every slot |
| **DSP cores for the new carrier** | – | 37 per sector | Reserved for 6G | On reconfiguration |
| **Common memory (CM)** | Banks of the shared carrier | Banks of the shared carrier, plus 4.6 MB per sector | By bank, for each buffer half | Every slot |
| **Decoders** | Shared | Shared | Task queues with 125 µs work first | Every task |
| **Scheduler cores** | Own cores | Own cores and the arbitrator | Fixed core assignment | On reconfiguration |
| **External memory** | Own partition | Own partition | Fixed, protected by hardware | On reconfiguration |
| **Spare GPU or tensor capacity** | – | Sensing and AI receiver | Radio first, then edge AI | Within 5 µs |

**How the split changes as 6G grows**

| Stage | 6G share of mid-band | 5G / 6G cores on the shared carrier, per sector | New 6G carrier, per sector | Cores per site, shared pool | Cores per site, separate hardware | CM needed per site |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **1. Today** | 0% | 10 / 0 | – | 30 | 30 | 14.2 MB |
| **2. First 6G users** | 10% | 9 / 1 | – | 33 | 60 | 14.2 MB |
| **3. 6G growth** | 50% | 5 / 5 | 37 | 144 | 171 | 28.0 MB |
| **4. Mostly 6G** | 90% | 1 / 9 | 37 | 144 | 171 | 28.0 MB |

- **Stage 2 is where sharing helps most.** 6G starts with 3 extra cores per site instead of 30.
- **From stage 3 the new band dominates.** It needs more than three times the cores of the shared carrier, and sharing saves 16% of the site total.
- **The two carriers could also share their cores.** The table keeps 37 cores per sector for the new carrier. In the [multi-carrier simulator](#114-several-carriers-with-different-slot-lengths), one common pool needs about 43 cores per sector instead of 48 if a core changes its program in 2 µs. At 5 µs, this saving is gone unless some cores are pinned. [With TDD](#115-several-carriers-with-tdd) the comparison is 43 to 51 cores at 2 µs, if changing between downlink and uplink also takes 2 µs.
- **From stage 2 to stage 4 the shared carrier needs no new hardware.** Only the split moves from 5G to 6G.

Core and memory counts come from [section 7](#7-partition-options), at full load and with 10 GFLOPS per core. The CM column is for the shared pool. They are model results, not vendor data.

**What has been shown in practice**

| Public result | What it says about hardware |
| :--- | :--- |
| Ericsson and Apple showed MRSS over the air in 2026, with 5G and a simulated 6G system on one mid-band TDD base station [[15]](#references) [[16]](#references) | One base station can serve both systems. The 6G side was still a simulation. |
| Samsung and KT reached 3 Gbps outdoors at 7 GHz with 256 digital ports [[18]](#references) | The new band needs new radio units |
| Optus and Nokia matched the outdoor footprint of a 3.5 GHz 5G layer in the upper 6 GHz band, next to a live 5G network [[17]](#references) | Existing sites can be reused |
| The operator group NGMN supports MRSS as the migration baseline, but says proof of performance and hardware reuse is still missing [[15]](#references) | The partition question in this document is still open |

No commercial network runs 5G and 6G on shared hardware yet, because the 6G standard is not finished ([Reference C](#reference-c-standards-timeline)).

### 1.3 Research questions

| ID | Question | Tested in |
| :--- | :--- | :--- |
| **RQ1** | Should 5G and 6G share one compute pool or run on separate hardware? | Cases 1, 8 and 9 |
| **RQ2** | Which baseband functions belong in fixed hardware, and which in software? | Cases 3 and 4 |
| **RQ3** | How do subcarrier spacing and bandwidth change the best partition for each RAT? | Case 2 |
| **RQ4** | How should memory and buses be divided so that every slot deadline is met? | Cases 1 to 5 |
| **RQ5** | Can AI and sensing share the hardware without causing radio deadline misses? | Cases 5 and 6 |
| **RQ6** | What does a multi-vendor split cost in scheduling delay? | Case 7 |

### 1.4 Co-design problem

Choose where each function runs, and how much of each resource it gets, so that energy and cost are as low as possible while every deadline is met.

| Element | Definition in this study |
| :--- | :--- |
| **Decide** | Function placement (hardware or software), compute share per RAT, memory partition, acceleration model |
| **Minimize** | Energy per bit, hardware cost, unused capacity |
| **Subject to** | Slot deadline, memory capacity, bus bandwidth, power limit, decoding error target |
| **Given** | RAT configuration, traffic load, hardware platform |

### 1.5 Findings so far

These answers come from the calculations and the simulator in this repository. They hold for the assumptions in [section 12](#12-assumptions-and-open-points).

| ID | Answer so far | Based on | Still open |
| :--- | :--- | :--- | :--- |
| **RQ1** | Share the pool when 5G and 6G share a carrier: 11 cores do the work of 10 + 10. Carriers with different slot lengths can share too: about 43 cores do the work of 11 + 37, but only if a core changes its program in about 2 µs. | Simulators, Cases 1 and 9 | Real 6G cost per block, real switching time |
| **RQ1**, TDD | Sharing also works with TDD. On a single carrier, moving a core must take only about 10 µs if 5G dominates one direction and 6G the other. | Sections 11.3 and 11.5 | Real switching time |
| **RQ1**, beams | Two devices per block bring up to 60% more data, but need about four times the cores. | Section 11.7 | Real isolation between beams |
| **RQ1**, neighbors | Let each cell choose its own border between 5G and 6G. A common border helps only if the cells have a similar traffic mix and receivers suppress their own RAT well. With different mixes, free cells were also the safer choice in uplink and with beams. | Sections 11.8 and 11.11 | Real suppression in receivers |
| **RQ1**, aggregation | Let 6G devices use both carriers. This frees mid-band blocks for 5G without extra cores, but only if the new band has room and most 6G devices reach it. | Sections 7.6 and 11.12 | 6G rules, uplink |
| **RQ1**, wider 6G carrier | A 6G carrier of 200 MHz can share its first 100 MHz with 5G. It needs up to 20 cores instead of 11, and a smaller guaranteed 6G share on the shared part. | Section 11.14 | Final 6G channel widths |
| **RQ1**, control | Use the same control symbols for both RATs, unless there are many small packets. | Section 11.9 | Whether the 6G standard allows it |
| **RQ1**, decision time | One arbitrator decision takes at most about 2.5 µs in C++, within its budget of 30 µs. | Section 11.10 | A real-time system, where nothing interrupts the decision |
| **RQ2** | Keep FFT and decoding in fixed hardware. Keep channel estimation and equalization programmable. | Cases 3 and 4 | Neural receivers |
| **RQ3** | Slot length barely changes the compute rate. A 500 µs slot needs about four times the memory of a 125 µs slot, which in turn has much less time for fixed steps. In uplink, a block on the 7 GHz band is received 6 dB weaker than on mid-band, although it has four times the antenna ports. | Case 2 | The 6G numerology is not standardized |
| **RQ4** | Give each RAT its own memory banks and change the split only in the buffer half that is about to be filled. Two devices per block need about twice the memory. | Sections 7.4, 8 and 11.7 | Bus and memory contention inside a slot |
| **RQ5** | Yes, if AI jobs release the hardware within 26.8 µs. In the simulator, no radio slot is then late. Sensing shares cores well only if its result may take about one slot. | Cases 5 and 6, section 11.13 | Memory and bus delays |
| **RQ6** | A 500 µs one-way delay costs 2 slots at 30 kHz and 8 slots at 120 kHz. | Case 7 | Effect on throughput and latency |

## 2. Spectrum sharing between RATs

### 2.1 MRSS Arbitrator

The anchor __MRSS Arbitrator__ which can split radio resources between 5G and 6G which sits in 6G RAN SW.

3GPP is considering MRSS as a key mechanism for 5G-6G coexistence, mainly because spectrum below 7 GHz is scarce. Experience with 4G/5G dynamic spectrum sharing (DSS) showed that sharing has a cost: signalling overhead, control-channel bottlenecks and neighbour-cell interference. The open question for MRSS is therefore how efficiently the two technologies can coexist, more than whether they can [[1]](#references).

```mermaid
flowchart LR
    T5["5G traffic"] --> S5["5G scheduler"]
    T6["6G traffic"] --> S6["6G scheduler"]
    S5 <--> ARB["MRSS Arbitrator<br/>in 6G RAN SW"]
    S6 <--> ARB
    ARB --> SP["Shared carrier"]
    ARB --> HW["Shared compute pool"]
```

The arbitrator divides radio resources. In a co-design study its decision also sets the compute load of each RAT in the next slot, so the radio split and the compute split should be simulated together. [Section 8](#8-mrss-arbitrator-design-for-an-ericsson-type-baseband) gives a full design, and [section 8.11](#811-how-rrm-is-shared-between-the-5g-and-6g-schedulers) shows how radio resource management (RRM) is shared between the two schedulers.

### 2.2 Multi-vendor split

A multi-vendor split means that the 5G and 6G systems sharing the spectrum come from different vendors. This is harder than a single-vendor setup because the arbitrator has to divide resources between two separate schedulers. Those schedulers need a common view of which resources can be shared and which are reserved, and they need to coordinate on a millisecond timescale [[1]](#references).

| Option | How it works | Main consequence |
| :--- | :--- | :--- |
| **Single-vendor MRSS** | One vendor supplies both the 5G and 6G baseband, so coordination stays inside its software | Closest integration, but can tie the operator to its 5G vendor |
| **Inter-vendor MRSS** | 5G and 6G basebands from different vendors share the same spectrum, and possibly the same radio unit | Needs a new standard interface between the schedulers, and may perform worse than a single-vendor setup |
| **Radio and baseband from different vendors** | Open fronthaul connects one vendor's radio unit to another vendor's baseband | Already used in 5G, but does not by itself coordinate two vendors' schedulers |
| **New vendor in a new band** | The new vendor brings its own 6G radio and baseband | No sharing with 5G is needed, but the existing 5G hardware is not reused |

Industry views differ. NTT Docomo wants operators to be free to choose inter-vendor MRSS, and has asked how to reduce its performance gap. Nokia would prefer to avoid a new interface because of the cost of standardizing, testing and integrating it. Ericsson says that sharing one radio unit between separate 5G and 6G systems would be complex in practice [[7]](#references).

### 2.3 From DSS to MRSS

MRSS follows 4G/5G dynamic spectrum sharing (DSS), but starts from a better position because 5G is a leaner system than LTE [[1]](#references):

| Topic | DSS (LTE + 5G) | MRSS (5G + 6G) | Meaning for the hardware |
| :--- | :--- | :--- | :--- |
| **Always-on signals** | LTE reference signals across the whole carrier | No such signals in 5G. The remaining ones are sparse and configurable | Fewer holes in the data, so simpler processing |
| **Control channel** | 5G had to fit around fixed LTE control symbols | Regions can be separate, partly shared or fully shared | Both RATs may decode the same symbols |
| **Duplex** | Mostly FDD coverage bands | FDD and TDD, including mid-band | The arbitrator must follow the TDD pattern |
| **Link to other bands** | Early 5G coverage | FR1 carrier for coverage, higher bands added for capacity | One node serves carriers with different slot lengths |
| **Timing** | Improved in later releases, too late for early devices | Must be complete in the first 6G release | Plan for sharing from the first hardware version |

**What sharing costs.** With DSS, 5G lost 23% to 30% of its data resources compared with a pure 5G carrier, depending on the number of LTE antenna ports. For MRSS, the largest remaining cost is the 5G control region. This is an example for a 100 MHz TDD carrier at 30 kHz with a DDDSU pattern [[1]](#references):

| 5G signal | Share of all resources | Share of downlink resources |
| :--- | ---: | ---: |
| Regular control channel (PDCCH) | 11.30% | 16.48% |
| CSI reference signals | 0.47% | 0.69% |
| Tracking reference signals | 0.27% | 0.40% |
| Common control (CORESET 0) | 0.25% | 0.37% |
| System information (SIB1) | 0.25% | 0.37% |
| Synchronization block (SSB) | 0.21% | 0.31% |
| **Total** | **12.76%** | **18.61%** |

If 6G needs a separate control region of its own, this cost is added again. That is why overlapping control regions matter in [section 8.10](#810-complex-conditions). The simulator compares separate and overlapping regions in [section 11.9](#119-control-regions).

## 3. HW/SW co-design concepts

What is **architectural trade-off** here, 6G Hardware vs. Legacy 5G Hardware?

| Aspect | Legacy 5G hardware | 6G-ready hardware |
| :--- | :--- | :--- |
| **Compute** | Fixed ASICs for one RAT | Programmable pool for 5G, 6G, sensing and AI |
| **Flexibility** | New functions often need new hardware | New waveforms and receivers by software update |
| **Efficiency** | Best for the fixed task, but idle when traffic is low | More overhead per task, but free capacity can be reused |
| **Timing** | Predictable by design | Needs reserved cores, memory and bus priority |
| **Baseband power** | 450 W per site in the specification | 720 W, for 3.4 times the throughput |
| **Hardware cost** | $69,000 per site in the specification | $84,000 |
| **Failure** | Affects one RAT | Can affect every RAT on the node |

**In short:** 6G-ready hardware trades higher cost, higher baseband power and harder timing for flexibility and reuse. It pays off only if the shared capacity is really used. The full specification comparison is in [Reference A](#reference-a-specification).

### 3.1 DU / baseband

* DU/Baseband partitioning: Running MRSS on new 6G-ready baseband hardware means a single high-capacity compute pool handles both 5G New Radio (NR) and 6G signal processing simultaneously. Today, cloud RAN solution is capable of running both 5G SA and MRSS.

[Section 6.1](#61-complete-base-station-hardware) shows the complete hardware, and [section 6.3](#63-vendor-platforms) the platforms of five vendors.

### 3.2 Radio unit and RF front end

* Radio Unit (RU) & RF Front-End Sharing: When MRSS runs on new 6G-capable Radio Units (such as FR1 or upper mid-band FR3 hardware), the physical transceiver chain is shared across both radio access technologies.

Field trials around 7 GHz have used a 256-port base station prototype, compared with 64 ports in today's commercial 5G deployments. They reached more than 3 Gbps for a single user over 100 MHz in an urban outdoor environment [[2]](#references).

### 3.3 Software–hardware co-design

* In a baseband view, software–hardware co-design is the concurrent engineering and optimal partitioning of DSP and protocol tasks between _dedicated hardware logic_ and _programmable software processors_. Here, aiming for a) 5G + 6G will run on same high capacity and computational hardware but partitioning b) they have separate hardware to run RAN SW.

The two options compare as follows:

| | a) Shared hardware, partitioned | b) Separate hardware |
| :--- | :--- | :--- |
| **DSP cores for one MRSS carrier** | 11 | 10 + 10 |
| **CM for one MRSS carrier** | 4.7 MB | 9.5 MB |
| **Isolation** | Needs reserved cores and memory banks | Given by the hardware |
| **Vendors** | One vendor for both RATs | Can be different |
| **Scenario** | P1 and P2 in [section 7.2](#72-partition-scenarios) | P3 |

Where the line between software and hardware falls depends on the acceleration model [[3]](#references):

| Model | What runs in software | What runs on the accelerator |
| :--- | :--- | :--- |
| **Look-aside** | The host CPU runs the physical-layer chain | Selected tasks such as LDPC coding, with results returned to the host |
| **Inline** | RLC and MAC | The High-PHY chain, which connects directly to the fronthaul without returning data to host memory |

### 3.4 Memory partitioning

* System-level memory partitioning exploration during Place and Route (PnR) in Radio Access Network (RAN) multicore architectures involves
  systematically modeling and optimizing how SRAMs, caches, and scratchpads are physically sliced, banked, and placed to meet strict TTI
  (Transmission Time Interval) deterministic latency and high-bandwidth throughput targets.

The specification applies the same idea at server level: radio data goes straight into accelerator memory, and RAN and AI workloads use separate, isolated memory partitions. See [section A5](#a5-memory-and-bus-limits).

## 4. RAT profiles

These are the RAT configurations to simulate. 5G values follow 3GPP TS 38.104 [[8]](#references). **The 6G rows are assumptions**, because 3GPP is still studying waveform, modulation and numerology. What 3GPP has settled on so far includes individual channels of up to 400 MHz and reuse of the 5G site grid at around 7 GHz [[9]](#references).

The approved 3GPP requirements study also gives targets that a 6G platform has to reach [[9]](#references): a peak rate of 36 Gbps downlink and 18 Gbps uplink over 600 MHz of combined bandwidth, and 23.4 bps/Hz downlink spectral efficiency in dense urban areas. The profiles below use only 4 layers, so they stay well below these peaks.

| Parameter | LTE | NR FR1 | NR FR2-1 | 6G-A (assumed) | 6G-B (assumed) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Channel bandwidth | 20 MHz | 100 MHz | 400 MHz | 400 MHz | 400 MHz |
| Subcarrier spacing | 15 kHz | 30 kHz | 120 kHz | 30 kHz | 120 kHz |
| Slot (LTE: subframe) | 1,000 µs | 500 µs | 125 µs | 500 µs | 125 µs |
| Resource blocks | 100 | 273 | 264 | 1,092 | 264 |
| FFT size | 2,048 | 4,096 | 4,096 | 16,384 | 4,096 |
| Antenna ports | 4 | 64 | 64 | 256 | 256 |
| Role in the study | Legacy load | 5G baseline, MRSS carrier | 5G with a short deadline | 6G on the 5G numerology | 6G as in the specification |

- **6G-A** extends the NR FR1 grid to 400 MHz with the same spectral utilization.
- **6G-B** uses the 125 µs slot assumed in the [specification](#reference-a-specification) and borrows the NR FR2-1 resource block count.
- **6G on 200 MHz:** 5G stays at 100 MHz, so 6G can also be twice as wide as the shared carrier. [Section 11.14](#1114-6g-carrier-of-200-mhz) simulates this with 546 blocks of 30 kHz.
- **Antenna ports** are modelling choices based on the 64T64R and 256T256R arrays in the specification.

## 5. Workload model

Each slot is a chain of tasks. The model gives every task a compute load and a data size, both derived from the RAT profile.

```mermaid
flowchart LR
    A["FFT"] --> B["Channel estimation"] --> C["Weights and equalization"] --> D["LDPC decoding"] --> E["L2 MAC"]
    A --> F["ISAC range-Doppler"]
    F --> E
```

| Task | Load per slot | Grows mainly with |
| :--- | :--- | :--- |
| **FFT** | 5 · N · log2(N) · 14 · P | Antenna ports, bandwidth |
| **Channel estimation** | 8 · K · D · S · L | Bandwidth, layers |
| **MMSE weights** | 8 · R · (S · L² + L³) | Layers |
| **Equalization** | 8 · K · (14 − D) · S · L | Bandwidth, layers |
| **LDPC decoding** | K · (14 − D) · L · Q coded bits | Throughput |
| **Fronthaul data** | K · 14 · S · 2 · b bits | Streams, bandwidth |

Compute loads are in real floating-point operations (FLOP). **N** is the FFT size, **P** antenna ports, **R** resource blocks, **K** = 12 · R subcarriers, **D** pilot symbols, **S** streams from the radio, **L** layers, **Q** bits per symbol and **b** bits per I or Q sample.

Results per sector at full load, with S = 8, L = 4, D = 2, Q = 8 (256-QAM), code rate 0.75 and b = 9 (LTE uses S = 4, L = 2):

| RAT | FFT per slot | Channel estimation and equalization per slot | Rate needed for that stage | Throughput | Fronthaul |
| :--- | ---: | ---: | ---: | ---: | ---: |
| LTE | 6.3 MFLOP | 1.1 MFLOP | 4.3 GFLOPS | 0.2 Gbps | 1.2 Gbps |
| NR FR1 | 220.2 MFLOP | 12.2 MFLOP | 95.0 GFLOPS | 1.9 Gbps | 13.2 Gbps |
| NR FR2-1 | 220.2 MFLOP | 11.8 MFLOP | 367.5 GFLOPS | 7.3 Gbps | 51.1 Gbps |
| 6G-A | 4,110.4 MFLOP | 48.6 MFLOP | 380.0 GFLOPS | 7.5 Gbps | 52.8 Gbps |
| 6G-B | 880.8 MFLOP | 11.8 MFLOP | 367.5 GFLOPS | 7.3 Gbps | 51.1 Gbps |

The rate column assumes this stage may use 25.6% of the slot, which is its share in the [timing budget](#93-baseline-timing-budget) (32 of 125 µs). It is a sustained rate, so real hardware needs a higher peak rate.

[Section 7.3](#73-dsp-pool-distribution) turns these rates into DSP cores, and [section 7.4](#74-common-memory-cm-distribution) sizes the common memory.

As a check, three 6G-B sectors need about 153 Gbps of fronthaul, close to the ~145 Gbps in the specification.

### 5.1 Worked example

One NR FR1 sector at full load, step by step:

| Step | Calculation | Result |
| :--- | :--- | ---: |
| 1. Subcarriers | K = 12 · 273 | 3,276 |
| 2. Channel estimation | 8 · 3,276 · 2 · 8 · 4 | 1.68 MFLOP |
| 3. MMSE weights | 8 · 273 · (8 · 16 + 64) | 0.42 MFLOP |
| 4. Equalization | 8 · 3,276 · 12 · 8 · 4 | 10.06 MFLOP |
| 5. Receiver stage per slot | 1.68 + 0.42 + 10.06 | 12.16 MFLOP |
| 6. Time for this stage | 500 µs · 32 / 125 | 128 µs |
| 7. Rate needed | 12.16 MFLOP / 128 µs | 95.0 GFLOPS |
| 8. DSP cores at 10 GFLOPS | 95.0 / 10 = 9.5, rounded up | 10 |
| 9. Coded bits per slot | 3,276 · 12 · 4 · 8 | 1.26 Mbit |
| 10. Throughput | 1.26 Mbit · 0.75 / 500 µs | 1.9 Gbps |
| 11. Radio samples per slot | 3,276 · 14 · 8 · 2 · 9 bits | 0.83 MB |
| 12. Soft values per slot | 1.26 M values · 8 bits | 1.26 MB |
| 13. CM for the sector | 2 · 0.83 + 0.45 + 2 · 1.26 + 0.12 | 4.7 MB |

Step 13 adds the channel estimates (0.45 MB) and decoded bits (0.12 MB) from [section 7.4](#74-common-memory-cm-distribution).

## 6. Hardware platform

This section shows the hardware from three sides: a complete base station that any vendor could build (6.1), the starting values for the models (6.2) and the published platforms of five vendors (6.3). Section 6.4 gives the steps from site requirements to a finished partition.

### 6.1 Complete base station hardware

A 5G base station is called a gNB. The diagram shows one sector of a base station that runs 5G and 6G, from the antennas to the core network. It is a vendor-neutral proposal that uses the sizes calculated in sections 5 and 7.

![Complete base station hardware: two radio units, fronthaul, common memory, DSP pool, decoders, control CPU with the arbitrator, central unit and the 5G and 6G core networks](./docs/images/gnb-hardware.svg)

**The path of one uplink slot**

| Step | Hardware | What happens | 5G and 6G |
| ---: | :--- | :--- | :--- |
| 1 | Antennas, amplifiers | Signals of both RATs arrive together on the mid-band carrier | Same hardware |
| 2 | Radio logic | FFT, then beamforming reduces 64 or 256 ports to 8 streams | Same logic on the mid-band carrier |
| 3 | Fronthaul | 13 Gbps to the baseband for mid-band, 51 Gbps for the new band | One link per carrier |
| 4 | Common memory | Samples are written to buffer half A, while half B holds the previous slot | Separate banks |
| 5 | DSP pool | Channel estimation and equalization | Separate cores, split again in every slot |
| 6 | FEC accelerators | LDPC decoding. HARQ data stays in external memory | Shared task queue |
| 7 | Control CPU | The schedulers report demand. The arbitrator sets the split two slots ahead | Own schedulers, one arbitrator |
| 8 | Upper L2, CU | RLC, then PDCP with deciphering | One instance per RAT |
| 9 | Core network | User data leaves through the core | 5G core and 6G core |

Downlink uses the same units in the opposite direction, with encoding and precoding instead of decoding and equalization. Step 7 runs in parallel with the others, because it prepares a later slot.

**Where the partition is made:** steps 4 and 5 change in every slot, and step 6 changes with every task. Everything else is either common hardware or fixed when the carrier is set up. [Section 8](#8-mrss-arbitrator-design-for-an-ericsson-type-baseband) describes how.

### 6.2 Topology and starting values

The drawing below shows the long-term platform from the [specification](#reference-a-specification), with edge AI on the same node.

<details>
<summary>Deployment topology: cell site, far-edge node and regional core</summary>

```text

+---------------------------------------------------------------------------------------------------+
|                                   6G SUSTAINABLE DEPLOYMENT TOPOLOGY                              |
+---------------------------------------------------------------------------------------------------+

[1. CELL SITE(gNB) / ANTENNA TIER]  (Power Envelope: High RF Efficiency + Passive Reflection)
+-------------------------------------------------------+     +-------------------------------------+
| Active Giga-MIMO Radio & ISAC Array (FR3: 7-24 GHz)   |     | Passive / Semi-Passive RIS Panels   |
| - 256T256R GaN/CMOS RFICs                             |     | - Metamaterial Beam Steering        |
| - Integrated Monostatic/Bistatic Sensing Transceivers |     | - Near-Zero Watt Coverage Extension |
| - On-Tower DFE (Digital Front-End) Beamforming ASIC   |     +-------------------------------------+
+---------------------------+---------------------------+
                            |  High-Speed Optical eCPRI / RoCEv2 (400G/800G Deterministic Link)
                            v
[2. FAR-EDGE CONVERGED NODE]  (Unified Heterogeneous Server - Deterministic Real-Time Partition)
+---------------------------------------------------------------------------------------------------+
|  +-----------------------------+      PCIe Gen6 / CXL 3.0       +------------------------------+  |
|  | DPU / SmartNIC Subsystem    |<==============================>| Unified HBM / DDR5 Memory    |  |
|  | - IEEE 1588 PTP Sync        |      (Zero-Copy GPUDirect)     +---------------+--------------+  |
|  | - Hardware QoS & Crypto     |                                                ^                 |
|  | - L2 MAC Real-Time Sched.   |                                                |                 |
|  +-----------------------------+                                                v                 |
|  +---------------------------------------------------------------------------------------------+  |
|  | Hardware-Partitioned Compute Fabric (Dynamic Time/Space Slicing)                            |  |
|  |                                                                                             |  |
|  | [Partition A: Deterministic RAN & ISAC]        [Partition B: Multi-Tenant Edge AI]          |  |
|  | - AI-Native L1 PHY (Neural Rx, Channel Est.)   - Enterprise AI Inference / Local Agents     |  |
|  | - Radar/Sensing Point-Cloud Extraction         - Real-Time Digital Twin Telemetry           |  |
|  | - Executed on: Tensor/Vector Baseband + GPU    - Executed on: Reclaimed GPU/NPU Slices      |  |
|  +---------------------------------------------------------------------------------------------+  |
|  | Host Control CPU (ARM / RISC-V Low-Power Cores): L3 RRC, Local Telemetry, Thermal Governor  |  |
|  +---------------------------------------------------------------------------------------------+  |
+-------------------------------------------------+-------------------------------------------------+
                                                  |  Optical Transport (Deterministic Segment Routing)
                                                  v
[3. REGIONAL / CENTRAL CLOUD CORE]  (Evolutionary 5G SA + 6G AI/Sensing Domains)
+---------------------------------------------------------------------------------------------------+
|  +---------------------------------+   +-------------------------------------------------------+  |
|  | DPU-Accelerated User Plane      |   | Heterogeneous Compute Pool (CPU + Regional GPU)       |  |
|  | - Converged 5G/6G UPF           |   | - PS Domain (5G SBA Evolved: AMF/SMF/PCF)             |  |
|  | - Line-Rate Packet Forwarding   |   | - 6G AI Domain (Intent Engine, Model Lifecycle)       |  |
|  | - Sensing Data Offload Filter   |   | - 6G Sensing Core (Multi-Cell Object Fusion)          |  |
|  +---------------------------------+   +-------------------------------------------------------+  |
+---------------------------------------------------------------------------------------------------+

```

</details>

Use these resources as the starting platform. Values come from the specification unless marked.

| Resource | Starting value | What it limits |
| :--- | :--- | :--- |
| **Radio unit logic** | Fixed-function digital front end | FFT and beamforming |
| **Tensor / vector cores and GPU** | Set by you, from the rates in section 5 | Channel estimation, equalization, AI, ISAC |
| **DSP pool** | 10 GFLOPS sustained per core (assumption) | Channel estimation, equalization |
| **Common memory (CM)** | 24 banks of 256 KB per MRSS carrier (assumption) | Data shared between DSPs and accelerators |
| **FEC block** | On-die LDPC / Polar accelerator | Decoding |
| **DPU / SmartNIC** | Arm cores, PTP time sync | L2 scheduling, packet input and output |
| **Accelerator memory** | HBM3e, 32–48 GB for L1 and ISAC, > 3 TB/s | Buffers, channel data, model weights |
| **Bus** | PCIe Gen6 x16, ~256 GB/s in both directions together | Transfers between devices |
| **Fronthaul link** | 400G / 800G optical | Radio data into the node |
| **Compute power** | 720 W per site for 6G, 450 W for 5G | Total baseband load |

### 6.3 Vendor platforms

**Three platform types**

| Type | Examples | Who can change the partition | Main question to test |
| :--- | :--- | :--- | :--- |
| **Purpose-built chip** | Ericsson, Nokia, Huawei | The vendor | Is the pool large enough for 6G by software update? |
| **GPU server** | NVIDIA | Software developers | Does Layer 1 keep its deadline when edge AI runs on the same GPU? |
| **Standard server** | Intel with Samsung | Software developers, within the accelerator's limits | How many CPU cores does the 6G carrier need? |

The diagram places the functions from section 6.1 on the platforms of five vendors. It uses public statements only. Dashed boxes mark what the sources do not say, and yellow boxes are proposals of this study.

![Base station platforms of Ericsson, Nokia, Huawei, NVIDIA, and Intel with Samsung, showing which unit runs the radio, fronthaul, Layer 1, Layer 2 and Layer 3 functions](./docs/images/vendor-platforms.svg)

| Vendor | What is published | What it means for the 5G/6G partition |
| :--- | :--- | :--- |
| **Ericsson** | RAN Processors 6672 and 6655 use Ericsson's own system-on-chip. The 6672 runs up to six 4G and 5G modes in one unit [[21]](#references) [[22]](#references). 6G baseband can run on the platforms that host 5G baseband [[11]](#references). | Closest to P1, a pool shared in every slot. The split inside the chip is under Ericsson's control |
| **Nokia** | Layer 1 and Layer 2 run on capacity cards, separate from Layer 3 and transport [[23]](#references). The Levante, Lodos and Ponente cards use the ReefShark chip [[24]](#references). A GPU card for the same module was reported in 2026 [[25]](#references). | Sharing inside one card resembles P1. One card per RAT resembles P3 |
| **Huawei** | The BBU5900 has main control boards (UMPT) and baseband boards (UBBP), and the radio units are separate [[26]](#references). | As for Nokia: P1 inside a board, P3 with one board per RAT |
| **NVIDIA** | Layer 1 runs inline on the GPU without fixed-function accelerators. The CPU handles orchestration and host control, and the network card connects the radios [[27]](#references). | P1 or P4. The partition is software, so it can be studied and changed. LDPC decoding uses GPU capacity and no separate block |
| **Intel, Samsung** | The Xeon 6 SoC combines CPU cores, a vRAN accelerator and Ethernet with time synchronization on one chip [[28]](#references). Samsung runs its vRAN software on it in a commercial network [[29]](#references). | CPU cores can be assigned per RAT, which gives P2, or shared by software, which gives P1 |

The last column is an assessment by this study, not a vendor statement. The sources used here do not say how any of these vendors divides cores and memory between 5G and 6G.

[Reference B](#reference-b-accelerators) compares the accelerator chips of NVIDIA and Huawei in more detail.

### 6.4 Design flow

The flow below leads from a site plan to a hardware partition. Each step names the section or script that supports it.

![Design flow in seven steps: describe the site, calculate the work, choose the platform, place the functions, choose the partition, simulate, then build and measure, with loops back when a check fails](./docs/images/design-flow.svg)

**Example: the shared mid-band carrier of one sector**

| Step | Decision or result |
| :--- | :--- |
| 1. Site | One 100 MHz carrier, used by 5G and 6G |
| 2. Work | 95 GFLOPS at full load, or 10 DSP cores |
| 3. Platform | A purpose-built baseband with a common DSP pool |
| 4. Placement | FFT in the radio, equalization on DSPs, LDPC in fixed logic, arbitrator in software |
| 5. Partition | P1, with 11 cores and 24 banks of common memory |
| 6. Simulation | Performs like two separate pools of 10 cores if moving a core costs up to 50 µs |
| 7. Measurement | Open: the real time to move a core, and the real 6G cost per block |

If 6G blocks need more than about 1.5 times the work of 5G blocks, 11 cores are no longer enough at 80% load ([section 11.3](#113-slot-by-slot-simulator)). The flow then returns to step 5 for a larger pool.

## 7. Partition options

### 7.1 Where each function can run

| Function | Software (CPU / DPU cores) | Programmable accelerator (DSP pool, tensor, GPU) | Fixed hardware | Suggested start |
| :--- | :---: | :---: | :---: | :--- |
| FFT and beamforming | – | Possible | Yes | Fixed hardware in the radio unit |
| Channel estimation | Low bandwidth only | Yes | Possible | Accelerator |
| Equalization | Low bandwidth only | Yes | Possible | Accelerator |
| LDPC decoding | Low throughput only | Possible | Yes | Fixed FEC block |
| ISAC range-Doppler | – | Yes | Possible | Accelerator, in parallel |
| L2 MAC scheduling | Yes | – | – | DPU cores |
| MRSS arbitration | Yes | – | – | Software, next to the 6G scheduler |
| L3 RRC and control | Yes | – | – | Host CPU |

The suggestions follow the specification. The simulation should test them, not take them as given.

### 7.2 Partition scenarios

Scenarios P1 to P3 cover options a) and b) in [section 3.3](#33-softwarehardware-co-design).

| Scenario | Compute | Memory | Expected strength | Expected risk |
| :--- | :--- | :--- | :--- | :--- |
| **P1 Dynamic shared pool** | One pool, split again every slot | Shared, with reserved areas per RAT | Highest utilization | Interference between RATs |
| **P2 Static split** | One pool, fixed share per RAT | Fixed partition per RAT | Predictable timing | Misses when the load shifts |
| **P3 Separate hardware** | One device per RAT | Separate | Full isolation | Unused capacity, higher cost |
| **P4 Shared pool with AI** | P1 plus AI on spare capacity | Radio data isolated from AI | AI revenue from idle capacity | Radio must preempt AI in time |

### 7.3 DSP pool distribution

The DSP pool runs channel estimation, MMSE weights and equalization. FFT and LDPC decoding stay in fixed hardware. Cores per sector, assuming each core sustains 10 GFLOPS:

| RAT | 100% load | 72% load | 28% load | 10% load |
| :--- | ---: | ---: | ---: | ---: |
| LTE | 1 | 1 | 1 | 1 |
| NR FR1 | 10 | 7 | 3 | 1 |
| NR FR2-1 | 37 | 27 | 11 | 4 |
| 6G-A | 39 | 28 | 11 | 4 |
| 6G-B | 37 | 27 | 11 | 4 |

How the pool is divided in each scenario:

| Scenario | DSP pool rule | Cores for one MRSS carrier |
| :--- | :--- | ---: |
| **P1 Dynamic shared pool** | Cores follow the resource block split in every slot | 11 (10, plus 1 for rounding to whole cores) |
| **P2 Static split** | Fixed groups that cannot lend cores | 5 + 5 |
| **P3 Separate hardware** | Each RAT has a full-size pool | 10 + 10 |
| **P4 Shared pool with AI** | As P1. AI runs on the GPU or tensor slices, not on the radio DSPs | 11 |

Rules for a pool that serves carriers with different slot lengths:

1. **Pin** a small group of cores for the RAT with the shortest slot, so a long task never blocks it.
2. **Cut long tasks into pieces.** One 500 µs NR FR1 slot covers four 125 µs 6G-B slots, so give up cores at each 125 µs boundary.
3. **Keep tasks of one RAT on the same cores** where possible, to avoid reloading program memory.
4. **Turn off** cores that no RAT needs. At 10% load, NR FR1 needs only 1 of its 10 cores.

[Section 11.4](#114-several-carriers-with-different-slot-lengths) tests the first three rules. Pieces of 2 to 4 µs work well, and pinning is useful when a switch takes about 5 µs. With TDD, use 2 µs pieces and the larger reserve from [section 11.5](#115-several-carriers-with-tdd).

### 7.4 Common memory (CM) distribution

Baseband chips of this type use three memory levels. Ericsson's many-core architecture (EMCA), for example, is described in public theses as having local memory in each DSP, a common memory shared by all DSPs, and external memory [[13]](#references) [[14]](#references).

| Level | Holds | Access |
| :--- | :--- | :--- |
| **Local data memory (LDM)** | The block a core is working on. Programs have a separate local memory | Private to one DSP, fastest |
| **Common memory (CM)** | Data passed between radio input, DSPs and decoder | Shared by the pool |
| **External memory (EM)** | HARQ history, sensing history, AI models | Largest, slowest |

CM needed per sector at full load. Radio samples and soft values are stored twice, so that one slot can be received while the previous one is processed:

| CM region | LTE | NR FR1 | NR FR2-1 | 6G-A | 6G-B |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Radio samples (IQ), 2 buffers | 0.30 MB | 1.65 MB | 1.60 MB | 6.60 MB | 1.60 MB |
| Channel estimates and weights | 0.04 MB | 0.45 MB | 0.44 MB | 1.82 MB | 0.44 MB |
| Soft values for decoding, 2 buffers | 0.46 MB | 2.52 MB | 2.43 MB | 10.06 MB | 2.43 MB |
| Decoded bits | 0.02 MB | 0.12 MB | 0.11 MB | 0.47 MB | 0.11 MB |
| **Total** | **0.8 MB** | **4.7 MB** | **4.6 MB** | **19.0 MB** | **4.6 MB** |

This assumes 9-bit samples, 8-bit soft values and 4 bytes per channel coefficient. Soft values take the most space, so their bit width is a good first parameter to optimize.

Example CM layout for one MRSS carrier, 24 banks of 256 KB:

```text
+----------------------+----------------------+-------------+
| Half A: 11 banks     | Half B: 11 banks     | 2 banks     |
| slot N (receiving)   | slot N-1 (processing)| control and |
| [ 5G ... | ... 6G ]  | [ 5G ... | ... 6G ]  | messages    |
+----------------------+----------------------+-------------+
             ^ each half keeps the split of its own slot
```

- **Moving the split is safe** because the arbitrator only changes the half that is about to be filled. The half in use keeps its old split.
- **Bank ownership** prevents 5G and 6G tasks from competing for the same bank.
- **AI gets no CM.** Its data stays in its own external memory partition.

### 7.5 From partition to real deployment

**Which partition fits which site**

| Situation at the site | Start with | Reason |
| :--- | :--- | :--- |
| Baseband can run 5G and 6G, same vendor | P1 dynamic shared pool | Fewest cores, and the split follows the traffic |
| Same as above, but timing is not yet proven | P2 static split, then P1 | Predictable during the first phase |
| 5G baseband cannot run 6G | P3 separate hardware, or replace the baseband | No shared pool is possible |
| 5G and 6G from different vendors | P3 separate hardware | Vendors cannot pool cores or memory |
| Spare accelerator capacity and demand for AI | P4, after P1 is stable | AI must never delay the radio |

**Rollout steps**

| Step | What to do | Go on only if |
| :--- | :--- | :--- |
| 1. Survey | Record radio units, baseband type, free cores, memory, fronthaul, power and cooling | The limits in section 6 are known for this site |
| 2. Measure 5G | Collect load per slot, busy hours and bursts for at least one week | Peak and average load are known |
| 3. Size | Use sections 5 and 7 with measured traffic, and add headroom | Cores and CM fit with about 10% headroom |
| 4. Simulate | Run the [simulator](#113-slot-by-slot-simulator) with this load | No overload and no late slots |
| 5. Lab test | Run both RATs on the target hardware, including the faults in section 8.7 | Slot time stays within the deadline |
| 6. Pilot | Reserve a small 6G share (P2) on a few sites | 5G speed, latency and dropped calls do not get worse |
| 7. Dynamic sharing | Turn on P1, first with a high guaranteed 5G share | Late slots stay below the agreed limit |
| 8. Expand | Raise the 6G share as devices appear, then add the new band and AI | Power and temperature stay within limits |

**Way back:** keep the 5G-only configuration ready on every site. If 5G gets worse, first return to the static split, then to 5G only.

**What to watch in operation:** late slots per RAT, core and CM use, moves of the split per second, 5G latency before and after, baseband power and cabinet temperature.

The steps and limits are recommendations from this study. An operator has to set the exact values.

### 7.6 Layer 1 between 5G and 6G, with Carrier Aggregation

Layer 1 (L1) turns radio samples into data blocks. The arbitrator divides resource blocks, and this decides how much L1 work each RAT gets. The picture shows each step, and what changes when 6G devices use both carriers at the same time:

![Layer 1 processing steps divided between 5G and 6G on the mid-band and new-band carriers, and the same sector without and with Carrier Aggregation](./docs/images/l1-distribution.svg)

The numbers come from [tools/l1_distribution.py](./tools/l1_distribution.py), which uses the formulas of section 5:

```bash
python3 tools/l1_distribution.py                                   # equal split, then the CA example
python3 tools/l1_distribution.py --share6 0.1                      # only few 6G users
python3 tools/l1_distribution.py --mid5 0.9 --mid6 0.4 --new 0.7   # another traffic mix
```

**L1 work per sector at full load**

| L1 step | Runs on | 5G mid-band | 6G mid-band | 6G new band | How it is divided |
| :--- | :--- | ---: | ---: | ---: | :--- |
| **FFT and beamforming** | Radio unit | 440 GFLOPS, common | Common | 7,046 GFLOPS | Not divided, one FFT per carrier |
| **Fronthaul** | Optical link | 6.6 Gbps | 6.6 Gbps | 51.1 Gbps | By blocks |
| **Samples and soft values** | Common memory | 2.4 MB | 2.4 MB | 4.6 MB | By bank, every slot |
| **Channel estimation** | DSP pool | 0.7 cores | 0.7 cores | 5.1 cores | By core, every slot |
| **MMSE weights** | DSP pool | 0.2 cores | 0.2 cores | 1.3 cores | By core, every slot |
| **Equalization** | DSP pool | 3.9 cores | 3.9 cores | 30.4 cores | By core, every slot |
| **LDPC decoding** | Fixed decoders | 0.9 Gbps | 0.9 Gbps | 7.3 Gbps | By task, 125 µs work first |
| **All DSP steps** | DSP pool | **4.8 cores** | **4.8 cores** | **36.7 cores** | |

This is for an equal split of the mid-band. With 10% 6G, 5G needs 8.6 cores and 6G 1.0. The FFT is the exception: it always covers the whole carrier, so its cost does not depend on the split. In every slot, equalization takes about 83% of the DSP work.

**What Carrier Aggregation means here**

With Carrier Aggregation (CA), one device uses several carriers at once. It works inside one RAT:

| Case | Carriers of one device | On the example site |
| :--- | :--- | :--- |
| **6G CA** | 6G part of the mid-band and the new band | Possible with the hardware of section 1.2 |
| **5G CA** | 5G part of the mid-band and a second 5G carrier | Not possible, there is only one 5G carrier. A 400 MHz FR2 carrier would add a radio, 37 DSP cores and 4.6 MB per sector |
| **5G and 6G together** | One carrier of each RAT | This is not CA but dual connectivity. 3GPP has discussed it as a migration option [[32]](#references). Not used here |

In 5G, CA is visible only from the MAC layer upwards, and each carrier keeps its own HARQ [[30]](#references). This section assumes the same for 6G. The operator group NGMN asks that MRSS supports 6G CA [[31]](#references).

**What changes when CA is turned on**

| Part | CA off | CA on |
| :--- | :--- | :--- |
| **L1 of each carrier** | Own chain per carrier | The same. A block needs the same work, whoever uses it |
| **6G MAC scheduler** | Each device has one carrier | Divides the data of a device between both carriers |
| **MRSS arbitrator** | Gets the 6G demand of the mid-band | Gets only the 6G demand that the new band cannot take, so 5G can get more blocks |
| **DSP cores** | Follow the traffic of each carrier | Work moves from the shared pool to the cores of the new band |
| **HARQ feedback** | On the same carrier | If it is sent on the mid-band, one 500 µs slot reports at least four 125 µs slots |
| **Buffer for sent data** | Until the feedback on the same carrier | Feedback on the mid-band comes later, so sent data must be kept longer. [Section 11.12](#1112-carrier-aggregation) shows the times |
| **Uplink power** | All on one carrier | Shared by both carriers. Devices at the cell edge should keep one uplink carrier |
| **Place of the baseband** | Carriers can be in different nodes | Both carriers should be in one node, because the scheduler decides for both |

**Example:** 5G needs 70% and 6G 50% of the mid-band, which is 20% too much. Other 6G devices use 50% of the new band. The calculation assumes that 60% of the mid-band 6G traffic comes from devices that also reach the new band.

| CA for 6G | Mid-band blocks, 5G / 6G | New band used | DSP cores, 5G / 6G mid-band / 6G new band | User data, 5G / 6G | Not carried |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Off | 50% / 50% | 50% | 4.8 / 4.8 / 18.4 | 0.94 / 4.59 Gbps | 0.38 Gbps |
| On | 70% / 30% | 55% | 6.7 / 2.9 / 20.3 | 1.32 / 4.59 Gbps | 0 |

**What this shows**

- **CA for 6G helps 5G.** 6G data moves to the new band, and 5G gets the free mid-band blocks. In the example, 5G carries 40% more data.
- **A small move is enough.** 20% of the mid-band is only about 5% of the new band, because the new band carries almost four times the data.
- **CA needs no extra DSP cores here.** The work per bit is about the same on both carriers, so the existing 11 + 37 cores are enough. The total rises only because more data is carried.
- **One 6G device gets a higher peak rate:** 8.2 instead of 7.3 Gbps with half of the mid-band.
- **CA does not help** if the new band is full, or if the 6G devices are outside its reach.

**Limits:** this is a calculation for average load. It counts the receive work of section 5 for all data, while the transmit chain has other steps (encoding, modulation, precoding) that are not modelled. It also leaves out retransmissions and fixed signals, so in practice more data must move: 72% of the mid-band 6G data in the simulator, instead of 40% here. [Section 11.12](#1112-carrier-aggregation) shows this and the effect on latency.

## 8. MRSS arbitrator design for an Ericsson-type baseband

> **Proposed design, not an Ericsson document.** Ericsson has not published the internal design of its MRSS arbitrator. This section combines Ericsson's public statements with the models above. All timings, message fields and bank counts are proposals to test in simulation.

### 8.1 What Ericsson has published

| Public statement | Consequence for this design |
| :--- | :--- |
| 6G baseband can run on the hardware platforms that host 5G baseband. A single resource arbitration protocol can then manage both, if they are under common radio resource management [[11]](#references). | One arbitrator, on the same baseband as both schedulers |
| Both systems schedule data dynamically, so the schedulers can handle most of the sharing, with coordination on a millisecond timescale [[10]](#references). | The arbitrator decides in every slot |
| Initial access and Layer 1 control signaling are not scheduled dynamically and need extra specification work [[10]](#references). | Fixed signals are reserved before the split |
| 6G gets its own synchronization block (SSB), which 5G-only devices must not see. SSB and system information should add well below 1% overhead [[10]](#references). | A small, known 6G reservation |
| 5G and 6G control regions can overlap if both use the same hashing function, which is still under discussion [[10]](#references). | Support both full and partial overlap |
| When IoT traffic is absent, 6G can use nearly the whole carrier, apart from the reference signals that NB-IoT and LTE-M need [[10]](#references). | IoT reservation that can shrink |
| Ericsson researchers studied a controller that sets the LTE/NR split every subframe and plans ahead with reinforcement learning [[12]](#references). | The decision rule can be replaced by a learned one |

### 8.2 Architecture

```mermaid
flowchart TB
    CFG["Slow control: carrier setup, share policy"]
    subgraph BB["Common baseband node"]
        NR["5G NR scheduler"]
        SG["6G scheduler"]
        ARB["MRSS Arbitrator"]
        DSPM["DSP pool manager"]
        CMM["CM manager"]
        L1["Layer 1: DSP pool, CM, FEC accelerators"]
    end
    RU["Shared radio unit"]
    CFG --> ARB
    NR -- "demand report" --> ARB
    SG -- "demand report" --> ARB
    ARB -- "5G grant" --> NR
    ARB -- "6G grant" --> SG
    ARB -- "core split" --> DSPM
    ARB -- "bank split" --> CMM
    DSPM --> L1
    CMM --> L1
    NR --> L1
    SG --> L1
    L1 <--> RU
    L1 -- "load, misses, temperature" --> ARB
```

| Block | Task | Runs on |
| :--- | :--- | :--- |
| **Slow control** | Sets carrier, fixed signals, share policy and limits | Control CPU |
| **5G and 6G schedulers** | Report demand, then choose users inside their grant | Software cores |
| **MRSS Arbitrator** | Splits resource blocks, DSP cores and CM banks | Software, 6G RAN SW |
| **DSP pool manager** | Assigns cores at the slot boundary | Software with hardware task queues |
| **CM manager** | Sets bank ownership for the next buffer half | Software with memory protection |
| **Layer 1** | Processes both RATs and reports load | DSP pool and accelerators |

#### Full functional diagram

![Full design of the proposed MRSS arbitrator: inputs, ten decision steps, outputs, and execution on the DSP pool and common memory](./docs/images/mrss-arbitrator-design.svg)

How to read it:

1. **Inputs** arrive two slots before the slot they apply to.
2. **Steps 1 to 4** find out what is possible: valid reports, expected demand, fixed signals and hardware limits.
3. **Steps 5 to 7** divide the blocks: urgent traffic first, then guaranteed shares, then lending.
4. **Steps 8 to 10** turn the result into block ranges, cores and memory banks, and check it. If a rule is broken, the last safe split is used.
5. **Execution** starts with user selection in the schedulers. The new split takes effect at the slot boundary.
6. **Feedback** from Layer 1 corrects the next decisions.

The script in section 11.2 covers steps 3 to 7 and 9 in simplified form. Steps 1, 2, 8, 10 and the fallback are design only.

The arbitrator never selects users. That keeps each scheduler independent and the interface small.

### 8.3 Resource classes

| Class | Examples | Who decides | How often |
| :--- | :--- | :--- | :--- |
| **Fixed** | 5G and 6G SSB, reference signals, random access | Slow control | On reconfiguration |
| **Restricted** | Control regions, IoT resources | Slow control sets the limits, the arbitrator uses what is free | Every slot |
| **Shared** | Data channels of both RATs | Arbitrator | Every slot |

Example of one shared slot. Time runs from left to right, and each row is a group of resource blocks:

```text
 symbol       0   1   2   3   4   5   6   7   8   9  10  11  12  13 
            +---+---+---+---+---+---+---+---+---+---+---+---+---+---+
 upper edge | C6| C6| 6G data                                       |
            | C6| C6| 6G data                           | S6| S6| S6|
            +---+---+---+---+---+---+---+---+---+---+---+---+---+---+
 border     | moves in every slot, set by the arbitrator            |
            +---+---+---+---+---+---+---+---+---+---+---+---+---+---+
            | C5| C5| 5G data       | R5| 5G data                   |
            | C5| C5| S5| S5| S5| S5| 5G data                       |
 lower edge | C5| C5| 5G data           | IoT carrier, if active    |
            +---+---+---+---+---+---+---+---+---+---+---+---+---+---+
 C5, C6 = control    S5, S6 = sync block    R5 = reference signal
```

The positions are examples. 5G fills from one edge and 6G from the other, so a single moving border separates them. That keeps grants short and each RAT's memory in one piece.

### 8.4 Messages

| Message | From → to | Main fields |
| :--- | :--- | :--- |
| **Policy** | Slow control → arbitrator | 6G weight, fixed blocks, IoT blocks, maximum DSP cores |
| **Demand report** | Scheduler → arbitrator | Slot number, blocks needed, blocks with priority, retransmissions |
| **Grant** | Arbitrator → scheduler | Slot number, block range, control region, valid-until slot |
| **Resource commit** | Arbitrator → DSP and CM managers | Slot number, cores per RAT, banks per RAT, buffer half |
| **Status** | Layer 1 → arbitrator | Core load, late tasks, temperature limit |

Every message carries the slot number, so late or old messages can be recognized and dropped.

### 8.5 Workflow for each slot

The decision for slot N is made two slots earlier. This leaves one slot to prepare Layer 1.

```mermaid
sequenceDiagram
    participant NR as 5G scheduler
    participant SG as 6G scheduler
    participant ARB as MRSS Arbitrator
    participant HW as DSP and CM managers
    participant L1 as Layer 1
    Note over NR,L1: Slot N-2: decide
    L1->>ARB: Status
    NR->>ARB: Demand report for slot N
    SG->>ARB: Demand report for slot N
    ARB->>ARB: Split blocks, cores and banks
    ARB->>NR: Grant for slot N
    ARB->>SG: Grant for slot N
    ARB->>HW: Resource commit for slot N
    NR->>NR: Select 5G users
    SG->>SG: Select 6G users
    Note over NR,L1: Slot N-1: prepare
    NR->>L1: 5G slot configuration
    SG->>L1: 6G slot configuration
    HW->>L1: Set bank owners in the free CM half
    Note over NR,L1: Slot N: on air
    HW->>L1: Switch DSP cores at the slot boundary
    L1->>L1: Send and receive both RATs
```

Proposed time budget for the decision slot (500 µs at 30 kHz):

| Step | Budget | Ends at |
| :--- | ---: | ---: |
| 1. Collect status and demand | 50 µs | 50 µs |
| 2. Arbitrate | 30 µs | 80 µs |
| 3. Send grants and resource commit | 20 µs | 100 µs |
| 4. Both schedulers select users, in parallel | 250 µs | 350 µs |
| 5. Check that allocations stay inside the grants | 50 µs | 400 µs |
| Margin | 100 µs | 500 µs |

Step 2 has been measured with a C++ version of the arbitrator. The hardest decision took 2.5 µs on a laptop ([section 11.10](#1110-arbitrator-in-c)).

### 8.6 Decision rule

1. **Limit the carrier** to the blocks that the available DSP cores can process.
2. **Reserve** fixed signals and active IoT resources.
3. **Serve priority traffic** of both RATs first. If it does not fit, scale both down equally.
4. **Give each RAT its guaranteed share** of the rest, but never more than it needs. If the 6G carrier is wider than the 5G carrier, 6G then fills the blocks that only it can use ([section 11.14](#1114-6g-carrier-of-200-mhz)).
5. **Lend unused blocks** to the other RAT.
6. **Convert the result** into DSP cores and CM banks.

Results from the script in [section 11.2](#112-mrss-arbitrator) for a 273-block carrier, 11 DSP cores and a 50/50 policy:

| Case | 5G / 6G blocks | 5G / 6G DSP cores | 5G / 6G CM banks per half |
| :--- | ---: | ---: | ---: |
| **A** 5G only | 268 / 4 | 10 / 1 | 10 / 1 |
| **B** Both RATs full | 139 / 134 | 5 / 5 | 5 / 5 |
| **C** 6G burst, little 5G traffic | 48 / 225 | 2 / 8 | 2 / 8 |
| **D** 5G priority burst | 208 / 65 | 8 / 3 | 8 / 3 |
| **E** Both full, IoT active (12 blocks) | 133 / 128 | 5 / 5 | 5 / 5 |
| **F** Both full, pool cut to 8 cores | 103 / 98 | 4 / 4 | 4 / 4 |
| **G** Night, low load | 28 / 14 | 1 / 1 | 1 / 1 |

- **Case A:** 6G keeps only its 4 fixed blocks, so 5G loses almost nothing.
- **Case D:** 5G priority traffic is served in full, and 6G still gets a share.
- **Case F:** the arbitrator schedules less radio traffic instead of missing deadlines.
- **Case G:** 9 of the 11 cores can be turned off.

#### Slot-by-slot example

A demand report made in slot N-2 sets the split for slot N. The CM halves alternate, so the split can change in every slot.

| Report slot | Situation | 5G / 6G blocks needed | Used in slot | 5G / 6G blocks granted | 5G / 6G cores | CM half: banks |
| ---: | :--- | ---: | ---: | ---: | ---: | :--- |
| 0 | 5G busy, little 6G | 220 / 20 | 2 | 228 / 24 | 8 / 1 | A: 8 / 1 |
| 1 | Steady | 220 / 20 | 3 | 228 / 24 | 8 / 1 | B: 8 / 1 |
| 2 | 6G burst arrives | 220 / 240 | 4 | 139 / 134 | 5 / 5 | A: 5 / 5 |
| 3 | 5G load falls | 120 / 240 | 5 | 128 / 145 | 5 / 6 | B: 5 / 5 |
| 4 | 5G priority traffic arrives | 180 / 240 | 6 | 188 / 85 | 7 / 3 | A: 7 / 3 |
| 5 | Both quiet | 20 / 30 | 7 | 28 / 34 | 1 / 2 | B: 1 / 2 |

All rows include 8 fixed blocks for 5G and 4 for 6G. The burst reported in slot 2 is first served in slot 4. Until then it can only use what earlier grants left for 6G.

### 8.7 Operating states and faults

```mermaid
stateDiagram-v2
    [*] --> Setup
    Setup --> Dynamic: both schedulers ready
    Dynamic --> Static: reports late or missing
    Static --> Dynamic: reports stable again
    Dynamic --> Protect: hardware limit
    Protect --> Dynamic: recovered
    Static --> SingleRAT: one RAT stops
    SingleRAT --> Setup: RAT restarts
```

"Hardware limit" means lost cores, too much heat or repeated deadline misses.

| Fault | Response |
| :--- | :--- |
| One demand report is late | Reuse the last report for that RAT, for a limited number of slots |
| Reports keep failing | Go to Static and use the fixed policy split |
| A scheduler exceeds its grant | Drop the extra allocation in step 5 and count the event |
| DSP cores are lost or slowed by heat | Go to Protect and lower the usable blocks |
| CM banks of a half are still in use | Keep the old split for one more slot |
| One RAT stops | Give the other RAT all shared blocks, but keep the fixed signals until the cell is reconfigured |

### 8.8 Deployment options

| Option | Arbitration | DSP pool and CM |
| :--- | :--- | :--- |
| **Same baseband** (reference design) | Every slot, internal messages | Shared, split per slot |
| **Two basebands, same vendor** | Every slot if the link is fast enough | Separate, only blocks are shared |
| **Different vendors** | Slower or static, over a standard interface that does not exist yet | Separate |

The benefit of pooling DSP cores and CM is only available in the first option.

### 8.9 Tests for the arbitrator

| Test | Pass condition |
| :--- | :--- |
| Overlap | No block is granted to both RATs |
| Fixed signals | Always reserved, in every case |
| Limits | Cores and banks never exceed the pool |
| Work conservation | No block stays free while a RAT has demand and cores are available |
| Fairness | Both RATs reach their guaranteed share under full load |
| Reaction time | A new burst is served within 2 slots of its demand report |
| Faults | Each fault in section 8.7 ends in the listed state |

The script in section 11.2 passed 200,000 random input combinations for fixed signals, limits and work conservation. The [simulator](#113-slot-by-slot-simulator) adds tests for overlap, guaranteed shares and reaction time. The fault tests are not implemented yet.

### 8.10 Complex conditions

The basic rule in section 8.6 is not enough in a live cell. These conditions also have to be handled. The last column shows whether the script in section 11.2 or a simulator (sections 11.3 to 11.9) covers them.

**Radio resources**

| Condition | Why it is hard | Proposed handling | Covered |
| :--- | :--- | :--- | :---: |
| **HARQ retransmissions** | They have deadlines and may collide with new traffic | Count them as priority demand | Simulator |
| **Control region overlap** | 5G and 6G control messages compete for the same symbols | Start with separate regions, then test partial and full overlap | Simulator (11.9) |
| **Synchronization and reference signals** | Fixed positions cut holes in the other RAT's data | Keep a map per slot, and let data avoid those positions | Block count only |
| **Random access and paging** | Must stay available even with no traffic | Fixed resources for each RAT | Block count only |
| **IoT carriers** | Long-lived devices that cannot be moved | Reserve only while active, plus their reference signals | Script |
| **Very short transmissions** | Low-latency traffic cannot wait two slots | Small standing reserve, or interrupt data already scheduled | No |

**Duplex, beams and interference**

| Condition | Why it is hard | Proposed handling | Covered |
| :--- | :--- | :--- | :---: |
| **TDD pattern** | 5G and 6G must send and receive at the same time | One common pattern, with separate decisions for downlink and uplink slots | Simulator |
| **Uplink grants** | Users need the grant several slots ahead | Longer lead time for uplink than for downlink | Simulator |
| **Uplink power** | Devices near the cell edge cannot use wide allocations | Limit block count per user and give edge users the better blocks | Simulator (11.6), without choosing better blocks |
| **Massive MIMO beams** | Both RATs share antennas and transmit power | Split power along with blocks, and test joint beams later | Simulator (11.7), without the power split |
| **Users sharing the same blocks** | More layers raise the DSP load for the same blocks | Use the cost per block and layer, not blocks alone | Simulator (11.7) |
| **Neighbor cells** | A different split next door causes interference | Let each cell decide freely. Align the border only if neighbors have a similar traffic mix | Simulator (11.8 and 11.11) |

**Compute and memory**

| Condition | Why it is hard | Proposed handling | Covered |
| :--- | :--- | :--- | :---: |
| **Unequal cost per block** | 6G receivers may need more work than 5G | Separate core and CM cost for each RAT | Simulator |
| **Whole cores and banks** | Rounding can exceed the pool | Keep one core, and one bank per half, in reserve | Both |
| **Cores moving between RATs** | A moved core loses time while it loads the other RAT's program | Keep cores with their last RAT, and plan for the lost time | Simulator |
| **Different slot lengths** | A 125 µs RAT cannot wait for a 500 µs task | Pinned cores and tasks cut into pieces | Simulator (11.4) |
| **Several carriers** | Each carrier has its own arbitrator, but the pool is shared | A higher-level step divides the pool between carriers first | Simulator (11.4) |
| **CM and bus contention** | Average load looks fine while a burst causes a miss | Limit bandwidth per RAT and simulate single slots | No |
| **Heat or core loss** | The pool shrinks during operation | Protect state from section 8.7 | Script (smaller pool) |

**Control quality**

| Condition | Why it is hard | Proposed handling | Covered |
| :--- | :--- | :--- | :---: |
| **Old information** | Demand changes during the two-slot delay | Forecast from recent slots, and correct the error in the next one | Simulator (delay only) |
| **Unstable split** | Fast swings waste cores and confuse link adaptation | Limit the change per slot unless there is priority traffic | No |
| **Fairness over time** | A fair slot does not mean a fair second | Track a running balance and adjust the 6G weight | No |
| **Gaming** | A scheduler can ask for more than it needs | Compare requests with actual use and lower the trusted demand | No |

**Suggested order for simulation:** the simulators already cover HARQ, separate cost per RAT, TDD, uplink and several carriers. Several carriers can also be combined with TDD, uplink power can be limited, devices can share blocks with beams, neighbor cells can interfere, and both RATs can have control regions. The next steps are in [section 13.2](#132-roadmap).

### 8.11 How RRM is shared between the 5G and 6G schedulers

Radio resource management (RRM) decides who may use the radio, and how much of it. Here it works in three layers. Some functions are common to both RATs, one splits the resources between them, and the rest stay separate in each scheduler. The common layer follows Ericsson's statement that one arbitration protocol can manage both systems under common RRM [[11]](#references). The division of functions below is part of this proposal.

![RRM sharing between 5G and 6G: a common RRM layer, the arbitrator between two schedulers, and the same carrier divided among users in three situations](./docs/images/rrm-sharing-5g-6g.svg)

**Which RRM function is shared**

| RRM function | Common RRM | Arbitrator | 5G / 6G scheduler | Time scale |
| :--- | :---: | :---: | :---: | :--- |
| Admission of new users | ✔ | – | – | Seconds |
| Choice of RAT and cell, handover | ✔ | – | – | Seconds |
| Sharing policy and guaranteed shares | ✔ | – | – | Minutes |
| TDD pattern, fixed signals, IoT carriers | ✔ | – | – | On reconfiguration |
| Power and energy limits | ✔ | – | – | Seconds to minutes |
| Split of blocks, DSP cores and CM banks | – | ✔ | – | Every slot |
| Demand report | – | – | ✔ | Every slot |
| User selection inside the grant | – | – | ✔ | Every slot |
| Modulation, coding, layers and beams | – | – | ✔ | Every slot |
| HARQ retransmissions | – | – | ✔ | Every slot |

The Slow control block in section 8.2 carries the common RRM settings to the arbitrator.

**Example with users**

The carrier has 273 blocks, 11 DSP cores and a 50/50 policy. Fixed signals take 8 blocks for 5G and 4 for 6G. Each cell shows blocks received / blocks needed:

| User | Service | Priority | Both RATs busy | 5G goes quiet | 5G urgent traffic |
| :--- | :--- | :---: | ---: | ---: | ---: |
| U1 (5G) | Voice | Yes | 10 / 10 | 10 / 10 | 10 / 10 |
| U2 (5G) | Video | No | 60 / 60 | – | 31 / 60 |
| U3 (5G) | Download | No | 46 / 120 | – | 0 / 120 |
| U6 (5G) | Urgent data | Yes | – | – | 150 / 150 |
| U4 (6G) | XR | Yes | 40 / 40 | 40 / 40 | 40 / 40 |
| U5 (6G) | Download | No | 105 / 200 | 200 / 200 | 30 / 200 |
| **5G / 6G grant** | with fixed signals | | **124 / 149** | **18 / 244** | **199 / 74** |
| **5G / 6G DSP cores** | | | 5 / 6 | 1 / 9 | 7 / 3 |
| **5G / 6G CM banks per half** | | | 5 / 6 | 1 / 9 | 7 / 3 |

- **Both RATs busy:** priority users of both RATs are served first, and the rest is split equally. 6G gets the larger grant only because its priority user needs more.
- **5G goes quiet:** 6G borrows the blocks that 5G does not need, and the cores and CM banks move with them.
- **5G urgent traffic:** the border moves back towards 6G. 6G keeps its priority user and half of what is left, while U3 waits.

**Who decides what in the first situation**

1. Common RRM has already admitted the five active users, chosen a RAT for each, and set the 50/50 policy.
2. The 5G scheduler reports 190 blocks, 10 of them with priority. The 6G scheduler reports 240, with 40 priority blocks.
3. The arbitrator grants 124 blocks to 5G and 149 to 6G. It does not know the users, only the totals.
4. Each scheduler divides its own grant: 5G among U1, U2 and U3, and 6G between U4 and U5.

The grants, cores and banks come from the script in [section 11.2](#112-mrss-arbitrator). The division among users uses a simple fixed order, with priority users first. A real scheduler would also weigh channel quality and fairness. As in section 8.5, each split is decided two slots before it is used.

## 9. Simulation plan

### 9.1 Flow

```mermaid
flowchart TD
    A["1. Choose RAT profile and traffic"] --> B["2. Generate tasks per slot"]
    B --> C["3. Map tasks to hardware or software"]
    C --> D["4. Simulate compute, memory and bus timing"]
    D --> E{"5. All deadlines and limits met?"}
    E -- "No" --> C
    E -- "Yes" --> F["6. Record energy, cost and utilization"]
    F --> G["7. Change one parameter and repeat"]
    G --> A
```

### 9.2 Timing and energy model

| Quantity | Model |
| :--- | :--- |
| **Task time** | load / (peak rate × efficiency) + data / bandwidth + fixed overhead |
| **Slot time** | Longest path through the task chain, so parallel tasks are not added together |
| **Deadline met** | Slot time ≤ deadline |
| **Energy per bit** | Average compute power / throughput |
| **Utilization** | Busy time / available time, for each resource |

Efficiency and fixed overhead have to come from benchmarks on the target hardware. Until then, treat them as sweep parameters.

### 9.3 Baseline timing budget

Use this as the baseline for 6G-B. It comes from version 4 of the specification.

For 6G FR3 operations at `120 kHz` subcarrier spacing (SCS), one OFDM slot equals **125.0 μs** (8 slots per 1 ms subframe), requiring complete uplink/downlink L1 + ISAC round-trip processing within **≤ 100.0 μs**.

| Pipeline Stage | Hardware Path & Protocol | Budget | Worst-Case | Memory / Bus Isolation Mechanism |
| :--- | :--- | ---: | ---: | :--- |
| **1. Fronthaul Ingress & Sync** | DFE → Optical 800G → DPU MAC | 12.0 μs | 9.5 μs | Hardware IEEE 1588v2 timestamping; RoCEv2 lossless PFC queue. |
| **2. Zero-Copy IQ DMA** | DPU → PCIe Gen6 x16 → HBM3e | 8.0 μs | 5.2 μs | GPUDirect RDMA bypassing host CPU & system DDR5 completely. |
| **3. L1 Neural Rx & Eq.** | Tensor / Vector Baseband Engine | 32.0 μs | 28.5 μs | Hardware-pinned compute queues; weights resident in HBM3e. |
| **4. Channel Decoding** | Integrated FEC Hardware Block | 18.0 μs | 15.0 μs | Dedicated on-die LDPC/Polar accelerator; zero bus traversal. |
| **5. ISAC Range-Doppler FFT** | Parallel Tensor Slice (Concurrent) | 25.0 μs | 21.8 μs | Runs concurrently with Stages 3–4 on isolated HBM memory banks. |
| **6. L2 MAC & DL Prep** | DPU Arm → CXL 3.0 → Radio DFE | 20.0 μs | 15.0 μs | Cache-coherent CXL 3.0 descriptor ring update; DL IQ egress. |
| **Total Slot Round-Trip** | **End-to-End Deterministic Loop** | **90.0 μs** | **73.2 μs** | **51.8 μs guard margin inside 125.0 μs slot (VC0 priority)** |

Stage 5 runs in parallel with stages 3 and 4, so it does not add to the totals.

<details>
<summary>Earlier budget from version 3 of the specification (95 µs)</summary>

Version 3 divides the same 125 µs slot differently. It is kept here for comparison.

| Pipeline stage | Path | Budget | How it stays predictable |
| :--- | :--- | ---: | :--- |
| **1. Optical input and framing** | 400G/800G QSFP-DD → DPU with IEEE 1588 time stamps | 4.5 µs | Hardware removes eCPRI/RoCEv2 headers, no CPU interrupt |
| **2. Direct memory placement** | DPU → PCIe Gen6 x16 (GPUDirect RDMA) → HBM3e | 2.2 µs | Samples go straight into pinned ring buffers |
| **3. L1 AI-PHY and ISAC** | Partition A (tensor/vector cores and GPU) | 58.0 µs | FFT and channel estimation (36 µs) plus ISAC range-Doppler (22 µs) |
| **4. Hand-off to L2** | HBM → CXL 3.0 Type 3 memory pool → DPU Arm cores | 3.8 µs | Shared coherent memory, no PCIe copy |
| **5. L2 scheduling and uplink grant** | DPU scheduler → control plane and UPF | 14.5 µs | Hardware QoS queues, forwarding through SR-IOV |
| **6. Downlink beamforming and output** | Accelerator → DPU → optical link → radio unit | 12.0 µs | Precoding on tensor cores, paced sending by the DPU |
| **Total** | Far-edge round trip | **95.0 µs** | 30.0 µs (24%) margin in the slot |

The main difference: version 3 calls the two parts of stage 3 concurrent but adds their times (36 + 22 µs), while version 4 leaves ISAC out of the total because it runs in parallel. Version 3 also has no separate stage for channel decoding, and version 4 combines L2 and downlink preparation. Use version 4 for new work.

</details>

### 9.4 Parameters to sweep

| Parameter | Baseline | Sweep |
| :--- | :--- | :--- |
| RAT profile | NR FR1 + 6G-B | All rows in section 4 |
| 6G share of the MRSS carrier | 50% | 0% to 100% in steps of 10% |
| Cell load | 72% | 10%, 28%, 50%, 72%, 100% |
| Streams S / layers L | 8 / 4 | 8 to 64 / 4 to 16 |
| Partition scenario | P1 | P1 to P4 |
| DSP cores per MRSS carrier | 11 | 6 to 20 |
| Core switching time | 0 µs | 0 to 100 µs, or 0 to 10 µs with several carriers |
| Longest piece of DSP work | 8 µs | 2 to 16 µs |
| Cores pinned to the shortest slot | 0 | 0 to 30 of 44 |
| TDD pattern | DDDSU | DDDSU, DDSUU, DDDDDDDSUU |
| Uplink load | 40% per RAT | 0% to 45% per RAT |
| Device preparation time | 2 slots | 1 to 4 slots |
| Device power | No limit | 23 and 26 dBm |
| Cell radius | 300 m | 150 to 500 m |
| Devices per block | 1 | 1, 2, 4 |
| Isolation between beams | 25 dB | 15 to 30 dB |
| Load of the neighbor cells | 0% | 0% to 80% |
| 6G share in the neighbor cells | 50% | 50% to 100% |
| Control symbols, 5G + 6G | None | 2 + 0, 2 + 2 |
| Overlap of the control regions | 0% | 0%, 50%, 100% |
| CM per MRSS carrier | 24 banks of 256 KB | 12 to 48 banks |
| Soft value width | 8 bits | 4 to 8 bits |
| Acceleration model | Inline | Inline, look-aside |
| ISAC | On, parallel | Off, parallel, serial |
| AI load on spare capacity | 0% | 0% to 70% |
| Scheduler exchange delay | 0 µs | 0 to 500 µs one way |

### 9.5 Metrics

| Metric | Unit | Target or reference |
| :--- | :--- | :--- |
| Worst-case slot time | µs | ≤ 100 of a 125 µs slot (6G-B) |
| Deadline miss rate | Misses per slot | Set for the study, for example 10⁻⁵ |
| Compute utilization | % | 28% (5G) and 72% (6G) in the specification |
| Baseband energy | nJ/bit | See Case 8 |
| Peak bus and memory bandwidth | GB/s | Below the limits in section 6 |
| Block error rate | – | 10% for the first transmission, a common link-adaptation target |

### 9.6 Experiments

| Experiment | Compare | Answers |
| :--- | :--- | :--- |
| **E1** | P1, P2 and P3 while sweeping the 6G share | RQ1 |
| **E2** | FFT and decoder in hardware or on the accelerator | RQ2 |
| **E3** | 6G-A and 6G-B on the same platform | RQ3 |
| **E4** | Inline and look-aside, for one to three sectors | RQ2, RQ4 |
| **E5** | ISAC off, parallel and serial | RQ4, RQ5 |
| **E6** | P4 with different AI loads and preemption times | RQ5 |
| **E7** | Scheduler exchange delay from 0 to 500 µs | RQ6 |
| **E8** | DSP core and CM bank counts, with the arbitrator from section 8 | RQ1, RQ4 |
| **E9** | TDD patterns and uplink load, with equal and opposite traffic | RQ1 |
| **E10** | Separate and shared pools for carriers with different slot lengths | RQ1, RQ3 |
| **E11** | As E10, with TDD patterns on each carrier | RQ1, RQ3 |
| **E12** | Uplink with limited device power, for several cell sizes | RQ1, RQ3 |
| **E13** | Several devices on the same blocks, for different core and bank counts | RQ1, RQ4 |
| **E14** | Neighbor cells with different load, and with another border between 5G and 6G | RQ1, RQ3 |
| **E15** | Separate and overlapping control regions, for different bursts and message sizes | RQ1 |
| **E16** | Time of one arbitrator decision in C++, compared with the 30 µs budget | RQ1 |
| **E17** | Seven cells with their own arbitrators, with free, fixed and common borders, uplink and beams | RQ1 |
| **E18** | Carrier Aggregation of the 6G carriers, for different loads, reach, pools and feedback | RQ1, RQ3 |
| **E19** | 6G carrier of 200 MHz that shares 100 MHz with 5G, for different loads, pools and guaranteed shares | RQ1, RQ3 |

### 9.7 Tools

No single tool covers the whole problem, so combine levels and pass results between them.

| Level | Tool | Use it for |
| :--- | :--- | :--- |
| Analytic | [Section 11](#11-calculations-and-simulators) | First sizing and sanity checks |
| Decision time | [C++ arbitrator](#1110-arbitrator-in-c) | Time of one arbitrator decision |
| Slot | [MRSS simulator](#113-slot-by-slot-simulator) | Arbitration, HARQ, DSP pool and CM limits |
| Several cells | [Seven-cell simulator](#1111-neighbor-cells-with-their-own-arbitrator) | Interference between cells that each decide alone |
| Inside a slot | [Multi-carrier simulator](#114-several-carriers-with-different-slot-lengths) | DSP work of several carriers, in microseconds |
| Link | [Sionna](https://nvlabs.github.io/sionna/) | Error rates and receiver algorithms |
| Network | [ns-3 5G-LENA](https://5g-lena.cttc.es/) | Traffic, scheduling and per-slot load |
| Protocol stack | [OpenAirInterface](https://openairinterface.org/) | Real 5G software and task timing |
| Architecture | [gem5](https://www.gem5.org/) | Cores, caches and memory |
| System | [SystemC](https://systemc.org/) | Accelerators, buses and HW/SW partitioning |

A practical order is: analytic model, then the MRSS simulator, then 5G-LENA traffic traces, then a SystemC or gem5 model of the platform, with OpenAirInterface timings used for calibration.

### 9.8 Traffic and test scenarios

Use the same scenarios for every partition option, so that results can be compared. The latency column gives simulator results for P1 with 11 cores, averaged over five runs:

| Scenario | 5G / 6G load | Mean burst | What it tests | Latency (5G / 6G) | Cores used |
| :--- | ---: | ---: | :--- | ---: | ---: |
| **S1** Balanced | 40% / 40% | 40 blocks | Reference | 7.7 / 7.7 ms | 9.5 |
| **S2** 5G busy hour | 72% / 8% | 40 blocks | Lending to 5G, early 6G rollout | 7.4 / 4.0 ms | 10.1 |
| **S3** 6G busy hour | 8% / 72% | 40 blocks | Lending to 6G, late migration | 4.0 / 7.3 ms | 10.0 |
| **S4** Night | 5% / 5% | 40 blocks | Turning cores off | 4.0 / 4.0 ms | 2.9 |
| **S5** Large bursts | 40% / 40% | 160 blocks | Reaction to sudden demand | 19.5 / 21.9 ms | 9.5 |
| **S6** Too much traffic | 45% / 45% | 40 blocks | Fairness when not everything fits | **Overload** | 10.0 |

S6 is overloaded at 90% new traffic because retransmissions and fixed signals also need blocks. S1 uses the default settings. For S2, for example, run `python3 sim/mrss_sim.py --load5 0.72 --load6 0.08`.

**Traffic model:** in every slot, each RAT receives a random number of bursts (Poisson), and each burst has a random size (exponential). Replace this with recorded traffic for a specific site. The function `simulate` accepts fixed arrivals through its `arrivals` argument.

### 9.9 What can be run today

| Experiment | Status | How |
| :--- | :--- | :--- |
| **E1** Partition scenarios | Ready for P1 to P3 | `--experiment share` |
| **E2** FFT and decoder placement | Calculation only | Cases 3 and 4 |
| **E3** 6G-A and 6G-B | Partly: 6G-A on the shared carrier next to 6G-B on the new band | `sim/multi_carrier.py`, Case 2 |
| **E4** Inline and look-aside | Calculation only | Case 4 |
| **E5** ISAC | Parallel is ready, serial is a calculation | `sim/edge_ai.py --experiment sense`, `guests`, Case 5 |
| **E6** AI on spare capacity | Ready | `sim/edge_ai.py --experiment ai-rule`, `ai-limit`, `ai-evict`, `ai-load`, `ai-tdd`, `guests` |
| **E7** Exchange delay | Fixed at two slots. Change `GRANT_DELAY` in the code to test others | Case 7 |
| **E8** Core and bank counts | Ready | `--experiment pool`, `--cores`, `--banks` |
| **E9** TDD and uplink | Ready | `--experiment tdd`, `uplink`, `tdd-share`, `tdd-switch` |
| **E10** Several carriers | Ready | `sim/multi_carrier.py --experiment pool`, `piece`, `switch`, `pinned`, `site` |
| **E11** Several carriers with TDD | Ready | `sim/multi_carrier.py --experiment tdd`, `tdd-pattern`, `tdd-switch`, `tdd-load`, `tdd-site` |
| **E12** Uplink power | Ready | `sim/mrss_sim.py --experiment power`, `power-load`, `power-quality`, and `sim/multi_carrier.py --experiment power` |
| **E13** Beams | Ready | `sim/mrss_sim.py --experiment beams`, `beams-memory`, `beams-always`, `beams-isolation`, and `sim/multi_carrier.py --experiment beams` |
| **E14** Neighbor cells | Ready | `sim/mrss_sim.py --experiment neighbors`, `neighbors-border`, `neighbors-uplink`, `neighbors-beams`, and `sim/multi_carrier.py --experiment neighbors` |
| **E15** Control regions | Ready | `sim/mrss_sim.py --experiment control`, `control-burst`, `control-size`, `control-beams`, and `sim/multi_carrier.py --experiment control` |
| **E16** Decision time | Ready | `tools/cpp_arbitrator.py` |
| **E17** Neighbor cells with their own arbitrator | Ready | `sim/multi_cell.py --experiment border`, `mix`, `margin`, `change`, `receiver`, `uplink`, `beams`, `tdd-beams` |
| **E18** Carrier Aggregation | Ready | `sim/multi_carrier.py --experiment ca`, `ca-reach`, `ca-pool`, `ca-tdd` |
| **E19** 6G carrier of 200 MHz | Ready | `sim/mrss_sim.py --experiment wide`, `wide-weight`, `wide-share`, `wide-tdd`, and `sim/multi_carrier.py --experiment wide-pool`, `wide-ca` |

### 9.10 Calibration and validation

The model gives requirements, not device performance. To turn it into a prediction:

1. **Measure single tasks.** Time channel estimation, equalization and decoding on the target device for several block counts and layers.
2. **Fit the model.** Replace the 10 GFLOPS per core with the measured rate, and set `--cost5` and `--cost6` from the measured time per block.
3. **Measure the variation.** Set `--jitter` from the spread of the task times, then choose `--headroom`.
4. **Measure core switching.** Time how long a core needs to load the other RAT's program, and set `--switch_us`.
5. **Check with a second case.** Predict a load that was not used for fitting. Report the error along with the results.

For every published result, record the commit, the full command, the number of seeds and the run length. The `--csv` option stores all settings next to the results.

## 10. Illustrative cases

Each case isolates one design decision. The numbers come from the workload model in section 5 and the timing budget in section 9.3. They show the direction and rough size of an effect, not a measured result.

| Case | Decision | Main finding |
| :--- | :--- | :--- |
| [1](#case-1-shared-pool-or-separate-hardware) | Shared pool or separate hardware | Sharing needs half the compute on an MRSS carrier |
| [2](#case-2-short-or-long-slot) | Short or long slot | Same compute rate, but about four times the CM for the long slot |
| [3](#case-3-where-to-run-the-fft) | Where to run the FFT | It belongs in the radio unit |
| [4](#case-4-inline-or-look-aside-decoding) | Inline or look-aside decoding | Look-aside breaks the 100 µs target with three sectors |
| [5](#case-5-sensing-in-parallel-or-in-series) | Sensing in parallel or in series | Parallel sensing adds no time |
| [6](#case-6-sharing-with-edge-ai) | Sharing with edge AI | AI must release the hardware within 26.8 µs |
| [7](#case-7-schedulers-from-two-vendors) | Schedulers from two vendors | The same delay costs more slots on 6G-B |
| [8](#case-8-baseband-energy-per-bit) | Baseband energy per bit | The converged site uses less than half the energy per bit |
| [9](#case-9-lte-5g-and-6g-on-one-node) | LTE, 5G and 6G on one node | Sharing saves cores if switching is fast or busy hours differ |

### Case 1: shared pool or separate hardware

**Setup:** one 100 MHz NR FR1 carrier shared between 5G and 6G. At full load the receiver stage needs 95 GFLOPS per sector, whichever RAT uses the carrier. This assumes both RATs cost the same per resource block.

| 6G share of the carrier | 5G needs | 6G needs | P1: shared pool of 95 | P2: 47.5 + 47.5 | P3: 95 + 95 |
| ---: | ---: | ---: | :--- | :--- | :--- |
| 10% | 85.5 | 9.5 | Fits | **5G misses** | Fits |
| 50% | 47.5 | 47.5 | Fits | Fits | Fits |
| 90% | 9.5 | 85.5 | Fits | **6G misses** | Fits |

**DSP pool and CM (5G / 6G):**

| 6G share | P1 cores | P1 CM banks, both halves | P2 cores | P3 cores |
| ---: | ---: | ---: | ---: | ---: |
| 10% | 9 / 1 | 18 / 2 | 5 / 5 | 10 / 10 |
| 50% | 5 / 5 | 10 / 10 | 5 / 5 | 10 / 10 |
| 90% | 1 / 9 | 2 / 18 | 5 / 5 | 10 / 10 |

P1 needs about 4.7 MB of CM in total. P3 needs about 9.5 MB, because each side must hold a full carrier.

**Finding:** P1 handles every split with 95 GFLOPS. P3 also does, but needs 190 GFLOPS and is never more than half used. P2 fails as soon as the load moves away from 50/50.

**Simulated:** the [simulator](#113-slot-by-slot-simulator) adds queues, HARQ and the time lost when a core moves. P1 keeps its advantage while a move costs up to about 50 µs of the 128 µs window. With TDD and opposite traffic in downlink and uplink, the limit is only about 10 µs.

### Case 2: short or long slot

**Setup:** 6G-A and 6G-B have the same bandwidth and nearly the same throughput. Fixed steps (fronthaul input, DMA and L2) take 29.7 µs in the worst case.

| | 6G-A (500 µs) | 6G-B (125 µs) |
| :--- | ---: | ---: |
| Receiver compute rate | 380.0 GFLOPS | 367.5 GFLOPS |
| Share of the slot used by fixed steps | 5.9% | 23.8% |
| Radio data buffered per slot and sector | 3.3 MB | 0.8 MB |

**DSP pool and CM:** 6G-A needs 39 cores and 19.0 MB of CM. 6G-B needs 37 cores and 4.6 MB.

**Finding:** the slot length barely changes the compute rate. A short slot makes fixed overhead critical and favors hardware data paths. A long slot leaves more room for software but needs about four times the buffer memory.

**To simulate:** check whether 19.0 MB of CM per sector is realistic. If not, part of the soft values must move to external memory, which adds bus traffic.

### Case 3: where to run the FFT

**Setup:** 6G-B with 256 antenna ports, one sector.

| | FFT in the radio unit | FFT in the baseband node |
| :--- | ---: | ---: |
| Extra baseband compute | 0 | 7.0 TFLOPS |
| Fronthaul, frequency-domain samples | 51 Gbps (8 streams) | At least 1,635 Gbps (256 ports) |
| Fits an 800G link | Yes | **No** |

**DSP pool and CM:** in the radio unit, the FFT uses no DSP cores or CM in the node. In the node it would need about 705 more cores and 25.5 MB of CM for each buffered slot.

**Finding:** the FFT needs about 19 times the compute rate of the receiver stage, and moving it to the node overloads the fronthaul. It is the clearest candidate for fixed hardware in the radio unit.

The fronthaul figure for the baseband option uses frequency-domain samples as a lower bound. Time-domain samples would need more.

### Case 4: inline or look-aside decoding

**Setup:** 6G-B, 8-bit soft values, and 128 GB/s in each direction on PCIe Gen6 x16. Look-aside sends 1.2 MB of soft values per slot and sector to a separate decoder and reads the bits back.

| | Inline | Look-aside, 1 sector | Look-aside, 3 sectors |
| :--- | ---: | ---: | ---: |
| Extra bus time per slot | 0 µs | 10.4 µs | 31.2 µs |
| Worst-case slot time | 73.2 µs | 83.6 µs | **104.4 µs** |
| Meets the 100 µs target | Yes | Yes | **No** |

**DSP pool and CM:** both options use 37 cores per sector. With look-aside, the 2.4 MB of soft values per sector stay in CM until the bus transfer ends, so a slow bus also blocks memory. With inline decoding, the decoder reads CM directly.

**Finding:** look-aside works for a small site, but the bus becomes the limit as sectors are added. This assumes the three sectors share one bus and are transferred one after another.

### Case 5: sensing in parallel or in series

**Setup:** the worst-case values from the timing budget. Sensing (ISAC) takes 21.8 µs.

```text
Parallel  | input 9.5 | DMA 5.2 | receiver + decoding 43.5 | L2 15.0 |            = 73.2 us
                                | sensing 21.8 |

Serial    | input 9.5 | DMA 5.2 | receiver + decoding 43.5 | sensing 21.8 | L2 15.0 | = 95.0 us
```

**DSP pool and CM:** a full range-Doppler FFT over one slot and 8 streams takes about 27 MFLOP. Finishing it in 25 µs would need about 110 DSP cores, three times the receiver's 37. It therefore belongs on a tensor slice, not in the DSP pool. Sensing reads the same radio samples from CM as the receiver, so it needs no second copy, but the buffer can only be released when both are done.

**Finding:** in parallel, sensing adds no time and could take up to 43.5 µs before it delays the slot. In series it uses most of the margin to the 100 µs target. Parallel sensing needs its own compute and memory bandwidth, so it costs area instead of time. [Section 11.13](#1113-sensing-and-edge-ai) simulates how many cores this takes.

### Case 6: sharing with edge AI

**Setup:** P4, with AI jobs on the same accelerator. The radio needs 73.2 µs in the worst case and the target is 100 µs.

| AI behavior | Delay before the radio starts | Slot time | Meets 100 µs |
| :--- | ---: | ---: | :--- |
| Evicted by hardware in 5 µs | 5 µs | 78.2 µs | Yes |
| Longest delay allowed | 26.8 µs | 100.0 µs | Just |
| Runs a 50 µs job to the end | 50 µs | 123.2 µs | **No** |

**DSP pool and CM:** AI gets neither. It uses GPU or tensor slices and its own external memory partition, so an AI job cannot take cores or CM banks from the radio.

**Finding:** AI can share the accelerator only if its jobs can be interrupted, or are shorter than 26.8 µs. Average utilization does not show this problem, so the simulation has to track single slots. [Section 11.13](#1113-sensing-and-edge-ai) does this and confirms the limit.

### Case 7: schedulers from two vendors

**Setup:** inter-vendor MRSS, where the 5G and 6G schedulers exchange requests and grants over an external link. A decision needs one round trip.

| One-way delay | Slots lost, 500 µs slot | Slots lost, 125 µs slot |
| ---: | ---: | ---: |
| 50 µs | 1 | 1 |
| 200 µs | 1 | 4 |
| 500 µs | 2 | 8 |

**DSP pool and CM:** two vendors cannot pool cores or memory, so an MRSS carrier needs 10 + 10 cores and about 9.5 MB of CM, as in P3.

**Finding:** the schedulers work with old information, and the effect is larger with short slots. Slower exchange means larger guard resources or a more static split, which moves P1 toward P2.

### Case 8: baseband energy per bit

**Setup:** baseband power divided by average site throughput, both from the specification.

| Site | Baseband power | Throughput | Energy per bit |
| :--- | ---: | ---: | ---: |
| 5G only | 450 W | 3.5 Gbps | 129 nJ/bit |
| 5G + separate edge AI | 1,100 W | 3.5 Gbps | 314 nJ/bit |
| Converged 6G | 720 W | 12.0 Gbps | 60 nJ/bit |

**DSP pool and CM:** at 28% load NR FR1 needs 3 of its 10 cores, and at 10% load only 1. Cores and CM banks that are not needed should be turned off, otherwise energy per bit rises quickly at night.

**Finding:** the gain comes from higher throughput, not lower power. The converged node uses more power than the 5G baseband, so its advantage disappears below about 5.6 Gbps if its power stays constant. Low-load operation therefore needs its own simulation runs.

### Case 9: LTE, 5G and 6G on one node

**Setup:** a three-sector site where each RAT has its own carrier: LTE 20 MHz, NR FR1 100 MHz and 6G-B 400 MHz. Unlike in Case 1, no spectrum is shared. The question is whether the DSP pool should be.

The table adds up the cores as if all RATs needed them at the same moment:

| Situation | LTE / 5G / 6G load | LTE / 5G / 6G cores needed | Shared pool, plus 1 for rounding |
| :--- | :--- | ---: | ---: |
| All at full load | 100% / 100% / 100% | 1.3 / 28.5 / 110.2 | 142 |
| 5G busy hour | 72% / 100% / 28% | 0.9 / 28.5 / 30.9 | 62 |
| 6G busy hour | 10% / 28% / 100% | 0.1 / 8.0 / 110.2 | 120 |
| Night | 10% / 10% / 10% | 0.1 / 2.9 / 11.0 | 16 |

Separate pools need 2 + 29 + 111 = 142 cores, because each must handle its own full load.

**DSP pool and CM:** at full load the site needs 3 · (0.8 + 4.7 + 4.6) = 30.4 MB of CM. LTE runs at 1,000 µs per subframe and 6G-B at 125 µs per slot, so long LTE and 5G tasks must be cut into pieces as described in [section 7.3](#73-dsp-pool-distribution).

**Finding:** counted this way, a shared pool saves nothing when all RATs are full together, and 15% (120 instead of 142 cores) when 5G and 6G are busy at different hours. At night, 126 of 142 cores can be turned off.

**What the simulator adds:** the RATs do not need their cores at the same moment. 6G-B uses them for 32 µs of every 125 µs, and LTE and 5G work fits in between. In [section 11.4](#114-several-carriers-with-different-slot-lengths), 115 shared cores give the same latency as 2 + 29 + 111 separate cores, in the same busy hour. That run has 80% new traffic on the mid-band and new-band carriers and 40% on LTE, and assumes that switching a core takes no time. Real switching time reduces this saving.

**Still to simulate:** measured daily traffic for each RAT.

## 11. Calculations and simulators

All code here needs only standard Python.

### 11.1 Workload, DSP cores and CM

This reproduces the tables in sections 5, 7.3 and 7.4. Change `RATS` to test other configurations.

```python
from math import ceil, log2

# name: (SCS kHz, resource blocks, FFT size, antenna ports, streams S, layers L)
RATS = {
    "LTE 20 MHz":         (15,  100,  2048,   4, 4, 2),
    "NR FR1 100 MHz":     (30,  273,  4096,  64, 8, 4),
    "NR FR2-1 400 MHz":   (120, 264,  4096,  64, 8, 4),
    "6G-A 400 MHz/30k":   (30,  1092, 16384, 256, 8, 4),
    "6G-B 400 MHz/120k":  (120, 264,  4096,  256, 8, 4),
}
SYM, DMRS, QM, RATE, IQ_BITS = 14, 2, 8, 0.75, 9
EQ_SHARE = 32 / 125            # stage 3 share of the slot in the timing budget
CORE_GFLOPS = 10               # assumed sustained rate of one DSP core

def workload(scs, rb, nfft, ports, s, l):
    slot = 1000 / (scs / 15)                       # slot length in us
    sc = 12 * rb                                   # subcarriers
    fft = 5 * nfft * log2(nfft) * SYM * ports      # real FLOP per slot
    est = 8 * sc * DMRS * s * l                    # channel estimation
    wgt = 8 * rb * (s * l**2 + l**3)               # MMSE weights, one per RB
    eq = 8 * sc * (SYM - DMRS) * s * l             # equalization
    bits = sc * (SYM - DMRS) * l * QM              # coded bits per slot
    need = (est + wgt + eq) / (EQ_SHARE * slot) / 1e3   # GFLOPS
    iq = sc * SYM * s * 2 * IQ_BITS / 8            # bytes per slot
    chan = 4 * (sc + rb) * s * l                   # estimates and weights, 4 B each
    cm = 2 * iq + chan + 2 * bits + bits * RATE / 8  # IQ and soft values buffered twice
    return {
        "slot_us": slot,
        "fft_mflop": fft / 1e6,
        "rx_mflop": (est + wgt + eq) / 1e6,
        "rx_gflops_needed": need,
        "info_gbps": bits * RATE / slot / 1e3,
        "fronthaul_gbps": sc * SYM * s * 2 * IQ_BITS / slot / 1e3,
        "dsp_cores": ceil(need / CORE_GFLOPS),
        "cm_mb": cm / 1e6,
    }

for name, cfg in RATS.items():
    print(f"{name:19s}", {k: round(v, 1) for k, v in workload(*cfg).items()})
```

### 11.2 MRSS arbitrator

This reproduces the case table in section 8.6.

```python
from math import ceil

CARRIER_RB = 273        # 100 MHz at 30 kHz
CORES_PER_RB = 9.5 / 273    # receiver-stage DSP cores (section 5)
BANKS_PER_RB = 9.26 / 273   # 256 KB CM banks per buffer half

def arbitrate(need5, need6, prio5=0, prio6=0, fixed5=0, fixed6=0,
              iot=0, weight6=0.5, cores=11):
    """Split one slot between 5G and 6G. All demands are in resource blocks."""
    # 1. Limit the carrier to what the DSP pool can process (1 core for rounding)
    usable = min(CARRIER_RB - iot, int((cores - 1) / CORES_PER_RB))
    pool = usable - fixed5 - fixed6
    if pool < 0:
        raise ValueError("fixed signals do not fit")
    # 2. Priority traffic first, scaled down only if it does not fit
    prio5, prio6 = min(prio5, need5), min(prio6, need6)
    scale = min(1, pool / max(1, prio5 + prio6))
    g5, g6 = int(prio5 * scale), int(prio6 * scale)
    left = pool - g5 - g6
    # 3. Each RAT gets its guaranteed share, but never more than it needs
    share6 = int(left * weight6)
    add6 = min(need6 - g6, share6)
    add5 = min(need5 - g5, left - share6)
    # 4. Unused resource blocks go to the RAT that still has demand
    spare = left - add5 - add6
    more5 = min(spare, need5 - g5 - add5)
    more6 = min(spare - more5, need6 - g6 - add6)
    rb5, rb6 = fixed5 + g5 + add5 + more5, fixed6 + g6 + add6 + more6
    # 5. DSP cores and CM banks follow the resource block split
    return {"rb": (rb5, rb6),
            "cores": tuple(ceil(r * CORES_PER_RB) for r in (rb5, rb6)),
            "cm_banks_per_half": tuple(ceil(r * BANKS_PER_RB) for r in (rb5, rb6))}

CASES = {
    "A 5G only":            dict(need5=260, need6=0, fixed5=8, fixed6=4),
    "B balanced, full":     dict(need5=300, need6=300, fixed5=8, fixed6=4),
    "C 6G burst":           dict(need5=40, need6=400, fixed5=8, fixed6=4),
    "D 5G priority burst":  dict(need5=200, need6=300, prio5=150, fixed5=8, fixed6=4),
    "E IoT active":         dict(need5=300, need6=300, fixed5=8, fixed6=4, iot=12),
    "F pool cut to 8":      dict(need5=300, need6=300, fixed5=8, fixed6=4, cores=8),
    "G night, low load":    dict(need5=20, need6=10, fixed5=8, fixed6=4),
}
if __name__ == "__main__":
    for name, case in CASES.items():
        print(f"{name:20s}", arbitrate(**case))
```

### 11.3 Slot-by-slot simulator

[sim/mrss_sim.py](./sim/mrss_sim.py) runs the arbitrator over thousands of slots with random traffic. It adds what the script in 11.2 leaves out: queues, the two-slot decision delay, HARQ, separate DSP and CM costs for 5G and 6G, the time lost when a DSP core moves between RATs, and TDD with separate downlink and uplink.

```bash
python3 sim/mrss_sim.py                             # one run
python3 sim/mrss_sim.py --load6 0.6 --cost6 1.5     # change settings
python3 sim/mrss_sim.py --tdd DDDSU --ul6 0.3       # downlink and uplink slots
python3 sim/mrss_sim.py --experiment all            # all tables below, in 11.6 to 11.9 and 11.14, about 16 minutes
python3 sim/mrss_sim.py --experiment cost --csv out.csv
python3 -m unittest discover -s tests               # 221 tests, about 9 minutes
```

**What happens in each slot**

1. HARQ results from two slots ago arrive. Failed blocks wait for retransmission, and are lost after four attempts.
2. New traffic joins the 5G and 6G queues.
3. Both RATs send, using the split decided two slots ago. Retransmissions go first.
4. The arbitrator reads the demand and decides the split for two slots ahead, within the DSP core and CM bank limits.

**TDD and uplink**

Without `--tdd`, every slot is the same and only one direction is simulated. With a pattern such as `DDDSU`, 5G and 6G follow the same pattern, and the arbitrator splits downlink and uplink slots separately.

| Topic | How it is modelled |
| :--- | :--- |
| **D, S and U slots** | D is downlink and U is uplink. S carries downlink data in 6 of its 14 symbols. |
| **Downlink decision** | Two slots ahead, as before |
| **Uplink demand** | The base station knows it only after the device has sent a buffer report in a U slot |
| **Uplink decision** | The grant is sent in the last downlink slot that leaves the device `--ul_prep` slots. It is decided one slot earlier. |
| **HARQ feedback** | For downlink, it waits for the next U slot. Uplink is decoded in the base station after two slots. |
| **DSP cost of downlink** | Precoding 14 symbols and computing the weights takes 11.74 + 0.42 = 12.16 MFLOP per slot, the same as the uplink receiver in [section 5.1](#51-worked-example). The default factor is therefore 1.0. |
| **CM cost of downlink** | No soft values are stored, so a downlink block needs about half the CM |

Example for `DDDSU`:

```text
 slot           0    1    2    3    4    5    6    7    8    9   10   11
 pattern        D    D    D    S    U    D    D    D    S    U    D    D

 downlink data  arrive/decide  -> send in 2 -> decoded in 4                    = 4 slots  (2.0 ms)
 uplink data    arrive .......... report in 4 .. decide in 6, grant in 7,
                                  send in 9 -> decoded in 11                   = 11 slots (5.5 ms)
```

**All settings**

| Setting | Default | Meaning |
| :--- | ---: | :--- |
| `--policy` | P1 | P1 shared pool, P2 static core split, P3 separate pools |
| `--load5`, `--load6` | 0.4 | New traffic as a share of the carrier |
| `--cost5`, `--cost6` | 1.0 | DSP cost per block, relative to section 5 |
| `--cm5`, `--cm6` | 1.0 | CM cost per block, relative to section 7.4 |
| `--cores`, `--banks` | 11 | DSP cores, and CM banks per buffer half |
| `--bler`, `--harq_gain` | 0.1 | First error rate, and its multiplier for each retransmission |
| `--switch_us` | 0 | Time a DSP core loses when it moves to the other RAT, out of its 128 µs window per slot |
| `--tdd` | empty | Slot pattern, such as `DDDSU` |
| `--ul5`, `--ul6` | 0.4 | New uplink traffic as a share of the uplink slots. With a pattern, `--load5` and `--load6` are shares of the downlink. |
| `--ul_prep` | 2 | Slots a device needs between the grant and sending |
| `--ul_power`, `--cell_m`, `--ul_quality` | 0, 300, 0.25 | Limited device power, see [section 11.6](#116-uplink-power-limits) |
| `--beams`, `--beam_db`, `--beam_always` | 1, 25, 0 | Devices that share blocks, see [section 11.7](#117-beams) |
| `--nb_load`, `--nb_share6`, `--nb_same_db` | 0, 0.5, 3 | Interference from neighbor cells, see [section 11.8](#118-neighbor-cells) |
| `--ctrl5`, `--ctrl6`, `--ctrl_overlap`, `--ctrl_cce` | 0, 0, 0, 4 | Control regions, see [section 11.9](#119-control-regions) |
| `--dl_cost`, `--dl_cm` | 1.0, 0.5 | DSP and CM cost of a downlink block, relative to uplink |
| `--jitter`, `--headroom` | 0 | Random variation of the DSP load, and the margin planned for it |
| `--burst` | 40 | Mean size of one burst, in resource blocks |
| `--weight6` | 0.5 | Share of the shared blocks guaranteed to 6G |
| `--fixed5`, `--fixed6` | 8, 4 | Blocks always reserved for fixed signals |
| `--max_tx` | 4 | Transmissions before a block is lost |
| `--tb_rb` | 32 | Largest transport block, in resource blocks |
| `--slots`, `--warmup` | 10,000, 500 | Run length in 500 µs slots, and slots left out of the statistics |
| `--seed`, `--seeds` | 1, 5 | First random seed, and number of runs to average |
| `--experiment` | – | `share`, `cost`, `pool`, `harq`, `jitter`, `switch`, `switch-stress`, `tdd`, `uplink`, `tdd-share`, `tdd-switch`, `power`, `power-load`, `power-quality`, `beams`, `beams-memory`, `beams-always`, `beams-isolation`, `neighbors`, `neighbors-border`, `neighbors-uplink`, `neighbors-beams`, `control`, `control-burst`, `control-size`, `control-beams` or `all` |
| `--csv` | – | File for all results and settings |

With P3, `--cores` and `--banks` are the size of each RAT's own pool.

**Output columns**

| Column | Meaning |
| :--- | :--- |
| `5G Gbps`, `6G Gbps` | Data delivered without errors |
| `5G p99 ms`, `6G p99 ms` | Latency that 99% of the data stays below, from arrival to decoding |
| `6G retx` | Share of sent 6G blocks that are retransmissions |
| `5G late`, `6G late` | Share of slots in which the DSP work was not finished in time |
| `used cores` | Average number of DSP cores in use |
| `moves/slot` | Average number of cores that change RAT per slot |
| `HARQ MB` | Largest memory needed for soft values of failed blocks |
| `overload` | Yes if less than 98% of the traffic is delivered |

With `--tdd`, these columns are for downlink, and four more show the uplink (`UL`). `HARQ MB` then counts uplink only, because downlink soft values are stored in the device.

The CSV file also holds the mean latency, lost blocks, CM banks used and queue length.

**Results**

Average of five runs of 5 seconds each, at 80% total load with 10% first-transmission errors, unless stated. Latency is the 99th percentile from arrival to successful decoding. The shortest possible value is 2 ms. "Overload" means the traffic does not fit, so queues keep growing.

*Shared or separate DSP pools (RQ1):*

| 6G share of traffic | P1: 11 shared cores (5G / 6G) | P2: 6 + 5 cores (5G / 6G) | P3: 10 + 10 cores (5G / 6G) |
| ---: | ---: | ---: | ---: |
| 10% | 7.4 / 4.0 ms | **5G overload** / 4.0 ms | 7.4 / 4.0 ms |
| 50% | 7.7 / 7.7 ms | 8.7 / 10.3 ms | 7.7 / 7.7 ms |
| 90% | 4.0 / 7.3 ms | 4.1 ms / **6G overload** | 4.0 / 7.3 ms |

*DSP cost of 6G, with equal traffic and 5G cost 1.0:*

| 6G cost per block | 11 cores (5G / 6G) | Average cores used |
| ---: | ---: | ---: |
| 1.0 | 7.7 / 7.7 ms | 9.5 |
| 1.25 | 7.8 / 8.1 ms | 10.4 |
| 1.5 | 8.2 / 102.3 ms | 11.0 |
| 1.75 and above | **Overload** | 11.0 |

At a cost of 1.5, 12 cores bring 6G back to 8.5 ms, and 10 cores are overloaded.

*HARQ:*

| First error rate | Latency (5G / 6G) | 6G blocks that are retransmissions | Peak HARQ memory |
| ---: | ---: | ---: | ---: |
| 0% | 4.3 / 4.4 ms | 0% | 0 MB |
| 10% | 7.7 / 7.7 ms | 9.2% | 1.0 MB |
| 20% | 46.7 / 82.7 ms | 17.0% | 1.4 MB |
| 30% | **Overload** | 23.6% | 1.6 MB |

*DSP load that varies by 5%, with 13 cores:*

| Planned headroom | Late slots (5G / 6G) | Latency (5G / 6G) |
| ---: | ---: | ---: |
| 0% | 24.4% / 7.5% | **5G overload** / 53.3 ms |
| 5% | 0.56% / 5.4% | 9.7 / 13.5 ms |
| 10% | 0.05% / 0.06% | 7.7 / 7.7 ms |
| 15% | 0% / 0% | 7.7 / 7.7 ms |

*Core switching cost (5G / 6G latency):*

| Setup | Time lost per move | 80% load, normal bursts | 86% load, large bursts |
| :--- | ---: | ---: | ---: |
| P3, 10 + 10 cores | – | 7.7 / 7.7 ms | 46.4 / 47.6 ms |
| P1, 11 cores | 0 µs | 7.7 / 7.7 ms | 46.4 / 47.6 ms |
| P1, 11 cores | 50 µs | 7.8 / 7.8 ms | 47.2 / 48.5 ms |
| P1, 11 cores | 100 µs | 9.4 / 9.5 ms | 54.5 / 60.2 ms |
| P1, 12 cores | 100 µs | 8.5 / 8.5 ms | 52.0 / 55.0 ms |

Large bursts average 160 blocks instead of 40. A core stays with its last RAT until the other one needs it, so only 0.3 to 1.2 cores move per slot. The arbitrator knows the lost time and assigns extra cores to make up for it, so switching causes no late slots.

*Pool size and CM banks, with equal traffic and equal cost:*

| Setup | Latency (5G / 6G) | Result |
| :--- | ---: | :--- |
| 11 cores, 11 banks per half | 7.7 / 7.7 ms | Reference |
| 10 cores | 7.7 / 7.6 ms | Enough for this load |
| 9 cores | 8.4 / 42.5 ms | Too small |
| 10 banks per half | 7.5 / 7.8 ms | Enough for this load |
| 9 banks per half | 7.1 / 19.0 ms | Too small |
| 8 banks per half | **Overload** | The CM limits the carrier, not the DSP pool |

*TDD pattern, with 11 shared cores and 80% load in each direction:*

| Pattern | Downlink latency (5G / 6G) | Uplink latency (5G / 6G) | Average cores used |
| :--- | ---: | ---: | ---: |
| None, one direction | 7.7 / 7.7 ms | – | 9.5 |
| DDDSU | 11.9 / 10.4 ms | 26.8 / 24.5 ms | 8.6 |
| DDSUU | 13.3 / 15.1 ms | 17.3 / 18.3 ms | 8.7 |
| DDDDDDDSUU | 12.5 / 11.1 ms | 30.2 / 28.4 ms | 9.1 |

*Uplink load, with DDDSU:*

| Uplink load per RAT | Uplink latency (5G / 6G) | Downlink latency (5G / 6G) |
| ---: | ---: | ---: |
| 20% | 8.6 / 8.5 ms | 11.6 / 9.9 ms |
| 30% | 11.5 / 12.1 ms | 11.8 / 9.9 ms |
| 40% | 26.8 / 24.5 ms | 11.9 / 10.4 ms |
| 45% | **Overload** | 12.6 / 10.4 ms |

*Opposite traffic, with DDDSU: downlink is 72% 5G and 8% 6G, uplink is 8% 5G and 72% 6G:*

| Setup | Time lost per move | 5G downlink | 6G uplink | Core moves per slot |
| :--- | ---: | ---: | ---: | ---: |
| P3, 10 + 10 cores | – | 9.7 ms | 29.6 ms | 0 |
| P2, 6 + 5 cores | – | **Overload** | **Overload** | 0 |
| P1, 11 cores | 0 µs | 9.7 ms | 29.6 ms | 2.8 |
| P1, 11 cores | 10 µs | 9.9 ms | 32.0 ms | 2.9 |
| P1, 11 cores | 25 µs | 12.0 ms | 64.7 ms | 3.2 |
| P1, 11 cores | 50 µs | 40.3 ms | **Overload** | 3.4 |
| P1, 14 cores | 50 µs | 11.2 ms | 39.7 ms | 3.5 |
| P1, 14 cores | 100 µs | **Overload** | **Overload** | 4.5 |

With equal traffic in both directions, 50 µs per move changes the latency by less than 0.5 ms.

**What this shows**

- **A shared pool of 11 cores performs like two separate pools of 10.** This confirms Case 1 with queues and HARQ included. It still holds when each move costs a core up to 50 µs. At 100 µs, latency rises by about 15% to 30% and throughput stays the same.
- **A static split fails when traffic is uneven.** One RAT is overloaded while cores of the other stay idle.
- **The 6G compute cost matters most.** At 80% load, 11 cores are enough only while a 6G block costs less than about 1.5 times a 5G block.
- **Memory can be the limit too.** With 8 banks per half the carrier is overloaded although DSP cores are free, so size cores and CM together.
- **TDD can make switching much more expensive.** If 5G dominates the downlink and 6G the uplink, the split turns around in every TDD period and cores move about four times as often. The shared pool then needs switching times of about 10 µs, or more cores.
- **Uplink is the slower direction.** With DDDSU it has one slot in five, and each transfer waits for a report and a grant.
- **Plan for variation.** About 10% headroom is needed if the DSP load varies by 5%.

**Limits of the simulator:** one carrier and one cell. For several carriers, see section 11.4. It has control regions only with `--ctrl5` and `--ctrl6` ([section 11.9](#119-control-regions)), and beams only with `--beams` ([section 11.7](#117-beams)). Downlink quality changes only with beams or neighbor cells ([section 11.8](#118-neighbor-cells)). Uplink uses the same modulation and layers as downlink, so its throughput is optimistic unless `--ul_power` is set ([section 11.6](#116-uplink-power-limits)). Downlink and uplink work use separate time windows in a slot and do not compete for cores, and changing a core from downlink to uplink work of the same RAT is free. The error rate is fixed instead of coming from a radio channel. Switching time is a setting, not a measured value, and it is the same for every move. Moving CM banks is free, because each buffer half is assigned before it is filled. Late DSP work counts as a failed block. The 6G cost factor is unknown today, so use the sweep, not a single value.

### 11.4 Several carriers with different slot lengths

[sim/multi_carrier.py](./sim/multi_carrier.py) answers a question that the simulator in 11.3 cannot: how do carriers with different slot lengths share one DSP pool? It follows the DSP work in microseconds and uses the same arbitrator, queues and HARQ.

```bash
python3 sim/multi_carrier.py                             # mid-band and new 6G band
python3 sim/multi_carrier.py --cores 40 --piece_us 4     # change settings
python3 sim/multi_carrier.py --split 11+37               # a separate pool per carrier
python3 sim/multi_carrier.py --carriers mid,new,lte --sectors 3 --cores 115
python3 sim/multi_carrier.py --experiment all            # all tables for several carriers, about 10 minutes
```

**Carriers**

| Name | RATs | Slot | Blocks | Time for the DSP work of a slot | Cores at full load |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `mid` | 5G and 6G, shared through MRSS | 500 µs | 273 | 128 µs | 10 |
| `new` | 6G only (profile 6G-B) | 125 µs | 264 | 32 µs | 37 |
| `lte` | LTE only | 1,000 µs | 100 | 256 µs | 1 |

As in section 7.3, the DSP work may take 25.6% of a slot. It starts when the slot has been received.

**How the pool is shared**

1. **Plan.** When a carrier decides a slot, a planner tells its arbitrator how much DSP work it may use. Each carrier has a guaranteed amount. Work that another carrier has not planned can be borrowed.
2. **Cut.** The DSP work of each slot is cut into short pieces, 8 µs long by default.
3. **Run.** A free core takes a piece of the job with the earliest deadline. A 125 µs slot therefore goes before a 500 µs slot, which continues in the gaps.
4. **Check.** Work that cannot meet its deadline is dropped. Its blocks count as failed, and HARQ sends them again.

```mermaid
flowchart LR
    LTE["LTE<br/>1,000 µs slots"] --> PL
    MID["Mid-band, 5G and 6G<br/>500 µs slots"] --> PL
    NEW["New band, 6G<br/>125 µs slots"] --> PL
    PL["Planner<br/>guarantee and lending"] --> CUT["Work cut<br/>into pieces"]
    CUT --> EDF["Earliest deadline first"]
    EDF --> PIN["Pinned cores<br/>new band only"]
    EDF --> COM["Common cores<br/>all carriers"]
```

**Main settings**

| Setting | Default | Meaning |
| :--- | ---: | :--- |
| `--carriers`, `--sectors` | mid,new / 1 | What the site contains |
| `--cores` | 48 | DSP cores of the whole site |
| `--split` | – | Separate pools, one number per carrier |
| `--pinned` | 0 | Cores that only serve the shortest slot |
| `--piece_us` | 8 | Longest piece of work |
| `--switch_us` | 0 | Time lost when a core changes the RAT or carrier type |
| `--headroom` | 0 | Reserve: part of the common cores that the plan leaves free |
| `--mid5`, `--mid6`, `--new`, `--lte` | 0.4 / 0.4 / 0.8 / 0.4 | New traffic as a share of the carrier |

**Results**

Average of three runs with 2 seconds of traffic each (1 second for the three-sector site). Latency is the 99th percentile. "Late slots" is the highest value of all RATs.

*Separate or shared pool, one sector*

| Pool | Cores | 5G mid-band | 6G mid-band | 6G new band | Late slots | Switches per ms |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Separate, 11 + 37 | 48 | 7.0 ms | 7.8 ms | 1.5 ms | 0 | 42 |
| Shared | 48 | 7.0 ms | 7.8 ms | 1.5 ms | 0 | 263 |
| Shared | 44 | 7.0 ms | 7.8 ms | 1.5 ms | 0 | 239 |
| Shared | 40 | 7.0 ms | 7.8 ms | 1.5 ms | 0 | 223 |
| Shared | 38 | 7.0 ms | 7.8 ms | 1.5 ms | 0 | 214 |
| Shared | 36 | 7.0 ms | 7.8 ms | 1.9 ms | 0 | 205 |
| Shared | 32 | 7.0 ms | 7.8 ms | **Overload** | 0 | 184 |

*Length of a piece, with 2 µs lost per switch*

| Longest piece | Reserve | Cores | 5G mid-band | 6G mid-band | 6G new band | Late slots | Switches per ms |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 µs | 6.25% | 40 | 7.0 ms | 7.8 ms | 1.5 ms | 0 | 237 |
| 4 µs | 12.5% | 43 | 7.0 ms | 7.8 ms | 1.5 ms | 0 | 252 |
| 8 µs | 25% | 50 | 7.0 ms | 7.8 ms | 1.5 ms | 0 | 281 |
| 16 µs | 50% | 50 | 7.0 ms | 7.8 ms | **Overload** | 0 | 217 |
| 16 µs | 50% | 74 | 7.0 ms | 7.8 ms | 1.5 ms | 0 | 273 |

*Time lost per switch, with pieces of 4 µs*

| Time per switch | Reserve | Cores | 5G mid-band | 6G mid-band | 6G new band | Late slots | Switches per ms |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 µs | 0% | 40 | 7.0 ms | 7.8 ms | 1.5 ms | 0 | 233 |
| 2 µs | 0% | 40 | 7.0 ms | 7.8 ms | **Overload** | 25% | 235 |
| 2 µs | 12.5% | 43 | 7.0 ms | 7.8 ms | 1.5 ms | 0 | 252 |
| 5 µs | 25% | 50 | 7.0 ms | 7.8 ms | 1.5 ms | 0 | 292 |
| 10 µs | 37.5% | 60 | 7.0 ms | 7.8 ms | 1.5 ms | 0 | 348 |

*Pinned cores, with 5 µs lost per switch, pieces of 4 µs and 25% reserve*

| Pinned cores | Cores in total | 5G mid-band | 6G mid-band | 6G new band | Late slots | Switches per ms |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 50 | 7.0 ms | 7.8 ms | 1.5 ms | 0 | 292 |
| 0 | 44 | 7.0 ms | 7.8 ms | 12.4 ms | 0 | 258 |
| 15 | 44 | 7.0 ms | 7.8 ms | 1.5 ms | 0 | 171 |
| 25 | 44 | 7.0 ms | 7.8 ms | 1.5 ms | 0 | 112 |
| 30 | 44 | 10.5 ms | 11.3 ms | 1.6 ms | 0 | 83 |

*Three sectors with LTE, mid-band and the new band*

| Pool | Cores | LTE | 5G mid-band | 6G mid-band | 6G new band | Late slots | Switches per ms |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Separate, 29 + 111 + 2 | 142 | 9.0 ms | 7.8 ms | 7.7 ms | 1.4 ms | 0 | 305 |
| Shared | 142 | 9.0 ms | 7.8 ms | 7.7 ms | 1.4 ms | 0 | 658 |
| Shared | 125 | 9.0 ms | 7.8 ms | 7.7 ms | 1.4 ms | 0 | 625 |
| Shared | 115 | 9.0 ms | 7.8 ms | 7.7 ms | 1.4 ms | 0 | 616 |
| Shared | 110 | 9.0 ms | 7.8 ms | 7.7 ms | 1.5 ms | 0 | 613 |
| Shared | 100 | 9.0 ms | 7.8 ms | 7.7 ms | 5.3 ms | 0 | 637 |

**Why sharing helps here.** The new band needs 37 cores, but only for 32 µs of every 125 µs. The mid-band work has 128 µs, so it fits in the gaps. This depends on how much of a slot the DSP work may take. The smallest pool that can serve both carriers at full load, calculated with the planner for pieces of 4 µs:

| DSP time per slot | Separate pools | One shared pool |
| ---: | ---: | ---: |
| 25.6% (baseline) | 10 + 37 = 47 | 37 |
| 51.2% | 5 + 19 = 24 | 19 |
| 76.8% | 4 + 13 = 17 | 13 |
| 100% | 3 + 10 = 13 | 12 |

**What this shows**

- **Different slot lengths can share a pool well.** In the ideal case, 38 to 40 shared cores give the same latency as 11 + 37 separate cores, even with both carriers busy.
- **Switching time decides whether it is worth it.** The shared pool needs about 43 cores at 2 µs per switch, 50 at 5 µs and 60 at 10 µs. Separate pools need 48, so at 5 µs the saving is gone.
- **Pinning wins part of it back.** At 5 µs per switch, 44 cores are enough if 15 to 25 of them are pinned to the new band. Too many pinned cores slow down mid-band.
- **Short pieces need a smaller reserve.** With 2 µs per switch, a core finishes three of four 8 µs pieces in a 32 µs window, but only one of two 16 µs pieces.
- **The reserve can be calculated.** Take the pieces that fit in the shortest window after one switch. For 4 µs pieces and 2 µs per switch, 7 of 8 fit, so the reserve is 12.5%. Without it, 25% of the new-band slots are late.

**Limits:** these results use one direction. [Section 11.5](#115-several-carriers-with-tdd) adds TDD. All slots start at the same time in all carriers and sectors. The work can be cut anywhere and spread over any number of cores, and every piece takes exactly its planned time. CM, bus load and the fixed steps before and after the DSP work are not included, so more cores may be needed in practice. The rest is as in section 11.3.

### 11.5 Several carriers with TDD

The simulator from section 11.4 also gives each carrier its own TDD pattern, in its own slot length. The rules for grants, buffer reports and feedback are those of section 11.3. LTE stays without TDD.

```bash
python3 sim/multi_carrier.py --tdd_mid DDDDDDDSUU --tdd_new DDDSU --piece_us 2 --headroom 0.0625
python3 sim/multi_carrier.py --experiment tdd-switch     # one of the tables below
```

**Downlink and uplink use the cores at different times**

| Slot | When the DSP work is done | Reason |
| :--- | :--- | :--- |
| Downlink (D, S) | In the last 25.6% of the slot before | The signal must be ready when the slot starts |
| Uplink (U) | In the first 25.6% of the slot after | The signal must first be received |

On mid-band, downlink work therefore starts 128 µs before the slot. This is 3 µs before the point where a new-band slot may end and its uplink work arrives:

```mermaid
flowchart LR
    A["Mid-band downlink work starts<br/>on all free cores"] -->|3 µs later| B["New-band work arrives<br/>32 µs until its deadline"]
    B --> C["Wait until the<br/>running piece ends"]
    C --> D["Change the program<br/>if needed"]
    D --> E["The time that is left<br/>for new-band work"]
```

**More settings**

| Setting | Default | Meaning |
| :--- | ---: | :--- |
| `--tdd_mid`, `--tdd_new` | – | Pattern of each carrier, empty for one direction |
| `--mid5_ul`, `--mid6_ul`, `--new_ul` | 0.4 / 0.4 / 0.8 | Uplink traffic as a share of the uplink slots |
| `--ul_prep` | 2 | Slots a device needs between the grant and sending, in slots of its carrier |
| `--dl_cost` | 1.0 | DSP work of a downlink block, relative to uplink |
| `--dir_switch` | 0 | 1 if a core also loses time when it changes between downlink and uplink |

**Results**

Average of three runs, as in section 11.4. Latency is the 99th percentile, for the slower RAT if both use the carrier. All tables after the first use DDDDDDDSUU on mid-band, DDDSU on the new band and pieces of 2 µs.

*TDD patterns, 40 shared cores, no switching time and no reserve*

| Mid-band pattern | New-band pattern | Longest piece | Mid-band DL | Mid-band UL | New band DL | New band UL | Late slots |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| DDDSU | DDDSU | 4 µs | 9.3 ms | 28.8 ms | 2.0 ms | 5.0 ms | 0 |
| DDDDDDDSUU | DDDSU | 4 µs | 9.8 ms | 32.0 ms | 2.0 ms | 5.8 ms | 1.8% |
| DDSUU | DDSUU | 4 µs | 11.8 ms | 19.2 ms | 2.5 ms | 28.1 ms | 12.5% |
| DDDSU | DDDSU | 2 µs | 9.3 ms | 28.8 ms | 2.0 ms | 5.0 ms | 0 |
| DDDDDDDSUU | DDDSU | 2 µs | 9.8 ms | 32.0 ms | 2.0 ms | 5.0 ms | 0 |
| DDSUU | DDSUU | 2 µs | 11.8 ms | 19.2 ms | 2.5 ms | 3.2 ms | 0 |

*Separate or shared pool, no switching time. Shared pools have a reserve of 6.25%*

| Pool | Cores | Mid-band DL | Mid-band UL | New band DL | New band UL | Late slots |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Separate, 11 + 37 | 48 | 9.8 ms | 32.0 ms | 2.0 ms | 5.0 ms | 0 |
| Shared | 48 | 9.8 ms | 32.0 ms | 2.0 ms | 5.0 ms | 0 |
| Shared | 43 | 9.8 ms | 32.0 ms | 2.0 ms | 5.0 ms | 0 |
| Shared | 40 | 9.8 ms | 32.0 ms | 2.0 ms | 5.0 ms | 0 |
| Shared | 36 | 9.8 ms | 32.0 ms | 4.0 ms | 12.4 ms | 0 |
| Shared | 32 | 9.8 ms | 32.0 ms | **Overload** | **Overload** | 0 |

*Switching time*

| Pool | Cores | Pinned | Time per switch | DL to UL counts | Reserve | New band DL | New band UL | Late slots |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Separate, 11 + 37 | 48 | 0 | 2 µs | no | 0% | 2.0 ms | 5.0 ms | 0 |
| Separate, 11 + 37 | 48 | 0 | 2 µs | yes | 0% | **Overload** | **Overload** | 100% |
| Separate, 11 + 40 | 51 | 0 | 2 µs | yes | 6.25% | 2.0 ms | 5.0 ms | 0 |
| Shared | 43 | 0 | 2 µs | yes | 12.5% | 2.0 ms | 5.0 ms | 0 |
| Separate, 12 + 46 | 58 | 0 | 5 µs | yes | 18.75% | 2.0 ms | 5.0 ms | 0 |
| Shared | 50 | 0 | 5 µs | yes | 25% | 1.9 ms | 40.7 ms | 12.4% |
| Shared | 54 | 0 | 5 µs | yes | 31.25% | 2.0 ms | 5.0 ms | 0 |
| Shared | 50 | 25 | 5 µs | yes | 25% | 2.0 ms | 5.0 ms | 0 |

*Equal traffic (40% per RAT and direction) or opposite traffic (72% 5G and 8% 6G in downlink, the reverse in uplink), 2 µs per switch*

| Mid-band traffic | Pool | 5G DL | 6G DL | 5G UL | 6G UL | Late slots |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Equal | Separate, 11 + 40 | 9.8 ms | 9.8 ms | 32.0 ms | 27.3 ms | 0 |
| Equal | Shared, 43 | 9.8 ms | 9.8 ms | 32.0 ms | 27.3 ms | 0 |
| Opposite | Separate, 11 + 40 | 10.5 ms | 8.0 ms | 15.0 ms | 24.2 ms | 0 |
| Opposite | Shared, 43 | 10.5 ms | 8.0 ms | 15.0 ms | 24.2 ms | 0 |

*Three sectors with TDD, and LTE without*

| Pool | Cores | LTE | Mid-band DL | Mid-band UL | New band DL | New band UL | Late slots |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Separate, 29 + 111 + 2 | 142 | 9.0 ms | 10.7 ms | 28.5 ms | 2.0 ms | 5.8 ms | 0 |
| Shared | 142 | 9.0 ms | 10.7 ms | 28.5 ms | 2.0 ms | 5.8 ms | 0 |
| Shared | 125 | 9.0 ms | 10.7 ms | 28.5 ms | 2.0 ms | 5.8 ms | 0 |
| Shared | 119 | 9.0 ms | 10.7 ms | 28.5 ms | 2.0 ms | 5.8 ms | 0 |
| Shared | 110 | 9.0 ms | 10.7 ms | 28.5 ms | 3.2 ms | 8.6 ms | 0 |

**How large the reserve must be.** Count the pieces that a core can still finish in the 32 µs window:

- **Time lost to running work:** one piece plus one switch, minus the head start of 3 µs. With the piece lengths used here, count at least 1 µs.
- **Time lost to the new work:** one more switch.

For pieces of 2 µs and 2 µs per switch, this leaves 32 − 1 − 2 = 29 µs. 14 of 16 pieces fit, so the reserve is 12.5%. The rule was tested with 11 combinations of piece length and switching time and 6 pairs of patterns, at full load. No slot was late with this reserve. With one piece less in reserve, slots were late in every combination, for at least three of the six pairs.

Cores per sector from this rule, for pieces of 2 µs, if a change between downlink and uplink also costs time:

| Time per switch | Shared, one direction | Shared, TDD | Separate, TDD |
| ---: | ---: | ---: | ---: |
| 0 µs | 37 | 40 | 48 |
| 2 µs | 40 | 43 | 51 |
| 5 µs | 46 | 54 | 58 |
| 10 µs | 54 | 99 | 68 |

**What this shows**

- **The shared pool still works with TDD.** With a switch of 2 µs, 43 shared cores do the work of 51 separate cores. If a change between downlink and uplink costs nothing, separate pools need 48.
- **TDD makes switching about twice as expensive.** Two switches can fall into the same short window. At 5 µs the shared pool needs 54 cores instead of 46, and at 10 µs about 99, more than separate pools.
- **Pinning helps here too.** At 5 µs per switch, 50 cores are enough if 25 of them are pinned to the new band.
- **Do not test only one pattern.** With DDDSU on both carriers and pieces of 4 µs, no slot is late even without a reserve, because the critical moments happen not to meet. With DDSUU on both, 12.5% of the new-band uplink slots are late.
- **Opposite traffic is no extra problem.** In section 11.3 it made core moves expensive. Here the reserve already allows for a switch in every window.
- **Separate pools are not free of switching.** If downlink and uplink use different programs, the new band alone needs 40 cores instead of 37 at 2 µs per switch.

**Limits:** the patterns of all carriers and sectors start at the same time, and LTE has one direction. Downlink work covers the whole grant, even if less data is sent. Downlink and uplink blocks cost the same by default. The head start of 3 µs follows from the 25.6% window, so other windows need a new calculation. The other limits are as in section 11.4.

### 11.6 Uplink power limits

A base station sends with a lot of power, but a phone with only about 0.2 W. A phone at the cell edge has to spread this power over all its blocks, so each block carries less data. Without this limit, the uplink results in sections 11.3 to 11.5 are too good. Both simulators can now include it:

```bash
python3 sim/mrss_sim.py --tdd DDDSU --ul5 0.15 --ul6 0.15 --ul_power 23 --cell_m 300
python3 sim/mrss_sim.py --experiment power               # also power-load, power-quality
python3 sim/multi_carrier.py --experiment power          # mid-band and the new band
```

**How it works**

```mermaid
flowchart LR
    A["New burst<br/>device at a random place"] --> B["Path loss<br/>and shadowing"]
    B --> C["Signal quality<br/>for one block"]
    C --> D["Most blocks<br/>for this device"]
    D --> E["Data per block"]
    E --> F["Blocks needed<br/>= DSP work"]
```

1. **Place.** Every uplink burst belongs to a device at a random place in the cell. Path loss follows the 3GPP model for cities without line of sight [[19]](#references), with 6 dB of random shadowing.
2. **Power.** A device sends with at most `--ul_power`. 23 dBm is the standard class, 26 dBm is power class 2 [[20]](#references). With twice as many blocks, each block gets half the power.
3. **Data per block.** The signal quality of a block is turned into data with 60% of the Shannon capacity, a common approximation. A full block needs about 30 dB per layer.
4. **Limit.** A device gets no more blocks once each of them would carry less than `--ul_quality` of a full block. The rest of the slot goes to other devices.
5. **Hardware.** A weak block carries less data, but it needs the same DSP work and CM as a full one.

| | Mid-band | New band (6G-B) | Effect on the new band |
| :--- | ---: | ---: | :--- |
| Frequency | 3.5 GHz | 7 GHz | 6 dB more path loss |
| Width of a block | 360 kHz | 1,440 kHz | 6 dB more noise per block |
| Antenna ports | 64 | 256 | 6 dB more gain |

In total, a block on the new band is received 6 dB weaker than on mid-band, for the same device and the same number of blocks.

| Setting | Default | Meaning |
| :--- | ---: | :--- |
| `--ul_power` | 0 | Highest power of a device in dBm. 0 means no limit |
| `--cell_m` | 300 | Cell radius in meters |
| `--ul_quality` | 0.25 | Lowest data per block that the scheduler accepts, as a share of a full block |

**Results**

Average of five runs on one mid-band carrier with DDDSU, and of three runs for two carriers. Latency is the 99th percentile, for the slower RAT. At 500 m it depends on a few very weak devices and varies from run to run.

*Device power and cell size, with 30% uplink load*

| Device power | Cell radius | Data per uplink block | Uplink latency | Downlink latency | DSP cores used |
| :--- | ---: | ---: | ---: | ---: | ---: |
| No limit | any | 100% | 8.0 ms | 11.5 ms | 7.6 |
| 23 dBm | 150 m | 88% | 9.2 ms | 11.8 ms | 7.7 |
| 23 dBm | 300 m | 56% | 22.0 ms | 11.7 ms | 8.1 |
| 26 dBm | 300 m | 64% | 15.1 ms | 11.4 ms | 8.0 |
| 23 dBm | 500 m | 39% | 132.8 ms | 11.9 ms | 8.6 |
| 26 dBm | 500 m | 44% | 66.1 ms | 12.4 ms | 8.4 |

*How much uplink traffic fits, with 23 dBm*

| Cell radius | Uplink load, 5G + 6G | Data per uplink block | Uplink latency |
| :--- | ---: | ---: | ---: |
| 150 m | 60% | 89% | 16.2 ms |
| 150 m | 80% | 91% | 105.3 ms |
| 300 m | 40% | 57% | 29.9 ms |
| 300 m | 50% | 59% | 66.3 ms |
| 300 m | 60% | 60% | **Overload** |
| 500 m | 20% | 38% | 146.0 ms |
| 500 m | 30% | 39% | 132.8 ms |
| 500 m | 40% | 41% | **Overload** |

*Lowest quality that the scheduler accepts, 23 dBm and 300 m*

| Lowest quality | Data per uplink block | Uplink latency | DSP cores used |
| :--- | ---: | ---: | ---: |
| 5% | 50% | 29.0 ms | 8.3 |
| 10% | 51% | 24.9 ms | 8.2 |
| 25% | 56% | 22.0 ms | 8.1 |
| 40% | 62% | 36.9 ms | 8.0 |
| 60% | 73% | 105.3 ms | 7.9 |

*Two carriers with TDD on 40 shared cores, with 30% uplink load on mid-band*

| Device power | Cell radius | New-band uplink load | Data per block, mid-band / new band | Mid-band uplink | New-band uplink | Late slots |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| No limit | any | 20% | 100% / 100% | 14.7 ms | 2.0 ms | 0 |
| 23 dBm | 150 m | 20% | 89% / 71% | 15.0 ms | 2.6 ms | 0 |
| 23 dBm | 300 m | 20% | 57% / 41% | 27.5 ms | 16.1 ms | 0 |
| 26 dBm | 300 m | 20% | 66% / 47% | 19.5 ms | 8.5 ms | 0 |
| 23 dBm | 500 m | 20% | 40% / 32% | 133.2 ms | 112.2 ms | 0 |
| No limit | any | 40% | 100% / 100% | 14.7 ms | 2.1 ms | 0 |
| 23 dBm | 150 m | 40% | 89% / 71% | 15.0 ms | 3.5 ms | 0 |
| 23 dBm | 300 m | 40% | 57% / 42% | 27.5 ms | **Overload** | 0 |
| 26 dBm | 300 m | 40% | 66% / 48% | 19.5 ms | 14.1 ms | 0 |
| 23 dBm | 500 m | 40% | 40% / 32% | 133.2 ms | **Overload** | 0 |

**What this shows**

- **Power, not hardware, limits the uplink.** In a 300 m cell, a block carries a little more than half of its full data. The carrier can then take about 50% uplink load, compared with 80% at 150 m and 30% at 500 m.
- **The DSP pool does not have to grow.** A slot never has more than 273 blocks, however little they carry. The pool of 11 cores is still enough, and downlink latency stays about the same.
- **Each uplink bit costs more DSP work.** With 55% of the data per block, the same traffic needs about 1.8 times the blocks and the DSP work. A calculation of energy per bit should include this.
- **The new band suffers more.** At 300 m, its blocks carry about 42%, compared with 57% on mid-band. At 40% uplink load it is overloaded with 23 dBm devices, but not with 26 dBm.
- **Send devices at the cell edge to mid-band.** This keeps the new band for devices that can use it. The simulator does not move devices between carriers yet.
- **A limit of about 25% works best here.** With a lower one, weak devices take too many blocks. With a higher one, they get too few blocks and wait longer.

**Limits:** no line of sight, no movement, and interference from neighbor cells only with `--nb_load` ([section 11.8](#118-neighbor-cells)). Each burst has its own device. All devices use four layers and send at full power up to the highest quality. The number of devices per slot is not limited. Losses from the body, hands and walls are not included, so indoor devices are worse off. The error rate stays at `--bler`, because the data per block is adapted to the signal.

### 11.7 Beams

A base station with many antennas can send a separate beam to each device. Devices in different directions can then use the same resource blocks at the same time (multi-user MIMO). This gives more data on the same spectrum, but separating the devices needs much more DSP work and memory. Both simulators can include it:

```bash
python3 sim/mrss_sim.py --load5 0.6 --load6 0.6 --beams 2 --cores 42 --banks 22
python3 sim/mrss_sim.py --experiment beams               # also beams-memory, beams-always, beams-isolation
python3 sim/multi_carrier.py --experiment beams          # mid-band and the new band
```

**How it works**

```mermaid
flowchart LR
    A["Waiting data<br/>each device has<br/>a direction"] --> B["Try a sharing level<br/>cheapest first"]
    B --> C["Group devices<br/>in different beams"]
    C --> D["Split blocks<br/>5G and 6G, within<br/>cores and CM"]
    D --> E{"All data fits, or<br/>no more gain?"}
    E -- No --> B
    E -- Yes --> F["Use the level<br/>with the most data"]
```

1. **Direction.** Every device is in a random direction of the 120° sector. A beam is 12.8° wide with 64 antenna ports, and 6.4° with 256 ports on the new band.
2. **Groups.** Devices of the same RAT can share blocks if they are at least one beam width apart. 5G and 6G never share a block with each other.
3. **Interference.** Each beam leaks a little into the others. The strength of the wanted beam over one other beam is `--beam_db`. The resulting SINR gives the data per block, as in [section 11.6](#116-uplink-power-limits).
4. **Cost.** With twice the devices, a block has twice the streams and layers. The cost follows from the formulas in section 5 and the sizes in section 7.4.
5. **Decision.** The arbitrator can share a quarter, half, three quarters or all of the blocks. It uses the lowest level that serves all waiting data. If the hardware is the limit, it uses the level that delivers the most data. Both RATs get the same level.

*Cost and gain of a shared block, compared with one device*

| Devices per block | DSP work per block | CM per block | Data per device, at 25 dB | Data per block | DSP work per bit |
| :--- | ---: | ---: | ---: | ---: | ---: |
| 1 | 1.0× | 1.0× | 100% | 1.0× | 1.0× |
| 2 | 4.1× | 2.2× | 83% | 1.7× | 2.5× |
| 4 | 17.7× | 5.1× | 67% | 2.7× | 6.6× |

| Setting | Default | Meaning |
| :--- | ---: | :--- |
| `--beams` | 1 | Most devices per block: 1, 2 or 4. 1 switches beams off |
| `--beam_db` | 25 | Isolation between two beams in dB |
| `--beam_always` | 0 | 1 shares at the highest level even if it is not needed. For comparison only, and only in `mrss_sim.py` |

**Results**

Average of five runs on one mid-band carrier without TDD, and of three runs for two carriers. 100% load is one device on every block. Latency is the 99th percentile, for the slower RAT.

*DSP cores, with enough CM*

| Load, 5G + 6G | Most devices per block | DSP cores | Offered | Delivered | Latency | Devices per block, average | Cores used |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 120% | 1 | 11 | 2.26 Gbps | 1.64 Gbps | **Overload** | 1.0 | 10 |
| 120% | 2 | 11 | 2.26 Gbps | 1.64 Gbps | **Overload** | 1.0 | 10 |
| 120% | 2 | 20 | 2.26 Gbps | 1.84 Gbps | **Overload** | 1.2 | 18 |
| 120% | 2 | 30 | 2.26 Gbps | 2.13 Gbps | **Overload** | 1.7 | 29 |
| 120% | 2 | 42 | 2.26 Gbps | 2.26 Gbps | 4.4 ms | 1.8 | 31 |
| 180% | 2 | 42 | 3.41 Gbps | 2.63 Gbps | **Overload** | 2.0 | 39 |
| 180% | 4 | 42 | 3.41 Gbps | 2.63 Gbps | **Overload** | 2.0 | 39 |
| 180% | 4 | 80 | 3.41 Gbps | 2.99 Gbps | **Overload** | 2.4 | 70 |
| 180% | 4 | 120 | 3.41 Gbps | 3.33 Gbps | **Overload** | 3.0 | 109 |
| 180% | 4 | 170 | 3.41 Gbps | 3.41 Gbps | 4.1 ms | 3.1 | 118 |

*CM, with 120% load, two devices per block and 42 cores*

| CM banks per half | 5G | 6G | Latency | Banks used |
| :--- | ---: | ---: | ---: | ---: |
| 11 | 0.92 Gbps | 0.78 Gbps | **Overload** | 11.0 |
| 16 | 1.04 Gbps | 1.05 Gbps | **Overload** | 16.0 |
| 22 | 1.13 Gbps | 1.13 Gbps | 4.4 ms | 17.6 |

*Sharing only when needed, or always, with 42 cores*

| Load, 5G + 6G | Sharing | Latency | Devices per block, average | Cores used |
| :--- | ---: | ---: | ---: | ---: |
| 40% | Off | 4.0 ms | 1.0 | 5.7 |
| 40% | When needed | 4.0 ms | 1.1 | 7.0 |
| 40% | Always | 4.0 ms | 1.8 | 13.2 |
| 80% | Off | 7.5 ms | 1.0 | 9.5 |
| 80% | When needed | 4.0 ms | 1.4 | 16.8 |
| 80% | Always | 4.0 ms | 1.9 | 23.3 |

*Isolation between the beams, with 160% load, two devices per block and 42 cores*

| Isolation | Data per block and device | Delivered | Latency |
| :--- | ---: | ---: | ---: |
| 15 dB | 51% | 1.61 Gbps | **Overload** |
| 20 dB | 65% | 2.12 Gbps | **Overload** |
| 25 dB | 81% | 2.63 Gbps | **Overload** |
| 30 dB | 96% | 3.02 Gbps | 8.3 ms |

*Two carriers with TDD on one shared pool, with 120% downlink load on both and 60% uplink load*

| Most devices per block | DSP cores | Mid-band downlink | New-band downlink | Mid-band uplink | New-band uplink | Late slots |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 40 | **Overload** | **Overload** | 16.8 ms | 2.8 ms | 0 |
| 2 | 40 | 25.8 ms | **Overload** | 14.8 ms | 2.9 ms | 0 |
| 2 | 80 | 8.0 ms | **Overload** | 15.0 ms | 2.4 ms | 0 |
| 2 | 120 | 8.0 ms | 11.2 ms | 15.0 ms | 2.2 ms | 0 |
| 2 | 160 | 8.0 ms | 1.4 ms | 15.0 ms | 2.0 ms | 0 |

**What this shows**

- **Beams move the limit from spectrum to hardware.** Two devices per block deliver up to 60% more data, but the pool grows from 11 to 42 cores.
- **A pool sized without beams gains nothing.** With 11 cores, sharing would need more work than the cores can do. The arbitrator then leaves it off, and the result is the same as without beams.
- **Four devices per block are expensive.** They bring twice the data of a carrier without beams, but use about 12 times the DSP work. More than 120 cores are needed for 180% load.
- **CM has to grow too.** For 120% load, 16 banks per half are not enough and 22 are. In overload, an odd number of banks favors one RAT, because a bank always belongs to a single RAT. An even number avoids this.
- **Share only when needed.** At 40% load, sharing all the time takes almost twice the cores for the same latency. At 80% load, sharing where needed shortens the latency from 7.5 to 4.0 ms, but uses more cores than no sharing.
- **Good isolation saves hardware.** At 15 dB, two devices together carry no more than one device alone. With 42 cores, 160% load fits at 30 dB, but not at 25 dB.
- **Several carriers need one large pool.** With beams on both carriers, about 120 cores carry the traffic, and 160 cores keep the new band fast. The pool without beams has 40.

**Limits:** isolation is one fixed value, not a result of the antenna design or the channel. Total transmit power is not modelled, so beams that share it are too good in the downlink. Channel reports, beam search and moving devices are left out. Devices are spread evenly over the sector, while real devices are often close together. Each burst has its own device, and the DSP cost assumes that work grows exactly as in section 5. Neighbor cells interfere only with `--nb_load` ([section 11.8](#118-neighbor-cells)).

### 11.8 Neighbor cells

Neighbor cells use the same spectrum. A device at the cell edge receives them almost as strongly as its own cell, so its blocks carry less data. The same traffic then needs more blocks, and with them more DSP work and memory. Both simulators can include it:

```bash
python3 sim/mrss_sim.py --load5 0.3 --load6 0.3 --nb_load 0.5
python3 sim/mrss_sim.py --experiment neighbors           # also neighbors-border, neighbors-uplink, neighbors-beams
python3 sim/multi_carrier.py --experiment neighbors      # mid-band and the new band
```

**How it works**

```mermaid
flowchart LR
    A["New burst<br/>device at a random place"] --> B["Six neighbor sites<br/>path loss to each"]
    B --> C["For each site: is it<br/>active, does its beam hit,<br/>which RAT does it use?"]
    C --> D["Interference<br/>and SINR"]
    D --> E["Data per block"]
    E --> F["Blocks needed<br/>= DSP work and CM"]
```

1. **Place.** Six neighbor sites stand around the cell, at 1.73 times the cell radius. Path loss and shadowing are the same as in [section 11.6](#116-uplink-power-limits). A device that receives a neighbor better than its own cell would move there, so no neighbor is stronger than the own cell.
2. **Beams.** A neighbor sends its beams to its own devices. One of them hits our device with the chance beam width / 120°, which is about 11% on mid-band and 5% on the new band. Otherwise its signal is weaker by `--beam_db`.
3. **Downlink.** Each base station sends every block with the same power. The SINR of a device therefore depends on its place, but not on its number of blocks.
4. **Uplink.** Devices next door raise the noise at our base station. A weak device that spreads its power over many blocks suffers most. This needs `--ul_power`.
5. **Border between 5G and 6G.** A receiver knows the reference signals of its own RAT and can suppress part of this interference. It cannot do this for the other RAT. If a neighbor puts the border somewhere else, some blocks have 5G on one side and 6G on the other, and lose this advantage.

| Setting | Default | Meaning |
| :--- | ---: | :--- |
| `--nb_load` | 0 | Load of the neighbor cells, from 0 to 1. 0 means no interference |
| `--nb_share6` | 0.5 | 6G share of the shared carrier in the neighbor cells |
| `--nb_same_db` | 3 | Suppression of interference from the same RAT in dB. An assumption, not a measured value |
| `--cell_m`, `--beam_db` | 300, 25 | Cell radius, and strength of a beam outside its direction. Also used in 11.6 and 11.7 |

**Results**

Average of five runs on one mid-band carrier, and of three runs for two carriers. Latency is the 99th percentile, for the slower RAT unless a table shows both.

*Load of the neighbor cells, 11 DSP cores*

| Own load, 5G + 6G | Load next door | Data per block | Latency | DSP cores used |
| :--- | ---: | ---: | ---: | ---: |
| 50% | 0% | 100% | 4.0 ms | 6.7 |
| 50% | 20% | 87% | 4.7 ms | 7.5 |
| 50% | 50% | 72% | 7.9 ms | 8.6 |
| 50% | 80% | 62% | 21.2 ms | 9.6 |
| 60% | 0% | 100% | 4.0 ms | 7.7 |
| 60% | 20% | 87% | 5.8 ms | 8.6 |
| 60% | 50% | 72% | 22.9 ms | 9.8 |
| 60% | 80% | 62% | **Overload** | 10.0 |
| 70% | 0% | 100% | 4.7 ms | 8.7 |
| 70% | 20% | 87% | 12.5 ms | 9.6 |
| 70% | 50% | 72% | **Overload** | 10.0 |
| 70% | 80% | 62% | **Overload** | 10.0 |

*Border between 5G and 6G next door, with 60% own load in equal parts and 50% load next door*

| Suppression of the same RAT | 6G share next door | 5G data per block | 6G data per block | 5G latency | 6G latency | DSP cores used |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 dB | any | 61% | 61% | **Overload** | **Overload** | 10.0 |
| 3 dB | 50% | 72% | 72% | 20.8 ms | 22.9 ms | 9.8 |
| 3 dB | 65% | 68% | 72% | 52.2 ms | 29.8 ms | 9.9 |
| 3 dB | 80% | 65% | 72% | **Overload** | 34.3 ms | 10.0 |
| 3 dB | 100% | 61% | 72% | **Overload** | 34.3 ms | 10.0 |
| 10 dB | 50% | 89% | 89% | 4.7 ms | 5.0 ms | 8.4 |
| 10 dB | 65% | 78% | 89% | 9.5 ms | 5.6 ms | 8.9 |
| 10 dB | 80% | 69% | 89% | 14.0 ms | 5.9 ms | 9.3 |
| 10 dB | 100% | 61% | 89% | 35.3 ms | 6.5 ms | 9.9 |

*Uplink with DDDSU, 23 dBm, 50% downlink load and 30% uplink load*

| Cell radius | Load next door | Data per uplink block | Uplink latency | Downlink latency | DSP cores used |
| :--- | ---: | ---: | ---: | ---: | ---: |
| 150 m | 0% | 88% | 9.1 ms | 5.5 ms | 5.8 |
| 150 m | 50% | 65% | 57.5 ms | 11.6 ms | 7.4 |
| 150 m | 80% | 58% | 93.4 ms | 31.4 ms | 8.2 |
| 300 m | 0% | 56% | 22.3 ms | 5.5 ms | 6.2 |
| 300 m | 50% | 51% | 69.3 ms | 11.3 ms | 7.6 |
| 300 m | 80% | 48% | 102.6 ms | 27.2 ms | 8.3 |
| 500 m | 0% | 39% | 132.1 ms | 5.5 ms | 6.7 |
| 500 m | 50% | 38% | 183.9 ms | 11.4 ms | 8.0 |
| 500 m | 80% | 38% | 227.0 ms | 27.7 ms | 8.7 |

*Beams in the own cell, with 80% own load*

| Load next door | Most devices per block | DSP cores | Delivered | Latency | DSP cores used |
| :--- | ---: | ---: | ---: | ---: | ---: |
| 0% | 1 | 11 | 1.50 Gbps | 7.5 ms | 9.5 |
| 50% | 1 | 11 | 1.18 Gbps | **Overload** | 10.0 |
| 50% | 1 | 42 | 1.18 Gbps | **Overload** | 10.0 |
| 50% | 2 | 11 | 1.13 Gbps | **Overload** | 10.2 |
| 50% | 2 | 20 | 1.32 Gbps | **Overload** | 18.4 |
| 50% | 2 | 30 | 1.50 Gbps | 11.2 ms | 26.1 |
| 50% | 2 | 42 | 1.50 Gbps | 4.6 ms | 26.0 |

*Two carriers with TDD on 40 shared cores, 23 dBm, 50% downlink load, and 30% (mid-band) or 20% (new band) uplink load*

| Load next door | Mid-band data per block, down / up | New-band data per block, down / up | Mid-band downlink | New-band downlink | Mid-band uplink | New-band uplink | DSP pool in use |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0% | 100% / 57% | 100% / 41% | 8.0 ms | 1.4 ms | 26.3 ms | 15.9 ms | 15% |
| 20% | 86% / 55% | 92% / 41% | 8.2 ms | 1.4 ms | 34.8 ms | 17.9 ms | 16% |
| 50% | 72% / 52% | 82% / 40% | 10.0 ms | 1.6 ms | 68.3 ms | 20.9 ms | 18% |
| 80% | 62% / 49% | 75% / 40% | 16.0 ms | 2.0 ms | 94.7 ms | 24.8 ms | 20% |

**What this shows**

- **Neighbors cost capacity, not cores.** With 50% load next door, a block carries 72% of its data. The carrier takes 60% load but not 70%. The pool of 11 cores is still large enough, because a slot never has more than 273 blocks.
- **The same traffic uses more of the pool.** At 50% own load, the cores in use rise from 6.7 to 8.6 with 50% load next door, and to 9.6 with 80%. This leaves less spare capacity for AI jobs ([section 1.5](#15-findings-so-far), RQ5).
- **A different border next door costs data.** If the neighbors use more 6G than our cell, 5G meets 6G on part of its blocks. Its latency rises from about 21 to 52 ms with 65% 6G next door, and at 80% it is overloaded. 6G keeps its data per block, but waits a little longer. This does not mean that cells should always share one border, because that also stops lending inside each cell. [Section 11.11](#1111-neighbor-cells-with-their-own-arbitrator) compares both effects.
- **The border matters more with better receivers.** With 10 dB suppression, a full mismatch takes 5G from 89% to 61% of the data per block. With no suppression, the border makes no difference.
- **In uplink, small cells suffer most.** At 150 m, 80% load next door takes the data per block from 88% to 58%. At 500 m, noise is already the limit, so the data per block hardly changes. Latency still rises, because the weakest devices get even slower.
- **Beams win back the lost capacity, but need cores.** With 50% load next door, 80% own load fits only with two devices per block and about 30 cores. More cores without beams change nothing. With 11 cores, beams deliver slightly less than no beams.
- **The new band is affected less.** Its beams are half as wide and hit devices of other cells less often. It also has only one RAT, so it has no border to align.

**Limits:** the neighbor load is a setting. The neighbors do not run their own arbitrator and do not react to our cell, unlike in [section 11.11](#1111-neighbor-cells-with-their-own-arbitrator). Only the first ring of sites is included, and other sectors of the same site are not. The interference of a burst stays the same until it is finished, and the scheduler knows it exactly. All cells use the same TDD pattern at the same time, so uplink and downlink of different cells never meet. Downlink noise is left out, because interference is much stronger at these cell sizes. The LTE carrier has no neighbors.

### 11.9 Control regions

Every downlink slot starts with a few symbols that tell the devices which blocks are theirs. This control region costs space for data. If 5G and 6G each have their own region, the cost is paid twice. If both use the same symbols, the space is paid once, but both RATs compete for the control messages. Both simulators can include this:

```bash
python3 sim/mrss_sim.py --tdd DDDSU --load5 0.3 --load6 0.3 --ul5 0.15 --ul6 0.15 --ctrl5 2 --ctrl6 2
python3 sim/mrss_sim.py --experiment control             # also control-burst, control-size, control-beams
python3 sim/multi_carrier.py --experiment control        # mid-band and the new band
```

**How it works**

```text
 symbol          0   1   2   3   4   5  ...  13
 separate      | 5G    | 6G    | data            |   10 symbols for data, 22 + 22 messages
 half shared   | 5G| ab| 6G| data                |   11 symbols for data, 11 + 11 messages and 11 common
 same symbols  | ab    | data                    |   12 symbols for data, 22 common messages
```

The example has two symbols for each RAT and four elements per message. `ab` marks symbols that both RATs use.

1. **Space.** Data gets the symbols that the control regions leave free, in full downlink slots and in S slots. Uplink slots have no control region. The offered traffic stays the same, so the regions make the carrier fuller.
2. **Messages.** Every device that is served in a slot needs one control message, no matter how many blocks it gets. A region of 2 symbols and 273 blocks has 91 control channel elements (CCE) of 6 blocks each. A message takes 1 to 16 of them, more for devices with a weak signal.
3. **Uplink grants.** They use the region of an earlier downlink slot. With DDDSU, the grants for the uplink slot are all in the third slot. Downlink is decided first, but has to leave a fair part for waiting uplink devices.
4. **Sharing.** Each RAT first uses its own messages. Common messages are given out in turn, and what one RAT does not need goes to the other. The arbitrator then splits the blocks only between devices that have a message.

As a check: with DDDSU, two symbols take 16.7% of the downlink. The published value in [section 2.3](#23-from-dss-to-mrss) is 16.48%.

| Setting | Default | Meaning |
| :--- | ---: | :--- |
| `--ctrl5`, `--ctrl6` | 0 | Control symbols of each RAT per downlink slot, 0 to 3. 0 means that this region is not modelled |
| `--ctrl_overlap` | 0 | Part of the shorter region that both RATs use: 0 separate, 1 same symbols |
| `--ctrl_cce` | 4 | Mean number of elements per message. An assumption, not a measured value |

**Results**

Average of five runs on one mid-band carrier, and of three runs for two carriers. The first three tables use DDDSU with 30% uplink load. Latency is the 99th percentile, for the slower RAT.

*Position of the regions*

| Control symbols, 5G + 6G | Downlink load | Downlink latency | Uplink latency | Messages used |
| :--- | ---: | ---: | ---: | ---: |
| None | 50% | 5.5 ms | 8.1 ms | – |
| 5G only: 2 | 50% | 6.4 ms | 8.0 ms | – |
| 2 + 2, separate | 50% | 15.0 ms | 8.1 ms | 13% |
| 2 + 2, half shared | 50% | 7.5 ms | 8.0 ms | 16% |
| 2 + 2, same symbols | 50% | 6.4 ms | 8.1 ms | 23% |
| None | 60% | 5.5 ms | 8.1 ms | – |
| 5G only: 2 | 60% | 9.1 ms | 8.0 ms | – |
| 2 + 2, separate | 60% | **Overload** | 8.1 ms | 14% |
| 2 + 2, half shared | 60% | 21.3 ms | 8.1 ms | 20% |
| 2 + 2, same symbols | 60% | 9.0 ms | 8.1 ms | 28% |
| None | 70% | 6.4 ms | 8.0 ms | – |
| 5G only: 2 | 70% | 50.7 ms | 8.0 ms | – |
| 2 + 2, separate | 70% | **Overload** | 8.1 ms | 14% |
| 2 + 2, half shared | 70% | **Overload** | 8.0 ms | 21% |
| 2 + 2, same symbols | 70% | 47.8 ms | 8.2 ms | 33% |

*Size of the bursts, with 50% downlink load*

| Mean burst | Control symbols, 5G + 6G | Downlink latency | Uplink latency | Messages used |
| :--- | ---: | ---: | ---: | ---: |
| 17 kB | 2 + 2, separate | 15.0 ms | 8.1 ms | 13% |
| 17 kB | 2 + 2, half shared | 7.5 ms | 8.0 ms | 16% |
| 17 kB | 2 + 2, same symbols | 6.4 ms | 8.1 ms | 23% |
| 9 kB | 2 + 2, separate | 8.3 ms | 8.0 ms | 21% |
| 9 kB | 2 + 2, half shared | 6.1 ms | 8.0 ms | 27% |
| 9 kB | 2 + 2, same symbols | 5.5 ms | 8.0 ms | 40% |
| 4 kB | 2 + 2, separate | 6.3 ms | 8.0 ms | 38% |
| 4 kB | 2 + 2, half shared | 5.5 ms | 8.0 ms | 50% |
| 4 kB | 2 + 2, same symbols | 6.0 ms | 10.0 ms | 74% |
| 2 kB | 2 + 2, separate | 98.2 ms | 9.1 ms | 71% |
| 2 kB | 2 + 2, half shared | **Overload** | **Overload** | 80% |
| 2 kB | 2 + 2, same symbols | **Overload** | **Overload** | 88% |

*Size of a message, with 50% downlink load and bursts of 17 kB*

| Elements per message | Control symbols, 5G + 6G | Downlink latency | Uplink latency | Messages used |
| :--- | ---: | ---: | ---: | ---: |
| 4 | 2 + 2, separate | 15.0 ms | 8.1 ms | 13% |
| 4 | 2 + 2, half shared | 7.5 ms | 8.0 ms | 16% |
| 4 | 2 + 2, same symbols | 6.4 ms | 8.1 ms | 23% |
| 8 | 2 + 2, separate | 14.6 ms | 8.2 ms | 25% |
| 8 | 2 + 2, half shared | 7.6 ms | 8.3 ms | 35% |
| 8 | 2 + 2, same symbols | 6.5 ms | 9.4 ms | 45% |
| 16 | 2 + 2, separate | 17.0 ms | 10.8 ms | 55% |
| 16 | 2 + 2, half shared | **Overload** | 32.5 ms | 82% |
| 16 | 2 + 2, same symbols | **Overload** | **Overload** | 89% |

*Two devices per block, with 100% load, without TDD, on 42 cores*

| Elements per message | Control symbols, 5G + 6G | Latency | Devices per block | DSP cores used | Messages used |
| :--- | ---: | ---: | ---: | ---: | ---: |
| – | None | 4.0 ms | 1.6 | 24 | – |
| 4 | 2 + 2, separate | **Overload** | 2.0 | 28 | 28% |
| 4 | 2 + 2, same symbols | 5.5 ms | 1.8 | 31 | 50% |
| 8 | 2 + 2, separate | **Overload** | 2.0 | 28 | 57% |
| 8 | 2 + 2, same symbols | 23.9 ms | 1.8 | 31 | 95% |

*Two carriers with TDD on 40 shared cores, with 60% load in both directions*

| Control symbols, 5G + 6G | Mid-band downlink | New-band downlink | Mid-band uplink | New-band uplink |
| :--- | ---: | ---: | ---: | ---: |
| None | 8.0 ms | 1.4 ms | 17.3 ms | 2.8 ms |
| 5G only: 2 | 8.7 ms | 1.4 ms | 17.2 ms | 2.8 ms |
| 2 + 2, separate | **Overload** | 2.2 ms | 18.5 ms | 2.7 ms |
| 2 + 2, same symbols | 8.7 ms | 2.2 ms | 17.7 ms | 2.7 ms |
| 2 + 1, same symbols | 8.8 ms | 1.8 ms | 17.3 ms | 4.0 ms |

**What this shows**

- **A second control region is expensive.** With separate regions, the carrier is overloaded at 60% downlink load. If both RATs use the same symbols, it still carries 70%, the same as with the 5G region alone.
- **Many small bursts turn this around.** With bursts of 2 kB, common symbols run out of messages while blocks are still free, and both directions are overloaded. Separate regions still carry this traffic, although with high latency.
- **Let slow control choose the overlap.** Large downloads need the space, and many small packets need the messages. The best choice depends on the traffic, so it should be a policy and not a fixed design.
- **Weak devices need larger messages.** With 16 elements per message, only separate regions carry the traffic.
- **Beams depend on the control region.** Every device on a shared block needs its own message. With 8 elements per message, common symbols are 95% full, and latency rises from 4.0 to 24 ms.
- **Beams can hide a lack of space, at the price of cores.** With the same symbols for both RATs, more blocks are shared, and the cores in use rise.
- **The DSP pool cannot shrink.** Control regions make downlink slots smaller, but uplink slots keep all 273 blocks, so the largest slot still needs the same cores.

**Limits:** a control region covers the whole width of the carrier, and data never uses its free parts. The layout in [section 8.3](#83-resource-classes), where each RAT has control only on its own blocks, is not modelled separately. All messages have the same size. A device looks for its messages only in certain places, and such collisions are left out, so real regions carry fewer messages. Whether 5G and 6G can use the same symbols at all is still under discussion ([section 8.1](#81-what-ericsson-has-published)). Control messages are never lost. LTE has no control region here.

### 11.10 Arbitrator in C++

The simulators are written in Python, which is easy to change but slow. They show whether a split is good, not whether it can be decided in time. [cpp/arbitrator.cpp](./cpp/arbitrator.cpp) therefore contains the same decision rule in C++, and a test measures how long one decision takes. The budget is 30 µs in every slot ([section 8.5](#85-workflow-for-each-slot)).

```bash
python3 tools/cpp_arbitrator.py                          # build, compare and time, about 1 minute
python3 tools/cpp_arbitrator.py --build                  # only compile
python3 -m unittest tests.test_cpp_arbitrator            # tests of the C++ version only
```

The program has two source files, so an editor button that compiles only `main.cpp` fails with "undefined symbols". In VS Code, use Cmd+Shift+B or Ctrl+Shift+B. This needs a C++17 compiler (g++ or clang++). On macOS, `xcode-select --install` provides one. Without a compiler, the tests are skipped and everything else still works.

**What is compared:** 120,000 decisions, taken from random settings and from simulator runs. Both versions must return the same blocks, cores, memory banks and core owners. All results are equal.

**What is timed:** one complete decision, which means the split of the blocks and the assignment of cores and banks. Times in microseconds:

| Decisions | Python, median / slowest | C++, median / slowest | C++ with cold caches, median | C++ over 30 µs, with interruptions |
| :--- | ---: | ---: | ---: | ---: |
| Random settings | 300 / 674 | 1.2 / 2.5 | 2.1 | 433 of 1,000,000 |
| Normal load | 32 / 92 | 0.3 / 0.4 | 0.6 | 74 of 1,000,000 |
| Overload | 42 / 714 | 0.4 / 0.4 | 0.7 | 98 of 1,000,000 |
| TDD, moving cores | 68 / 122 | 0.5 / 1.0 | 1.1 | 168 of 1,000,000 |
| 6G on 200 MHz ([section 11.14](#1114-6g-carrier-of-200-mhz)) | 96 / 186 | 0.9 / 1.0 | 1.6 | 792 of 1,000,000 |
| Beams | 220 / 415 | 0.8 / 1.4 | 1.4 | 187 of 1,000,000 |

Measured on a laptop with an Intel Core i5-8279U (2.4 GHz), macOS and Apple clang 17. "Slowest" is the hardest decision without interruptions: each one is repeated, and its fastest time counts. "Cold caches" means that other data fills the processor caches before each decision, as other work would do in a real slot.

**What this shows**

- **The rule fits the budget.** The hardest decision takes 2.5 µs, about 12 times less than 30 µs. The arbitrator needs only a small part of one CPU core.
- **The work is limited in advance.** A decision tests whether a split fits the hardware at most 251 times, whatever the schedulers report. The most seen here is 136. This count does not depend on the computer.
- **The operating system is the real risk.** In up to 0.08% of the cases, a decision took longer than 30 µs because the system interrupted the program. The longest pause was 12.3 ms, or about 25 slots. A real arbitrator needs a CPU core of its own and a real-time operating system.
- **Python would be too slow.** Even at normal load, its median is already above the budget.

**Limits:** this is a laptop and not a baseband processor, so the times are a first indication. Collecting reports and sending grants are separate steps in section 8.5 and are not included. With beams, the simulator tries up to nine ways to share blocks in each slot. Each try needs one decision like those above, plus an estimate of the data it would carry. That search is not part of the C++ version. The checks and fallback states of [section 8.7](#87-operating-states-and-faults) are not included either, except that faulty input is refused.

### 11.11 Neighbor cells with their own arbitrator

In [section 11.8](#118-neighbor-cells), the load and the border of the neighbor cells are settings. In a real network, every cell moves its border between 5G and 6G in every slot. Should cells agree on a common border, or should each decide freely? `sim/multi_cell.py` runs seven cells side by side to find out:

```bash
python3 sim/multi_cell.py                                    # every cell decides freely
python3 sim/multi_cell.py --border common --margin 27        # a common border
python3 sim/multi_cell.py --tdd DDDSU --load 0.3             # downlink and uplink
python3 sim/multi_cell.py --beams 2 --cores 30 --banks 40    # two devices per block
python3 sim/multi_cell.py --experiment all                   # all tables below, about 20 minutes
```

**How it works**

```mermaid
flowchart LR
    A["Seven cells,<br/>each with its own traffic,<br/>DSP pool and arbitrator"] --> B["Blocks on the air<br/>in this slot"]
    B --> C["Common blocks of<br/>each pair of cells:<br/>same RAT or other RAT"]
    C --> D["Data per block<br/>of new devices"]
    D --> A
    A --> E["Common border,<br/>updated from the traffic<br/>of all cells"]
    E --> A
```

1. **Seven cells.** Each cell uses the arbitrator, HARQ and hardware limits of `sim/mrss_sim.py`. The pattern of seven cells is repeated in all directions, so every cell has six neighbors and none is at the edge.
2. **Place on the carrier.** 5G fills the carrier from the lower end and 6G from the upper end. The other RAT is met only where one cell uses 5G beyond the point where a neighbor starts with 6G.
3. **Interference.** The program counts the common data blocks in every slot and averages them over about 20 slots. Fixed signals are not counted, because they always meet each other and not the data. A new device then gets its data per block as in section 11.8.
4. **Feedback.** Weaker blocks mean that a cell needs more of them. This disturbs its neighbors more, which then also need more blocks.
5. **Downlink and uplink.** All cells use the same TDD pattern, so base stations only disturb downlink and devices only disturb uplink. Both directions are measured separately, and each has its own common border.
6. **Beams.** A neighbor with two devices per block also sends two beams per block. One of them then hits our device twice as often, and the weak side lobes of both add up.

| Border rule | What a cell may do |
| :--- | :--- |
| **Free** | Each arbitrator uses the whole carrier, as in the rest of this document |
| **Fixed** | All cells use the same border, set by `--weight6`. No cell may cross it |
| **Common** | All cells use the same border. It moves every `--update_ms` with the traffic and the queues of all cells |
| **Margin** | Blocks by which a cell may cross a fixed or common border |

| Setting | Default | Meaning |
| :--- | ---: | :--- |
| `--border`, `--margin` | free, 0 | Border rule, see above |
| `--update_ms` | 100 | Time between two updates of a common border |
| `--load`, `--share6` | 0.4, 0.5 | Traffic per cell, and its 6G part |
| `--spread` | 0 | Difference between cells. With 0.3, their 6G parts lie between 20% and 80% |
| `--swing`, `--swing_ms` | 0, 1000 | Change of the 6G part over time, and length of one cycle |
| `--same_db` | 3 | Suppression of interference from the same RAT in dB, an assumption |
| `--tdd` | empty | Slot pattern of all cells, such as DDDSU. Empty means downlink only |
| `--ul_load`, `--ul_power` | 0.2, 23 | Uplink traffic per cell, and power of a device in dBm. Only used with `--tdd` |
| `--beams` | 1 | Devices that can share a block: 1, 2 or 4. Needs more `--cores` and `--banks` |

**Results**

Average of three runs, with 11 DSP cores per cell unless a table shows another number. Latency is the 99th percentile of the slower RAT in the worst of the seven cells. "Overload" means that at least one cell cannot carry its traffic. A star marks results where this happened to only one cell in one of the three runs.

*Same traffic mix in all cells, half 5G and half 6G*

| Load per cell | Border | Data per block, 5G / 6G | Blocks used | Blocks that meet the other RAT | Worst latency |
| ---: | :--- | ---: | ---: | ---: | ---: |
| 40% | Free | 60% / 60% | 78% | 17% | 11.3 ms |
| 40% | Fixed | 64% / 64% | 73% | 0% | 13.3 ms |
| 40% | Common | 64% / 64% | 73% | 0% | 13.2 ms |
| 40% | Common, margin 27 | 62% / 62% | 75% | 6% | 13.0 ms |
| 45% | Free | 57% / 57% | 91% | 15% | 21.5 ms |
| 45% | Common | 60% / 61% | 86% | 0% | 24.5 ms |
| 50% | Any | 57% to 58% | 98% to 100% | 0% to 3% | **Overload** |

*Different mix: from 20% 6G in one cell to 80% in another*

| Load per cell | Border | Data per block, 5G / 6G | Blocks used | Blocks that meet the other RAT | Worst latency |
| ---: | :--- | ---: | ---: | ---: | ---: |
| 30% | Free | 68% / 68% | 53% | 14% | 5.8 ms |
| 30% | Common | 72% / 72% | 50% | 0% | 11.3 ms |
| 30% | Common, margin 27 | 71% / 71% | 51% | 5% | 8.8 ms |
| 35% | Free | 63% / 63% | 65% | 19% | 7.5 ms |
| 35% | Common | 69% / 69% | 60% | 0% | 20.7 ms |
| 35% | Common, margin 27 | 67% / 67% | 62% | 8% | 12.5 ms |
| 40% | Free | 58% / 58% | 81% | 26% | 14.2 ms |
| 40% | Common | 66% / 65% | 70% | 0% | **Overload** |
| 40% | Common, margin 27 | 62% / 62% | 75% | 11% | **Overload** |
| 40% | Common, margin 55 | 60% / 60% | 78% | 18% | 31.0 ms |
| 40% | Common, margin 137 | 58% / 58% | 81% | 26% | 14.7 ms |

*Traffic in all cells that swings between 20% and 80% 6G every second, at 40% load*

| Border | Update every | Worst latency, no margin | Worst latency, margin 27 |
| :--- | ---: | ---: | ---: |
| Free | – | 13.7 ms | – |
| Fixed | – | **Overload** | – |
| Common | 10 ms | 12.8 ms | 13.2 ms |
| Common | 50 ms | 27.2 ms | 16.0 ms |
| Common | 100 ms | 49.3 ms | 25.8 ms |
| Common | 500 ms | **Overload** | **Overload** |

*Better receivers: the same RAT is suppressed by 10 dB*

| Traffic mix | Load per cell | Border | Data per block, 5G / 6G | Cores used | Worst latency |
| :--- | ---: | :--- | ---: | ---: | ---: |
| Same in all cells | 60% | Free | 74% / 73% | 9.7 | 26.7 ms |
| Same in all cells | 60% | Common | 82% / 82% | 8.7 | 16.8 ms |
| 20% to 80% 6G | 40% | Free | 75% / 75% | 7.1 | 8.0 ms |
| 20% to 80% 6G | 40% | Common | 88% / 88% | 6.2 | 10.0 ms |
| 20% to 80% 6G | 50% | Free | 66% / 66% | 9.3 | 24.8 ms |
| 20% to 80% 6G | 50% | Common | 85% / 85% | 7.3 | **Overload** |

*Downlink and uplink: DDDSU, 23 dBm devices, 30% downlink load*

| Suppression of the same RAT | Traffic mix | Uplink load | Border | Data per uplink block, 5G / 6G | Uplink blocks used | Worst uplink latency | Worst downlink latency |
| ---: | :--- | ---: | :--- | ---: | ---: | ---: | ---: |
| 3 dB | Same in all cells | 20% | Free | 49% / 49% | 49% | 207.7 ms | 7.3 ms |
| 3 dB | Same in all cells | 20% | Common | 52% / 52% | 46% | 208.7 ms | 9.5 ms |
| 3 dB | Same in all cells | 30% | Free | 48% / 48% | 73% | 204.7 ms | 7.5 ms |
| 3 dB | Same in all cells | 30% | Common | 51% / 51% | 69% | 191.8 ms | 9.5 ms |
| 3 dB | 20% to 80% 6G | 20% | Free | 49% / 50% | 49% | 210.3 ms | 8.8 ms |
| 3 dB | 20% to 80% 6G | 20% | Common | 53% / 53% | 46% | 190.5 ms | 15.5 ms |
| 3 dB | 20% to 80% 6G | 30% | Free | 48% / 48% | 72% | 187.8 ms | 8.7 ms |
| 3 dB | 20% to 80% 6G | 30% | Common | 52% / 52% | 67% | **Overload** | 14.3 ms |
| 10 dB | Same in all cells | 30% | Free | 51% / 51% | 69% | 118.2 ms | 6.0 ms |
| 10 dB | Same in all cells | 30% | Common | 55% / 55% | 64% | 68.0 ms | 6.0 ms |
| 10 dB | 20% to 80% 6G | 30% | Free | 51% / 51% | 69% | 125.2 ms | 6.5 ms |
| 10 dB | 20% to 80% 6G | 30% | Common | 56% / 56% | 63% | 96.8 ms* | 6.7 ms |

*Two devices per block in all cells, downlink only*

| Load per cell | Traffic mix | Most devices per block | DSP cores | Border | Devices per block | Data per block and device | Cores used | Worst latency |
| ---: | :--- | ---: | ---: | :--- | ---: | ---: | ---: | ---: |
| 40% | Same in all cells | 1 | 11 | Free | 1.00 | 60% | 8.3 | 11.7 ms |
| 40% | Same in all cells | 2 | 11 | Free | 1.03 | 59% | 8.8 | 19.2 ms |
| 40% | Same in all cells | 2 | 30 | Free | 1.24 | 57% | 13.2 | 6.2 ms |
| 50% | Same in all cells | 1 | 11 | Free | 1.00 | 57% | 10.0 | **Overload** |
| 50% | Same in all cells | 2 | 11 | Free | 1.05 | 58% | 10.3 | **Overload** |
| 50% | Same in all cells | 2 | 30 | Free | 1.46 | 48% | 21.1 | 10.8 ms |
| 60% | Same in all cells | 1 | 11 | Free | 1.00 | 58% | 10.0 | **Overload** |
| 60% | Same in all cells | 2 | 11 | Free | 1.05 | 58% | 10.3 | **Overload** |
| 60% | Same in all cells | 2 | 30 | Free | 1.73 | 44% | 28.5 | **Overload** |
| 50% | 20% to 80% 6G | 2 | 30 | Free | 1.48 | 47% | 22.4 | 17.0 ms |
| 50% | 20% to 80% 6G | 2 | 30 | Common | 1.65 | 51% | 22.1 | 31.2 ms |

*Beams together with DDDSU, 23 dBm devices and 20% uplink load, half 5G and half 6G*

| Downlink load | Most devices per block | DSP cores | Data per block and device, down / up | Cores used | Worst downlink latency | Worst uplink latency |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 40% | 1 | 11 | 60% / 49% | 7.1 | 23.7 ms | 252.0 ms* |
| 40% | 2 | 30 | 56% / 51% | 11.1 | 7.8 ms | 156.2 ms |
| 50% | 1 | 11 | 57% / 49% | 8.2 | **Overload** | 246.2 ms |
| 50% | 2 | 30 | 48% / 51% | 16.6 | 15.5 ms | 154.3 ms |

**What this shows**

- **Cells slow each other down.** At 40% load per cell, 78% of the blocks are in use, because each block carries only about 60% of its data. The network is full at about 50% load. With a fixed load next door, section 11.8 cannot show this.
- **A common border improves every block, but stops lending.** It adds 3 to 8 points of data per block with 3 dB suppression, and 8 to 19 with 10 dB, so cells use fewer blocks and cores. In exchange, a RAT can no longer use what the other one leaves free in its own cell.
- **With different traffic in each cell, let cells decide freely.** At 40% load, a common border overloads the cells whose mix is far from the average, while free cells still work. A margin reduces the damage, but it reaches the latency of free cells only when it is so large that the border hardly limits anything.
- **With the same mix, it depends on the receivers.** With 3 dB, free cells are slightly better. With 10 dB, the common border is better: 16.8 instead of 26.7 ms, with one core less.
- **A common border must move quickly.** If the traffic mix changes within a second, an update every 10 ms works as well as free cells. Updates every 100 ms already cost a lot of latency.
- **In uplink, the device power matters more than the border.** With 3 dB suppression, a common border adds only 3 to 4 points of data per block. The latency of about 200 ms comes from a few weak devices at the cell edge, and it differs more between random runs than between border rules. With 10 dB and the same mix, a common border helps here too: 68 instead of 118 ms.
- **Beams move the limit, but less than in a single cell.** With 30 cores, two devices per block carry 50% load, which one device per block cannot. At 60%, the network is full again, because every extra beam also disturbs the neighbors. In section 11.8, where only the own cell uses beams, 80% load was possible.
- **Beams without more cores make things worse.** With 11 cores, latency at 40% load rises from 11.7 to 19.2 ms. The core count decides, not the antenna.
- **Beams do not change the choice of border.** With a different mix in each cell, free cells are still faster: 17.0 against 31.2 ms.
- **Recommendation:** start with free cells. Add a common border if neighbor cells have a similar mix, receivers suppress their own RAT well, and the border can follow the traffic quickly.

**Limits:** one carrier, without control regions and without time lost when cores move. All cells use the same TDD pattern at the same time. Uplink results are less certain than downlink results, because few weak devices decide them and only three runs were made. The data per block of a device is set when its data arrives, from the average interference at that time. Changes from slot to slot are therefore not a cause of failed blocks. All cells have the same load, and only the mix differs. The exchange between cells takes no time, which favors the common border. Whole cells are assumed to use the carrier in the same order, 5G from below and 6G from above.

### 11.12 Carrier Aggregation

[Section 7.6](#76-layer-1-between-5g-and-6g-with-carrier-aggregation) calculates Carrier Aggregation (CA) for average load. The simulator adds what an average hides: bursts, queues, HARQ and late feedback. `sim/multi_carrier.py` has CA for the two 6G carriers, in downlink:

```bash
python3 sim/multi_carrier.py --ca fast --split 11+37 --piece_us 2 --mid5 0.7 --mid6 0.5 --new 0.5
python3 sim/multi_carrier.py --experiment ca             # also ca-reach, ca-pool, ca-tdd
```

**How it works**

```mermaid
flowchart LR
    D["New 6G data on<br/>the mid-band"] --> R{"Device reaches<br/>the new band?"}
    R -- "no" --> M["Mid-band queue"]
    R -- "yes" --> W["Waits for either<br/>carrier"]
    W -- "new band has room" --> N["New band:<br/>own HARQ and L1"]
    W -- "no room for 4 slots,<br/>or the mid-band is free" --> M
    M --> A["Arbitrator divides the<br/>mid-band with 5G"]
```

1. **Choice of the carrier.** Before the new band decides a slot, the 6G scheduler looks for free blocks and free DSP time there. It fills them with mid-band data that has no grant yet. Devices that only use the new band go first.
2. **5G gets the free blocks.** If both RATs need more than the mid-band has, 6G data that can still move does not claim the guaranteed 6G share for up to 4 slots (2 ms). After that, it is treated like all other data.
3. **Own L1 and HARQ per carrier.** Failed blocks are repeated on the same carrier, as in 5G.
4. **Latency** counts from the arrival on the mid-band, whichever carrier sends the data.

| Setting | Default | Meaning |
| :--- | ---: | :--- |
| `--ca` | empty | `overflow` moves only what the mid-band cannot send in its next slot. `fast` moves everything the new band has room for. Empty means no CA |
| `--ca_reach` | 1.0 | Part of the mid-band 6G traffic from devices that also reach the new band |
| `--ca_feedback` | new | Carrier of the HARQ feedback for moved data: `new` or `mid` |

**Results**

Average of three runs with 11 + 37 cores and no switching time, unless a table shows something else. Latency is the 99th percentile. "6G mid-band" are the devices whose data arrives on the mid-band, also if it is moved.

*Different loads (5G mid-band / 6G mid-band / new band)*

| Load | CA | 6G data moved | 5G mid-band | 6G mid-band | 6G new band |
| :--- | :--- | ---: | ---: | ---: | ---: |
| 40% / 40% / 50% | Off | 0% | 7.0 ms | 7.8 ms | 0.9 ms |
| 40% / 40% / 50% | Overflow | 28% | 3.8 ms | 4.0 ms | 0.9 ms |
| 40% / 40% / 50% | Fast | 69% | 4.0 ms | 4.0 ms | 0.9 ms |
| 70% / 50% / 50% | Off | 0% | **Overload** | **Overload** | 0.9 ms |
| 70% / 50% / 50% | Overflow | 72% | 4.5 ms | 4.3 ms | 0.9 ms |
| 70% / 50% / 50% | Fast | 87% | 4.7 ms | 3.5 ms | 0.9 ms |
| 70% / 50% / 80% | Off | 0% | **Overload** | **Overload** | 1.5 ms |
| 70% / 50% / 80% | Overflow | 54% | **Overload** | 10.7 ms | 1.5 ms |
| 70% / 50% / 80% | Fast | 54% | **Overload** | 11.0 ms | 1.6 ms |

*Devices that reach the new band, with the load 70% / 50% / 50% and `fast`*

| Part of the mid-band 6G traffic | 6G data moved | 5G mid-band | 6G mid-band |
| ---: | ---: | ---: | ---: |
| 20% | 20% | **Overload** | 12.8 ms |
| 40% | 40% | **Overload** | 4.5 ms |
| 60% | 60% | **Overload** | 4.0 ms |
| 80% | 76% | 7.8 ms | 3.8 ms |
| 100% | 87% | 4.7 ms | 3.5 ms |

*Separate or shared pool, same load, `fast`*

| Pool | Cores | 6G data moved | 5G mid-band | 6G mid-band | 6G new band |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Separate, 11 + 37 | 48 | 87% | 4.7 ms | 3.5 ms | 0.9 ms |
| Shared | 48 | 87% | 4.7 ms | 3.5 ms | 0.9 ms |
| Shared | 40 | 87% | 4.7 ms | 3.5 ms | 0.9 ms |
| Shared | 36 | 87% | 4.5 ms | 3.5 ms | 0.9 ms |
| Shared | 32 | 83% | 4.7 ms | 4.0 ms | 0.9 ms |
| Shared | 28 | 75% | 8.0 ms | 5.7 ms | 1.0 ms |

*TDD with DDDDDDDSUU on the mid-band and DDDSU on the new band, same downlink load*

| CA | Feedback on | 6G data moved | 5G mid-band | 6G mid-band | 6G new band |
| :--- | :--- | ---: | ---: | ---: | ---: |
| Off | – | 0% | **Overload** | **Overload** | 1.3 ms |
| Overflow | New band | 76% | 8.0 ms | 5.7 ms | 1.3 ms |
| Overflow | Mid-band | 76% | 8.2 ms | 6.1 ms | 1.4 ms |
| Fast | New band | 86% | 8.0 ms | 5.0 ms | 1.3 ms |
| Fast | Mid-band | 86% | 8.2 ms | 5.8 ms | 1.4 ms |

Time until the result of a downlink slot of the new band is known:

| TDD, mid-band / new band | Feedback on the new band, average / longest | Feedback on the mid-band, average / longest |
| :--- | ---: | ---: |
| None | 0.25 / 0.25 ms | 0.8 / 1.0 ms |
| DDDSU / DDDSU | 0.4 / 0.6 ms | 1.9 / 3.0 ms |
| DDDDDDDSUU / DDDSU | 0.4 / 0.6 ms | 2.7 / 5.0 ms |

**What this shows**

- **CA removes the overload of 5G.** With 20% too much traffic on the mid-band, 5G goes from overload to about 5 ms, with the same 11 + 37 cores.
- **CA also helps without overload.** At 40% + 40% load, the latency of both RATs falls from 7 to 8 ms to about 4 ms.
- **More data must move than the calculation says.** On average, 40% of the 6G data would be enough. Retransmissions and fixed signals also need blocks, so the simulator moves 72%, and 60% of the devices in reach of the new band are not enough.
- **`fast` is the better rule here.** It moves more data and gives 6G the same or lower latency, without slowing down devices that only use the new band.
- **The new band must have room.** At 80% load there, CA helps 6G and makes the queue of 5G shorter, but 5G stays overloaded.
- **Late feedback costs little latency.** On the mid-band, it adds up to 0.8 ms to the 99th percentile of 6G. The base station must keep sent data for up to 5.0 instead of 0.6 ms.
- **The pool can still be shared.** With CA, 32 to 40 shared cores give almost the same latency as 11 + 37. This is without switching time, so [section 11.4](#114-several-carriers-with-different-slot-lengths) shows what a real pool needs on top.

**Limits:** CA works in downlink only, because in uplink a device would have to divide its power. A moved burst gets a new random signal quality on the new band, and one burst can be treated as several devices there. Without beams, neighbors or control regions, a transport block can mix data of several devices, and it then waits for the late feedback as a whole. With beams, 6G data does not give way to 5G (point 2), so 5G gains less. Time to turn on the second carrier and extra control messages are not included. The 6G rules are assumed to be like 5G.

### 11.13 Sensing and edge AI

Cases [5](#case-5-sensing-in-parallel-or-in-series) and [6](#case-6-sharing-with-edge-ai) calculate one slot. [sim/edge_ai.py](./sim/edge_ai.py) checks them with random traffic over many slots: it adds sensing and edge AI to the pool of [section 11.4](#114-several-carriers-with-different-slot-lengths) and counts late slots. This is the answer to RQ5.

```bash
python3 sim/edge_ai.py --ai fit --ai_us 50                              # edge AI only
python3 sim/edge_ai.py --sense 1 --sense_us 125 --cores 64 --ai fit     # sensing and edge AI
python3 sim/edge_ai.py --experiment all --time_ms 1000                  # all tables below, about 4 minutes
```

**How it works**

```mermaid
flowchart LR
    R["Radio work<br/>of 5G and 6G"] -- "first" --> P["Common cores"]
    S["Sensing: radio samples<br/>of each new-band slot"] -- "second" --> P
    A["Edge AI: always<br/>has work waiting"] -- "free cores only" --> P
    P --> Q{"Radio needs a core<br/>that AI is using"}
    Q -- "wait" --> W["AI job runs to its end"]
    Q -- "evict" --> E["AI job is stopped,<br/>its work is lost"]
    Q -- "fit" --> F["Never happens: AI jobs end<br/>before the next slot"]
```

- **A core** is a small part of an accelerator with 10 GFLOPS here, so that all numbers compare with the DSP pool. In Case 6, AI uses GPU or tensor slices and not the DSP pool.
- **The radio** may start up to 26.8 µs late in a 125 µs slot, as in Case 6. Longer slots get more time in proportion. If the work is not ready then, its blocks fail and HARQ sends them again.
- **Sensing** needs 27.5 MFLOP for every new-band slot (Case 5), or 22 cores on average. It runs next to the receiver, and the slot does not wait for it.

| Setting | Default | Meaning |
| :--- | ---: | :--- |
| `--ai` | empty | Rule for AI jobs: `wait`, `evict` or `fit`. Empty means no AI |
| `--ai_us` | 50 | Length of one AI job on one core |
| `--ai_cores` | 0 | Most cores for AI. 0 means no limit |
| `--evict_us` | 5 | Time until a stopped AI job has left its core |
| `--sense` | 0 | 1 turns sensing on |
| `--sense_cores` | 0 | Own cores for sensing. 0 means that it uses the common cores |
| `--sense_us` | 43.5 | Time for sensing after the end of the slot |
| `--slack_us` | 26.8 | Delay that the radio can take in a 125 µs slot |

**Results**

Average of three runs of one second with one sector, 40% 5G and 40% 6G load on the mid-band and 80% on the new band, unless a table shows something else. Latency is the 99th percentile of the new band. The mid-band latency is the same in all rows. "AI cores" is the average number of cores whose AI work was completed. "Lost" is the work of stopped jobs.

*AI rule and job length, 48 cores*

| AI jobs | Rule | Late radio slots | 6G new band | AI cores | Lost | Cores in use |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| None | – | 0% | 1.5 ms | 0 | 0 | 22% |
| 25 µs | Wait | 0% | 1.5 ms | 37.3 | 0 | 100% |
| 25 µs | Evict | 0% | 1.5 ms | 29.7 | 7.7 | 84% |
| 25 µs | Fit | 0% | 1.5 ms | 34.8 | 0 | 95% |
| 50 µs | Wait | **9.5%** | 4.8 ms | 36.7 | 0 | 100% |
| 50 µs | Evict | 0% | 1.5 ms | 23.1 | 14.3 | 70% |
| 50 µs | Fit | 0% | 1.5 ms | 31.1 | 0 | 87% |
| 100 µs | Wait | **49.9%** | **Overload** | 38.4 | 0 | 100% |
| 100 µs | Evict | 0% | 1.5 ms | 7.7 | 29.7 | 38% |
| 100 µs | Fit | 0% | 1.5 ms | 23.8 | 0 | 72% |

*Longest delay that the radio can take, 40 cores*

| What delays the radio | Late radio slots | 6G new band |
| :--- | ---: | ---: |
| AI jobs of 20, 26 or 28 µs that run to the end | 0% | 1.5 ms |
| AI jobs of 32 µs that run to the end | **6.0%** | 8.1 ms |
| AI jobs of 40 µs that run to the end | **26.6%** | **Overload** |
| 0, 5, 15 or 25 µs to stop an AI job | 0% | 1.5 ms |
| 30 µs to stop an AI job | **100%** | **Overload** |
| 5 µs to stop an AI job, but no slack for the radio | **100%** | **Overload** |

*Cores that AI gets, 48 cores and jobs of 50 µs*

| Load: 5G / 6G mid-band / new band | Radio uses | Evict: AI cores | Fit: AI cores |
| :--- | ---: | ---: | ---: |
| 10% / 10% / 10% | 4% | 44.1 | 38.2 |
| 40% / 40% / 50% | 16% | 32.2 | 33.3 |
| 40% / 40% / 80% | 22% | 23.1 | 31.1 |

*TDD with DDDDDDDSUU on the mid-band and DDDSU on the new band, 43 cores*

| AI jobs | Rule | Late radio slots | 6G new band | AI cores | Lost |
| :--- | :--- | ---: | ---: | ---: | ---: |
| None | – | 0% | 1.8 ms | 0 | 0 |
| 25 µs | Wait | 0% | 1.8 ms | 33.4 | 0 |
| 25 µs | Evict | 0% | 1.8 ms | 28.6 | 4.8 |
| 25 µs | Fit | 0% | 1.8 ms | 27.3 | 0 |
| 50 µs | Wait | **59.7%** | **Overload** | 33.7 | 0 |
| 50 µs | Evict | 0% | 1.8 ms | 22.1 | 11.3 |
| 50 µs | Fit | 0% | 1.8 ms | 19.7 | 0 |

*Sensing without AI. The radio is never late in this table*

| Time for sensing | Cores | Total | Late sensing results |
| :--- | :--- | ---: | ---: |
| 43.5 µs | 48 for the radio, 66 for sensing | 114 | 0% |
| 43.5 µs | Common | 114 | **18.3%** |
| 43.5 µs | Common | 124 | 0% |
| 93.75 µs | 48 for the radio, 30 for sensing | 78 | 0% |
| 93.75 µs | Common | 48 | **22.3%** |
| 93.75 µs | Common | 56 | 0% |
| 125 µs | 48 for the radio, 23 for sensing | 71 | 0% |
| 125 µs | Common | 40 | **16.1%** |
| 125 µs | Common | 44 | 0% |

*Radio, sensing (125 µs) and AI jobs of 50 µs together on common cores*

| Cores | AI rule | Late radio slots | Late sensing results | AI cores | Cores in use |
| ---: | :--- | ---: | ---: | ---: | ---: |
| 48 | Wait | **13.0%** | **21.3%** | 15.1 | 100% |
| 48 | Evict | 0% | 0% | 1.6 | 71% |
| 48 | Fit | 0% | 0% | 2.4 | 73% |
| 64 | Wait | **45.7%** | 0% | 32.0 | 100% |
| 64 | Evict | 0% | 0% | 20.3 | 83% |
| 64 | Fit | 0% | 0% | 21.0 | 84% |

**What this shows**

- **The limit of Case 6 holds.** Up to 25 µs to stop an AI job causes no late slot, and 30 µs makes all new-band slots late. Jobs that run to the end are harmless up to 28 µs and harmful from 32 µs on.
- **Average use hides the problem.** The radio needs only 22% of the cores, but AI jobs of 50 µs that run to the end still make 9.5% of the slots late.
- **AI can use most of the free cores without harm.** With `fit` and jobs of 25 µs, 95% of the cores are in use and radio latency does not change.
- **The best rule depends on the case.** Short jobs can simply run to the end. For longer ones, `fit` is better at high load without TDD, because `evict` loses the work of stopped jobs. `evict` is better at low load and with TDD, because `fit` also waits for slots that stay empty.
- **Fast sensing does not share well.** With 43.5 µs, sensing and radio need cores at the same moment, and the radio goes first. The common pool then needs 124 cores, more than the 114 separate ones.
- **Sensing with more time shares very well.** With one full slot (125 µs), 44 common cores replace 71 separate ones, and even the radio alone was given 48. The price is a later sensing result, and radio samples that stay in memory longer.
- **Sensing takes the place of AI.** On 48 cores, almost nothing is left for AI. With 64 cores, AI gets about 20.

**Limits:** a job for one core is the simplest form of AI work. Real accelerators run larger jobs on many cores at once, and starting or loading them takes time. AI and sensing do not slow the radio through memory or buses here, although they would on real hardware. A stopped job loses all its work. The radio, sensing and AI are assumed to run equally well on the same kind of core. The slack of 26.8 µs comes from the timing budget in Reference A and is not a measurement.

### 11.14 6G carrier of 200 MHz

A 5G carrier below 7 GHz can be at most 100 MHz wide [[8]](#references). 3GPP plans 6G channels of up to 400 MHz [[9]](#references). A 6G carrier of 200 MHz can therefore share only a part with one 5G carrier:

```text
              |<------- 5G carrier, 100 MHz ------->|
              +-------------------------------------+-------------------------------------+
Blocks        |  273 shared blocks (MRSS)           |  273 blocks, only for 6G            |
              |  5G ->                       <- 6G  |                               <- 6G |
              +-------------------------------------+-------------------------------------+
              |<--------------------------- 6G carrier, 200 MHz ------------------------->|
```

```bash
python3 sim/mrss_sim.py --mhz6 200 --cores 20 --banks 20 --load5 0.6 --load6 1.0 --weight6 0.1
python3 sim/multi_carrier.py --mhz6 200 --mid5 0.6 --mid6 0.9 --piece_us 2         # with the new band
python3 sim/mrss_sim.py --experiment wide                # also wide-weight, wide-share, wide-tdd
python3 sim/multi_carrier.py --experiment wide-pool      # also wide-ca
```

`--mhz6` accepts 100 to 400 MHz. Loads stay shares of 100 MHz, so `--load6 1.4` is 140% of what 100 MHz can carry.

**How the arbitrator divides the wider carrier**

1. **6G uses its own blocks first.** It needs the shared blocks only for the rest, so more of them are left for 5G.
2. **The guaranteed share (`--weight6`) counts for the shared part only.**
3. **5G keeps its cores.** If the pool is too small for all 546 blocks, the guaranteed shares on the shared part get their cores first, and the blocks of 6G alone come after them. 5G then gets as many blocks as on a 100 MHz carrier, except that the last core can go to 6G.

**What 200 MHz needs per sector at full load**

| | 100 MHz | 200 MHz |
| :--- | ---: | ---: |
| Resource blocks at 30 kHz | 273 | 546 |
| FFT size | 4,096 | 8,192 |
| FFT work | 1 | about 2.2 times |
| DSP cores (calculated / pool in the simulator) | 9.5 / 11 | 19 / 20 |
| CM banks per half (calculated / used here) | 9.3 / 11 | 18.5 / 20 |

**Results**

Average of five runs for one carrier and three runs for several. Latency is the 99th percentile. For one carrier, the pool has as many CM banks per half as cores. No slot is late in any run.

*Traffic and pool size, one carrier*

| 5G / 6G load | 6G carrier | Cores | 5G rate | 6G rate | 5G latency | 6G latency |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 40% / 40% | 100 MHz | 11 | 0.75 Gbps | 0.76 Gbps | 7.7 ms | 7.7 ms |
| 40% / 40% | 200 MHz | 11 | 0.75 Gbps | 0.76 Gbps | 4.5 ms | 4.0 ms |
| 40% / 40% | 200 MHz | 20 | 0.75 Gbps | 0.76 Gbps | 3.5 ms | 3.8 ms |
| 60% / 60% | 100 MHz | 11 | 0.82 Gbps | 0.82 Gbps | **Overload** | **Overload** |
| 60% / 60% | 200 MHz | 11 | 0.85 Gbps | 1.05 Gbps | **Overload** | **Overload** |
| 60% / 60% | 200 MHz | 14 | 1.13 Gbps | 1.13 Gbps | 19.0 ms | 4.0 ms |
| 60% / 60% | 200 MHz | 17 | 1.13 Gbps | 1.13 Gbps | 4.7 ms | 3.5 ms |
| 40% / 140% | 100 MHz | 11 | 0.75 Gbps | 0.89 Gbps | 11.6 ms | **Overload** |
| 40% / 140% | 200 MHz | 11 | 0.75 Gbps | 1.13 Gbps | 8.6 ms | **Overload** |
| 40% / 140% | 200 MHz | 17 | 0.75 Gbps | 2.21 Gbps | 8.6 ms | **Overload** |
| 40% / 140% | 200 MHz | 20 | 0.75 Gbps | 2.60 Gbps | 9.0 ms | 77.6 ms |

*Guaranteed 6G share on the shared part, 20 cores*

| 5G / 6G load | Guaranteed 6G share | 5G latency | 6G latency |
| :--- | ---: | ---: | ---: |
| 75% / 100% | 0% | 4.8 ms | 20.5 ms |
| 75% / 100% | 10% | 10.4 ms | 17.5 ms |
| 75% / 100% | 25% | **Overload** | 5.0 ms |
| 75% / 100% | 50% | **Overload** | 3.5 ms |
| 85% / 120% | 0% | 14.1 ms | **Overload** |
| 85% / 120% | 10% or 25% | **Overload** | **Overload** |
| 85% / 120% | 50% | **Overload** | 4.7 ms |

*Users move from 5G to 6G, 20 cores and a guaranteed 6G share of 10%*

| 5G / 6G load | 5G latency | 6G latency | Cores in use on average |
| :--- | ---: | ---: | ---: |
| 80% / 80% | 13.8 ms | 4.0 ms | 18.2 |
| 60% / 100% | 4.0 ms | 5.3 ms | 18.2 |
| 40% / 120% | 3.7 ms | 4.8 ms | 18.1 |
| 20% / 140% | 4.0 ms | 4.4 ms | 18.2 |

*TDD with DDDSU, 60% / 100% downlink and 40% / 100% uplink load*

| 6G carrier | Cores | Downlink 5G / 6G | Uplink 5G / 6G |
| ---: | ---: | ---: | ---: |
| 100 MHz | 11 | **Overload** / **Overload** | 36.5 ms / **Overload** |
| 200 MHz | 11 | **Overload** / **Overload** | 24.5 ms / **Overload** |
| 200 MHz | 16 | **Overload** / 8.2 ms | 18.9 / 23.7 ms |
| 200 MHz | 20 | 15.2 / 5.5 ms | 12.5 / 9.4 ms |

*With the new band at 80% load, and 60% 5G and 90% 6G load on the mid-band, no TDD. The last row keeps a reserve of 6.25%*

| 6G mid-band | Pool | Cores | Time per switch | 5G mid-band | 6G mid-band | 6G new band |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| 100 MHz | Separate, 11 + 37 | 48 | 0 | **Overload** | **Overload** | 1.5 ms |
| 200 MHz | Separate, 20 + 37 | 57 | 0 | 5.5 ms | 3.5 ms | 1.5 ms |
| 200 MHz | Shared | 36 | 0 | 5.5 ms | 3.5 ms | 1.9 ms |
| 200 MHz | Shared | 32 | 0 | 5.5 ms | 3.5 ms | **Overload** |
| 200 MHz | Shared | 40 | 2 µs | 5.5 ms | 3.5 ms | 1.5 ms |

*Wider carrier or Carrier Aggregation (CA), same mid-band load, 11 + 37 cores for 100 MHz and 20 + 37 for 200 MHz*

| New band load | 6G mid-band | CA | 5G mid-band | 6G mid-band | 6G new band |
| ---: | ---: | :--- | ---: | ---: | ---: |
| 50% | 100 MHz | Off | **Overload** | **Overload** | 0.9 ms |
| 50% | 100 MHz | Fast | 4.0 ms | 4.0 ms | 0.9 ms |
| 50% | 200 MHz | Off | 5.5 ms | 3.5 ms | 0.9 ms |
| 50% | 200 MHz | Fast | 3.8 ms | 3.5 ms | 0.9 ms |
| 80% | 100 MHz | Off | **Overload** | **Overload** | 1.5 ms |
| 80% | 100 MHz | Fast | **Overload** | **Overload** | 1.5 ms |
| 80% | 200 MHz | Off | 5.5 ms | 3.5 ms | 1.5 ms |
| 80% | 200 MHz | Fast | 3.8 ms | 3.8 ms | 1.6 ms |

**What this shows**

- **Spectrum alone is not enough.** At 60% + 60% load, 200 MHz with the old 11 cores stays overloaded. 14 cores are enough at this load, and 20 are needed to use the whole carrier.
- **5G gains too.** 6G moves to its own blocks and leaves more of the shared part to 5G. At 40% + 40% load, latency falls from 7.7 to about 4 ms with the same 11 cores.
- **The guaranteed share for 6G must become smaller.** 6G already owns 273 blocks. With 50% of the shared part on top, 5G was overloaded at 75% load, although all traffic fits on the carrier. With 10%, both RATs were served.
- **One pool serves the whole change from 5G to 6G.** The same 20 cores carry 160% load, whether 5G or 6G has most of the traffic.
- **Sharing with the new band saves more than before.** With 2 µs per switch, 40 common cores do the work of 20 + 37 separate ones. This is even less than the 48 separate cores of the site with 100 MHz.
- **Try Carrier Aggregation first if the new band has room.** At 50% load there, CA removes the overload without more spectrum on the mid-band. At 80% it does not, but the wider carrier does.

**Limits:** 5G has one carrier here. With 5G Carrier Aggregation, it could use the second 100 MHz as well, and all 200 MHz could be shared. The model gives each block the same power, so 200 MHz sends twice the power of 100 MHz. All 6G devices can use the full width, while the first ones may support less. The fixed 6G signals stay at 4 blocks. The radio unit, the FFT and the fronthaul must support 200 MHz, which the simulators do not check. Sections 7.6 and 11.11 still use 100 MHz.

## 12. Assumptions and open points

| Topic | What to know |
| :--- | :--- |
| **6G numerology** | Not standardized. The specification assumes 120 kHz (125 µs slots). A 30 kHz grid gives 500 µs slots and a very different partition problem, so simulate both. |
| **Workload model** | The formulas in section 5 count main operations only. They leave out demodulation, HARQ, control channels, the transmit chain, interference and neural receivers. The simulators add HARQ, and control regions and interference as options. |
| **Hardware efficiency** | No benchmark data is included. Rates in section 5 are requirements, not what a device delivers. |
| **Compute power** | The specification gives a cell-site compute envelope of 100–300 W but models 450 W and 720 W of baseband power per site. Decide which limit applies before using power as a constraint. |
| **DSP and CM sizes** | Based on an assumed 10 GFLOPS per core and 256 KB per bank. They are not figures for any Ericsson product. |
| **Arbitrator** | A proposal built on public information. It splits whole resource blocks. Uplink power is included only with `--ul_power`, beams only with `--beams`, and neighbor cells only with `--nb_load`. |
| **Control channels** | The 5G control region can take about 16% of downlink resources ([section 2.3](#23-from-dss-to-mrss)). The simulator includes control regions only with `--ctrl5` and `--ctrl6`. Results without them are optimistic. |
| **Security** | Isolation between RATs, vendors and AI tenants is described in section A6 but not modelled. |
| **Timing budget** | Design targets from the specification, not measurements. Only the arbitration step has been measured, on a laptop ([section 11.10](#1110-arbitrator-in-c)). |
| **Power and cost** | Model outputs that depend on the assumptions in section A4. |
| **Carrier Aggregation** | Included with `--ca` for the two 6G carriers in downlink ([section 11.12](#1112-carrier-aggregation)). The 6G rules are assumed to be like 5G. |
| **6G carrier wider than 100 MHz** | Included with `--mhz6` in the simulators for one and for several carriers ([section 11.14](#1114-6g-carrier-of-200-mhz)). All other results use 100 MHz. |
| **Sensing and edge AI** | Included only in `sim/edge_ai.py` ([section 11.13](#1113-sensing-and-edge-ai)). Memory and bus delays are not. |
| **Not covered** | Mobility, core network performance and O-RAN interfaces. |

## 13. Future improvements

### 13.1 Prepared for change

The 6G standard, the hardware and the traffic will all change. The study therefore keeps uncertain values as settings, not as fixed parts of the design.

| What may change | How the study is prepared | What to update |
| :--- | :--- | :--- |
| **6G slot length and bandwidth** | Each carrier type has its own radio profile | The profile in `sim/multi_carrier.py` and [section 4](#4-rat-profiles) |
| **6G receiver cost** | Separate DSP and memory cost for each RAT | `--cost6`, `--cm6` |
| **Faster DSP cores or accelerators** | Work is counted in operations first, then converted to cores | Core rate in section 5 and the constants in the simulator |
| **Control region rules** | Separate, partly shared and fully shared regions | `--ctrl_overlap` |
| **More antennas** | Beam width follows from the number of antenna ports | The radio profile, and the cost formulas in section 5 |
| **Better decision rules** | The arbitrator is one function with clear inputs and outputs | Only the rule, while the hardware limits stay the same |

### 13.2 Roadmap

These steps are planned and not part of the repository yet. They are listed in the suggested order.

| Step | What it adds | Finished when |
| :--- | :--- | :--- |
| **1. Arbitrator on a real-time system** | Removes the interruptions seen in section 11.10 | Ten million decisions in a row stay below 30 µs |
| **2. Neighbor cells with different loads** | In section 11.11, all cells have the same load and exchange data without delay | Busy cells next to quiet ones are compared, with a delay for the common border |
| **3. Agent for slow control** | Adapts the sharing policy to the traffic, see section 13.3 | It beats the best fixed policy on traffic it was not trained on |
| **4. Bus and memory timing** | Finds delays inside a slot that average load hides | Section 9.2 is simulated for single slots |
| **5. Neural receivers** | Tests the largest unknown in the 6G cost | Their cost per block is measured on an accelerator |
| **6. Calibration on a test system** | Turns requirements into predictions | Section 9.10 is completed with measured values |

### 13.3 Where agents and learning fit

How fast a decision must be made decides which method can be used.

| Decision | Time available | Suitable method |
| :--- | :--- | :--- |
| Split of blocks, cores and memory in each slot | About 30 µs | Fixed rule, or a small trained model whose result the arbitrator checks. Language models are too slow |
| Sharing policy: 6G weight, overlap of control regions, use of beams, border with neighbors | Seconds to minutes | Learning agent in the slow control block of section 8.2 |
| Planning: pool size, rollout stage, energy | Hours to months | Optimization or planning agents, with approval by a person |

An agent should only propose settings. The hardware limits, the guaranteed shares and the last safe split of section 8.7 stay outside its control, so a bad proposal cannot cause late slots. Ericsson researchers have already studied reinforcement learning for the split between LTE and NR [[12]](#references). The simulators can serve as the training environment, with the fixed rule as the baseline.

## Reference A: specification

This section combines versions 3 and 4 of the specification. Where they differ, it uses v4 for the timing budget (section 9.3) and the trade-off analysis (section A6).

Before using the figures below:

- **They are model outputs, not field measurements.** They depend on the assumptions listed in section A4.1.
- **Power savings depend on the deployment.** The model shows lower site power for 6G. An independent study of multi-layer networks instead found that adding 6G raised power consumption by 33% [[4]](#references).

**Scope:** Real-Deployment Hardware Partitioning, Sustainability Engineering, Economic Modeling & Low-Level Interconnect Budgets *(Note: O-RAN intermediary interfaces are intentionally excluded from this baseline specification).*

### A1. Summary

**Real-world 5G hardware partitions workloads across rigid, fixed-function ASICs and general-purpose CPUs, whereas sustainable 6G deployments shift to unified, heterogeneous compute fabrics combining domain-specific tensor accelerators, DPUs, and shared GPU/CPU pools.** By moving away from siloed telecom silicon and avoiding O-RAN interface overheads, operators can deploy an evolutionary, software-defined architecture that co-hosts deterministic radio processing alongside AI inference and sensing workloads on the exact same physical servers.

Across a 5-year lifecycle, **converged 6G AI-RAN macro sites reduce energy consumption per gigabit by ~75–79% and cut 5-year Net Total Cost of Ownership (TCO) by 13.6% against RAN-only 5G ASIC sites (and 29.8% against 5G sites with separate edge AI servers).** At a 1,000-site regional scale, this architecture eliminates **8,853 metric tons of CO₂ (vs. RAN-only 5G) to 22,555 metric tons (vs. 5G with separate edge AI)** over five years while achieving sub-millisecond deterministic L1/ISAC timing via zero-copy CXL 3.0 and GPUDirect memory architectures.

### A2. Architectural Shift: 5G vs. 6G Hardware Partitioning

In commercial 5G Standalone (SA) deployments, hardware is strictly partitioned by protocol layer and traffic plane to guarantee deterministic sub-millisecond timing. In contrast, 6G (targeted for 3GPP Release 21 around 2029–2030) introduces **Integrated Sensing and Communication (ISAC)**, **FR3 upper mid-band (7–24 GHz)**, and **AI-native physical layers (AI-PHY)**. These workloads break traditional hardware silos because neural channel estimation and beamforming require massive parallel matrix multiplication rather than fixed scalar logic.

| Architectural Layer / Function | Commercial 5G SA Partitioning | Sustainable 6G Real-Deployment Partitioning | Key Sustainability & Performance Shift |
| :--- | :--- | :--- | :--- |
| **RF Front-End & Antenna** | Massive MIMO (64T64R) with dedicated GaN PAs and static analog/digital beamforming ASICs. | **Giga-MIMO (256T256R+)** with high-efficiency GaN/CMOS hybrids, integrated ISAC radar transceivers, and passive Reconfigurable Intelligent Surfaces (RIS). | RIS panels reflect signals with near-zero active power draw, reducing dense small-cell power budgets. |
| **Layer 1 (PHY Baseband)** | Fixed-function custom ASICs or inline PCIe FPGA look-aside cards dedicated strictly to LDPC/Polar coding and FFT. | **Programmable Tensor/Vector Baseband Silicon + Inline GPUs** running both deterministic DSP and neural receivers. | Eliminates stranded silicon; idle radio compute cycles during off-peak hours shift dynamically to edge AI inference. |
| **Layer 2 / Layer 3 (MAC/RLC/PDCP)** | High-core-count x86/ARM server CPUs with hardware-offloaded crypto and packet scheduling. | **SmartNICs / DPUs (Data Processing Units)** handling deterministic L2 scheduling, timing sync (PTP), and zero-copy memory routing. | Frees host CPU cores from I/O interrupts and packet polling, cutting server thermal design power (TDP). |
| **Core & User Plane (UPF)** | Centralized x86 servers or P4-programmable switches routing Connectivity Plane (CP/UP) packets. | **Converged PS, Sensing, and AI Domains** accelerated by DPUs and regional GPU clusters for digital twins and intent routing. | Anchors to the 5G Service-Based Architecture (SBA) to prevent rip-and-replace capital waste. |

### A3. Meaningful & Sustainable Network Approach

To achieve commercial viability and meet strict energy-per-bit targets, 6G hardware partitioning relies on four core sustainability pillars:

* **Dynamic Workload Multi-Tenancy (Zero Stranded Capacity):** In 5G, dedicated baseband ASICs sit at less than 15% utilization during overnight hours while still drawing baseline static power. Sustainable 6G edge nodes partition hardware using real-time hardware isolation (such as Multi-Instance GPU [MIG] or deterministic hardware queues on many-core baseband processors). During peak traffic, 80% of tensor cores execute 6G L1/ISAC processing; during off-peak troughs, 70% dynamically pivot to enterprise AI inference, local LLM serving, or digital twin rendering.
* **Domain-Specialized Programmable Silicon over Pure General-Purpose CPUs:** Running 6G terabit or FR3 Giga-MIMO signal processing purely on general-purpose x86 CPUs violates cell-site power budgets (<= 100 W to 300 W compute envelopes). Combining low-power RISC-V/ARM control cores with specialized matrix/tensor engines achieves ASIC-class energy efficiency while remaining software-upgradable across 3GPP releases.
* **DPU-Centric Data Movement (Memory & I/O Decoupling):** Moving massive IQ samples and ISAC radar point clouds across PCIe buses burns significant energy. Sustainable 6G nodes use **RDMA over Converged Ethernet (RoCEv2)** and **GPUDirect** managed by an onboard DPU, allowing radio front-end packets to land directly in accelerator HBM/SRAM memory without touching the host CPU.
* **Brownfield 5G SA Core Evolution:** Rather than deploying a parallel physical core, operators partition their existing cloud-native 5G Core infrastructure to host a dedicated **AI Domain** and **Sensing Core** alongside the existing Packet Switched (PS) domain. This preserves existing UPF and transport investments while isolating heavy AI telemetry from mission-critical session mobility.

### A4. Power and cost model

<details>
<summary>Single-site power and cost model</summary>

#### A4.1 Model Baseline Assumptions
* **Site Configuration:** 3-sector urban macro cell operating 24/7 (8,760 hours/year) over a 5-year lifecycle.
* **Facility & Energy:** Outdoor cabinet Power Usage Effectiveness (PUE) of `1.25` and baseline commercial electricity rate of `$0.16 / kWh`.
* **Capacity & Utilization:** 5G SA site averages `3.5 Gbps` effective site throughput with ~28% baseband ASIC utilization. Converged 6G FR3 Giga-MIMO site averages `12.0 Gbps` throughput with ~72% blended compute utilization (RAN + ISAC + Edge AI).
* **AI Monetization (6G):** Reclaiming idle off-peak GPU/Tensor slices yields `$650/month` (`$7,800/year`) in localized AI-as-a-Service (AIaaS) inference revenue.

#### A4.2 Five-Year Power & TCO Comparison Matrix

| Metric / Cost Component | Dedicated 5G SA (ASIC RAN-Only) | Dedicated 5G SA + Siloed Edge AI | Converged 6G AI-RAN (Giga-MIMO + RIS) | 6G vs. 5G+AI Variance |
| :--- | :--- | :--- | :--- | :--- |
| **RF / Radio Unit Power (3 Sectors)** | 2,550 W (64T64R GaN) | 2,550 W (64T64R GaN) | **1,860 W** (GaN/CMOS + RIS) | **-27.1%** |
| **Baseband / Compute Power** | 450 W (Fixed ASIC) | 1,100 W (450W ASIC + 650W AI) | **720 W** (Converged DPU/Tensor/GPU) | **-34.5%** |
| **Total Average Site IT Power** | 3,000 W | 3,650 W | **2,580 W** | **-29.3%** |
| **Annual Facility Energy (w/ 1.25 PUE)** | 32,850 kWh | 39,968 kWh | **28,251 kWh** | **-29.3%** |
| **Energy Efficiency (Watts / Gbps)** | 857.1 W/Gbps | 1,042.9 W/Gbps | **215.0 W/Gbps** | **-79.4%** |
| **Hardware & Install CapEx (5-Yr)** | $69,000 | $91,000 | **$84,000** | **-7.7%** |
| **5-Year Electricity OpEx** | $26,280 | $31,974 | **$22,601** | **-29.3%** |
| **5-Year Site Lease & Maintenance** | $90,000 | $105,000 | **$92,500** | **-11.9%** |
| **Gross 5-Year TCO** | **$185,280** | **$227,974** | **$199,101** | **-12.7%** |
| **5-Year Edge AI Revenue Offset** | $0 | $0 (Internal use only) | **-$39,000** ($650/mo AIaaS) | **+$39,000 Value** |
| **Net 5-Year TCO** | **$185,280** | **$227,974** | **$160,101** | **-29.8%** |

#### A4.3 Key Economic & Sustainability Takeaways
* **RF Power Dominance:** Power Amplifiers (PAs) and radio units account for **70%–85%** of total site energy. Converged 6G sites achieve net power reductions primarily by pairing AI-driven faster-than-symbol PA sleep modes with passive RIS panels that extend FR3 coverage without active RF power draw.
* **Avoiding Siloed Hardware Duplication:** Adding standalone edge AI servers to legacy 5G ASIC sites (`$227,974` 5-year TCO) creates severe power and space penalties. Co-hosting RAN and AI on a single DPU/Tensor/GPU node saves **$7,000 in upfront CapEx** and **1,070 W of continuous power** compared to running parallel boxes.
* **The Multi-Tenant Tipping Point:** Without AIaaS monetization, a 6G site's Gross TCO (`$199,101`) is roughly `7.5%` higher than a barebones 5G RAN-only site (`$185,280`) due to richer Giga-MIMO and accelerator hardware. Monetizing just `35%` of off-peak compute capacity shifts the 6G site to a **net savings of $25,179 per site** over five years.

</details>

<details>
<summary>1,000-site rollout and regional sensitivity</summary>

Scaling the single-site architecture across a **1,000-site regional metro network** over a 5-year deployment horizon demonstrates massive cumulative sustainability and capital efficiency gains. Carbon emissions are modeled using a standard grid emission factor of `0.385 metric tons CO₂ / MWh` (`385 g CO₂/kWh`).

#### A4.4 Cumulative 5-Year Energy, Carbon & Cash Flow (1,000 Sites)

| 1,000-Site Network Metric (5-Year Cumulative) | Dedicated 5G SA (ASIC RAN-Only) | Dedicated 5G SA + Siloed Edge AI | Converged 6G AI-RAN (Giga-MIMO + RIS) | 6G Net Advantage (vs. 5G+AI) |
| :--- | :--- | :--- | :--- | :--- |
| **Total Network Capacity Delivered** | 3.50 Tbps | 3.50 Tbps (+Edge AI) | **12.00 Tbps (+ISAC & AI)** | **+242.9% Throughput** |
| **5-Year Total Facility Energy** | 164,250 MWh | 199,840 MWh | **141,255 MWh** | **-58,585 MWh Saved** |
| **5-Year Carbon Footprint (Metric Tons CO₂)** | 63,236 tCO₂ | 76,938 tCO₂ | **54,383 tCO₂** | **-22,555 tCO₂ Abated** |
| **Year 1 Outflow before AI revenue** | $92.26M | $118.39M | **$107.02M** | **-$11.37M** |
| **Year 1 Outflow (CapEx + Yr1 Net OpEx)** | $92.26M | $118.39M | **$99.22M** | **-$19.17M Yr1 Outflow** |
| **Annual Steady-State Net OpEx (Yrs 2–5)** | $23.26M / yr | $27.39M / yr | **$15.22M / yr** | **-$12.17M / yr Savings** |
| **5-Year Gross Expenditure** | $185.28M | $227.97M | **$199.10M** | **-$28.87M Savings** |
| **5-Year AIaaS Revenue** | $0.00M | $0.00M | **$39.00M** | **+$39.00M Revenue** |
| **Cumulative 5-Year Net Cash Outflow** | **$185.28M** | **$227.97M** | **$160.10M** | **-$67.87M Net Savings** |

*Note: Compared against the Dedicated 5G RAN-Only baseline, the 1,000-site Converged 6G rollout saves **22,995 MWh** of electricity, abates **8,853 metric tons of CO₂**, and reduces 5-year net cash outflow by **$25.18M** while delivering 3.4x higher network capacity.*

#### A4.5 Regional Market TCO Sensitivity (Per-Site 5-Year Net TCO)

Because electricity tariffs and outdoor cooling efficiency (PUE) vary globally, the table below models per-site 5-year Net TCO across three distinct regional profiles. Site power, CapEx, lease and maintenance, and AIaaS revenue are held at the section A4 baseline values:

| Regional Market Archetype | Grid Tariff & PUE | Dedicated 5G SA (RAN-Only) | Dedicated 5G SA + Siloed AI | Converged 6G AI-RAN | 6G Net Savings vs. 5G+AI |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Nordic / Hydro-Powered Grid** *(e.g., Sweden, Norway — low tariff, free-air cooling)* | $0.08 / kWh, PUE `1.15` | $171,089 | $210,708 | **$147,896** | **-$62,812 (-29.8%)** |
| **North America Urban Baseline** *(Standard commercial tariff, active cabinet cooling)* | $0.16 / kWh, PUE `1.25` | $185,280 | $227,974 | **$160,101** | **-$67,873 (-29.8%)** |
| **High-Tariff Europe / Dense APAC** *(e.g., Germany, UK, Japan — high energy & AIaaS demand)* | $0.32 / kWh, PUE `1.35` | $215,765 | $265,064 | **$186,318** | **-$78,746 (-29.7%)** |

</details>

### A5. Memory and bus limits

In 6G FR3 systems operating with wide channel bandwidths (`400 MHz` to `800 MHz`) and short Transmission Time Intervals (`TTI = 125 µs` to `250 µs` at 60/120 kHz subcarrier spacing), moving raw baseband IQ samples and monostatic ISAC radar echoes through traditional OS kernel stacks causes fatal deadline misses.

To guarantee deterministic sub-millisecond execution without O-RAN fronthaul overhead, the Far-Edge Converged Node enforces a strict hardware-timed pipeline over **PCIe Gen6 (64 GT/s, ~256 GB/s bidirectional x16)** and **Compute Express Link (CXL 3.0)** cache-coherent memory pooling.

* **Sustained Fronthaul Bandwidth:** A 3-sector 256T256R Giga-MIMO site using compressed frequency-domain IQ streams requires `~145 Gbps` (`~18.1 GB/s`) sustained ingress/egress bandwidth. PCIe Gen6 x16 (`256 GB/s` duplex) operates at `< 8%` link saturation, preventing bus contention with background Edge AI weight loading.
* **Hardware QoS & Thermal Preemption:** Partition A (L1 RAN + ISAC) is assigned **Virtual Channel 0 (VC0 - Isochronous High Priority)** on PCIe Gen6/CXL 3.0 links and dedicated HBM3e memory controllers. Partition B (Multi-Tenant Edge AI) runs on best-effort **VC1** queues and is subject to sub-microsecond hardware clock gating if junction temperatures approach thermal limits.

### A6. Operational Trade-Offs & Deployment Analysis

Deploying the converged 6G AI-RAN architecture trades higher upfront silicon complexity and tighter edge thermal envelopes for a **3.4x capacity boost**, **29.3% lower site power draw** vs. 5G+AI, and **software-defined operational agility**. Engineering teams must govern six primary trade-off dimensions using hardware-enforced mitigations:

| Trade-Off Dimension | Architectural Gain | Operational / Engineering Risk | Hardware & Software Mitigation Strategy |
| :--- | :--- | :--- | :--- |
| **Capacity vs. Multi-Tenant Contention** | **3.4x site throughput** (12.0 vs. 3.5 Gbps) + ISAC sensing while lifting utilization from ~28% to ~72%. | Sudden cellular traffic bursts collide with active Enterprise AI inference, causing L1 slot misses or frame drops. | Enforce **non-preemptible hardware slicing** (MIG / dedicated tensor queues) that instantly evicts Partition B (AI) within <5 μs when Partition A (RAN) demand spikes. |
| **Memory Bandwidth vs. Upfront CapEx** | Eliminates PCIe/DDR5 bottlenecks for 400G/800G IQ streams and neural receivers via HBM3e and CXL 3.0. | Higher per-node hardware CapEx ($84k vs. $69k for barebones 5G ASIC) delays payback if AIaaS uptake is slow. | Size HBM3e strictly to active L1/ISAC working sets (32–48 GB) and monetize just 35% of off-peak cycles ($650/mo) to break even in **Year 1.9**. |
| **Compute Wattage vs. Total Site Power** | Cuts total site IT power by **29.3%** (2,580 W vs. 3,650 W 5G+AI) and energy/bit by **79.4%** (215.0 W/Gbps). | Baseband compute node rises from 450 W to 720 W, creating thermal hotspots inside outdoor edge cabinets (PUE 1.35+ regions). | Implement **closed-loop thermal power capping** on the RISC-V/ARM governor: when cabinet intake exceeds 45°C, throttle Partition B (AI) clocks first while locking Partition A (RAN) TDP. |
| **Active RF vs. Passive RIS Coverage** | Extends FR3 (7–24 GHz) cell-edge coverage at near-zero active wattage, lowering radio unit draw by **27.1%** (1,860 W). | Passive RIS panels deliver lower beamforming gain than active transceivers and require precise beam-tracking sync. | Deploy semi-passive RIS controllers fed by low-rate out-of-band control channels from the DPU MAC scheduler to synchronize beam states with active Giga-MIMO tracking. |
| **Consolidated Footprint vs. Blast Radius** | Removes separate edge AI servers, cutting cabinet lease/maintenance by **11.9%** and avoiding tower climbs for 6G upgrades. | Hosting RAN, ISAC, and third-party AI on one physical server expands the failure and cybersecurity blast radius. | Isolate RAN and AI domains via **IOMMU / SR-IOV hardware memory protection**, separate DPU cryptographic roots of trust, and automated neighboring-cell failover upon node fault. |
| **Orchestration Agility vs. Determinism** | Enables seamless software-defined migration from 5G NR to 6G FR3 waveforms across 3GPP releases. | Complex sub-millisecond timing (73.2 μs round-trip) increases software integration and lifecycle testing overhead. | Lock L1/L2 deterministic pipelines into validated **immutable real-time containers** pinned to VC0/HBM partitions, decoupling 3GPP firmware updates from rapid AI model CI/CD pipelines. |

Three further points apply during rollout:

* **Thermal and Power Density at the Edge:** Placing Giga-MIMO baseband and edge AI GPUs together raises the heat per cabinet (2.58 kW of IT load). Power capping in hardware must give the L1 radio slices priority over AI inference, so that thermal throttling never causes radio frame drops.
* **Memory Bandwidth vs. Compute FLOPS:** 6G AI-PHY algorithms and ISAC radar processing are heavily memory-bandwidth bound rather than compute bound. Selecting accelerators with integrated High Bandwidth Memory (`HBM3e`, `> 3 TB/s`) and Coherent `CXL 3.0` memory pooling delivers superior performance-per-watt compared to scaling discrete CPU/GPU cards over standard DDR5/PCIe lanes.
* **Brownfield Coexistence (Dynamic Spectrum & Hardware Sharing):** During early 6G rollouts, the same edge hardware must simultaneously process legacy 5G NR carriers and new 6G FR3 carriers. Software-defined tensor baseband processors allow operators to shift compute partitions between 5G and 6G waveforms via firmware updates as user device penetration grows, avoiding costly tower climbs and hardware swaps.

## Reference B: accelerators

Running 5G, 6G and AI on one compute pool makes the accelerator a central design decision. NVIDIA, for example, says its AI Aerial platform can allocate 5G and AI workloads dynamically on the same GPU and move to 6G through a software upgrade [[5]](#references). These are vendor claims.

The rest of this section comes from an earlier NVIDIA and Huawei comparison (December 2026), which looks at data-centre accelerators. These chips exceed the 100–300 W cell-site compute envelope given in the specification, so the comparison is more relevant to regional or central sites than to the cell site.

In short, the comparison finds that NVIDIA leads by 3 to 4 years on individual chips: compute density, memory bandwidth, energy efficiency and software maturity. Huawei, limited by U.S. export controls on advanced lithography, reaches similar or higher total compute per system by linking many more chips with optical interconnects, at the cost of much higher power use.

<details>
<summary>Full NVIDIA and Huawei comparison: chips, systems, strengths and outlook</summary>

#### Chip specifications

| Specification | Huawei Ascend 910C (2025 dual-die flagship) | Huawei Ascend 950 (2026 PR / DT series) | NVIDIA H100 / H200 (Hopper) | NVIDIA B200 / B300 (Blackwell / Ultra) |
| :--- | :--- | :--- | :--- | :--- |
| **Process node** | Domestic 7nm-class (SMIC) | Domestic 7nm-class (SMIC) | TSMC 4nm (4N) | TSMC 4nm (4NP dual-die) |
| **BF16 / FP16 compute** | ~750–780 TFLOPS (~76–79% of H100) | ~500–1,000 TFLOPS (variant dependent) | 989 TFLOPS (dense) | 2,250–2,500 TFLOPS |
| **FP8 / FP4 throughput** | No native FP8/FP4 hardware support | 1,000 TFLOPS (FP8)<br>2,000 TFLOPS (FP4) | 1,979 TFLOPS (FP8)<br>No native FP4 | 4,500–5,000 TFLOPS (FP8)<br>9,000–15,000 TFLOPS (FP4) |
| **Memory capacity** | 128 GB HBM2e / HBM3 | 112–128 GB HiBL 1.0 (PR)<br>144 GB HiZQ 2.0 (DT) | 80 GB HBM3 (H100)<br>141 GB HBM3e (H200) | 180–192 GB HBM3e (B200)<br>288 GB HBM3e (B300) |
| **Memory bandwidth** | 3.2 TB/s | 1.4–1.6 TB/s (950PR)<br>4.0 TB/s (950DT) | 3.35 TB/s (H100)<br>4.80 TB/s (H200) | 8.0 TB/s |
| **Chip interconnect** | UnifiedBus (~350 GB/s) | UnifiedBus 2.0 (up to 2 TB/s) | NVLink 4 (900 GB/s) | NVLink 5 (1.8 TB/s) |
| **Thermal design power (TDP)** | ~600 W | ~900 W (950PR) | 700 W (SXM) | 1,000–1,400 W |
| **Energy efficiency (BF16)** | ~0.80 W per TFLOP | ~1.80 W per TFLOP | ~0.71 W per TFLOP | ~0.44–0.56 W per TFLOP |

#### Rack and SuperNode systems

| System metric | Huawei CloudMatrix 384 / Atlas 950 SuperPoD | NVIDIA GB200 / GB300 NVL72 |
| :--- | :--- | :--- |
| **Accelerators per domain** | 384 Ascend 910C chips (CloudMatrix 384)<br>1,024 to 8,192+ chips (Atlas 950/960 SuperPoDs) | 72 Blackwell GPUs + 36 Grace CPUs in one NVLink domain |
| **Physical footprint** | 16 racks (CloudMatrix 384), up to 160 cabinets for full SuperPoDs | 1 liquid-cooled rack |
| **Total compute** | ~300 PFLOPS (dense BF16, CloudMatrix 384), 1.7× GB200 NVL72 | ~180 PFLOPS (dense BF16, GB200 NVL72)<br>Up to 1,080 PFLOPS FP4 (GB300 NVL72) |
| **Total pooled memory** | ~49 TB HBM (CloudMatrix 384), 3.6× GB200 NVL72 | 13.8 TB HBM3e (GB200 NVL72)<br>Up to 20.7 TB HBM3e (GB300 NVL72) |
| **Total power draw** | ~559 kW (CloudMatrix 384), nearly 3.9× NVL72 | ~120–145 kW per NVL72 rack |
| **Power efficiency (BF16)** | ~1.87 W per TFLOP, including networking and CPUs | ~0.81 W per TFLOP, ~2.3× more efficient |

#### Where each company leads

**NVIDIA**

- **Speed per chip:** Blackwell delivers about 3× the BF16 compute of the Ascend 910C and up to 7× the low-precision throughput of the Ascend 950. FP8 and FP4 are supported natively.
- **Memory bandwidth:** memory feeds the compute cores 2× to 5× faster than on Ascend chips, which avoids stalls in memory-bound AI workloads. Up to 22 TB/s is planned for Rubin with HBM4.
- **Power and density:** better efficiency lowers total cost of ownership where grid capacity, floor space or cooling is limited.
- **Software:** CUDA, cuDNN, TensorRT-LLM and NCCL have had nearly two decades of optimization and work with almost all AI frameworks.
- **Supply:** an estimated ~6 million accelerators in 2026 against ~1.5 million for Huawei, or roughly 25× the newly shipped compute capacity.

**Huawei**

- **Scale-up size:** the optical UnifiedBus links 384 chips in CloudMatrix 384, and up to 8,192 in Atlas SuperPoDs, as one flat, low-latency, all-to-all network. A single NVLink domain is limited to 72–144 GPUs.
- **Pooled memory:** the larger shared HBM pool suits very large Mixture-of-Experts (MoE) models and long-context KV-cache inference.
- **Availability in China:** U.S. export controls block Blackwell chips from China, and Beijing restricts domestic firms from relying on approved H200 imports. Huawei offers a domestic, state-subsidized supply.
- **Low-cost power:** China's abundant, subsidized grid capacity offsets the higher power draw.

#### Outlook for 2026–2028

- **NVIDIA** is moving to the Rubin architecture (HBM4, NVLink 6) and aims to widen its single-chip lead from 7× to over 15×.
- **Huawei** is limited more by domestic HBM production than by logic wafer capacity. It is focusing on 3D die-stacking, its own memory standards (HiBL / HiZQ), optical interconnects and its CANN software stack, which already powers models such as DeepSeek, Qwen and Baichuan in China.

The comparison draws on manufacturer disclosures and independent analyses (Epoch AI, SemiAnalysis, OS Power and Spheron Network, 2025–2026). FLOPS figures are theoretical dense matrix throughput unless noted.

</details>

## Reference C: standards timeline

3GPP Release 20 covers the 6G studies, and Release 21 will be the first normative 6G release [[6]](#references).

| Milestone [[9]](#references) | Date |
| :--- | :--- |
| Study of the 6G radio interface starts | June 2025 |
| Study of 6G scenarios and requirements approved | June 2026 |
| Normative radio work starts | March 2027 |
| Study of the 6G radio interface due | June 2027 |
| Release 21: package approval and Stage 1 freeze | March 2027 |
| Release 21: Stage 2 freeze | June 2028 |
| Release 21: Stage 3 freeze | December 2028 |
| Release 21: ASN.1 / OpenAPI freeze | March 2029 |

Until then, the 6G hardware described here is a target design rather than a standardised product.

## Reference D: abbreviations

| Term | Meaning |
| :--- | :--- |
| **AMF** | Access and Mobility Management Function, in the 5G core |
| **AMX** | Advanced Matrix Extensions, matrix instructions of Intel CPUs |
| **BBU** | Baseband Unit |
| **BLER** | Block error rate |
| **CA** | Carrier Aggregation, one device uses several carriers of the same RAT |
| **CCE** | Control channel element, the unit of control messages |
| **CM** | Common memory, shared by the DSP cores |
| **CORESET** | Control resource set, the region that carries control messages |
| **CPRI** | Common Public Radio Interface, link between radio and baseband |
| **CSI** | Channel state information |
| **CU** | Central Unit, runs the upper protocol layers |
| **CXL** | Compute Express Link, a coherent link between processors and memory |
| **DFE** | Digital front end in the radio unit |
| **DPU** | Data processing unit, a network card with its own processors |
| **DSP** | Digital signal processor |
| **DSS** | Dynamic spectrum sharing between LTE and 5G |
| **DU** | Distributed unit, the baseband part of the RAN |
| **eCPRI** | Enhanced CPRI, the packet-based version |
| **EM** | External memory |
| **EMCA** | Ericsson many-core architecture |
| **FDD, TDD** | Frequency and time division duplex |
| **FEC** | Forward error correction |
| **FR1, FR2, FR3** | Frequency ranges: below 7.125 GHz, millimeter wave, and 7 to 24 GHz (FR3 is an informal name) |
| **gNB** | 5G base station |
| **GNSS** | Global Navigation Satellite System, used as a time source |
| **HARQ** | Hybrid automatic repeat request: failed blocks are sent again and combined |
| **HBM** | High-bandwidth memory |
| **IQ** | In-phase and quadrature samples of the radio signal |
| **ISAC** | Integrated sensing and communication |
| **LDM** | Local data memory of one DSP core |
| **LDPC** | Low-density parity-check code, used for data channels |
| **MAC, RLC, PDCP, RRC** | Protocol layers above the physical layer |
| **MIG** | Multi-Instance GPU, hardware partitioning of a GPU |
| **MMSE** | Minimum mean square error, a common equalizer type |
| **MRSS** | Multi-RAT spectrum sharing between 5G and 6G |
| **NR** | New Radio, the 5G radio interface |
| **PDCCH** | Physical downlink control channel |
| **PTP** | Precision Time Protocol (IEEE 1588) |
| **PUE** | Power usage effectiveness: total facility power divided by IT power |
| **QAT** | QuickAssist Technology, Intel's encryption accelerator |
| **RAN** | Radio access network |
| **RAT** | Radio access technology, such as LTE, 5G or 6G |
| **RB** | Resource block, 12 subcarriers. Called "block" in this document |
| **RDMA, RoCE** | Remote direct memory access, and its version over Ethernet |
| **RIS** | Reconfigurable intelligent surface |
| **RRM** | Radio resource management |
| **RU** | Radio unit |
| **SCS** | Subcarrier spacing |
| **SDAP** | Service Data Adaptation Protocol |
| **SMF** | Session Management Function, in the 5G core |
| **SoC** | System-on-chip |
| **SSB** | Synchronization signal block |
| **SyncE** | Synchronous Ethernet |
| **TCO** | Total cost of ownership |
| **TTI** | Transmission time interval |
| **UPF** | User plane function of the core network |
| **vRAN** | Virtualized RAN, RAN software on standard servers |
| **XR** | Extended reality |

## Documents in this repository

```text
README.md         this document
docs/             the PDF version, and the diagrams in docs/images/
sim/              the four simulators
sim/models/       radio models that the simulators share
cpp/              the arbitrator in C++
tests/            tests, one file per simulator and model, and one for the C++ version
tools/            scripts that build the PDF, and compare and time the C++ version
```

| File | Contents |
| :--- | :--- |
| [README.md](./README.md) | This document |
| [docs/5G_vs_6G_Hardware_Partitioning_Deployment.pdf](./docs/5G_vs_6G_Hardware_Partitioning_Deployment.pdf) | The same content as one PDF, with table of contents, bookmarks and page numbers |
| [docs/images/overview.svg](./docs/images/overview.svg) | Overview image at the top of this page |
| [docs/images/gnb-hardware.svg](./docs/images/gnb-hardware.svg) | Diagram of the complete base station hardware |
| [docs/images/vendor-platforms.svg](./docs/images/vendor-platforms.svg) | Diagram of five vendor platforms |
| [docs/images/l1-distribution.svg](./docs/images/l1-distribution.svg) | Diagram of Layer 1 between 5G and 6G |
| [docs/images/design-flow.svg](./docs/images/design-flow.svg) | Diagram of the design flow |
| [docs/images/mrss-arbitrator-design.svg](./docs/images/mrss-arbitrator-design.svg) | Diagram of the arbitrator design |
| [docs/images/rrm-sharing-5g-6g.svg](./docs/images/rrm-sharing-5g-6g.svg) | Diagram of RRM sharing between the schedulers |
| [sim/mrss_sim.py](./sim/mrss_sim.py) | Slot-by-slot simulator |
| [sim/multi_carrier.py](./sim/multi_carrier.py) | Simulator for several carriers with different slot lengths, with or without TDD |
| [sim/multi_cell.py](./sim/multi_cell.py) | Simulator for seven neighbor cells with their own arbitrators |
| [sim/edge_ai.py](./sim/edge_ai.py) | Simulator for sensing and edge AI on the radio's cores |
| [sim/models/uplink_power.py](./sim/models/uplink_power.py) | Uplink power model, used by both simulators |
| [sim/models/beams.py](./sim/models/beams.py) | Beam model, used by both simulators |
| [sim/models/neighbors.py](./sim/models/neighbors.py) | Interference from neighbor cells, used by all simulators |
| [sim/models/control.py](./sim/models/control.py) | Control regions, used by both simulators |
| [tests/test_mrss_sim.py](./tests/test_mrss_sim.py), [tests/test_multi_carrier.py](./tests/test_multi_carrier.py), [tests/test_uplink_power.py](./tests/test_uplink_power.py), [tests/test_beams.py](./tests/test_beams.py), [tests/test_neighbors.py](./tests/test_neighbors.py), [tests/test_control.py](./tests/test_control.py), [tests/test_multi_cell.py](./tests/test_multi_cell.py), [tests/test_edge_ai.py](./tests/test_edge_ai.py), [tests/test_wide.py](./tests/test_wide.py), [tests/test_combinations.py](./tests/test_combinations.py) | Tests for the simulators |
| [cpp/arbitrator.hpp](./cpp/arbitrator.hpp), [cpp/arbitrator.cpp](./cpp/arbitrator.cpp) | The arbitrator in C++ |
| [cpp/main.cpp](./cpp/main.cpp) | Program that repeats or times decisions |
| [tests/test_cpp_arbitrator.py](./tests/test_cpp_arbitrator.py) | Tests that compare the C++ version with Python |
| [tools/l1_distribution.py](./tools/l1_distribution.py), [tests/test_l1_distribution.py](./tests/test_l1_distribution.py) | Layer 1 work of 5G and 6G, without and with Carrier Aggregation, and its tests |
| [tools/cpp_arbitrator.py](./tools/cpp_arbitrator.py) | Builds, compares and times the C++ version |
| [.github/workflows/tests.yml](./.github/workflows/tests.yml) | Continuous integration: GitHub compiles everything and runs all tests on each push to `main` and each pull request |
| [pyproject.toml](./pyproject.toml), [.vscode/tasks.json](./.vscode/tasks.json) | Settings for editors: where the modules are, how to build and test |
| [tools/build_pdf.py](./tools/build_pdf.py) | Builds the PDF from this README |

**Update the PDF** after every change to this README. This needs Google Chrome, Chromium or Edge, and an internet connection for the diagrams:

```bash
python3 -m venv .venv
.venv/bin/pip install --only-binary :all: markdown pymupdf
.venv/bin/python tools/build_pdf.py
```

The PDF replaces three earlier documents: specification v3, specification v4 and the NVIDIA and Huawei comparison. Their content is now in section 9.3 and References A and B. The original pages remain in the Git history.

## References

1. X. Lin, [A 3GPP Perspective on Spectrum Sharing for 5G-to-6G Migration: From LTE-NR DSS Lessons to MRSS Design](https://arxiv.org/abs/2604.26853), arXiv, 2026.
2. S. Lee et al., [Extreme-MIMO Field Trials in 7 GHz Band: Unlocking the Potential of New Spectrum for 6G](https://arxiv.org/abs/2603.21632), arXiv, 2026.
3. C.-L. I et al., [Intelligence as a Founding Principle: The O-RAN Architecture for Artificial Intelligence and Its Reference Implementations](https://arxiv.org/abs/2611.28282), arXiv, 2026.
4. D. López-Pérez et al., [Capacity and Power Consumption of Multi-Layer 6G Networks Using the Upper Mid-Band](https://arxiv.org/abs/2411.09660), arXiv, 2024.
5. NVIDIA, [AI-RAN: 5G and 6G Solutions](https://www.nvidia.com/en-us/industries/telecommunications/ai-ran/).
6. 3GPP, [Release 21](https://www.3gpp.org/specifications-technologies/releases/release-21).
7. Light Reading, [6G is shaping up to be a big multivendor letdown](https://www.lightreading.com/6g/6g-is-shaping-up-to-be-a-big-multivendor-letdown), 2026.
8. 3GPP, [TS 38.104: NR Base Station radio transmission and reception](https://www.3gpp.org/ftp/Specs/PDF/2026-09/Rel-19/38_series/38104-j60.pdf), Release 19, section 5.3.2.
9. N. H. Tu et al., [6G as It Is Actually Being Built: Insights from Early 3GPP Standardization](https://arxiv.org/abs/2610.05694), arXiv, 2026.
10. Ericsson, [Multi-RAT spectrum sharing and 5G–6G migration](https://www.ericsson.com/en/blog/2026/4/5g-6g-spectrum-sharing-mrss), 2026.
11. Ericsson, [6G RAN architecture in 3GPP, an evolution of 5G](https://www.ericsson.com/en/blog/2026/12/inside-the-6g-ran-architecture-what-carries-over-from-5g-and-whats-new), 2026.
12. U. Challita and D. Sandberg, [Deep Reinforcement Learning for Dynamic Spectrum Sharing of LTE and NR](https://arxiv.org/abs/2102.11176), arXiv, 2021.
13. D. Fahlborg, [Measuring one-way Packet Delay in a Radio Network](https://liu.diva-portal.org/smash/get/diva2:1218215/FULLTEXT01.pdf), Master's thesis, Linköping University, 2018.
14. J. Joy, [Evaluating Temporal Decoupling in a Virtual Platform](https://www.diva-portal.org/smash/get/diva2:1530379/FULLTEXT01.pdf), Master's thesis, KTH.
15. The Mobile Network, [Operators back 5G - 6G spectrum sharing, but call for more work](https://the-mobile-network.com/2026/09/operators-back-5g-6g-spectrum-sharing-but-call-for-more-work/), 2026.
16. Computerworld, [MWC: When it comes to 6G, Apple is a leader, not a follower](https://www.computerworld.com/article/4137355/mwc-when-it-comes-to-6g-apple-is-a-leader-not-a-follower.html), 2026.
17. G. Daniels, [Asia-Pacific tables a golden band for 6G](https://6gfutures.substack.com/p/asia-pacific-tables-a-golden-band), 6G Futures, 2026.
18. J. P. Tomás, [Samsung, KT validate 7 GHz 6G in field trial](https://rcrwireless.com/20260223/carriers/samsung-kt-6g), RCR Wireless, 2026.
19. 3GPP, [TR 38.901: Study on channel model for frequencies from 0.5 to 100 GHz](https://www.3gpp.org/ftp/specs/PDF/2026-09/Rel-19/38_series/38901-j50.pdf).
20. 3GPP, [TS 38.101-1: User Equipment radio transmission and reception, Range 1](https://www.etsi.org/deliver/etsi_ts/138100_138199/13810101/16.21.00_60/ts_13810101v162100p.pdf).
21. Ericsson, [RAN Compute](https://ericsson.com/en/portfolio/networks/ericsson-radio-system/ran-compute).
22. Ericsson, [Next-generation Ericsson RAN Compute breaks ground in network processing power](https://www.ericsson.com/en/press-releases/2023/11/next-generation-ericsson-ran-compute-breaks-ground-in-network-processing-power), 2023.
23. Nokia, [Next-generation AirScale 5G portfolio powered by ReefShark technology](https://nokia.com/about-us/news/releases/2021/06/24/nokia-launches-next-generation-airscale-5g-portfolio-powered-by-reefshark-technology), 2021.
24. Nokia, [Ultra-performance AirScale baseband](https://www.nokia.com/about-us/news/releases/2023/06/21/nokia-launches-ultra-performance-airscale-baseband-and-brings-the-power-of-artificial-intelligence-to-mobile-networks/), 2023.
25. IEEE ComSoc Technology Blog, [Analysis: Nokia's new AI-RAN platform and standalone AI-RAN node with NVIDIA GPUs](https://techblog.comsoc.org/2026/07/15/analysis-nokias-new-ai-ran-platform-and-standalone-ai-ran-node-with-nvidia-gpus/), 2026.
26. Huawei, [DBS5900 Distributed Base Stations](https://support.huawei.com/en/products/wireless/base-station/dbs5900).
27. NVIDIA, [Aerial CUDA-Accelerated RAN: overview](https://docs.nvidia.com/aerial/cuda-accelerated-ran/latest/overview.html).
28. Intel, [Xeon 6 SoC: platform and performance advantages to accelerate vRAN deployments](https://cdrdv2-public.intel.com/846187/Intel-Xeon-6-SoC-P-cores-vRAN-Brief.pdf).
29. Samsung, [Virtualized RAN milestone for AI-native, 6G-ready networks](https://www.samsung.com/global/business/networks/insights/press-release/0203-samsung-achieves-another-industry-first-virtualized-ran-milestone-accelerating-ai-native-6g-ready-networks), 2026.
30. 3GPP, TS 38.300: NR overall description, section 6.7, [Carrier Aggregation](https://whatthespec.net/sos/spec/nr-38300/6.7), copy of version 19.3.0.
31. NGMN, [6G Architecture and Migration Options: An Operator View](https://www.ngmn.org/wp-content/uploads/2606_NGMN_6G_Architecture-and-Migration-Options-An-Operator-View_V1.0.pdf), 2026.
32. Light Reading, [6G talks raise more questions about 5G migration options](https://www.lightreading.com/6g/6g-talks-raise-more-questions-about-5g-migration), 2026.

## License

See [LICENSE](./LICENSE).

## Conclusion

**The question:** how should the hardware of a real site be divided when 5G and 6G both run on it?

**The answer:** share the hardware of the carrier that both systems use, and divide it again in every slot. Give the new 6G band its own radio and, at first, its own cores. Keep a guaranteed share for each system, and move from a fixed to a dynamic split only after tests on the target hardware.

| Part of the site | Recommended split | Main reason |
| :--- | :--- | :--- |
| **Mid-band radio** | Shared by 5G and 6G | Both use the same 100 MHz carrier, so no second radio is needed |
| **DSP cores for the shared carrier** | One pool of 11 cores per sector, divided in every slot | Separate hardware needs 10 + 10 cores for the same work |
| **Common memory** | One memory, with separate banks for 5G and 6G | Neither system can overwrite the data of the other. Waiting times on the common bus are still open |
| **FFT and decoding** | Fixed hardware | The FFT alone needs about 19 times the compute rate of the receiver stage |
| **Channel estimation and equalization** | Software on DSP cores | 6G methods are not final and can still change |
| **New 6G band** | Own radio and 37 cores per sector | A common pool saves about 5 of 48 cores, but only if a core changes its program in about 2 µs |
| **Decision in every slot** | One arbitrator for blocks, cores and memory | A decision takes at most about 2.5 µs in C++, and 30 µs are available |
| **6G carrier of 200 MHz** | 5G shares 100 MHz of it, and one pool of 20 cores per sector serves both | A 5G carrier below 7 GHz ends at 100 MHz. The wider carrier needs more cores, or its capacity stays unused |
| **Carrier Aggregation for 6G** | Turn it on when the mid-band is full | 5G goes from overload to about 5 ms without extra cores, if the new band has room |
| **Neighbor cells** | Each cell chooses its own split first | A common split helps only with similar traffic and good receivers |

**What it means for a rollout**

1. **The first 6G users need little hardware:** 33 cores per site instead of 60 with separate hardware.
2. **Later, the new band decides the size of the site:** 144 cores instead of 171. Sharing then saves 16%.
3. **The shared carrier needs no new hardware** while its 6G part grows from 10% to 90%. Only the split moves.

**When this answer does not hold**

- The 5G baseband cannot run 6G, or the two systems come from different vendors. Then use separate hardware ([section 7.5](#75-from-partition-to-real-deployment)).
- Moving a core between 5G and 6G takes too long. In the hardest TDD case on one carrier, the limit is about 10 µs.
- 6G needs much more computing per block than assumed. This is the largest unknown.

**How complete is this work?**

| Topic | State | What is missing |
| :--- | :--- | :--- |
| Split of blocks, cores and memory, with TDD, uplink, beams, neighbor cells and control regions | **Simulated**, every table can be repeated | Measured values from real hardware |
| Arbitrator | **Designed, simulated and timed in C++** | Test on a real-time baseband |
| Carrier Aggregation of the two 6G carriers | **Calculated and simulated** in downlink | Uplink, and the final 6G rules |
| 6G carrier of 200 MHz that 5G shares in part | **Simulated** | The final 6G rules, and radio units for this width |
| Sensing and edge AI on the radio's cores | **Calculated and simulated** | Memory and bus delays, and measurements on an accelerator |
| Hardware or software for each function | **Calculated** | Simulation inside a slot |
| Rollout steps and vendor comparison | **Described** from public information | Trial on a real site |
| Power and cost ([Reference A](#reference-a-specification)) | **Taken from a separate specification** | Link to the simulators, and measurements |

The main question is therefore answered by a model, not proven on a real network. Some parts can still be improved here, such as the delays of memory and buses inside a slot ([section 13.2](#132-roadmap)). Proof needs a finished 6G standard and measurements on real hardware.

**Do not mix the two kinds of numbers.** Core, memory and latency results come from the calculations and simulators here. Power and cost come from the specification in Reference A and include sales of AI capacity. Without these sales, its 6G site costs about 7.5% more over five years than a site with 5G only.
