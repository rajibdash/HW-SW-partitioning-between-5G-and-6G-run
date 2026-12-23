# Hardware partitioning between 5G Vs 6G run on real deployment

## Contents

- [Overview](#overview)
- [MRSS Arbitrator](#mrss-arbitrator)
  - [Multi-vendor split](#multi-vendor-split)
- [Architectural trade-offs](#architectural-trade-offs)
  - [DU / baseband](#du--baseband)
  - [Radio unit and RF front end](#radio-unit-and-rf-front-end)
  - [Software–hardware co-design](#softwarehardware-co-design)
  - [Memory partitioning](#memory-partitioning)
- [Full specification](#full-specification)
  - [Executive Summary](#executive-summary)
  - [1. Architectural Shift: 5G vs. 6G Hardware Partitioning](#1-architectural-shift-5g-vs-6g-hardware-partitioning)
  - [2. Meaningful & Sustainable Network Approach](#2-meaningful--sustainable-network-approach)
  - [3. End-to-End Real-Deployment Hardware Architecture Diagram](#3-end-to-end-real-deployment-hardware-architecture-diagram)
  - [4. Quantitative Power & TCO Comparison Model (Single Macro Site)](#4-quantitative-power--tco-comparison-model-single-macro-site)
  - [5. 1,000-Site Regional Rollout Projection & Sensitivity Analysis](#5-1000-site-regional-rollout-projection--sensitivity-analysis)
  - [6. Low-Level Memory & PCIe/CXL Bus Timing Budget (Sub-Millisecond L1/ISAC)](#6-low-level-memory--pciecxl-bus-timing-budget-sub-millisecond-l1isac)
  - [7. Operational Trade-Offs & Deployment Analysis](#7-operational-trade-offs--deployment-analysis)
- [Accelerator choice](#accelerator-choice)
  - [Chip specifications](#chip-specifications)
  - [Rack and SuperNode systems](#rack-and-supernode-systems)
  - [Where each company leads](#where-each-company-leads)
  - [Outlook for 2026–2028](#outlook-for-20262028)
- [Standards timeline](#standards-timeline)
- [Documents in this repository](#documents-in-this-repository)
- [References](#references)

## Overview

When deploying Multi-RAT Spectrum Sharing (MRSS) on 6G-capable RAN hardware at site, __hardware partitioning__ between 5G and 
6G splits physical compute and radio resources across shared baseband and radio units. Instead of requiring separate physical 
networks, modern RAN architectures partition resources dynamically across three primary layers.

## MRSS Arbitrator

The anchor __MRSS Arbitrator__ which can split radio resources between 5G and 6G which sits in 6G RAN SW.

3GPP is considering MRSS as a key mechanism for 5G-6G coexistence, mainly because spectrum below 7 GHz is scarce. Experience with 4G/5G dynamic spectrum sharing (DSS) showed that sharing has a cost: signalling overhead, control-channel bottlenecks and neighbour-cell interference. The open question for MRSS is therefore how efficiently the two technologies can coexist, more than whether they can [[1]](#references).

### Multi-vendor split

A multi-vendor split means that the 5G and 6G systems sharing the spectrum come from different vendors. This is harder than a single-vendor setup because the arbitrator has to divide resources between two separate schedulers. Those schedulers need a common view of which resources can be shared and which are reserved, and they need to coordinate on a millisecond timescale [[1]](#references).

| Option | How it works | Main consequence |
| :--- | :--- | :--- |
| **Single-vendor MRSS** | One vendor supplies both the 5G and 6G baseband, so coordination stays inside its software | Closest integration, but can tie the operator to its 5G vendor |
| **Inter-vendor MRSS** | 5G and 6G basebands from different vendors share the same spectrum, and possibly the same radio unit | Needs a new standard interface between the schedulers, and may perform worse than a single-vendor setup |
| **Radio and baseband from different vendors** | Open fronthaul connects one vendor's radio unit to another vendor's baseband | Already used in 5G, but does not by itself coordinate two vendors' schedulers |
| **New vendor in a new band** | The new vendor brings its own 6G radio and baseband | No sharing with 5G is needed, but the existing 5G hardware is not reused |

Industry views differ. NTT Docomo wants operators to be free to choose inter-vendor MRSS, and has asked how to reduce its performance gap. Nokia would prefer to avoid a new interface because of the cost of standardizing, testing and integrating it. Ericsson says that sharing one radio unit between separate 5G and 6G systems would be complex in practice [[7]](#references).

## Architectural trade-offs

What is **architectural trade-off** here, 6G Hardware vs. Legacy 5G Hardware?

### DU / baseband

* DU/Baseband partitioning: Running MRSS on new 6G-ready baseband hardware means a single high-capacity compute pool handles both 5G New Radio (NR) and 6G signal processing simultaneously. Today, cloud RAN solution is capable of running both 5G SA and MRSS. 

### Radio unit and RF front end

* Radio Unit (RU) & RF Front-End Sharing: When MRSS runs on new 6G-capable Radio Units (such as FR1 or upper mid-band FR3 hardware), the physical transceiver chain is shared across both radio access technologies.

Field trials around 7 GHz have used a 256-port base station prototype, compared with 64 ports in today's commercial 5G deployments. They reached more than 3 Gbps for a single user over 100 MHz in an urban outdoor environment [[2]](#references).

### Software–hardware co-design

* In a baseband view, software–hardware co-design is the concurrent engineering and optimal partitioning of DSP and protocol tasks between _dedicated hardware logic_ and _programmable software processors_. Here, aiming for a) 5G + 6G will run on same high capacity and computational hardware but partitioning b) they have separate hardware to run RAN SW.

Where the line between software and hardware falls depends on the acceleration model [[3]](#references):

| Model | What runs in software | What runs on the accelerator |
| :--- | :--- | :--- |
| **Look-aside** | The host CPU runs the physical-layer chain | Selected tasks such as LDPC coding, with results returned to the host |
| **Inline** | RLC and MAC | The High-PHY chain, which connects directly to the fronthaul without returning data to host memory |

### Memory partitioning

* System-level memory partitioning exploration during Place and Route (PnR) in Radio Access Network (RAN) multicore architectures involves
  systematically modeling and optimizing how SRAMs, caches, and scratchpads are physically sliced, banked, and placed to meet strict TTI
  (Transmission Time Interval) deterministic latency and high-bandwidth throughput targets.

The specification applies the same idea at server level: radio data goes straight into accelerator memory, and RAN and AI workloads use separate, isolated memory partitions. See [section 6](#6-low-level-memory--pciecxl-bus-timing-budget-sub-millisecond-l1isac) below.

## Full specification

This section combines versions 3 and 4 of the specification. Where they differ, it uses v4 for the timing budget (section 6.1) and the trade-off analysis (section 7).

Before using the figures below:

- **They are model outputs, not field measurements.** They depend on the assumptions listed in section 4.1.
- **Power savings depend on the deployment.** The model shows lower site power for 6G. An independent study of multi-layer networks instead found that adding 6G raised power consumption by 33% [[4]](#references).

**Scope:** Real-Deployment Hardware Partitioning, Sustainability Engineering, Economic Modeling & Low-Level Interconnect Budgets *(Note: O-RAN intermediary interfaces are intentionally excluded from this baseline specification).*

### Executive Summary

**Real-world 5G hardware partitions workloads across rigid, fixed-function ASICs and general-purpose CPUs, whereas sustainable 6G deployments shift to unified, heterogeneous compute fabrics combining domain-specific tensor accelerators, DPUs, and shared GPU/CPU pools.** By moving away from siloed telecom silicon and avoiding O-RAN interface overheads, operators can deploy an evolutionary, software-defined architecture that co-hosts deterministic radio processing alongside AI inference and sensing workloads on the exact same physical servers.

Across a 5-year lifecycle, **converged 6G AI-RAN macro sites reduce energy consumption per gigabit by ~75–79% and cut 5-year Net Total Cost of Ownership (TCO) by 13.6% against RAN-only 5G ASIC sites (and 29.8% against 5G sites with separate edge AI servers).** At a 1,000-site regional scale, this architecture eliminates **8,853 metric tons of CO₂ (vs. RAN-only 5G) to 22,555 metric tons (vs. 5G with separate edge AI)** over five years while achieving sub-millisecond deterministic L1/ISAC timing via zero-copy CXL 3.0 and GPUDirect memory architectures.

### 1. Architectural Shift: 5G vs. 6G Hardware Partitioning

In commercial 5G Standalone (SA) deployments, hardware is strictly partitioned by protocol layer and traffic plane to guarantee deterministic sub-millisecond timing. In contrast, 6G (targeted for 3GPP Release 21 around 2029–2030) introduces **Integrated Sensing and Communication (ISAC)**, **FR3 upper mid-band (7–24 GHz)**, and **AI-native physical layers (AI-PHY)**. These workloads break traditional hardware silos because neural channel estimation and beamforming require massive parallel matrix multiplication rather than fixed scalar logic.

| Architectural Layer / Function | Commercial 5G SA Partitioning | Sustainable 6G Real-Deployment Partitioning | Key Sustainability & Performance Shift |
| :--- | :--- | :--- | :--- |
| **RF Front-End & Antenna** | Massive MIMO (64T64R) with dedicated GaN PAs and static analog/digital beamforming ASICs. | **Giga-MIMO (256T256R+)** with high-efficiency GaN/CMOS hybrids, integrated ISAC radar transceivers, and passive Reconfigurable Intelligent Surfaces (RIS). | RIS panels reflect signals with near-zero active power draw, reducing dense small-cell power budgets. |
| **Layer 1 (PHY Baseband)** | Fixed-function custom ASICs or inline PCIe FPGA look-aside cards dedicated strictly to LDPC/Polar coding and FFT. | **Programmable Tensor/Vector Baseband Silicon + Inline GPUs** running both deterministic DSP and neural receivers. | Eliminates stranded silicon; idle radio compute cycles during off-peak hours shift dynamically to edge AI inference. |
| **Layer 2 / Layer 3 (MAC/RLC/PDCP)** | High-core-count x86/ARM server CPUs with hardware-offloaded crypto and packet scheduling. | **SmartNICs / DPUs (Data Processing Units)** handling deterministic L2 scheduling, timing sync (PTP), and zero-copy memory routing. | Frees host CPU cores from I/O interrupts and packet polling, cutting server thermal design power (TDP). |
| **Core & User Plane (UPF)** | Centralized x86 servers or P4-programmable switches routing Connectivity Plane (CP/UP) packets. | **Converged PS, Sensing, and AI Domains** accelerated by DPUs and regional GPU clusters for digital twins and intent routing. | Anchors to the 5G Service-Based Architecture (SBA) to prevent rip-and-replace capital waste. |

### 2. Meaningful & Sustainable Network Approach

To achieve commercial viability and meet strict energy-per-bit targets, 6G hardware partitioning relies on four core sustainability pillars:

* **Dynamic Workload Multi-Tenancy (Zero Stranded Capacity):** In 5G, dedicated baseband ASICs sit at less than 15% utilization during overnight hours while still drawing baseline static power. Sustainable 6G edge nodes partition hardware using real-time hardware isolation (such as Multi-Instance GPU [MIG] or deterministic hardware queues on many-core baseband processors). During peak traffic, 80% of tensor cores execute 6G L1/ISAC processing; during off-peak troughs, 70% dynamically pivot to enterprise AI inference, local LLM serving, or digital twin rendering.
* **Domain-Specialized Programmable Silicon over Pure General-Purpose CPUs:** Running 6G terabit or FR3 Giga-MIMO signal processing purely on general-purpose x86 CPUs violates cell-site power budgets (<= 100 W to 300 W compute envelopes). Combining low-power RISC-V/ARM control cores with specialized matrix/tensor engines achieves ASIC-class energy efficiency while remaining software-upgradable across 3GPP releases.
* **DPU-Centric Data Movement (Memory & I/O Decoupling):** Moving massive IQ samples and ISAC radar point clouds across PCIe buses burns significant energy. Sustainable 6G nodes use **RDMA over Converged Ethernet (RoCEv2)** and **GPUDirect** managed by an onboard DPU, allowing radio front-end packets to land directly in accelerator HBM/SRAM memory without touching the host CPU.
* **Brownfield 5G SA Core Evolution:** Rather than deploying a parallel physical core, operators partition their existing cloud-native 5G Core infrastructure to host a dedicated **AI Domain** and **Sensing Core** alongside the existing Packet Switched (PS) domain. This preserves existing UPF and transport investments while isolating heavy AI telemetry from mission-critical session mobility.

### 3. End-to-End Real-Deployment Hardware Architecture Diagram

The following architectural blueprint illustrates the physical hardware partitioning across 
the Cell Site, Far Edge, and Regional Core without O-RAN intermediary layers:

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

### 4. Quantitative Power & TCO Comparison Model (Single Macro Site)

#### 4.1 Model Baseline Assumptions
* **Site Configuration:** 3-sector urban macro cell operating 24/7 (8,760 hours/year) over a 5-year lifecycle.
* **Facility & Energy:** Outdoor cabinet Power Usage Effectiveness (PUE) of `1.25` and baseline commercial electricity rate of `$0.16 / kWh`.
* **Capacity & Utilization:** 5G SA site averages `3.5 Gbps` effective site throughput with ~28% baseband ASIC utilization. Converged 6G FR3 Giga-MIMO site averages `12.0 Gbps` throughput with ~72% blended compute utilization (RAN + ISAC + Edge AI).
* **AI Monetization (6G):** Reclaiming idle off-peak GPU/Tensor slices yields `$650/month` (`$7,800/year`) in localized AI-as-a-Service (AIaaS) inference revenue.

#### 4.2 Five-Year Power & TCO Comparison Matrix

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

#### 4.3 Key Economic & Sustainability Takeaways
* **RF Power Dominance:** Power Amplifiers (PAs) and radio units account for **70%–85%** of total site energy. Converged 6G sites achieve net power reductions primarily by pairing AI-driven faster-than-symbol PA sleep modes with passive RIS panels that extend FR3 coverage without active RF power draw.
* **Avoiding Siloed Hardware Duplication:** Adding standalone edge AI servers to legacy 5G ASIC sites (`$227,974` 5-year TCO) creates severe power and space penalties. Co-hosting RAN and AI on a single DPU/Tensor/GPU node saves **$7,000 in upfront CapEx** and **1,070 W of continuous power** compared to running parallel boxes.
* **The Multi-Tenant Tipping Point:** Without AIaaS monetization, a 6G site's Gross TCO (`$199,101`) is roughly `7.5%` higher than a barebones 5G RAN-only site (`$185,280`) due to richer Giga-MIMO and accelerator hardware. Monetizing just `35%` of off-peak compute capacity shifts the 6G site to a **net savings of $25,179 per site** over five years.

### 5. 1,000-Site Regional Rollout Projection & Sensitivity Analysis

Scaling the single-site architecture across a **1,000-site regional metro network** over a 5-year deployment horizon demonstrates massive cumulative sustainability and capital efficiency gains. Carbon emissions are modeled using a standard grid emission factor of `0.385 metric tons CO₂ / MWh` (`385 g CO₂/kWh`).

#### 5.1 Cumulative 5-Year Energy, Carbon & Cash Flow (1,000 Sites)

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

#### 5.2 Regional Market TCO Sensitivity (Per-Site 5-Year Net TCO)

Because electricity tariffs and outdoor cooling efficiency (PUE) vary globally, the table below models per-site 5-year Net TCO across three distinct regional profiles. Site power, CapEx, lease and maintenance, and AIaaS revenue are held at the Section 4 baseline values:

| Regional Market Archetype | Grid Tariff & PUE | Dedicated 5G SA (RAN-Only) | Dedicated 5G SA + Siloed AI | Converged 6G AI-RAN | 6G Net Savings vs. 5G+AI |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Nordic / Hydro-Powered Grid** *(e.g., Sweden, Norway — low tariff, free-air cooling)* | $0.08 / kWh, PUE `1.15` | $171,089 | $210,708 | **$147,896** | **-$62,812 (-29.8%)** |
| **North America Urban Baseline** *(Standard commercial tariff, active cabinet cooling)* | $0.16 / kWh, PUE `1.25` | $185,280 | $227,974 | **$160,101** | **-$67,873 (-29.8%)** |
| **High-Tariff Europe / Dense APAC** *(e.g., Germany, UK, Japan — high energy & AIaaS demand)* | $0.32 / kWh, PUE `1.35` | $215,765 | $265,064 | **$186,318** | **-$78,746 (-29.7%)** |

### 6. Low-Level Memory & PCIe/CXL Bus Timing Budget (Sub-Millisecond L1/ISAC)

In 6G FR3 systems operating with wide channel bandwidths (`400 MHz` to `800 MHz`) and short Transmission Time Intervals (`TTI = 125 µs` to `250 µs` at 60/120 kHz subcarrier spacing), moving raw baseband IQ samples and monostatic ISAC radar echoes through traditional OS kernel stacks causes fatal deadline misses.

To guarantee deterministic sub-millisecond execution without O-RAN fronthaul overhead, the Far-Edge Converged Node enforces a strict hardware-timed pipeline over **PCIe Gen6 (64 GT/s, ~256 GB/s bidirectional x16)** and **Compute Express Link (CXL 3.0)** cache-coherent memory pooling.

#### 6.1 End-to-End Symbol & Frame Timing Budget (`125 µs` Slot Pipeline)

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

#### 6.2 Memory Bandwidth & Isolation Guardrails
* **Sustained Fronthaul Bandwidth:** A 3-sector 256T256R Giga-MIMO site using compressed frequency-domain IQ streams requires `~145 Gbps` (`~18.1 GB/s`) sustained ingress/egress bandwidth. PCIe Gen6 x16 (`256 GB/s` duplex) operates at `< 8%` link saturation, preventing bus contention with background Edge AI weight loading.
* **Hardware QoS & Thermal Preemption:** Partition A (L1 RAN + ISAC) is assigned **Virtual Channel 0 (VC0 - Isochronous High Priority)** on PCIe Gen6/CXL 3.0 links and dedicated HBM3e memory controllers. Partition B (Multi-Tenant Edge AI) runs on best-effort **VC1** queues and is subject to sub-microsecond hardware clock gating if junction temperatures approach thermal limits.

### 7. Operational Trade-Offs & Deployment Analysis

Deploying the converged 6G AI-RAN architecture trades higher upfront silicon complexity and tighter edge thermal envelopes for a **3.4x capacity boost**, **29.3% lower site power draw** vs. 5G+AI, and **software-defined operational agility**. Engineering teams must govern six primary trade-off dimensions using hardware-enforced mitigations:

| Trade-Off Dimension | Architectural Gain | Operational / Engineering Risk | Hardware & Software Mitigation Strategy |
| :--- | :--- | :--- | :--- |
| **Capacity vs. Multi-Tenant Contention** | **3.4x site throughput** (12.0 vs. 3.5 Gbps) + ISAC sensing while lifting utilization from ~28% to ~72%. | Sudden cellular traffic bursts collide with active Enterprise AI inference, causing L1 slot misses or frame drops. | Enforce **non-preemptible hardware slicing** (MIG / dedicated tensor queues) that instantly evicts Partition B (AI) within <5 μs when Partition A (RAN) demand spikes. |
| **Memory Bandwidth vs. Upfront CapEx** | Eliminates PCIe/DDR5 bottlenecks for 400G/800G IQ streams and neural receivers via HBM3e and CXL 3.0. | Higher per-node hardware CapEx ($84k vs. $69k for barebones 5G ASIC) delays payback if AIaaS uptake is slow. | Size HBM3e strictly to active L1/ISAC working sets (32–48 GB) and monetize just 35% of off-peak cycles ($650/mo) to break even in **Year 1.9**. |
| **Compute Wattage vs. Total Site Power** | Cuts total site IT power by **29.3%** (2,580 W vs. 3,650 W 5G+AI) and energy/bit by **79.4%** (215.0 W/Gbps). | Baseband compute node rises from 450 W to 720 W, creating thermal hotspots inside outdoor edge cabinets (PUE 1.35+ regions). | Implement **closed-loop thermal power capping** on the RISC-V/ARM governor: when cabinet intake exceeds 45°C, throttle Partition B (AI) clocks first while locking Partition A (RAN) TDP. |
| **Active RF vs. Passive RIS Coverage** | Extends FR3 (7–24 GHz) cell-edge coverage at near-zero active wattage, lowering radio unit draw by **27.1%** (1,860 W). | Passive RIS panels deliver lower beamforming gain than active transceivers and require precise beam-tracking sync. | Deploy semi-passive RIS controllers fed by low-rate out-of-band control channels from the DPU MAC scheduler to synchronize beam states with active Giga-MIMO tracking. |
| **Consolidated Footprint vs. Blast Radius** | Removes separate edge AI servers, cutting cabinet lease/maintenance by **11.9%** and avoiding tower climbs for 6G upgrades. | Hosting RAN, ISAC, and third-party AI on one physical server expands the failure and cybersecurity blast radius. | Isolate RAN and AI domains via **IOMMU / SR-IOV hardware memory protection**, separate DPU cryptographic roots of trust, and automated neighboring-cell failover upon node fault. |
| **Orchestration Agility vs. Determinism** | Enables seamless software-defined migration from 5G NR to 6G FR3 waveforms across 3GPP releases. | Complex sub-millisecond timing (73.2 μs round-trip) increases software integration and lifecycle testing overhead. | Lock L1/L2 deterministic pipelines into validated **immutable real-time containers** pinned to VC0/HBM partitions, decoupling 3GPP firmware updates from rapid AI model CI/CD pipelines. |

Two further points apply during rollout:

* **Memory Bandwidth vs. Compute FLOPS:** 6G AI-PHY algorithms and ISAC radar processing are heavily memory-bandwidth bound rather than compute bound. Selecting accelerators with integrated High Bandwidth Memory (`HBM3e`, `> 3 TB/s`) and Coherent `CXL 3.0` memory pooling delivers superior performance-per-watt compared to scaling discrete CPU/GPU cards over standard DDR5/PCIe lanes.
* **Brownfield Coexistence (Dynamic Spectrum & Hardware Sharing):** During early 6G rollouts, the same edge hardware must simultaneously process legacy 5G NR carriers and new 6G FR3 carriers. Software-defined tensor baseband processors allow operators to shift compute partitions between 5G and 6G waveforms via firmware updates as user device penetration grows, avoiding costly tower climbs and hardware swaps.

## Accelerator choice

Running 5G, 6G and AI on one compute pool makes the accelerator a central design decision. NVIDIA, for example, says its AI Aerial platform can allocate 5G and AI workloads dynamically on the same GPU and move to 6G through a software upgrade [[5]](#references). These are vendor claims.

The rest of this section comes from the [NVIDIA vs. Huawei comparison](./NVIDIA_vs_Huawei_AI_Chips_Comparison.pdf) (December 2026), which looks at data-centre accelerators. These chips exceed the 100–300 W cell-site compute envelope given in the specification, so the comparison is more relevant to regional or central sites than to the cell site.

In short, the comparison finds that NVIDIA leads by 3 to 4 years on individual chips: compute density, memory bandwidth, energy efficiency and software maturity. Huawei, limited by U.S. export controls on advanced lithography, reaches similar or higher total compute per system by linking many more chips with optical interconnects, at the cost of much higher power use.

### Chip specifications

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

### Rack and SuperNode systems

| System metric | Huawei CloudMatrix 384 / Atlas 950 SuperPoD | NVIDIA GB200 / GB300 NVL72 |
| :--- | :--- | :--- |
| **Accelerators per domain** | 384 Ascend 910C chips (CloudMatrix 384)<br>1,024 to 8,192+ chips (Atlas 950/960 SuperPoDs) | 72 Blackwell GPUs + 36 Grace CPUs in one NVLink domain |
| **Physical footprint** | 16 racks (CloudMatrix 384), up to 160 cabinets for full SuperPoDs | 1 liquid-cooled rack |
| **Total compute** | ~300 PFLOPS (dense BF16, CloudMatrix 384), 1.7× GB200 NVL72 | ~180 PFLOPS (dense BF16, GB200 NVL72)<br>Up to 1,080 PFLOPS FP4 (GB300 NVL72) |
| **Total pooled memory** | ~49 TB HBM (CloudMatrix 384), 3.6× GB200 NVL72 | 13.8 TB HBM3e (GB200 NVL72)<br>Up to 20.7 TB HBM3e (GB300 NVL72) |
| **Total power draw** | ~559 kW (CloudMatrix 384), nearly 3.9× NVL72 | ~120–145 kW per NVL72 rack |
| **Power efficiency (BF16)** | ~1.87 W per TFLOP, including networking and CPUs | ~0.81 W per TFLOP, ~2.3× more efficient |

### Where each company leads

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

### Outlook for 2026–2028

- **NVIDIA** is moving to the Rubin architecture (HBM4, NVLink 6) and aims to widen its single-chip lead from 7× to over 15×.
- **Huawei** is limited more by domestic HBM production than by logic wafer capacity. It is focusing on 3D die-stacking, its own memory standards (HiBL / HiZQ), optical interconnects and its CANN software stack, which already powers models such as DeepSeek, Qwen and Baichuan in China.

The comparison draws on manufacturer disclosures and independent analyses (Epoch AI, SemiAnalysis, OS Power and Spheron Network, 2025–2026). FLOPS figures are theoretical dense matrix throughput unless noted.

## Standards timeline

3GPP Release 20 covers the 6G studies, and Release 21 will be the first normative 6G release [[6]](#references).

| Release 21 milestone | Date |
| :--- | :--- |
| Package approval and Stage 1 freeze | March 2027 |
| Stage 2 freeze | June 2028 |
| Stage 3 freeze | December 2028 |
| ASN.1 / OpenAPI freeze | March 2029 |

Until then, the 6G hardware described here is a target design rather than a standardised product.

## Documents in this repository

| Document | Contents |
| :--- | :--- |
| [All documents combined (PDF)](./5G_vs_6G_Hardware_Partitioning_Combined.pdf) | The three PDFs below in one file, with bookmarks |
| [Specification v4 (PDF)](./5G_vs_6G_Hardware_Partitioning_Specification-v4.pdf) | Latest version |
| [Specification v3 (PDF)](./5G_vs_6G_Hardware_Partitioning_Specification-v3.pdf) | Previous version, including its own timing budget |
| [NVIDIA vs. Huawei AI chips (PDF)](./NVIDIA_vs_Huawei_AI_Chips_Comparison.pdf) | Source of the comparison in [Accelerator choice](#accelerator-choice) |

The [full specification](#full-specification) above combines both versions.

## References

1. X. Lin, [A 3GPP Perspective on Spectrum Sharing for 5G-to-6G Migration: From LTE-NR DSS Lessons to MRSS Design](https://arxiv.org/abs/2604.26853), arXiv, 2026.
2. S. Lee et al., [Extreme-MIMO Field Trials in 7 GHz Band: Unlocking the Potential of New Spectrum for 6G](https://arxiv.org/abs/2603.21632), arXiv, 2026.
3. C.-L. I et al., [Intelligence as a Founding Principle: The O-RAN Architecture for Artificial Intelligence and Its Reference Implementations](https://arxiv.org/abs/2611.28282), arXiv, 2026.
4. D. López-Pérez et al., [Capacity and Power Consumption of Multi-Layer 6G Networks Using the Upper Mid-Band](https://arxiv.org/abs/2411.09660), arXiv, 2024.
5. NVIDIA, [AI-RAN: 5G and 6G Solutions](https://www.nvidia.com/en-us/industries/telecommunications/ai-ran/).
6. 3GPP, [Release 21](https://www.3gpp.org/specifications-technologies/releases/release-21).
7. Light Reading, [6G is shaping up to be a big multivendor letdown](https://www.lightreading.com/6g/6g-is-shaping-up-to-be-a-big-multivendor-letdown), 2026.

## License

See [LICENSE](./LICENSE).
