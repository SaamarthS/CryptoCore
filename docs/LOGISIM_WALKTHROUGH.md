# CryptoCore in Logisim | Team walkthrough

[Controls](#controls) · [LFSR](#lfsr) · [SPN](#spn) · [AES-128](#aes-128) · [Fault demo](#fault-demo) · [Team workflow](#team-workflow)

Open [CryptoCore.circ](../hardware/logisim/CryptoCore.circ) in **Logisim Evolution 3.7.2**. From GitHub, clone the repo or choose **Code → Download ZIP** and extract it first. The entire classroom demo runs offline in this one file. Python and the browser can stay closed.

> “We built three clocked datapaths sharing one control panel. I'll select a core, show what changes on a rising edge, then check both the ciphertext and the recovered input.”

| MODE | Core | Default input → cipher → recovered (hex) | Pause here | DONE at edge |
|---|---|---|---|---|
| 00 | Green LFSR | 52 → F4 → 52 | 1 and 2 for feedback | 18 |
| 01 | Blue SPN | 00 → 2C → 00 | 2 for the permutation | 6 |
| 10 | Purple AES-128 | 00 → 69 → 00 on byte zero | 11 for the full cipher | 22 |
| 11 | Idle | All cores held clear | Show the decoder | Never |

## Controls

1. Choose **File → Open** and select the circuit. Double-click **main** in the left project tree. Choose the hand-shaped **Poke Tool**. Turn off automatic ticks in **Simulate**. Leave simulation enabled.
2. Click the square **RESET** pin until it reads 1. Click the individual bits of **MODE** to get the two digits above. Start with 00. Leave **CUSTOM** and **FLIP** at 0. DATA and KEY are ignored with CUSTOM low.
3. Set **START** to 1. If **CLK** at the far left is high, click it to bring it low while reset is asserted. Set **RESET** to 0. Leave START high.
4. Click the clock symbol once to go from low to high. That's **edge 1**. Click again to return low. The registers hold. Click once more for edge 2. The tables show values **after** each rising edge.
5. Pause at the indicated edge. To finish quickly, choose 4 or 8 Hz in **Simulate** and enable automatic ticks. Stop automatic ticks when **DONE** is 1. A successful run holds **MATCH = 1**, **ERROR = 0** and **BACK = PLAIN**. Check CIPHER against the table too.
6. To repeat or change modes, go back to step 2. Reset clears the previous result immediately. Take any screenshot before switching.

![Completed AES example with shared controls, three cores, phase indicators and four words per AES row](logisim-panel.png)

### Explain the common circuit

Scroll below the word displays on **main**. Follow SEL through a comparator, XOR with 1 and an OR gate. Each core gets `reset_i = RESET OR (MODE != i)`. For MODE 01, only the middle comparator matches. With RESET low, the SPN can run while the other two remain clear. The clock is shared.

The control circuit decides **when** to write. The datapath decides **what** to write. A multiplexer selects an input, logic computes the next value and an enabled register stores it on a rising edge. Matching tunnel labels connect distant wires on the same sheet.

Watch **S0–S9**. A single high bit marks the active processing phase. S0 after loading means the first operation will be captured on the **next** edge. The indicators repeat on the return pass with **DECRYPT** high. All can be low between passes. Wait for **DONE** before judging MATCH or ERROR.

Double-click **LFSR**, **SPN** or **AES128** in the project tree to inspect wiring. Return to **main** for live readings. Opening a circuit definition separately can show different inputs.

## LFSR

Select **00**. Point to **STATE** (feedback register) and **BYTE** (working data register) below the blocks. The input is hex 52, the letter R. The seed is A6. Read the left half first, then the right half.

| Forward edge | STATE | BYTE | Return edge | STATE | BYTE |
|---:|---|---|---:|---|---|
| 1 | A6 | 52 | 10 | A6 | F4 |
| 2 | D3 | 29 | 11 | D3 | 7A |
| 3 | 69 | 14 | 12 | 69 | BD |
| 4 | 34 | 8A | 13 | 34 | 5E |
| 5 | 1A | 45 | 14 | 1A | 2F |
| 6 | 0D | A2 | 15 | 0D | 97 |
| 7 | 86 | D1 | 16 | 86 | 4B |
| 8 | C3 | E8 | 17 | C3 | A5 |
| 9 | E1 | F4 | 18 | E1 | 52 |

**Predict edge 2 aloud.** Trace the XOR taps. Number bits from 0 on the right. A6 is `10100110`. The old Q0, Q2, Q3 and Q4 are 0, 1, 0 and 0. Their XOR is 1. Shift right and insert 1 at bit 7 to get `11010011` (D3). At the same edge, the new high bit of BYTE is D0 XOR Q0, or 0 XOR 0. Shifting 52 right gives 29.

**Why 18 edges?** Edge 1 loads. Edges 2–9 process eight bits, least significant first. BUSY drops at edge 9. Edge 10 saves F4 in CIPHER and reloads the working registers with the return input and original seed. Edges 11–18 replay the same eight key bits. XOR twice with the same bit restores the input. The repeated STATE column shows that the seed was restored.

## SPN

Select **01**. This substitution–permutation network works on two four-bit halves of one byte. Open **SPN** and follow the sections for key rotation, encryption and decryption. MID and the internal BACK register are inside the core.

| Edge | CIPHER | DECRYPT | DONE | What happens with input 00 and key 00 |
|---:|---|---|---|---|
| 1 | 00 | 0 | 0 | Load PLAIN = 00 and K0 = 00. Both rotated keys are 00. |
| 2 | 00 | 0 | 0 | XOR with K0 gives 00. Substitute to get CC. Interleave to get F0. XOR with K1 stores MID = F0. |
| 3 | 2C | 0 | 0 | Substitute F and 0 to get 2 and C. XOR with K2 stores CIPHER = 2C. |
| 4 | 2C | 1 | 0 | Reload RX = 2C for the inverse path. |
| 5 | 2C | 1 | 0 | Undo K2 and substitution to get F0. Undo K1 and permutation to store internal BACK = CC. |
| 6 | 2C | 0 | 1 | Inverse substitution gives 00. Undo K0. RECOVERED drives the panel’s BACK = 00 and MATCH rises. |

**Show how CC becomes F0.** A small ROM implements a truth table. Addresses 0 through F return `C 5 6 B 9 0 A D 3 E F 8 4 7 1 2`. The permutation is fixed wiring. Source bits 0 through 7 go to positions `0 2 4 6 1 3 5 7`. CC has ones at 2, 3, 6 and 7. They land at 4, 6, 5 and 7, giving F0. K1 and K2 are left rotations of K0 by one and two bits.

## AES-128

Select **10**. Read each row below the phase indicators from left to right as four 32-bit words. The purple block shows only byte zero. With this vector the first byte is already 00 before completion, so use all four words and DONE.

~~~text
Input    00112233 44556677 8899AABB CCDDEEFF
Key      00010203 04050607 08090A0B 0C0D0E0F
Cipher   69C4E0D8 6A7B0430 D8CDB780 70B4C55A
Return   00112233 44556677 8899AABB CCDDEEFF
~~~

Follow **CTW0** during encryption, then **OUTW0** during decryption. Each entry is the first word of the live state. The other three words update alongside it.

| Edge | Operation | CTW0 | Edge | Operation | OUTW0 |
|---:|---|---|---:|---|---|
| 1 | Initial key XOR | 00102030 | 12 | Final key XOR | 7AD5FDA7 |
| 2 | Round 1 | 89D810E8 | 13 | Inverse 1 | 54D990A1 |
| 3 | Round 2 | 4915598F | 14 | Inverse 2 | 3E1C22C0 |
| 4 | Round 3 | FA636A28 | 15 | Inverse 3 | B458124C |
| 5 | Round 4 | 24724023 | 16 | Inverse 4 | E8DAB690 |
| 6 | Round 5 | C81677BC | 17 | Inverse 5 | 36339D50 |
| 7 | Round 6 | C62FE109 | 18 | Inverse 6 | 2D6D7EF0 |
| 8 | Round 7 | D1876C0F | 19 | Inverse 7 | 3BD92268 |
| 9 | Round 8 | FDE3BAD2 | 20 | Inverse 8 | A7BE1A69 |
| 10 | Round 9 | BD6E7C3D | 21 | Inverse 9 | 6353E08C |
| 11 | Final, skip mixing | 69C4E0D8 | 22 | Final, skip inverse mixing | 00112233 |

**Walk through AES128.** Start at the forward datapath. Each column is four bytes. On the first edge, `00112233 XOR 00010203 = 00102030`. For the next nine edges the same round logic is reused.

1. **SubBytes** uses each byte as an address into a substitution table.
2. **ShiftRows** rearranges byte connections across columns.
3. **MixColumns** combines the four bytes in each column using finite-field arithmetic and XOR. A multiplexer bypasses this stage in the final round.
4. **AddRoundKey** XORs the state with the expanded round key. The registers capture the result for the next round.

At edge 11 compare **all four** cipher words with the known answer above. Edge 12 starts from the ciphertext and last round key. Follow the reverse key schedule, inverse row wiring, inverse substitution, key XOR and inverse column logic. The last inverse round bypasses column mixing. At edge 22 the equality logic checks all 16 recovered bytes.

## Fault demo

1. Reset, select **00**, leave CUSTOM low and set **FLIP = 1**. Run again. Predict the result before edge 10.
2. CIPHER still displays F4. The return path XORs it with 01, so BYTE reloads F5. At edge 18, BACK is 53, DONE is 1, MATCH is 0 and ERROR is 1.
3. Clear FLIP. With reset high set **CUSTOM = 1**, click DATA and type **41**, then click KEY and type **37** in hex. Release reset and run LFSR to see **41 → 76 → 41**. Retry with KEY = 00 to show INVALID. An all-zero feedback register stays zero forever.
4. Restore CUSTOM and FLIP to 0 for the next presenter. SPN accepts a zero key. In AES, CUSTOM replaces only byte zero of the input and key. The remaining 15 bytes keep their example values.

### Questions to rehearse

| Faculty question | Answer to demonstrate |
|---|---|
| Why check ciphertext when MATCH is high? | Two incorrect operations could undo each other. Compare with a known ciphertext as well as the original input. |
| Does ERROR authenticate a message? | It compares with a saved original. The separate file host handles authentication. This panel demonstrates raw AES-128 block operations. LFSR and SPN are teaching examples. |
| Why can several gates operate in one cycle? | Combinational logic settles between edges. Registers commit the result together. Physical clock limits would require timing analysis on hardware. These are simulated edge counts. |
| Why does nothing move? | Check RESET = 0, START = 1, MODE other than 11, simulation enabled and INVALID = 0. Pulse reset if DONE is already high. Count rising edges only. |

## Team workflow

For a group rehearsal, one person can operate **main**, a second can trace the active core and a third can compare checkpoints against this guide. Rotate roles after each run.

| Area | Start here | A useful first change |
|---|---|---|
| Control and display | [Panel and engines](../scripts/build_multicore.py), especially Panel.panel | Label the active direction more clearly and check idle mode. |
| Serial datapath | [LFSR wrapper](../scripts/build_console.py) and [serial circuit](../hardware/logisim/serial_lab.circ) | Trace a second seed by hand and add a regression test. |
| SPN | [spn_core](../scripts/build_multicore.py) and [algorithm spec](ALGORITHM_SPEC.md) | Add a nonzero key example showing K1, K2 and MID. |
| AES | [Forward logic](../scripts/build_aes.py) and [aes_core](../scripts/build_multicore.py) | Add assertions for the first word at intermediate edges. |
| Verification | [Panel tests](../tests/test_console.py) and [interface](INTERFACE_SPEC.md) | Check default and custom vectors, idle, reset and faults. |

### Make a change safely

1. Clone [CryptoCore](https://github.com/SaamarthS/CryptoCore). If you want to contribute without write access, fork it first and clone your fork. From the root, run `git switch -c lab/my-change`. Read [working agreements](../AGENTS.md) and the [interface](INTERFACE_SPEC.md). The standalone panel holds DONE until reset. The batch interface has different timing.
2. For a visual experiment, use **File → Save As** on a separate copy. The rebuild command overwrites **CryptoCore.circ**. Record permanent changes in the corresponding builder so teammates can reproduce them.
3. For automated tests, install Python and Java, then run the following in PowerShell from the repo root. Adjust the JAR path to your installation. Skip the build line if you're only testing the checked-in project.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:LOGISIM_JAR = 'C:\path\to\logisim-evolution-3.7.2-all.jar'
$env:CRYPTOCORE_SIM_TESTS = '1'
.\.venv\Scripts\python.exe -m scripts.build_console
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_console.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
~~~

4. Confirm the simulator cases ran without skips. Reopen the regenerated file, repeat the three default runs and inject a fault. For a mismatch, record MODE, inputs, first differing rising edge, expected and observed values. Check the preceding phase and register enable first.
5. Review `git status --short` and `git diff --stat`. Update [progress](PROGRESS.md) with results and limitations. Commit the relevant builder, generated circuit, tests and docs together. Push your branch and open a pull request with the before/after trace. Keep private keys, uploads, virtual environments and simulator binaries out of Git.

See [demo and setup](DEMO.md) for the separate host workflow and [hardware design](HARDWARE_DESIGN.md) for more circuit detail.
