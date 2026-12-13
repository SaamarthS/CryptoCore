# Hardware design
| A | B | XOR |
|---|---|---|
|0|0|0|
|0|1|1|
|1|0|1|
|1|1|0|

Y = A'B + AB'. The two ones are diagonal in a two-variable K-map, so neither minterm combines. A two-input mux selects load or feedback: D = L·seed + L'·shift. In the three-variable K-map, the four cells for D=1 form two adjacent pairs (one for each selected data input). Each state register samples D only on an enabled rising edge. Clearing a register is asynchronous, active high.

| State | Active control | Next |
|---|---|---|
| Idle, start low | Hold | Idle |
| Idle, start high | Load seed and byte | Bit 0 |
| Bit 0..6 | Enable shift, compute ciphertext bit | Next bit |
| Bit 7 | Enable final shift | Done |
| Done | Result stable | Idle |

A one-hot shift register counts the eight processing edges. Serial byte shift feeds the mixed bit into the high end. After eight shifts the resulting bits are in original file order. Reset clears controller and data. Named nets let students inspect each D and Q. Examine seed 01, data 00 and then continue with the returned state. S-box ROM and fixed bit permutation illustrate table-driven combinational logic. RAM buffering is a separate system extension. See the lab guide for simulator checks.
