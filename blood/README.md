# Flicks in Blood

A rewrite of [Flicks](https://github.com/anomalyco/flicks) from Rust to Blood, crate by crate. Written with AI agents.

## Rules
- The Rust crate stays beside its port, as the reference, until the whole is done.
- A crate counts as ported when its tests are ported and pass, and the port and the original print the same for the same random and real files (`compare/`, with the Rust half in `crates/*/examples/`).
- Hostile files and network input never end the program: every length is checked before it is used.
- Speed is measured against the Rust release build on the same input. More than 3 times slower isn't done.
- Notices stay: see `../THIRD_PARTY_NOTICES`. No GPL code.

## Licence
12 crates are MIT OR Apache-2.0 (94,744 lines): their ports carry the same licence and may be published.
The other 12 (36,345 lines) are UNLICENSED: a port of them stays on this Mac until Anomaly licenses or allows it.

## Order

| Step | Crates | Rust lines | May be published | State |
|---|---|---|---|---|
| 1 | `container`: bits, MP4, Matroska | 14,496 | yes | bits done |
| 2 | `mpegts`, `testkit` | 3,943 | yes | |
| 3 | `aac`, `ac3`, `opus` | 16,886 | yes | |
| 4 | `h264`, `hevc`, `vp9`, `av1` | 53,644 | yes | |
| 5 | `platform`, `gpu`: hardware decoding and drawing | 5,775 | yes | |
| 6 | the protocol, from a description and not from `client` | 2,625 | yes | |
| 7 | `metadata`, `library`, `server`, `subtitle` | 15,138 | no | |
| 8 | `audio`, `player`, `ui`, `desktop` | 9,461 | no | |
| 9 | `core`, `net`, `store`: nothing uses them yet | 9,121 | no | |

## Measured
Apple silicon, 60 MB of random bytes, median of 5 runs, Blood against Rust (28/12/2026):

| What | Rust | Blood | Same result |
|---|---|---|---|
| Fields of 1 to 13 bits | 190 ms | 158 ms | yes |
| Exp-Golomb codes | 3,269 ms | 2,362 ms | yes |
| Escape, unescape, find NAL units | 172 ms | 142 ms | yes |

100,000 random cases of every bit operation give the same 72 MB of text.
