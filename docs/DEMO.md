# December 21 lab demonstration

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
