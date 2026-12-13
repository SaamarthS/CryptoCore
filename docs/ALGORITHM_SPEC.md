# Algorithm specification
## Serial LFSR
Use an 8-bit Fibonacci register. Read Q0, shift right, and insert Q0 XOR Q2 XOR Q3 XOR Q4 into Q7. The characteristic polynomial is x^8+x^4+x^3+x^2+1. Seed is 01..FF. Consume each input byte least-significant bit first. XOR each input bit with the pre-edge Q0. Carry state across bytes. Repeating the operation from the original seed recovers the input. Seed 01 encrypts byte 00 to 01. Empty input consumes no clocks.

## Two-round teaching SPN
Block and key each occupy one byte. Use PRESENT's four-bit substitution C 5 6 B 9 0 A D 3 E F 8 4 7 1 2 independently on the high and low nibble. P interleaves the nibbles: source bits 0,1,2,3,4,5,6,7 move to 0,2,4,6,1,3,5,7. First whiten with K, then apply S, P and XOR ROL8(K,1). Finish with S and XOR ROL8(K,2). Invert these operations in reverse order. Key 00 and block 00 yield 2C (CC interleaves to F0, whose substituted value is 2C). Blocks are one byte, so no padding is required.
## Security boundary
Both ciphers are exhaustively searchable classroom examples. The LFSR repeats and is linear. Independent SPN blocks reveal repeated bytes. Separate 256-bit HMAC keys protect the frame. The tiny cipher key cannot provide confidentiality even when the frame is authenticated.
## Extended architecture
For standard AES-GCM, use 128-bit AES encryption, unique 96-bit nonces per key, inc32 counters, GHASH over padded AAD and ciphertext with bit lengths, and a 128-bit tag. No PKCS#7. A library reference can validate future circuit vectors.

