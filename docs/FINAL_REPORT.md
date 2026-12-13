# Hardware-Accelerated Cryptographic Co-Processor
RV College of Engineering · Applied Digital Logic and Design & Computer Organization · December 2026

## Objective and design
The demonstration moves cipher transitions into Logisim Evolution and uses a Python host to frame files and verify integrity. An examiner can observe the same transaction at three levels: input file, controller handshake and internal register state. The LFSR illustrates sequential feedback. The two-round SPN adds substitution, diffusion and a key schedule. A third circuit implements standard AES-128 encryption for GCM.

The stream core consumes one bit per processing edge. A four-tap XOR network drives the most-significant state bit while a second XOR inserts the encrypted bit into a byte shift register. A one-hot controller counts eight shifts. In the SPN, nibble ROMs implement a nonlinear S-box, a splitter rewires bit positions, and rotated keys feed XOR gates. Input RAM, a registered address counter and a final-word ROM allow the host to submit 256 bytes per JVM. The AES datapath iterates ten rounds over sixteen byte lanes and expands its round key in circuit. The host implements GCM counter handling and GHASH.

## Results
With LFSR seed 01 and input 00, the observed byte was 01 and the next state was 71. The SPN under key 00 mapped 00 to 2C. For AES-128, the simulator produced 69c4e0d86a7b0430d8cdb78070b4c55a on the FIPS example. Tests compare simulated output with independent software, reconstruct a binary image, reject ciphertext edits and exercise the RAM boundary. See PROGRESS.md for the final test run.

| 32-byte encryption | Total host wall time (s) | Inside JVM subprocess calls (s) | Observed rising edges | JVM launches |
|---|---:|---:|---:|---:|
| LFSR simulation | 0.610154 | 0.592238 | 320 | 1 |
| SPN simulation | 0.517105 | 0.501124 | 128 | 1 |
| AES-GCM simulation | 2.719934 | 2.654515 | 44 | 4 |

The same host measured 0.000152, 0.000070 and 0.006746 seconds for the respective reference paths. These single-run measurements include initialization and local machine load. JVM time is a subset of end-to-end time. The 44 AES edges comprise four AES calls, each with one load edge and ten round edges. Two calls generate H and the tag mask and two encrypt payload counters. Educational batch totals include priming and controller overhead. FPGA measurements require board deployment.

## Limitations and interpretation
Linear feedback and one-byte keys make the two teaching ciphers reversible demonstrations with weak secrecy. Their integrity derives from an independent host HMAC. AES-GCM uses a separate format and tag. The host loads files into memory. AES simulation launches a JVM for each 16-byte block, which limits practical file size. The project demonstrates functional partitioning and measurable logic timing. It establishes no physical speedup.

## Poster copy
**Question** — Can a file host delegate real cipher work to a clocked digital circuit and verify the returned bytes?

**Diagram** — File → Python framing → Logisim registers, FSM and datapath → output pins → host authentication and file recovery.

**Evidence** — Show the ninth rising edge of the LFSR, the SPN substitution ROM, the published AES answer, identical file hashes and a rejected one-bit edit. Caption the timing table with the byte count, backend and timing units.

## Viva prompts
- **Why reject a zero seed?** XOR feedback from an all-zero state always returns zero.
- **Why can the stream circuit decrypt?** Applying the same keystream XOR twice cancels it.
- **Which component remembers a round?** The clocked state and phase registers hold results between rising edges.
- **How does ROM implement Boolean logic?** Its address selects the truth-table row. Each output bit is a Boolean function of that address.
- **Why omit MixColumns on the last AES round?** FIPS 197 defines that final round as SubBytes, ShiftRows and AddRoundKey.
- **Where does integrity come from?** Educational frames use HMAC-SHA256. GCM combines GHASH with the encrypted initial counter to form its tag.
- **How can we tell Logisim did the work?** The adapter parses simulated output pins. Missing or invalid simulator output raises an error. The reference is exercised separately.
- **Why can a design with fewer edges take longer to run here?** Each JVM launch, circuit parse and event simulation consumes host time. Clock counts measure a different quantity.

## References
- [NIST FIPS 197, Advanced Encryption Standard](https://csrc.nist.gov/pubs/fips/197/final)
- [NIST SP 800-38D, GCM and GMAC](https://csrc.nist.gov/pubs/sp/800/38/d/final)
- [Logisim Evolution verification guide](https://github.com/logisim-evolution/logisim-evolution/blob/main/src/main/resources/doc/en/html/guide/verify/index.html)
