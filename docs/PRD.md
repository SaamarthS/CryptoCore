# Product requirements
For the December 21 RVCE demonstration, a student must be able to open the circuit, single-step a known input, predict its next state, then recover an arbitrary binary payload through the host. The submitted abstract assigns about 75% of development to host software and 25% to logic. A simulated cipher is the central acceptance gate.

| User journey | Acceptance check |
|---|---|
| Student examines the XOR unit | All four combinations match the truth table in Logisim. |
| Operator encrypts text or an uploaded file | Host preserves all bytes, shows mode, and exports a versioned authenticated frame. |
| Operator decrypts a file | Header and tag are verified before decryption. Empty, odd and binary payloads round trip. |
| Examiner compares two implementations | Identical inputs generate identical raw ciphertext. Missing simulator causes an explicit error. |
| Digital designer inspects a transaction | Start accepts a seed and byte, clock advances the datapath, completion exposes stable output and continuation state. |
| QA changes a ciphertext bit | Host rejects the frame. |

Use deterministic lab vectors, explicit bit order, a local-only UI and reproducible tests. Host timing includes Python work and simulator startup when selected. Demo payloads should be small enough for interactive use. FPGA speed and security claims require separate evidence.

MVP covers the LFSR, software and simulator comparison, binary framing and integrity. The second teaching baseline uses a small explicitly specified SPN. AES-128/GCM is an extension. The abstract's 128-bit block diagrams apply to standard AES. HMAC on educational frames is a separate host operation.
