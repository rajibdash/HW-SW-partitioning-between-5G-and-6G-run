# Hardware partitioning between 5G Vs 6G run on real deployment

Hardware partitioning between 5G and 6G splits physical compute and radio resources across shared baseband and radio units.

## Contents

- [Overview](#overview)
- [MRSS Arbitrator](#mrss-arbitrator)
- [Architectural trade-offs](#architectural-trade-offs)
  - [DU / baseband](#du--baseband)
  - [Radio unit and RF front end](#radio-unit-and-rf-front-end)
  - [Software–hardware co-design](#softwarehardware-co-design)
  - [Memory partitioning](#memory-partitioning)
- [5G and 6G partitioning by layer](#5g-and-6g-partitioning-by-layer)
- [Modelled power, cost and timing](#modelled-power-cost-and-timing)
- [Accelerator choice](#accelerator-choice)
- [Standards timeline](#standards-timeline)
- [Documents in this repository](#documents-in-this-repository)
- [References](#references)

## Overview

When deploying Multi-RAT Spectrum Sharing (MRSS) on 6G-capable RAN hardware at site, __hardware partitioning__ between 5G and 
6G splits physical compute and radio resources across shared baseband and radio units. Instead of requiring separate physical 
networks, modern RAN architectures partition resources dynamically across three primary layers.

## MRSS Arbitrator

The anchor __MRSS Arbitrator__ which can split radio resources between 5G and 6G which sits in 6G RAN SW.

multi-vendor split.

3GPP is considering MRSS as a key mechanism for 5G-6G coexistence, mainly because spectrum below 7 GHz is scarce. Experience with 4G/5G dynamic spectrum sharing (DSS) showed that sharing has a cost: signalling overhead, control-channel bottlenecks and neighbour-cell interference. The open question for MRSS is therefore how efficiently the two technologies can coexist, more than whether they can [[1]](#references).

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

The specification applies the same idea at server level: radio data goes straight into accelerator memory, and RAN and AI workloads use separate, isolated memory partitions. See section 6 of the [v3](./5G_vs_6G_Hardware_Partitioning_Specification-v3.md) and [v4](./5G_vs_6G_Hardware_Partitioning_Specification-v4.pdf) specifications.

## 5G and 6G partitioning by layer

Summarised from section 1 of the [v4 specification](./5G_vs_6G_Hardware_Partitioning_Specification-v4.pdf).

| Layer | Commercial 5G SA | 6G target design |
| :--- | :--- | :--- |
| **RF front end and antenna** | 64T64R massive MIMO with dedicated beamforming ASICs | 256T256R or larger, with integrated sensing and passive reflecting surfaces (RIS) |
| **Layer 1 (PHY)** | Fixed-function ASICs or FPGA cards | Programmable tensor/vector baseband silicon plus inline GPUs |
| **Layer 2 / Layer 3** | x86/ARM server CPUs with crypto and scheduling offload | SmartNICs / DPUs for L2 scheduling, time sync and memory routing |
| **Core and user plane** | Centralised x86 servers or P4 switches | Packet, sensing and AI domains on DPUs and regional GPU clusters |

The full deployment topology, from cell site to far edge to regional core, is in [section 3 of the v3 specification](./5G_vs_6G_Hardware_Partitioning_Specification-v3.md#3-end-to-end-real-deployment-hardware-architecture-diagram).

## Modelled power, cost and timing

These are model outputs from the [v4 specification](./5G_vs_6G_Hardware_Partitioning_Specification-v4.pdf), not field measurements. They assume one 3-sector urban macro site over 5 years, at $0.16/kWh and a PUE of 1.25.

| Metric | 5G SA (RAN only) | 5G SA + separate edge AI | Converged 6G AI-RAN |
| :--- | ---: | ---: | ---: |
| Site throughput | 3.5 Gbps | 3.5 Gbps | 12.0 Gbps |
| Site IT power | 3,000 W | 3,650 W | 2,580 W |
| Power per Gbps | 857.1 W | 1,042.9 W | 215.0 W |
| Hardware and installation | $69,000 | $91,000 | $84,000 |
| Gross 5-year TCO | $185,280 | $227,974 | $199,101 |
| Net 5-year TCO | $185,280 | $227,974 | $160,101 |

- **Cost depends on AI revenue.** The 6G net figure includes $39,000 from selling spare compute for AI ($650 per month). Without it, the 6G site costs about 7.5% more than a RAN-only 5G site.
- **Power savings depend on the deployment.** The model shows lower site power for 6G. An independent study of multi-layer networks instead found that adding 6G raised power consumption by 33% [[4]](#references).
- **Timing is tight.** At 120 kHz subcarrier spacing a slot lasts 125 µs. The modelled worst-case round trip is 95 µs, which leaves a 30 µs margin.

Section 7 of the [v4 specification](./5G_vs_6G_Hardware_Partitioning_Specification-v4.pdf) covers the main risks and mitigations, including workload contention, heat and a larger failure domain.

## Accelerator choice

Running 5G, 6G and AI on one compute pool makes the accelerator a central design decision. NVIDIA, for example, says its AI Aerial platform can allocate 5G and AI workloads dynamically on the same GPU and move to 6G through a software upgrade [[5]](#references). These are vendor claims.

The [NVIDIA vs. Huawei comparison](./NVIDIA_vs_Huawei_AI_Chips_Comparison.pdf) looks at data-centre accelerators:

| | Huawei Ascend 910C | NVIDIA B200 / B300 |
| :--- | ---: | ---: |
| BF16 / FP16 compute | ~750–780 TFLOPS | 2,250–2,500 TFLOPS |
| Memory bandwidth | 3.2 TB/s | 8.0 TB/s |
| Thermal design power | ~600 W | 1,000–1,400 W |

These chips exceed the 100–300 W cell-site compute envelope given in the specification, so the comparison is more relevant to regional or central sites than to the cell site.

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
| [Specification v4 (PDF)](./5G_vs_6G_Hardware_Partitioning_Specification-v4.pdf) | Latest version. Adds the trade-off and risk mitigation matrix |
| [Specification v3 (Markdown)](./5G_vs_6G_Hardware_Partitioning_Specification-v3.md) · [PDF](./5G_vs_6G_Hardware_Partitioning_Specification-v3.pdf) | Architecture, topology diagram, cost model, 1,000-site rollout and bus timing |
| [NVIDIA vs. Huawei AI chips (PDF)](./NVIDIA_vs_Huawei_AI_Chips_Comparison.pdf) | Chip and rack-level comparison of AI accelerators |

Some figures differ between v3 and v4, including the regional cost sensitivity and the timing budget. This README uses v4. Both versions leave out O-RAN interfaces.

## References

1. X. Lin, [A 3GPP Perspective on Spectrum Sharing for 5G-to-6G Migration: From LTE-NR DSS Lessons to MRSS Design](https://arxiv.org/abs/2604.26853), arXiv, 2026.
2. S. Lee et al., [Extreme-MIMO Field Trials in 7 GHz Band: Unlocking the Potential of New Spectrum for 6G](https://arxiv.org/abs/2603.21632), arXiv, 2026.
3. C.-L. I et al., [Intelligence as a Founding Principle: The O-RAN Architecture for Artificial Intelligence and Its Reference Implementations](https://arxiv.org/abs/2611.28282), arXiv, 2026.
4. D. López-Pérez et al., [Capacity and Power Consumption of Multi-Layer 6G Networks Using the Upper Mid-Band](https://arxiv.org/abs/2411.09660), arXiv, 2024.
5. NVIDIA, [AI-RAN: 5G and 6G Solutions](https://www.nvidia.com/en-us/industries/telecommunications/ai-ran/).
6. 3GPP, [Release 21](https://www.3gpp.org/specifications-technologies/releases/release-21).

## License

See [LICENSE](./LICENSE).
