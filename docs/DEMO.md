# December 21 lab demonstration

## Image lab

1. Start `python -m host.lab` from the repo root with Logisim configured. Visit [Image lab](http://127.0.0.1:8510/#image). Use the bundled demo generator or drop a PNG, JPEG, GIF, WebP or BMP up to 32 MiB onto the preview.
2. Pick a card or type a zero-based block number and press Enter. Each small strip represents 16 encoded file bytes. Brighter cells indicate higher byte values. The first four hex bytes are printed on each card. Block 0 includes the file header. The selection shows the entire block in file order, with amber zero fill for a short final block.
3. Leave the public example key in place and click **Encrypt block & play**. Only the selected block and key go to the local trace API. Logisim Evolution runs aes128.circ once. The browser replays its 22 samples, advancing one rising edge at a time. Click the timing diagram for falling edges.
4. Pause at T0 after edge 1. Read the input XOR key in State Q. Select a state byte to see its captured S-box output in the edge inspector. Step through nine full rounds, then show the last round bypassing MixColumns. DONE rises on edge 11. Download the 16 ciphertext bytes or export all pins to CSV.
5. For a repeatable check, upload [logisim-panel.png](logisim-panel.png) and select block 10 (bytes 160–175). With key `000102030405060708090A0B0C0D0E0F`, expect `773948BBABDCD5C1800CD884AF3D2039`.

This exercise demonstrates a single raw AES encryption. For whole-file authenticated encryption, use AES-128/GCM in File studio. GCM encrypts counter blocks and has different outputs. Use demo keys because the key is visible in the trace and CSV.

Optional browser test with the lab running, Python Playwright and Microsoft Edge installed: `python tests/image_lab_browser.py`.

## Standalone Logisim demonstration

**New to the team?** Follow the [Logisim walkthrough and contributor guide](LOGISIM_WALKTHROUGH.md) for the controls, clock traces, faculty questions and steps to change and test a circuit.

Open **hardware/logisim/CryptoCore.circ** in Logisim Evolution 3.7.2. The file contains three working subcircuits and a common control panel. It runs offline with the browser and Python closed. Use the project tree to inspect LFSR, SPN or AES128. Return to **main** to operate the shared controls.

### Run the three examples

1. Select the hand-shaped poke tool. Hold RESET at 1 while setting the two MODE bits. Click individual bits in the square MODE pin. Leave CUSTOM and FLIP at 0. Set START to 1 and release RESET to 0.
2. In Simulate, set the tick frequency to 4 or 8 Hz and enable automatic ticks. For single stepping, disable automatic ticks and click the clock at the upper left. Each click toggles one half-cycle. Count low-to-high transitions.
3. Watch S0 through S9. The active phase moves with the clock. DECRYPT rises for the return pass. At DONE, check MATCH and compare PLAIN with BACK. The results hold while the clock continues.
4. Raise RESET, choose another MODE and release RESET. The decoder holds unselected cores clear. Switching modes discards the previous result.

| MODE | Core | Default plaintext | Ciphertext | Recovered | Rising edges |
|---|---|---|---|---|---:|
| 00 | LFSR | 52 | F4 | 52 | 18 |
| 01 | SPN | 00 | 2C | 00 | 6 |
| 10 | AES-128 | 00112233 44556677 8899AABB CCDDEEFF | 69C4E0D8 6A7B0430 D8CDB780 70B4C55A | Same as input | 22 |
| 11 | Idle | All cores reset | | | 0 |

Each engine uses a load edge, its processing edges, a reload edge and the return processing edges. The LFSR shifts eight times per pass. The SPN executes two rounds per pass. AES runs ten forward and ten inverse rounds. The AES symbol shows the first byte. The three rows below it show all four 32-bit words in order. During processing these rows expose intermediate states. Read the final words when DONE is high.

### Experiments for the viva

- **Serial feedback.** On the first LFSR edge, STATE = A6 and BYTE = 52. On edge 2, STATE = D3 and BYTE = 29. Explain the four XOR taps and the serial input at bit 7.
- **Custom inputs.** Hold RESET high, set CUSTOM to 1 and edit DATA and KEY in hex. Try 41 and 37. LFSR yields 76 and recovers 41. A zero LFSR seed raises INVALID and inhibits loading. SPN accepts a zero key. In AES the two controls replace byte zero only. Bytes 1–15 retain the FIPS example values. The default AES key is 000102030405060708090A0B0C0D0E0F.
- **Fault injection.** Set FLIP to 1 before releasing RESET. The return path inverts bit zero of the first ciphertext byte. With the default LFSR vector, F4 becomes F5 internally and BACK becomes 53. MATCH falls and ERROR rises at completion. In AES, check the full recovered block. The equality comparator uses the retained plaintext. The separate file application implements GCM authentication.
- **Digital logic.** Scroll below the top panel to inspect MODE comparators and reset gating. Inspect each subcircuit for phase registers, XOR gates, muxes and key storage. AES uses the final encryption key to reconstruct earlier keys in reverse order. Inverse ShiftRows, inverse substitution, key XOR and inverse column mixing recover the original block. The final inverse round bypasses column mixing.

To regenerate the standalone file from serial_lab.circ and the builders, run `python -m scripts.build_console` in the repository root. The generated file includes all three cores.

## Start with the circuit

Run `python -m host.lab` from the repository root. Open [the processor workbench](http://127.0.0.1:8510/) and click **Open in Logisim**. The browser reads a complete Logisim capture. The desktop simulator has its own independent clock and opens the saved project. For identical results use the default serial example on both sides.

1. In serial_lab.circ locate the row of one-bit registers T0 through T7, then the OR chain below it. One high phase bit keeps BUSY asserted. The last phase shifts into DONE.
2. On the browser, select LOAD to inspect the initial sample. Click the clock in Logisim until its first rising edge and select T0 in the browser. The two multiplexers loaded seed A6 and input 52.
3. Predict the next value before pressing Step. Q0, Q2, Q3 and Q4 are 0, 1, 0 and 0. Their XOR inserts 1 into Q7. The register becomes D3. D0 XOR Q0 is zero, so the data byte shifts to 29. Compare the falling edge by clicking its low interval on the timing diagram.
4. At clock nine, DONE rises, BUSY falls, STATE is E1 and BYTE is F4. Swap the input to F4, keep A6 and run again. The last byte returns to 52. Export the raw samples as CSV.
5. Select the reset fixture to see the controller clear. In the circuit library open the teaching project to poke individual gate and register inputs. Logic lab provides interactive Boolean tables and a mux K-map.
6. Select AES-128. The down-stream combinational buses show values for the current Q. The next rising edge captures the result. T9 bypasses MixColumns. Use **Flip input bit 0** to compare paired Logisim captures with the same key. This is a raw AES block experiment. Use File studio for authenticated GCM.

Every capture attaches output pins to a temporary copy of the selected schematic. Each CSV row represents one sampled clock level. Phase bits identify the active interval after the edge. A shift consumes the feedback visible immediately before that edge. Orange register borders indicate changes from the preceding half-cycle. Regenerate the wired example with `python -m scripts.build_bench`.

## Run on the current machine
From PowerShell at the repository root:

```powershell
Set-Location D:\CryptoCore
python -m streamlit run frontend/dashboard.py
```

Open the loopback address printed by Streamlit. Select LOGISIM_SIMULATION and LFSR, keep the public demonstration keys, encrypt the text RVCE and download the frame. Switch to Decrypt, upload that frame, and download the recovered four bytes. They should read 52 56 43 45 in hex. Repeat with an image file. An encrypted frame needs decryption before an image viewer can open it.

To demonstrate rejection, make a separate altered copy and try decrypting it with the same keys:

```powershell
python -c "from pathlib import Path; p=bytearray(Path('encrypted.ccr').read_bytes()); p[-1]^=1; Path('altered.ccr').write_bytes(p)"
```

The dashboard shows an integrity error. Repeat with SPN and expand the first-block trace. The trace is a software explanation. The result labeled LOGISIM_SIMULATION comes from the circuit. Select AES-128/GCM to demonstrate standard authenticated encryption with a fresh nonce. Keep simulator AES examples short because every block starts a JVM.

## Show the digital logic
1. Open hardware/logisim/teaching_lab.circ in Logisim Evolution 3.7.2. Select XorUnit and use the poke tool on A and B. Show that the output is high for 01 and 10.
2. Select SBox4. Input A=0 produces C. Select Permutation and change A from 01 to 02. The output moves from 01 to 04. RotateKey maps 80 to 01.
3. Open hardware/logisim/lfsr.circ. Reset simulation, leave automatic ticks disabled and step half-cycles. The default seed is 01 and data is 00. On the first rising edge the seed loads, busy rises and the byte remains 00. After the next edge the state and byte are both 80. At the ninth rising edge done=1, result=01 and state=71. Follow the named Q0 and MIXED nets to explain why.
4. Open spn.circ with default key and input zero. Step past RAM priming, load, and two rounds. The final bus is 2C. Change the inverse circuit's RAM cell zero to 2C and the recovered output is 00.
5. Open aes128.circ and use the default FIPS fixture. At done, read out00 through out15 in order. Compare with the vector in ALGORITHM_SPEC. T9 selects the bypass around MixColumns.

## Manual RAM workflow
Open lfsr_batch.circ or either SPN circuit, reset the simulation, right-click INPUT_RAM, and load a Logisim memory file. For two sample bytes use the following image:

```text
v2.0 raw
00 01
```

In the LAST ROM, set address 0 to 0 and address 1 to 1. Leave START high and RESET low. Batch priming refreshes address zero. Count outputs only on rising edges with done=1. For LFSR seed 01 the first output is 01 and the next is 70. The halt pin marks the final byte for the CLI. The GUI operator stops ticking at that point.

## CLI, dependencies and tests
Python 3.10+ is required. This project was tested with Python 3.14, Java 25 and Logisim Evolution 3.7.2. On another machine use a virtual environment, install requirements.txt, then set LOGISIM_JAR to the full path to that version's JAR and optionally JAVA_EXE to the Java executable. On the development machine the adapter finds the Downloads installation and JDK automatically.

```powershell
python -m host.cli encrypt LFSR input.ppm sample.ccr --engine LOGISIM_SIMULATION
python -m host.cli decrypt LFSR sample.ccr recovered.ppm --engine LOGISIM_SIMULATION
Get-FileHash input.ppm,recovered.ppm
$env:CRYPTOCORE_SIM_TESTS = '1'
python -m unittest discover -s tests -v
python -m benchmarks.run
```

CLI keys are prompted privately. Use a new output path. Byte-key modes also require the same independent 32-byte HMAC key for both operations. The dashboard's defaults are public lab fixtures. Without the simulator test flag, unittest explicitly skips JVM-backed tests. Java needs access to its normal user preferences on Windows.

## Regenerate editable schematics
```powershell
python scripts/build_circuits.py
python -m scripts.build_aes
python -m scripts.build_lab
```

The checked-in circuits open directly. Regeneration replaces the generated sheets, so apply permanent schematic changes to the corresponding builder and verify the resulting circuits.
