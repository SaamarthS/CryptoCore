# Hardware-Accelerated Cryptographic Co-Processor (AES-GCM / LFSR Stream Cipher)

A hybrid hardware/software cryptographic system combining a **Python host manager (75%)** with a **Logisim sequential FSM + SPN & LFSR digital logic circuit (25%)**.

## Quick Start

Run the executable launcher directly (starts the web dashboard and opens it in your browser):

```powershell
.\run
```

Or use `.\run.bat` (Windows) / `./run` (Git Bash/Linux/macOS):

- **Run Automated Tests**: `.\run --test`
- **Headless CLI Encrypt**: `.\run cli encrypt samples\mission_brief.txt locked.hcrypt --key "MySecret"`
- **Headless CLI Decrypt**: `.\run cli decrypt locked.hcrypt unlocked.txt --key "MySecret"`

## Architecture Walkthrough

1. **Prepares the File (`src/crypto_host.py`)**: Chops any text, image, or binary file into uniform 16-byte (128-bit) blocks and applies PKCS#7 padding.
2. **Scrambles Data in Hardware (`hardware/crypto_coprocessor.circ` & `src/hardware_sim.py`)**: Sends each 128-bit counter block and key to the Logisim co-processor (`FSM_Controller`, `LFSR_Keystream_32`, `SPN_SBox_Permute`), which runs a 4-round Substitution-Permutation Network with a 256x8 AES S-Box ROM, bit-rotation/ShiftRows wiring, and 4x32-bit Galois LFSRs ($x^{32} + x^{22} + x^2 + x + 1$) over 8 deterministic clock cycles.
3. **Locks & Seals the File (`src/crypto_host.py`)**: Computes a 128-bit **GF($2^{128}$) GHASH** authentication tag over the header AAD and ciphertext, packing everything into a tamper-evident `.hcrypt` container.
4. **Verifies & Unlocks**: Verifies the authentication tag in constant time before running CTR/SPN decryption in reverse. Any 1-bit modification immediately triggers a `TamperError`.
