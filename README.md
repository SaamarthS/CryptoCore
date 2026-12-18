# CryptoCore

CryptoCore demonstrates LFSR, SPN and AES-128 in Logisim and Verilog. Use [Image Lab](#image-lab) to follow an image block through AES or the [Verilog lab](#verilog-lab) to inspect all three processors in a waveform viewer.

## Team setup

Use PowerShell. If you already have a clone, run `git pull --ff-only` on `main` instead of cloning again. Start each command block from the repository root.

```powershell
git clone https://github.com/SaamarthS/CryptoCore.git
cd CryptoCore
```

Image Lab and the automated tests use Python 3.10+, Java and the Logisim Evolution 3.7.2 JAR. We tested Python 3.14 and Java 25. Replace the example JAR path below. Set `JAVA_EXE` to the full path of `java.exe` if Java is outside your PATH.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:LOGISIM_JAR = 'C:\path\to\logisim-evolution-3.7.2-all.jar'
```

In each new terminal, activate the same environment and set `LOGISIM_JAR` again. The standalone Verilog waveform demo only needs Icarus Verilog.

## Image Lab

```powershell
python -m host.lab
```

1. Open [Image Lab on this computer](http://127.0.0.1:8510/#image). Drop in [logisim-panel.png](docs/logisim-panel.png) and enter **10** in the block field. Press Enter.
2. Keep the demo key and select **Encrypt block & play**. The browser sends bytes 160–175 and the key to the local Logisim backend. A short final block gets visible zero fill.
3. Pause and select a byte in **State Q** to inspect its S-box lookup. Step to edge 11 and check for ciphertext `773948BBABDCD5C1800CD884AF3D2039`. You can download the 16 bytes or export the trace as CSV.

**Test Image Lab** in a second terminal with Microsoft Edge installed. Leave the lab running. The browser test checks automatic playback, manual stepping and two ciphertext downloads against an independent AES implementation.

```powershell
python -m pip install playwright
python tests/image_lab_browser.py
```

Expect two `Verified block` lines. This test runs separately from unittest discovery. Use public demo keys because captured pins and CSV exports include key material. Image Lab demonstrates one raw AES block. For authenticated encryption of a whole image, use AES-128/GCM in File Studio. [More demo steps](docs/DEMO.md#image-lab)

## Verilog lab

Install Icarus Verilog with `iverilog` and `vvp` on PATH. Run from the directory containing [vectors.hex](hardware/fpga/vectors.hex) using the commands below.

```powershell
Push-Location hardware/fpga
iverilog -g2005 -Irtl -s panel_tb -o panel.vvp rtl/cryptocore.v rtl/byte_rounds.v rtl/aes_round.v tb/panel_tb.v
vvp panel.vvp +waves
Pop-Location
```

Open `hardware/fpga/panel.vcd` in GTKWave. Expand **panel_tb → dut** and add `clk`, `phase`, `state`, `ciphertext`, `recovered`, `done`, `match` and `error`. Count from the first rising edge with START high. These runs include decryption, so AES takes twice as many edges as the Image Lab encryption.

| Test vector | DONE at edge | Expected result |
|---|---:|---|
| LFSR | 18 | 52 → F4 → 52 |
| SPN | 6 | 00 → 2C → 00 |
| AES-128 | 22 | Ciphertext starts with 69C4E0D8 and all 16 input bytes return |
| LFSR with FLIP | 18 | 52 → F4 → 53 and ERROR rises |

**Test the RTL** against the reference implementations and Logisim with the Python environment from Team setup.

```powershell
$env:CRYPTOCORE_SIM_TESTS = '1'
python -m unittest discover -s tests -p test_rtl.py -v
```

Expect three passing tests with no skips. If a test skips, check the simulator flag and the Icarus executables. [Verilog ports and generic synthesis](hardware/fpga/README.md) are documented separately. Board-specific deployment and physical timing measurements remain pending.

## Standalone Logisim demo

**New to the team?** Follow the [Logisim walkthrough and contributor guide](docs/LOGISIM_WALKTHROUGH.md) for the controls, clock traces, faculty questions and steps to change and test a circuit.

**For the classroom demo, open [CryptoCore.circ](hardware/logisim/CryptoCore.circ) directly in Logisim Evolution 3.7.2.** Select MODE 00 for LFSR, 01 for SPN or 10 for AES-128. Set START high and enable automatic ticks. Each core encrypts, decrypts and compares its result inside Logisim. The AES panel shows all 128 bits. [Standalone demo instructions](docs/DEMO.md)

![Logisim Evolution showing a completed AES-128 round trip](docs/logisim-panel.png)

The standalone project runs raw AES-128 encryption and decryption. The file host uses the following division of work.

| Mode | Work executed in Logisim | Work executed by the host |
|---|---|---|
| 8-bit LFSR | Serial feedback, XOR and state registers | Batch RAM transfer, framing and HMAC |
| Two-round byte SPN | S-box ROM, bit permutation, rotated keys, inverse circuit | Batch RAM transfer, framing and HMAC |
| AES-128/GCM | AES block encryption and key expansion | Nonce, counters, XOR, GHASH and tag verification |

**Start the hardware lab** with `python -m host.lab` from the repository root and open [the workbench](http://127.0.0.1:8510/). Run Logisim captures a transaction. Step and Play replay the measured pin values. Open in Logisim launches the editable project with its saved example inputs. Begin with [the wired serial circuit](hardware/logisim/serial_lab.circ).

**Start File studio** in a second terminal with `python -m streamlit run frontend/dashboard.py`. Choose LOGISIM_SIMULATION to run actual circuits. SOFTWARE_REFERENCE uses the manually implemented educational ciphers or the cryptography AESGCM library. FPGA_HARDWARE is reserved.

## Regression tests

Run all discovered tests in PowerShell. Run the [Image Lab browser test](#image-lab) separately.

```powershell
$env:CRYPTOCORE_SIM_TESTS = '1'
python -m unittest discover -s tests -v
```

[Demo, CLI and setup](docs/DEMO.md) · [Final report, timing, poster and viva](docs/FINAL_REPORT.md) · [Progress and blockers](docs/PROGRESS.md)

[Requirements](docs/PRD.md) · [Architecture](docs/ARCHITECTURE.md) · [Cipher specification](docs/ALGORITHM_SPEC.md) · [Logic design](docs/HARDWARE_DESIGN.md) · [Interface contract](docs/INTERFACE_SPEC.md) · [Team backlog](docs/ROADMAP.md)

Open hardware/logisim/teaching_lab.circ for small probeable circuits or lfsr.circ to single-step the full stream core. The larger AES circuit is in aes128.circ. Generators in scripts/ reproduce the editable schematics. Teaching keys and sample vectors in the repository are public fixtures.
