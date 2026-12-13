# Algorithm specification
## Serial LFSR
Use an 8-bit Fibonacci register. Read Q0, shift right, and insert Q0 XOR Q2 XOR Q3 XOR Q4 into Q7. The characteristic polynomial is x^8+x^4+x^3+x^2+1. Seed is 01..FF. Consume each input byte least-significant bit first. XOR each input bit with the pre-edge Q0. Carry state across bytes. Repeating the operation from the original seed recovers the input. Seed 01 encrypts byte 00 to 01. Empty input consumes no clocks.

## Two-round teaching SPN
Block and key each occupy one byte. Use PRESENT's four-bit substitution C 5 6 B 9 0 A D 3 E F 8 4 7 1 2 independently on the high and low nibble. P interleaves the nibbles: source bits 0,1,2,3,4,5,6,7 move to 0,2,4,6,1,3,5,7. First whiten with K, then apply S, P and XOR ROL8(K,1). Finish with S and XOR ROL8(K,2). Invert these operations in reverse order. Key 00 and block 00 yield 2C (CC interleaves to F0, whose substituted value is 2C). Blocks are one byte, so no padding is required.
## Security boundary
Both ciphers are exhaustively searchable classroom examples. The LFSR repeats and is linear. Independent SPN blocks reveal repeated bytes. Separate 256-bit HMAC keys protect the frame. The tiny cipher key cannot provide confidentiality even when the frame is authenticated.

## AES-128/GCM
Key length is 16 bytes. AES state byte i occupies row i mod 4 and column floor(i/4). Initialize by XORing the input block with the key. Each of the ten round updates uses the expanded key. Rounds 1–9 apply SubBytes, ShiftRows, MixColumns and AddRoundKey. Round 10 omits MixColumns. Words in the updated key are obtained by XORing the previous-round word with the preceding new word. For the first word use RotWord/SubWord of the last previous word and XOR Rcon into its first byte. Rcon begins at 01 and doubles in the AES field modulo 0x11B. The source byte for row r, column c after ShiftRows is (r, c+r mod 4).

GCM supports 12-byte IVs and full-length 16-byte tags in this project. J0 = IV || 00000001. Payload blocks are XORed with AES_K(inc32(J0)), then consecutive counters. A partial last block consumes the needed leading keystream bytes. H = AES_K(0^128). Starting from zero, GHASH XORs each 128-bit block into the accumulator and multiplies by H in GF(2^128) modulo x^128+x^7+x^2+x+1. Input order is AAD zero-filled to a block boundary, ciphertext zero-filled separately, then two 64-bit big-endian bit lengths. A zero-length field adds no data blocks. Tag = GHASH XOR AES_K(J0). Decrypt verifies the tag before returning plaintext. The file wrapper authenticates ASCII CCG1 as AAD. The lower-level vector tests can use empty AAD. GCM applies no PKCS#7 padding.

| Known-answer fixture (hex) | Output |
|---|---|
| AES block 00112233445566778899aabbccddeeff, key 000102030405060708090a0b0c0d0e0f | 69c4e0d86a7b0430d8cdb78070b4c55a |
| GCM zero key and IV, empty plaintext and AAD | Tag 58e2fccefa7e3061367f1d57a4e7455a |
| Same key and IV, 16 zero plaintext bytes, empty AAD | Ciphertext 0388dace60b6a392f328c2b971b2fe78, tag ab6e47d42cec13bdf53a67b21257bddf |

See [FIPS 197](https://csrc.nist.gov/pubs/fips/197/final) and [SP 800-38D](https://csrc.nist.gov/pubs/sp/800/38/d/final). The Python reference uses the installed cryptography AESGCM implementation. The Logisim path implements AES in the simulator and GHASH on the host. The implementation is an academic prototype.
