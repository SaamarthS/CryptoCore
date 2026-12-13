# Architecture
```mermaid
flowchart LR
  UI[CLI or dashboard] --> Frame[Host framing and HMAC]
  Frame --> Backend{Selected engine}
  Backend --> Ref[Python reference]
  Backend --> Batch[Batch adapter]
  Batch --> Sim[Logisim JVM]
  Sim --> Batch
  Ref --> Frame
  Batch --> Frame
```
The host owns bytes, length, key validation, integrity and I/O. Each LFSR transaction accepts a byte and an 8-bit state. Q0 feeds the output XOR. Feedback and shifting occur in Logisim on rising clock edges. The adapter takes continuation state from the simulator for the next byte. For the SPN, a round consists of two nibble substitutions, a fixed wire permutation and XOR with a rotated key. See the algorithm and interface contracts.

```mermaid
stateDiagram-v2
  Idle --> Run: accepted start loads registers
  Run --> Run: shift and mix one bit
  Run --> Done: eighth bit captured
  Done --> Idle: next rising edge
```
A failed simulator invocation aborts the file operation. Software reference and physical FPGA are distinct execution choices. The latter is reserved.
