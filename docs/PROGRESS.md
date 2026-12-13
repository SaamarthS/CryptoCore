# Development and handoff · December 13, 2026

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

## Local repository and publication
D:\CryptoCore is a standalone repository on main. GitHub repository creation was unavailable through the connected API, gh was absent, and browser automation could not initialize with the drive-root workspace. No remote was created. When a GitHub CLI session is available on the team machine, run from the repository root with the intended account:

```powershell
gh auth status
gh repo create CryptoCore --private --description "An educational digital cryptographic co-processor implemented in Logisim Evolution with a Python host, cipher verification and optional FPGA deployment." --source . --remote origin --push
```

## Next session
Rehearse DEMO.md on the presentation machine. Keep the demo inputs short for AES because every block launches a JVM. If faster simulation is desired, keep one AES simulation alive for multiple counter blocks. Choose an FPGA board only if the team elects the optional extension. The local simulator demo requires no repository publication or board.

## Release verification
The complete suite ran with CRYPTOCORE_SIM_TESTS=1 on December 13: 20 tests passed in 27.304 seconds, zero failures and zero skips. Coverage includes all 65,536 software SPN block/key pairs, all four simulated XOR combinations, all S-box/rotation/permutation table entries, register and shift captures, reset recovery, binary file reconstruction, educational and GCM authentication, simulated AES known answers and Streamlit text encryption in each cipher mode. Simulator tests use actual JVM output. Manual GUI rehearsal on the team's presentation machine remains outstanding. Regenerating all schematic files produced no Git diff. Python bytecode compilation passed.
