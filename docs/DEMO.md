# December 21 lab demonstration

## Standalone Logisim demonstration

Open **hardware/logisim/CryptoCore.circ** with Logisim Evolution 3.7.2. This one file contains the clock, controller, storage, two-pass serial cipher and comparator. It works offline with Python and the browser closed.

1. Select the hand-shaped poke tool. Keep CUSTOM, RESET and FLIP low. Click the square START pin to set it to 1.
2. In Simulate, set the tick frequency to 4 or 8 Hz and enable automatic ticks. For manual stepping, disable automatic ticks and click the clock at the upper left. Each toggle advances half a period. Count transitions from low to high.
3. Watch T0 through T7. The first rising edge loads PLAIN = 52 and STATE = A6. Edge 2 produces STATE = D3 and BYTE = 29. Edge 9 completes the first pass with BYTE = F4. Edge 10 captures CIPHER = F4 and reloads the saved seed. DECRYPT rises. Edge 18 produces RECOVERED = 52, DONE_ALL = 1 and MATCH = 1. The registers hold these results even as the clock continues.
4. Set RESET high. Set FLIP high, leave START high, then release RESET. The XOR mask changes F4 to F5 on the return path. RECOVERED becomes 53 and ERROR rises. This comparator can check equality because the original is stored locally. Cryptographic authentication is a separate file-host operation.
5. For a custom demonstration, hold RESET high, clear FLIP, set CUSTOM high and use the poke tool to edit USERDATA and USERKEY in hex. Try 41 and 37. Release RESET to see 41 → 76 → 41. A zero seed raises INVALID and inhibits the initial load. To stop in idle, lower START before releasing RESET.

Scroll down to trace the one-hot controller, BUSY reduction, feedback taps, muxes, shift registers and comparison logic. The same LFSR and data register perform both passes. The circuit saves the original byte and seed at the first load. At the second load it reads the first pass result and the saved seed. Only the second pass can assert DONE_ALL. To rebuild from the existing serial_lab.circ run `python -m scripts.build_console`.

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
