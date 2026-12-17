# Digital logic design
## Combinational foundation
| A | B | A XOR B |
|---|---|---|
|0|0|0|
|0|1|1|
|1|0|1|
|1|1|0|

XOR = A'B + AB'. Its two true cells are diagonal in a two-variable K-map. For a load/shift multiplexer, map D with load L as row and (seed,shift) in Gray order:

| L / (seed,shift) | 00 | 01 | 11 | 10 |
|---|---:|---:|---:|---:|
|0|0|1|1|0|
|1|0|0|1|1|

The two horizontal pairs yield D = L'·shift + L·seed. The 8-bit mux applies this bit equation to each lane. Registers provide the memory between evaluations. Physical wiring realizes rotations and permutations.

## Lab workbench and vectors
| Selectable circuit | Inputs → outputs | Single-step check |
|---|---|---|
| XorUnit | A,B → result (one bit each) | Try all four truth table rows. |
| SBox4 | A[4] → result[4] | 0 → C and F → 2. ROM contents are listed in ALGORITHM_SPEC. |
| Permutation | A[8] → result[8] | 02 → 04. |
| RotateKey | A[8] → result[8] | 80 → 01. |
| ByteRegister | D[8], EN, RESET, CLK → result[8] | EN=1, D=91, rising edge → 91. EN=0 holds. RESET=1 clears. |
| ShiftRegister | SERIAL, EN, RESET, CLK → result[8] | From zero, SERIAL=1, EN=1 → 80 on the first rising edge. |
| StreamDatapath | START, RESET, SEED[8], DATA[8], clock → result[8], state[8], status | Default 00 → 01 under seed 01. |
| SPNEncrypt / SPNDecrypt | START, RESET, KEY[8], input RAM and clock → result[8], status | Key 00 maps 00 ↔ 2C. |

The editable generators share the same register, gate, bus and control circuitry with the demonstration sheets. Named tunnels are electrical connections within one circuit. A bus list in the builder is ordered from bit zero upward.

## Clock controller
| State | Clock enables and datapath | Next |
|---|---|---|
| Idle | If START and ready, LOAD=1 captures input | First phase or idle |
| Active phase Ti | BUSY=1. Enable state transition or round register | Next phase |
| Final phase | Enable final result capture | Done |
| Done | Hold result, increment batch address on next rising edge | Idle |
| Any with RESET=1 | Asynchronously clear registers and phase chain | Idle |

A one-hot shift register advances the controller. Its OR reduction produces BUSY. Each phase bit is stored in a flip-flop. READY = NOT(BUSY OR DONE). The LFSR taps Q0,Q2,Q3,Q4 drive Q7. A second serial register inserts input bit XOR Q0 at the high end. The SPN uses an intermediate round register and two rotated round keys. Substitution is combinational ROM. No MixColumns is defined for the custom SPN.

Batch circuits use 256×8 input RAM, an 8-bit binary address counter built from an adder and register, and 256×1 LAST ROM. The RAM read port advances with ADDR. The first priming edge refreshes address zero. The manual one-byte LFSR circuit accepts DATA directly for easy probing.

## AES round datapath
The circuit has sixteen state registers and sixteen key registers, each 8 bits wide. Each lane reads the AES S-box in ROM. ShiftRows uses the source byte at row r, column (c+r) mod 4. For a column (a,b,c,d), total=a XOR b XOR c XOR d. The new first row is a XOR total XOR xtime(a XOR b), with cyclic equivalents for the other three rows. xtime is a 256×8 polynomial-doubling ROM. At T9 each mux selects the ShiftRows output directly. AddRoundKey follows in both cases. RotWord, SubWord and the hardware Rcon register generate the next key before the same capture edge.

## Verification
The automated suite reads actual output pins. It checks known answers, ROM/permutation truth tables, a reset-pulse fixture, register captures, software agreement and authenticated file recovery. lfsr_reset_test.circ asserts RESET across a clock interval during startup and verifies the controller recovers. For a visual walkthrough and RAM-file procedure see DEMO.md. Simulator correctness does not establish FPGA timing closure.

## Standalone three-core panel

CryptoCore.circ contains main, LFSR, SPN and AES128. A two-bit equality comparator for each engine drives its reset through RESET OR (MODE != engine ID). All three receive the same clock. Changing MODE clears the previous circuit. The panel ORs the one-hot phase buses since only the selected engine can run. S0 is the first processing interval after loading. The reload interval and completed state have no active processing phase.

The SPN uses separate forward and inverse nibble ROMs, fixed interleaving wires and two middle registers. Its key rotations are shared between directions. The AES forward circuit stores the final key and ciphertext. The return path first removes key 10. For a current expanded key with words W0 through W3, recover previous words 3, 2 and 1 by XORing adjacent current words. Recover word 0 with RotWord, SubWord and the reverse Rcon sequence starting at 36 hex. Inverse ShiftRows and inverse S-box lookup precede key XOR. The inverse column circuit adds four times the XOR of each opposite pair to both corresponding bytes before applying the forward column mixer. The last inverse round bypasses this mixer. Sixteen byte comparators contribute to MATCH.

All three engines latch their operands. FLIP is sampled on the return load and changes the least significant bit of the first ciphertext byte. The comparison uses the entire saved plaintext. See [the demo guide](DEMO.md) for inputs and timing.
