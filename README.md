### Hardware partitioning between 5G Vs 6G run on real deployment

Hardware partitioning between 5G and 6G splits physical compute and radio resources across shared baseband and radio units.

When deploying Multi-RAT Spectrum Sharing (MRSS) on 6G-capable RAN hardware at site, __hardware partitioning__ between 5G and 
6G splits physical compute and radio resources across shared baseband and radio units. Instead of requiring separate physical 
networks, modern RAN architectures partition resources dynamically across three primary layers.

The anchor __MRSS Arbitrator__ which can split radio resources between 5G and 6G which sits in 6G RAN SW.

multi-vendor split.

What is **architectural trade-off** here, 6G Hardware vs. Legacy 5G Hardware?

* DU/Baseband partitioning: Running MRSS on new 6G-ready baseband hardware means a single high-capacity compute pool handles both 5G New Radio (NR) and 6G signal processing simultaneously. Today, cloud RAN solution is capable of running both 5G SA and MRSS. 

* Radio Unit (RU) & RF Front-End Sharing: When MRSS runs on new 6G-capable Radio Units (such as FR1 or upper mid-band FR3 hardware), the physical transceiver chain is shared across both radio access technologies.

* In a baseband view, software–hardware co-design is the concurrent engineering and optimal partitioning of DSP and protocol tasks between _dedicated hardware logic_ and _programmable software processors_. Here, aiming for a) 5G + 6G will run on same high capacity and computational hardware but partitioning b) they have separate hardware to run RAN SW.

* System-level memory partitioning exploration during Place and Route (PnR) in Radio Access Network (RAN) multicore architectures involves
  systematically modeling and optimizing how SRAMs, caches, and scratchpads are physically sliced, banked, and placed to meet strict TTI
  (Transmission Time Interval) deterministic latency and high-bandwidth throughput targets.
