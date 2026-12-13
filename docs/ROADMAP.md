# Delivery backlog
Each ID is the matching issue number in the [GitHub tracker](https://github.com/SaamarthS/CryptoCore/issues?q=is%3Aissue). Use the tracker for current status, role ownership and dependencies. Estimates are student-hours before verification.

| ID | Work | Owner | Depends on | Hours | Labels |
|---|---|---|---|---:|---|
|1|Contracts, abstract reconciliation, PRD|A|—|2|documentation, MVP|
|2|Reference ciphers and known answers|C|1|3|software, MVP|
|3|XOR unit and batch transport|A/B|1|2|integration, digital logic, MVP|
|4|LFSR shift, feedback and XOR|B|1,3|3|digital logic, MVP|
|5|Start/done FSM, counters and I/O|B|4|3|digital logic, MVP|
|6|S-box, permutation and key schedule|B/C|2|3|digital logic|
|7|SPN round controller|B|6|3|digital logic|
|8|Binary host, integrity, adapter|A|2,3|3|software, integration, MVP|
|9|Cross-mode and tamper tests|C|4,5,8|2|testing, MVP|
|10|Dashboard and teaching views|A|8|2|software|
|11|Benchmark, final report, poster and viva|A/B/C|9|3|documentation, testing|
|12|AES-128 and authenticated GCM extension|B/C|9|16+|stretch|
|13|Physical synthesis and measurements|B|9, board access|8+|stretch, blocked|
|14|RAM batch buffering|A/B|5,8|4|integration|

Dec 13–15: freeze interfaces, establish simulatable baseline. Dec 16–18: compare independent implementations, finish SPN and UI. Dec 19–20: rehearse on demo machine, preserve test evidence. Dec 21: show XOR, register stepping, recovered file and rejected edit. Members work independently against the byte contract. When automation is unavailable use manual clock stepping. Retain the complete LFSR demonstration if AES or FPGA work slips.
