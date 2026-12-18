# Development and handoff · December 13, 2026

## December 18 · Team setup and verification

The [README](../README.md) now covers both labs, prerequisites, expected waveform results and separate browser and RTL test commands. Repeated all three RTL tests with Logisim enabled and no skips. The Edge test verified both ciphertext downloads for blocks 10 and 4145. Generated waveforms, simulator binaries and local environments stay out of Git.

## December 18 · Image lab

Added local image preview, indexed file blocks, explicit zero fill, AES-128 replay, selectable state bytes, S-box inspection and ciphertext download. The existing trace API receives a single block and key. File studio retains the full-file GCM workflow.

All 30 regression tests passed with real Logisim and Icarus enabled. The separate Edge test passed automatic playback, manual stepping, input changes and a narrow viewport check. Downloads for blocks 10 and 4145 of logisim-panel.png matched independent AES results, including three zero-fill bytes on the last block. See [demo instructions](DEMO.md#image-lab).

## December 17 · Board-independent Verilog

[Verilog lab](../hardware/fpga/README.md) adds a shared round-trip controller, byte datapaths, iterative AES-128 with reverse key expansion and a waveform testbench. Mode and operands latch on start. Reset arms the next transaction. The fault input is sampled at reload.

The existing 27 tests passed with Logisim enabled. Three additional RTL tests passed separately with Icarus Verilog 13 and Logisim 3.7.2. They covered 200 round trips including faults, rejected inputs and default panel traces. The four-vector waveform demo produced the expected outputs. Yosys 0.72 generic synthesis with -noabc and check -assert reported zero problems. Board constraints, device timing, physical verification and host communication remain open pending board identification.

## December 17 · Hardware lab

Added an editable, wired serial datapath and a loopback FastAPI workbench with a dependency-free browser interface. The trace viewer captures the real Logisim clock, controller phases and datapath pins for the wired LFSR, reset fixture, SPN in both directions and AES-128. It replays completed transactions independently of the GUI clock. The logic exercises are interactive truth tables. File studio runs separately on port 8501.

All 23 tests passed with simulator tests enabled in 30.505 seconds. The new tests check the serial shift equations, reset recovery, SPN intermediate register and FIPS AES round states. The original publication and release notes follow.

| Milestone | Evidence |
|---|---|
| Requirements and architecture | Teammate abstract read; roadmap, handshake and algorithms committed before core implementation. Chose an explicit two-round byte SPN and a separate standard AES path. |
| Baseline software | Manually implemented both teaching ciphers, versioned binary frames with separate HMAC and exhaustive software SPN round trips. |
| Simulator transport | Located 3.7.2 in Downloads and proved four XOR transactions through the CLI. Raw RAM images and clock-sampled completion traces drive multi-byte jobs. |
| Educational hardware | LFSR and inverse/forward SPN matched software, including a 259-byte LFSR request spanning two JVM batches. |
| AES-GCM | Circuit performs AES-128 and key scheduling. Host GHASH and counters matched library decryption and fixed vectors. Nonce, ciphertext and tag edit tests passed. |
| Demo and delivery | Streamlit dashboard, file CLI, circuit workbench, benchmarks, final report, poster text and viva prompts are available. |

## Engineering log
- Initial XOR and LFSR check exposed undefined mux inputs. Corrected the 3.7.2 multiplexer size attribute, then observed byte 01 and state 71.
- RAM address zero retained stale read data just after --load. Added a hardware priming edge that changes the address from FF to 00 before accepting START. Tests include nonzero first bytes and batch continuation.
- Clock instrumentation exposed both halves of each DONE pulse. Sample on DONE and clock high. Measured benchmark results are recorded in FINAL_REPORT.md.
- Team backlog IDs 1–12 and 14 have implementations or documentation. Item 13 is optional FPGA work and requires a board choice. Physical implementation and speedup are unmeasured.

## Repository and issue tracker

The project is published in the private [SaamarthS/CryptoCore repository](https://github.com/SaamarthS/CryptoCore). The local checkout at `D:\CryptoCore` tracks `origin/main`.

All 14 [roadmap items](ROADMAP.md) have corresponding [GitHub issues](https://github.com/SaamarthS/CryptoCore/issues?q=is%3Aissue). The issue numbers match the roadmap IDs. Issues #1–#12 and #14 are closed as completed. The remaining issue, [#13 · Physical synthesis and measurements](https://github.com/SaamarthS/CryptoCore/issues/13), belongs to Member B and is blocked on FPGA board selection and access.

Owner labels identify Member A (software and integration), Member B (digital logic) and Member C (cryptography and QA). Shared tasks carry each responsible role. GitHub's issue dependency links record the prerequisites from the roadmap.

## Next session
Rehearse DEMO.md on the presentation machine. Keep the demo inputs short for AES because every block launches a JVM. If faster simulation is desired, keep one AES simulation alive for multiple counter blocks. Choose an FPGA board only if the team elects the optional extension. The simulator demo can run on the presentation machine without an FPGA.

## Release verification
The complete suite ran with CRYPTOCORE_SIM_TESTS=1 on December 13: 20 tests passed in 27.304 seconds, zero failures and zero skips. Coverage includes all 65,536 software SPN block/key pairs, all four simulated XOR combinations, all S-box/rotation/permutation table entries, register and shift captures, reset recovery, binary file reconstruction, educational and GCM authentication, simulated AES known answers and Streamlit text encryption in each cipher mode. Simulator tests use actual JVM output. Manual GUI rehearsal on the team's presentation machine remains outstanding. Regenerating all schematic files produced no Git diff. Python bytecode compilation passed.

## December 17 · Standalone Logisim demonstration

Open hardware/logisim/CryptoCore.circ in Logisim Evolution 3.7.2. The two-pass LFSR console accepts interactive START, RESET, CUSTOM, FLIP, USERDATA and USERKEY inputs. It saves the original byte and seed, captures ciphertext, reloads the datapath and holds the final equality check. The comparator demonstrates error detection against a stored original. See DEMO.md for controls and expected values.

All 27 tests passed with simulator tests enabled in 95.034 seconds. Logisim's native API also exercised the unmodified schematic through the input pins, confirming 52 → F4 → 52, asynchronous reset, and 53 with ERROR high after fault injection. Inspected the native rendered panel and confirmed the desktop project opened. Desktop click automation was unavailable.

## December 17 · Integrated three-core console

CryptoCore.circ now contains a shared selector and clock with LFSR (00), SPN (01), AES-128 (10) and idle (11). This supersedes the single-engine console above. All three perform forward and inverse operations inside Logisim. The AES controls replace the first data and key bytes of the FIPS example. The full input, ciphertext and recovered block are displayed in four-word rows. See DEMO.md for the classroom sequence.

The complete suite passed all 27 tests with real simulation enabled in 129.953 seconds. Tests cover phase progression, default and custom vectors, zero seed, idle, reset, persistent results and fault injection across all engines. Native Logisim 3.7.2 API checks switched through all four modes in the unmodified project and rendered docs/logisim-panel.png. The desktop window opened successfully. Desktop mouse interaction was not automated.

## December 17 - Team walkthrough

Added the [Logisim walkthrough](LOGISIM_WALKTHROUGH.md) and contributor workflow. Captured default panel traces with Logisim Evolution 3.7.2 for all three modes. All four test_console cases passed with simulation enabled. This documentation change leaves circuit logic unchanged. Desktop clicks were not automated.
