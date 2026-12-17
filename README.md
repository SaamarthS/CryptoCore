# CryptoCore

**For the classroom demo, open [CryptoCore.circ](hardware/logisim/CryptoCore.circ) directly in Logisim Evolution 3.7.2.** Poke START high and enable automatic ticks. The circuit encrypts 52 to F4, recovers 52 and holds MATCH high. [Standalone demo instructions](docs/DEMO.md)
An educational digital cryptographic co-processor implemented in Logisim Evolution with a Python host, cipher verification and optional FPGA deployment.

| Mode | Work executed in Logisim | Work executed by the host |
|---|---|---|
| 8-bit LFSR | Serial feedback, XOR and state registers | Batch RAM transfer, framing and HMAC |
| Two-round byte SPN | S-box ROM, bit permutation, rotated keys, inverse circuit | Batch RAM transfer, framing and HMAC |
| AES-128/GCM | AES block encryption and key expansion | Nonce, counters, XOR, GHASH and tag verification |

**Start the hardware lab** with `python -m host.lab` from the repository root and open [the workbench](http://127.0.0.1:8510/). Run Logisim captures a transaction. Step and Play replay the measured pin values. Open in Logisim launches the editable project with its saved example inputs. Begin with [the wired serial circuit](hardware/logisim/serial_lab.circ).

**Start File studio** in a second terminal with `python -m streamlit run frontend/dashboard.py`. Choose LOGISIM_SIMULATION to run actual circuits. SOFTWARE_REFERENCE uses the manually implemented educational ciphers or the cryptography AESGCM library. FPGA_HARDWARE is reserved.

**Run the full suite** in PowerShell:

```powershell
$env:CRYPTOCORE_SIM_TESTS = '1'
python -m unittest discover -s tests -v
```

[Demo, CLI and setup](docs/DEMO.md) · [Final report, timing, poster and viva](docs/FINAL_REPORT.md) · [Progress and blockers](docs/PROGRESS.md)

[Requirements](docs/PRD.md) · [Architecture](docs/ARCHITECTURE.md) · [Cipher specification](docs/ALGORITHM_SPEC.md) · [Logic design](docs/HARDWARE_DESIGN.md) · [Interface contract](docs/INTERFACE_SPEC.md) · [Team backlog](docs/ROADMAP.md)

Open hardware/logisim/teaching_lab.circ for small probeable circuits or lfsr.circ to single-step the full stream core. The larger AES circuit is in aes128.circ. Generators in scripts/ reproduce the editable schematics. Teaching keys and sample vectors in the repository are public fixtures.
