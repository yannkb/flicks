# Flicks in Blood

Read `README.md` first: the rules of the port, the order of the crates and what was measured. The `AGENTS.md` above this folder is for the Rust code.

## Goals

1. **Never stops on a bad file.** 0 crashes on damaged and random input: run both halves of `compare/` on what `compare/*.py` makes.
2. **Same result as Rust.** 0 differences on the same input, but for those listed in `README.md`: `cmp` of the two outputs.
3. **Tests notice what breaks.** At least 95% (guess) of the breaks made on purpose that change the output fail `blood test`. Now: 40 of 42 for AC-3, all but two of more than 130 for Opus, 207 of 211 for H.264, all of 457 for H.265, all of 521 for VP9, 641 of 643 for AV1, all of 340 for `platform`, 171 of 177 for `gpu`, 205 of 206 for `client`, all of 292 for `metadata`, all of 283 for `subtitle`, all of 186 for `library`, 123 of 131 for `server`, 286 of 295 to 299 for `player` (and 24 of 27 for how it reads from afar), 67 of 88 for `desktop` and 132 of 197 for `screens`, where sizes and colours count as misses: under the goal.
4. **As fast as Rust.** At most 1.25 times its time (guess) for 10 minutes of sound, and never more than 3 times for anything: `time` of both halves. Now 0.6 to 1.1 for sound, 1.2 for H.264 with one thread and 1.4 with 8, 1.1 and 1.4 for H.265, 0.9 for VP9 with 1 or 8, 0.6 for AV1, 1.0 for hardware decoding and drawing, 1.1 for a request to a server, 1.7 through a proxy and 1.2 for merging, 1.5 for the first scan of a library and 1.1 for the next ones, 1.2 for names, 1.3 for subtitles (up to 4.5 for files that aren't UTF-8, over the goal), 0.5 to 1.1 for the server and 2.1 for its list of all films, 1.0 for the player alone and 1.5 for the app while a film plays (over the goal).
5. **All of Flicks.** The 21 crates that Flicks uses, in 8 steps. Now: all 8 on macOS, and the server on Linux, where it sends films as they are.

When they conflict, the lower number wins (confirmed by the owner on 28/12/2026).

## Principles

- One crate at a time: port, compare, break on purpose, review by someone who hasn't seen the work, then commit.
- A bug that Rust has as well stays until the Rust half is gone, and is listed in `README.md`. Decided against: fixing on the way, which would make the outputs differ.
- Only what Flicks uses is ported. Decided against: encoders, other rates and settings that nothing calls, and `core`, `net` and `store` (the owner, 01/01/2027).
- Known values in tests come from the Rust decoder, never from the port.
- Made-up films change their settings on the way. Films that didn't hid a crash in H.264.
- The user interface uses `pkg/ui` of Blood. Decided against: waiting for a port of Rune.
