# System architecture
```mermaid
flowchart LR
  UI[Streamlit or CLI] --> Service[File service]
  Service --> Frame[CCR1 HMAC or CCG1 GCM]
  Frame --> Mode{Selected engine}
  Mode --> Ref[Python cipher or AESGCM library]
  Mode --> Adapter[Python Logisim adapter]
  Adapter --> JVM[Logisim Evolution 3.7.2]
  JVM --> Pins[Clock, result, busy, done]
  Pins --> Adapter
```

**Educational batch path.** The host validates the key, opens a temporary directory, writes a raw input RAM image and selects the final address in a marker ROM. Logisim reads up to 256 bytes per JVM. An address register and adder index RAM. LFSR state persists within the circuit. On a batch boundary the adapter loads the last reported state into the next batch. SPN uses byte-local state and a key register. The caller receives a frame only after successful processing.

**AES-GCM path.** The host constructs counter blocks, requests AES encryption for H, the tag mask and payload counters, performs XOR and GHASH, and verifies the tag before releasing plaintext. Each AES invocation starts its own JVM with sixteen input and sixteen key bytes. On a load edge the core captures the original key and whitened state. Ten subsequent edges update both. The FIPS-defined key expansion, S-box, ShiftRows, MixColumns and final-round selection all run inside the circuit.

```mermaid
stateDiagram-v2
  [*] --> Idle
  Idle --> Idle: start low
  Idle --> Run: start accepted, load operands
  Run --> Run: next active phase
  Run --> Done: final rising edge
  Done --> Idle: advance byte address
  Run --> Idle: asynchronous reset
```

| Datapath | Registers | Key schedule | Processing edges after load |
|---|---|---|---:|
| LFSR | 8-bit stream state, 8-bit shifting byte, phase flip-flops | Seed loaded once per stream | 8 |
| SPN | Key, input, middle and result bytes, phase flip-flops | Two fixed rotations by one and two | 2 |
| AES-128 | Sixteen state bytes, sixteen key bytes, Rcon, phase flip-flops | RotWord, SubWord, Rcon and XOR word chain on every round | 10 |

A one-hot phase chain ensures only one round enable is asserted on a processing edge. Reset clears the phase and data registers. The educational batch wrapper inserts one priming edge before the first load. Pin traces are sampled once per completed byte on the rising edge. The measured clock count includes load and wrapper activity. Software reference calls produce zero JVM launches.

**Errors.** Bad keys, malformed frames, wrong authentication tags, unavailable engines, incomplete traces, undefined output bits and subprocess timeouts abort the request. The CLI opens a new destination only after successful authentication and processing. The dashboard exposes the error without providing output.
