# CryptoCore Verilog lab

The [controller](rtl/cryptocore.v) shares state registers across [LFSR and SPN](rtl/byte_rounds.v) and [AES-128](rtl/aes_round.v). The register transfer level (RTL) design runs the same encrypt, reload, decrypt and compare sequence as the [Logisim panel](../../docs/LOGISIM_WALKTHROUGH.md). No Python or ROM files are needed for synthesis. Keep [aes_tables.vh](rtl/aes_tables.vh) on the Verilog include path.

## Watch a run

Install Icarus Verilog with `iverilog` and `vvp` on PATH. From the repo root run these commands.

~~~powershell
cd hardware/fpga
iverilog -g2005 -Irtl -s panel_tb -o panel.vvp rtl/cryptocore.v rtl/byte_rounds.v rtl/aes_round.v tb/panel_tb.v
vvp panel.vvp +waves
~~~

Open the resulting **panel.vcd** in a waveform viewer such as GTKWave. Expand **panel_tb → dut**. Add clk, stage, algorithm, phase, state, ciphertext, recovered, decrypt, done, match and error. Use hexadecimal for buses. Count rising edges starting with the first edge with start high after reset. The testbench changes the external inputs after acceptance to check that the stored operands and mode survive. Watch **algorithm** for the selected core.

[vectors.hex](vectors.hex) contains mode, input, key and flip, all in hex. The [testbench](tb/panel_tb.v) prints 24 samples per vector. Each line contains state, ciphertext, recovered, LFSR state, phase and six binary flags in order (busy, decrypt, done, match, error, invalid).

| Mode | First edge | Forward | Reload | Return | Expected result |
|---|---|---|---|---|---|
| 00 | Load 52 and A6 | 2–9 | 10 | 11–18 | F4 → 52 |
| 01 | Load 00 and 00 | 2–3 | 4 | 5–6 | 2C → 00 |
| 10 | Initial key XOR | 2–11 | 12 | 13–22 | 69C4E0D86A7B0430D8CDB78070B4C55A → original block |
| 00 with flip | Load 52 and A6 | 2–9 | 10 | 11–18 | F4 → 53, error high |

## Wiring contract

- Assert active-high asynchronous **reset** before the first transaction and between runs. On a rising edge with **start** high, latch **mode**, **data_in** and **key_in**. Mode 11 waits. Mode 00 rejects a zero seed. Changing mode during a run has no effect until reset. This differs from the Logisim panel's live reset decoder.
- For the byte algorithms connect data and seed/key to bits 7:0. Results are zero-extended. AES accepts all 128 bits of both operands, byte zero in bits 127:120. This is a raw AES block. File framing, authentication and the FPGA host transport are outside this module.
- **phase** is one-hot during each processing pass. **state** is the live work register. The LFSR captures **ciphertext** on reload, the other modes on the last forward edge. **flip** is sampled at reload and corrupts only bit zero of the first return byte. For AES this is bit 120.
- **done** holds the result until reset. **recovered**, **match** and **error** are valid at done. LFSR busy briefly falls before reload, so wait for done. The single-run console differs from the [batch handshake](../../docs/INTERFACE_SPEC.md).

## Verify changes

From the repository root, install the Python requirements. Enable Logisim as described in the [team guide](../../docs/LOGISIM_WALKTHROUGH.md) for the live comparison.

~~~powershell
$env:CRYPTOCORE_SIM_TESTS = '1'
python -m unittest discover -s tests -p test_rtl.py -v
~~~

Check for skips if Icarus or Logisim is unavailable. The tests compare final outputs against Python and an independent AES library, and default phases, status and available state signals against Logisim. The SPN internal MID register is absent from the Logisim panel outputs.

For generic synthesis from **hardware/fpga**, use Yosys or substitute `yowasp-yosys` for `yosys`.

~~~powershell
yosys -p 'read_verilog -Irtl rtl/byte_rounds.v rtl/aes_round.v rtl/cryptocore.v; synth -top cryptocore -noabc; check -assert; stat'
~~~

## When the college confirms the board

Record the board revision, FPGA part, oscillator, pin map, I/O voltages and toolchain. Add a board wrapper with synchronized reset release, debounced buttons and clock enables. Use the example operands and display one byte at a time to conserve pins. Run vendor synthesis, placement, routing and timing checks. Verify the same four vectors on hardware before reporting physical performance. The testbench clock is arbitrary. The application still reserves FPGA_HARDWARE for a future transport.
