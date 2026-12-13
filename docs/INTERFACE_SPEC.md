# Interface v1

## Transport and handshake
Host bytes remain in file order. LFSR processes bits least significant first. SPN operates on a single byte. AES uses 16-byte column-major state, lane index 4c+r. Each AES request supplies 16 DATA constants and 16 KEY constants in increasing index order. The sixteen result pins are read in that order.

Educational batch transfer uses up to 256 input bytes per invocation. Input RAM at address i contains byte i. LAST is a 256×1 ROM with one at the last valid address. The adapter launches the installed JAR with `project.circ --tty table,halt --load input.hex`. A fresh temporary directory contains each request. Example input image:

```text
v2.0 raw
00 01
```

With SEED=01 the returned LFSR bytes are 01 and 70. Address 1 is the final word. The adapter confirms the exact number of completions. A zero-length educational message has no cipher transactions.

| Signal | Width | Contract |
|---|---:|---|
| START, RESET, CLK | 1 each | Start is sampled only when ready. Reset is active high and asynchronous. Registers capture rising edges. |
| BUSY, DONE | 1 each | BUSY covers processing. DONE marks a stable completed result for one clock period. |
| ADDR, DATA | 8 each | Address counter indexes the read-only-during-run input RAM. Counter advances on exit from DONE. |
| SEED or KEY | 8 | Nonzero LFSR seed or byte SPN key. AES supplies sixteen key bytes. |
| result, state | 8 each | Result at DONE. Only the LFSR returns a continuation state. |
| halt | 1 | Single transaction DONE, or LAST AND DONE for a batch. |
| clock_sample | 1 | Captures every clock transition for timing. The CLI suppresses halt from tabular output. |

The simulator prints data bits in most-significant-first text, separated into nibbles. The adapter strips grouping spaces, checks field widths and binary digits, then inspects done, busy and clock. Timeouts and partial responses are errors. See DEMO.md for manual memory loading.

## File formats
| Bytes | CCR1 educational frame |
|---|---|
| 0..3 | ASCII CCR1 |
| 4 | 01 for LFSR, 02 for SPN |
| 5..12 | Unsigned 64-bit big-endian ciphertext length |
| 13 onwards | Ciphertext followed by 32-byte HMAC-SHA256 |

HMAC input is the single cipher-key byte followed by the entire header and ciphertext. Supply an independent 32-byte MAC key. No keys are stored in the frame. Check HMAC with constant-time comparison and verify exact length before decryption. Reusing a stream seed repeats the keystream. The educational modes use explicit demonstration keys.

CCG1 consists of four ASCII magic bytes, a fresh random 12-byte nonce, ciphertext of original length and a 16-byte GCM tag. The magic bytes are AAD. A new frame obtains its nonce from the operating system CSPRNG. GCM requires nonce uniqueness for each key, so fixed fixture nonces are restricted to vector testing. The random construction carries a collision probability and the lab does not track key usage across machines. A valid frame may be opened by either backend.

**Execution modes.** SOFTWARE_REFERENCE and LOGISIM_SIMULATION are implemented. FPGA_HARDWARE is reserved and returns an unsupported-mode error. The batch CLI modes and raw memory transfer were exercised on 3.7.2. That version also advertises a test-vector GUI/CLI option. The automated comparison uses actual pin traces.
