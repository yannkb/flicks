# Flicks in Blood

A rewrite of [Flicks](https://github.com/anomalyco/flicks) from Rust to Blood, crate by crate.

## Rules
- The Rust crate stays beside its port, as the reference, until the whole is done.
- A crate counts as ported when its tests are ported and pass, and the port and the original print the same for the same random and real files (`compare/`, with the Rust half in `crates/*/examples/`).
- Hostile files and network input never end the program: every length is checked before it is used.
- Speed is measured against the Rust release build on the same input. More than 3 times slower isn't done.
- Notices stay: see `../THIRD_PARTY_NOTICES`. No GPL code.

## Licence
12 crates are MIT OR Apache-2.0 (94,744 lines): their ports carry the same licence.
The other 12 (36,345 lines) are marked UNLICENSED. Anomaly allowed their port, as the owner of this fork reported on 28/12/2026. It is not under an open licence: all rights stay with Anomaly.

## Before the first build
`scripts/awslc.sh` puts AWS-LC, for TLS and P-256, into `client/vendor/awslc`. It isn't in the repository. The script checks its SHA-256.

`scripts/linux.sh OUT [CPU]` builds `flicks` for Linux on x86-64 from a Mac with nix: one static program of 12 MB that needs nothing installed.

## Order

| Step | Crates | Rust lines | Open licence | State |
|---|---|---|---|---|
| 1 | `container`: bits, MP4, Matroska | 14,496 | yes | done |
| 2 | `mpegts`, `testkit` | 3,943 | yes | done: `mpegts` is `container/mpeg`, `compare/` does what `testkit` did |
| 3 | `aac`, `ac3`, `opus` | 16,886 | yes | `aac` done, without its encoder (1,470 lines), which nothing in Flicks uses; `ac3` done; `opus` done for 48 kHz, the only rate Flicks asks for |
| 4 | `h264`, `hevc`, `vp9`, `av1` | 53,644 | yes | done, without their draft modes, which nothing in Flicks uses |
| 5 | `platform`, `gpu`: hardware decoding and drawing | 5,775 | yes | done for macOS. No encoder for Windows or Linux, see "On Linux" |
| 6 | `client`: the protocol | 2,625 | no | done for macOS and Linux |
| 7 | `metadata`, `library`, `server`, `subtitle` | 15,138 | no | done, with the `flicks` command (`flicks.main`). On Linux, `server` sends films as they are |
| 8 | `audio`, `player`, `ui`, `desktop` | 9,461 | no | done for macOS: `audio` is `sound`, `ui` is `screens`. What only eyes and ears can judge is left, see "The app" |
| 9 | `core`, `net`, `store`: the heart of a password manager, which nothing in Flicks uses | 9,121 | no | not ported (01/01/2027). They go with the rest of Rust and stay in the history of git. `net` speaks iroh, which `anomalyco/blood-p2p` replaces with another protocol |

## Measured
Apple silicon, 60 MB of random bytes, median of 5 runs, Blood against Rust (28/12/2026):

| What | Rust | Blood | Same result |
|---|---|---|---|
| Fields of 1 to 13 bits | 190 ms | 158 ms | yes |
| Exp-Golomb codes | 3,269 ms | 2,362 ms | yes |
| Escape, unescape, find NAL units | 172 ms | 142 ms | yes |

100,000 random cases of every bit operation give the same 72 MB of text.

MP4, against the same functions in Rust:

- 149 films in every shape ffmpeg makes (9 video and 19 audio codecs, whole and in fragments, MP4 and MOV) read the same: every field, every sample.
- 47,537 damaged copies of them read the same, with the same errors, and none ends the program.
- Each of the 149 films and of 4,500 damaged ones written again in 9 ways, and as a stream, gives the same bytes (1 GB).
- A film of 2 hours with 496,938 samples opens in 11.5 ms (Rust 12.1), in fragments in 40 ms (Rust 114).

Differences on purpose: films are written in memory only, and titles longer than 65,535 bytes are cut instead of breaking the file.

Matroska and WebM, against the same functions in Rust:

- 136 films in every shape ffmpeg makes read the same: every field, frame, cue and seek. So do 1,088 copies of them written again in 8 ways, with every kind of lacing.
- 45,000 damaged copies and 15,000 films made with extreme times read the same, with the same errors, and none ends the program.
- The 136 films, 4,000 damaged ones and 3,000 with extreme times, each written again in 8 ways, give the same bytes (1.2 GB).
- A film of 2 hours with 496,938 frames opens in 2.2 ms (Rust 1.3), is indexed in 51 ms (Rust 60), and all its frames are read in 67 ms (Rust 444).

Differences on purpose: films are written in memory only, a tick longer than 2^32 ns is refused when writing, the default duration of a frame times its place in a block stops at 2^64 ticks, and the texts of I/O errors.

Transport and program streams, against the same functions in Rust:

- 324 films ffmpeg makes (7 kinds of file, 9 video and 15 audio codecs) and 120,000 damaged copies read the same: streams, units, times, warnings and errors. None ends the program.
- The heads of 3,000,000 random frames of sound read the same.
- 20,000 made-up language names read the same.
- A transport stream of 2 hours (243 MB) opens in 88 ms (Rust 99), a program stream (601 MB) in 225 ms (Rust 242).

Differences on purpose: clocks stop at 2^63 instead of starting again, and the texts of errors.

Bugs of the Rust reader that the port still has, so that both can be compared. To fix once the Rust half is gone:

- A unit has wrong bytes when the head of its PES packet goes over two transport packets: the rest of the head is taken for content.
- A unit with garbage between its packets can't be read, though the scan finds its end.
- A transport packet sent twice, which H.222.0 allows, counts twice (seen in the code, not tried).

`compare/films.py` makes and damages the films.

AAC, against the same decoder in Rust (28/12/2026):

- 682,000 frames and files give the same samples, bit for bit, or the same error; 427,000 of them are decoded. They come from 57 files made by ffmpeg and Apple's encoder, from made-up frames that use every part of AAC-LC, and from damaged copies of both. None ends the program.
- 10 minutes of stereo decode in 1.13 to 1.18 s (Rust 1.17 to 1.20).
- Three made-up sounds of 393 bytes and what they decode to are in the tests. Broken on purpose in 14 ways, one at a time, the decoder fails a test each time.

AC-3 and E-AC-3, against the same decoder in Rust (28/12/2026):

- 379,000 frames and files give the same samples, bit for bit, or the same error; 275,000 of them are decoded. They come from files made by ffmpeg, from made-up frames that use every part of the format Rust decodes, and from damaged copies of both. None ends the program.
- 10 minutes of 5.1 decode in 2.2 s, as AC-3 or E-AC-3 (Rust 2.0).
- Seven made-up sounds of 1.5 KB and what Rust makes of them are in the tests. Broken on purpose in 42 ways, one at a time, the decoder fails a test in 40. The other two change less than a millionth of the sound, and only the comparison sees them.

Not there: the control of the dynamic range, which Flicks turns off, enhanced coupling and the adaptive hybrid transform, which Rust refuses as well.

A suspected bug of the Rust decoder that the port still has: a ratio kept for a channel that isn't used any more counts when all ratios are 0, which should mean that nothing is stored (not checked against the standard).

Opus, against the same decoder in Rust (28/12/2026):

- 1,220,000 heads and packets give the same samples, bit for bit, or the same error; 1,001,000 of them are decoded. They come from 79 files made by ffmpeg, the 12 test files of RFC 8251, random packets with up to four streams, lost packets, and damaged copies. None ends the program.
- For that, two functions of the Rust copy (`exp2` and `cos` of 32 bits) are rounded from 64 bits, as in the port: Apple's own differ in the last bit. Against the crate as it is, no 120 samples in a row differ by more than 5 millionths of the loudest of them.
- All 20,075 packets of the RFC 8251 files leave the reader in the state that the files give.
- 10 minutes decode faster than in Rust: stereo music in 2.2 s (Rust 3.5), speech in 1.1 s (Rust 1.5), six channels in 6.3 s (Rust 9.4).
- 18 made-up sounds and what Rust makes of them are in the tests. Of more than 130 ways to break the decoder on purpose that change what it gives, the tests miss two, and the comparison sees those.

Not there: other rates than 48 kHz, the copy of a lost packet that the next one can have (FEC), and leaving out the first samples, which is up to the player. Each new decoder makes its tables again, in 0.4 ms.

`compare/sounds.py` makes and damages the sounds.

H.264, against the same decoder in Rust (28/12/2026):

- 37 films made by ffmpeg, as they are and as MP4, give the same pictures and errors with 1, 3 and 8 threads.
- 11,500 damaged copies of them and 43,500 made-up films with random settings and noise give the same with one thread. 18,000 of the made-up ones can change their settings or size on the way. None ends the program.
- With several threads, the same pictures come in the same order. In damaged films, parts that never came can hold other samples, as in Rust: they keep what was there before. With that overwritten, 1, 2 and 8 threads give the same samples.
- 240 pictures of 1920x1080 decode in 2.74 s with one thread (Rust 2.35), 0.99 s with 4 (Rust 0.72) and 0.77 s with 8 (Rust 0.54). With 8, the workers wait more than in Rust.
- 54 made-up films and what Rust makes of them are in the tests. Of 211 ways to break the decoder on purpose, the tests notice 207. Of the other four, one changes nothing, and no film of 4,000 shows the other three.

Not there, as in Rust: interlaced films, more than 8 bits, and other colours than 4:2:0. With several threads, an error in a picture comes some pictures later, and only the first of each batch is told.

Bugs of the Rust decoder that the port still has:

- A film that is started at a picture without others but not marked as a new start fails there with `frame number gap exceeds the supported reference limit`. The Mac's hardware plays it.
- After new settings with smaller picture numbers, the number of missing pictures is counted from a number that can't be any more. A debug build of Rust stops there.
- A change of the order of pictures that is of a kind that can't be adds an empty place to the list for good.

H.265 (HEVC), against the same decoder in Rust (28 and 29/12/2026):

- 45 films made by ffmpeg, as they are and as MP4, give the same pictures and errors. For six of them, ffmpeg gives the same samples.
- 18,000 made-up films with random settings and noise, 13,600 whose slices follow the grammar to the end (with tiles, lines that start on their own, slices that go on with others, and samples stored as they are) and 15,200 damaged ones give the same with one thread. None ends the program.
- 2 and 8 threads give the same samples as one, also in damaged films.
- 60 pictures of 1920x1080 decode in 0.98 s with one thread (Rust 0.89) and 0.34 s with 8 (Rust 0.25). With 10 bits: 1.05 s (Rust 0.98) and 0.38 s (Rust 0.29).
- 50 made-up films and what Rust makes of them are in the tests. Of 520 random ways to break the decoder, 9 don't compile and 54 change nothing in any film tried. The tests notice the other 457, 24 of them thanks to films chosen for them or tests of their own.

Not there, as in Rust: other colours than 4:2:0, more than 12 bits, and the tools of later editions.

Different from Rust, only for films that can't be:

- A number of tiles that is too large for 32 bits fails with `too many tiles`. Rust crashes.
- Slices of one picture whose settings differ in size, bits or grid fail with `SPS changed within a picture`.
- Where Rust stops inside of a picture and makes the rest grey (`internal error while decoding a picture`), such as for a list of no pictures, the slice fails with `reference index out of range` and what was decoded stays.

`compare/pictures.py` makes and damages the films. Those that follow the grammar were made by a copy of the decoder, changed to write bits where it reads them; it isn't in this folder.

VP9, against the same decoder in Rust (29/12/2026):

- 50 films, made by ffmpeg or from its films with new heads (other sizes on the way, pictures that aren't shown), give the same pictures and errors with 1 and 8 threads.
- 7,600 made-up films with random settings and noise, from 1x1 to 16384x4096, and 5,500 damaged ones give the same with one thread. None ends the program.
- Several threads (2, 5, 8 and 64 were tried) give the same pictures as one, also in damaged films.
- 60 pictures of 1920x1080 decode in 0.73 s with one thread (Rust 0.81) and 0.29 s with 8 (Rust 0.31). 40 pictures with 10 bits: 0.57 s (Rust 0.65) and 0.22 s (Rust 0.24). At a very high bitrate it is a tenth slower than Rust.
- 54 made-up films and what Rust makes of them are in the tests. Of 600 random ways to break the decoder, 28 don't compile and 51 change nothing in any film tried. The tests notice the other 521, 24 of them thanks to films chosen for them.

Not there: other colours than 4:2:0. Rust decodes them, but the player refuses them. Here they fail with `unsupported: only 4:2:0 video`. The size to show a picture at isn't given either, nor whether it is a key picture.

The noise ends many pictures early, so rare mixes deep in a picture are tried less often than the number of films suggests.

`compare/frames.py` makes and damages the films.

AV1, against the same decoder in Rust (29/12/2026):

- 44 of 46 films, from the AOM test files and SVT-AV1, give the same pictures with 1, 2, 4 and 10 threads. The other two have no colours and are refused.
- 10,000 made-up films with random settings and noise, 6,000 damaged copies of real ones and 120,000 small damaged films give the same with one thread, but for what is refused below. None ends the program. Rust crashes on 14 of the small ones.
- Several threads give the same pictures as one (77,000 films without errors, with 4 and 5 threads). With errors, they come at another time, as in Rust.
- 60 pictures of 1920x1080 decode in 0.81 s with one thread (Rust 1.42) and 0.48 s with 8 (Rust 0.74). With 10 bits: 1.45 s (Rust 1.97) and 0.62 s (Rust 0.84). At a very high bitrate: 2.5 s (Rust 3.2) and 1.5 s (Rust 1.7). Best of 5, while other programs ran.
- 48 made-up films, 8 small ones and what Rust makes of them are in the tests. Of 750 random ways to break the decoder, 28 don't compile and 79 change nothing in any film tried. Of the other 643, the tests noticed 617. Films were then added for 24 of the 26 they missed. In the last 200, tried after the rest, it was 172 of 177.
- A film of 200 KB with 20,000 pictures of 8x8 takes 54 MB (Rust 18). The review found that it took 1.3 GB, and a film of 219 bytes that never ended: both are in the tests.

Not there: other colours than 4:2:0, and more than 10 bits. Rust decodes some of them, but the player refuses them. Here they fail with `only 4:2:0 video with 8 or 10 bits`, and so does what comes after, up to a head that can be decoded.

Different from Rust, only for films that can't be:

- A block from a picture that is more than twice as large, or less than a sixteenth, fails with `reference frame size`. Rust decodes something, or crashes.
- A picture made from one with another number of bits fails with `reference frame format differs from the current frame`.

As in Rust: data that shows the same large picture again and again gives a copy each time, so one part with thousands of them takes much memory.

The noise reaches all kinds of blocks, but mixes that only a real encoder makes are tried by the 44 films alone.

`compare/obus.py` makes and damages the films.

Hardware decoding and encoding (`platform`), against the same functions in Rust (29/12/2026):

- 19 films made by ffmpeg, opened in 7 ways, are read, decoded and encoded again the same. Of the encoded film, one unit (SEI) of the first picture is left out: the Mac changes it on every run, also in Rust.
- 400,000 damaged settings and the pictures of 50,000 damaged films are read the same.
- 11,500 damaged films decode the same, and 3,500 decoded and encoded again give the same bytes. None ends the program. For that, both halves wait after each picture: otherwise even Rust differs from itself in 32 of 3,000, as the Mac finishes pictures at other moments.
- 11 sounds at 6 rates give the same AAC, bit for bit.
- 240 pictures of 3840x2160 with 10 bits decode in 1.4 s, as in Rust, with 25 MB of memory in both.
- Of 524 random ways to break it, 36 don't compile and 148 change nothing in any film tried. The tests notice the other 340, 21 of them thanks to tests added for them.

Drawing (`gpu`), against the same functions in Rust (29/12/2026):

- 18,000 random pictures of all kinds of colours, sizes and cuts give the same errors and the same pixels, but for 136 of 169 million bytes, which are one step of 255 apart.
- A picture of 3840x2160 takes 2.5 ms, and 3.6 to 3.7 ms with HDR, as in Rust (best of 8). Blood's times vary more.
- Of 204 random ways to break it, 27 change nothing. The tests notice 171 of the other 177. Five of the rest move at most 42 bytes of 28 million by one step, and one writes behind the end of a buffer.

Different from Rust:

- `pkg/ui` shows finished pictures only. So a film is drawn into a picture of its own, in sRGB, and `draw` waits for it. Rust draws into the window, which saves one step.
- `import` takes a picture of the decoder only, not any buffer.

Not there: `permissions`, which is for Windows only, and the priority of the thread that shows the film, which belongs to the player.

Tests need the hardware of a Mac with Apple silicon. Other versions of macOS could encode a little differently: the tests allow for some of that.

`compare/hardware.py` makes and damages the films, `compare/colors.py` makes the pictures.

The protocol (`client`), against the same functions in Rust (29/12/2026):

- 858,000 random names, addresses, links, catalogs, keys, messages and libraries to merge give the same text.
- 47,000 answers of a server, good and damaged, in pieces of all sizes, are read the same: status, body, kind of error.
- 3,000 signatures made on each side are good on the other.
- Of 76 kinds of certificates 72 are judged the same, and 4 are refused that Rust takes. 7 public sites are taken and 5 bad ones refused by both.
- With the real server in Rust it pairs, lists, saves progress and downloads 252 MB byte for byte. Each side goes on with the data folder of the other.
- 252 MB of films download in 0.42 to 0.48 s from this machine. Rust takes 0.51 to 0.52 s for 189 MB.
- A request to the server takes 0.5 ms as in Rust, and 1.5 ms through a proxy (Rust 0.9), for which the certificate is checked each time.
- 60,000 files of 3 servers are merged in 133 to 141 ms (Rust 117 to 121).
- Of 250 random ways to break it, 28 change nothing and 16 don't compile. The tests notice 205 of the other 206.

Different from Rust:

- Signatures have a random number in them, not one made from the message (RFC 6979).
- Refused here only: an RSA or EC key that isn't for signing, an authority in between that isn't for certificates, a trusted authority that has expired, isn't marked as one, is for clients only or calls something critical that nobody knows, a server's certificate for clients by Netscape's old mark or with the name of its issuer, and compact public keys (tag 5).
- TUBITAK's root is left out: Rust takes it for names in `.tr` only.
- Each connection is a new one for TLS. Rust takes up the last one.
- A capital sigma at the end of a word sorts as in the middle of one.
- JSON: half a surrogate pair is read as U+FFFD, not refused. Twice the same `error`, or a list for an object, may be read otherwise.
- A download that is started while it is being paused waits for the old one to end. In Rust both can write for a moment.
- A head between 408 KB and about twice that is refused. In Rust it depends on how the bytes arrive.
- Paths have to be UTF-8, and the texts of errors of the system and of TLS differ.

`compare/answers.py` makes and damages what is read, `compare/certificates.py` makes the certificates and runs both halves.

Names and TMDB (`metadata`), against the same functions in Rust (31/12/2026). The tests notice all 292 random breaks that change the output. 55,168 names take 152 ms (Rust 126). Different from Rust:

- JSON with half a surrogate pair, or with a number too large for a float, is read and not refused.
- TMDB is asked over TLS 1.3 only, without redirects, gzip or a proxy from the environment.
- Pictures are stored with the rights 0644 before the umask, not 0666.
- A title that the search of TMDB gives under another name only is found too (01/01/2027): "Le Voyage de Chihiro", "The Office US". When no result has the title, all names of up to five of them are asked for, a request each. With the right year the part after a colon is enough, and "Version Longue", "- Movie 01 -" and a second name after a hyphen are left out. The right year comes before the next one, and an answer that can't be read is passed over. A trial of this on a real library found 384 of the 416 videos that Rust's way misses.

Subtitles (`subtitle`), the same way (31/12/2026). The tests notice all 283 random breaks that change the output; 28 change nothing, 5 don't compile and 1 never ends. 345,316 cues take 372 ms (Rust 290). Files that aren't valid UTF-8 take 3.4 to 4.5 times as long as in Rust: that time is spent in `std.text.from_utf8_lossy`.

The films of the folders (`library`), against the same functions in Rust (31/12/2026):

- After each of 720 random changes to folders with films, good and damaged, both have the same tables. So do 24,000 steps of an earlier version.
- The tests notice all 186 random breaks that change the output. 42 change nothing and 11 don't compile.
- A first scan of 4,000 folders with one film each takes 2.7 to 2.9 s (Rust 1.9). One new film beside 16,000 folders takes 0.68 s (Rust 0.64).

Different from Rust:

- A scan doesn't wait for the disk at each commit (`synchronous=normal`): after a power cut the last writes can be missing, which the next scan finds again.
- On macOS a file name keeps the case it was asked with, and a folder under `/System/Volumes/Data` is stored by its short path.
- Half a surrogate pair in tags that were edited by hand is read as U+FFFD.
- A time past the year 2262 is stored as the largest number, not as 0.
- A folder given to `scan_changed` with a slash at its end gives other rows for folders.

`compare/names.py`, `compare/cues.py` and `compare/folders.py` make what both halves read.

The server (`server`), asked the same things as the server in Rust (31/12/2026). Both give the same answers, files and tables, but for what is listed below:

- HLS: 5,742 requests for 132 good films and 48 damaged ones, with the pictures and sound that are encoded compared by what they show.
- The library: 1,282 requests to folders that change meanwhile, 1,294 edits and uploads, and 3,102 edits and searches with a made-up TMDB.
- Pictures taken from films: 1,004 of 1,005 damaged films give the same file or the same refusal.
- The `flicks` command: 116 command lines, with what is left on the disk. So do `service install` and `uninstall`, with a made-up `launchctl`.
- `server/answers.txt` has 993 steps with what Rust answered. `blood test server` asks them again.
- Of 160 random breaks, 15 don't compile and 14 change nothing. The tests notice 123 of the other 131. The 8 they miss: two limits for films of 16 and 128 MB, the limits of 32 seconds and of 16 pictures out of order, a log line, a word of the help, `1000ms` in place of `1.0s`, and a message on Linux. `service install` and `uninstall` weren't broken on purpose.

| One request after the other, median of 7 rounds, M1 (01/01/2027) | Rust | Blood |
|---|---|---|
| A small answer | 0.34 ms | 0.19 ms |
| The list of 2,013 films | 1.20 ms | 2.47 ms |
| 64 KB of a film | 0.48 ms | 0.26 ms |
| 400 MB of a film | 233 ms | 172 ms |
| The first list of HLS | 0.48 ms | 0.38 ms |
| 4 seconds of 1080p encoded in 480, in 720 | 103, 143 ms | 104, 146 ms |
| 4 seconds of sound encoded | 16.2 ms | 16.9 ms |
| Memory after that, with 2,013 films | 52 MB | 88 MB |

At rest, Blood takes 0.02 s of a processor in 20 s, Rust less than 0.01.

A reviewer found what none of this did: a chunk of exactly the most allowed, without its last byte, ended the program, for anyone who could connect. That is fixed and tested.

Different from Rust:

- 200 connections at once, not 256: each has a thread. On Ctrl-C the program ends by the signal, not with status 0.
- The command has one page of help, and words of its own for commands that are wrong and for errors of the system.
- A folder that changed, and an edit, are seen up to 250 ms later. Until then a film that was removed answers 403, not 404.
- A part of HLS goes on when the player has left, and its limit of 12 seconds is checked between steps.
- JSON: names come in another order, a list for an object and `{"movie":null}` for a name are refused, and half a surrogate pair is read.
- A film in AV1 whose head says by mistake that it has no colours gives no picture.
- After a body that was refused before it was read, up to 1 MB, the connection can be used again. Rust closes it unless the body was there at once. A head between 408 KB and about twice that is refused, as in `client`.
- The file for `launchd` can be read by its owner only.

`compare/requests.py` runs both servers, and `compare/record.py` writes down what Rust answers.

Sound output (`sound`, 01/01/2027), against the same functions in Rust, with a made-up device in place of the Mac's:

- 9,000 outputs of 1 to 10 channels and 8 to 192 kHz, with pushes, buffers taken, pauses and jumps in any order, give the same samples, bit for bit, and the same times.
- 10 minutes of stereo at 44.1 kHz for a device of 48 kHz take 1.7 s (Rust 9.6).
- On the Mac's own output both say the same rate, channels and latency. The tests play silence there and check that the clock follows.
- Of 450 breaks on purpose, the tests miss those that change nothing and those that only show when a device fails or is changed.

Differences on purpose: a film is read from a far server in larger blocks (see "On Linux"), the format of the device itself isn't set, only asked for, and its latency is asked for again once a second instead of when the device changes. Rust stops the sound when there is no device left; here the Mac does, and starts it again (not tried).

Kept from Rust: a file that gives a rate such as 16,777,200 Hz makes filters of up to 57 million numbers, which takes seconds.

Playing films (`player`, 01/01/2027), against the same functions in Rust. A script plays, pauses, seeks and chooses tracks at made-up times, and both tell the sound that waits, the picture to show, its samples, the position and the subtitles of each step:

- 1,500 plays of 35 films as they are and 11,500 of damaged ones, decoded here: the same answers.
- 500 plays decoded by the Mac, which answers when it wants: 27 differ, by a picture that comes one step earlier or later. Rust against itself differs in 23 and Blood against itself in 13.
- 1,320 plays from a server that refuses, cuts off, swaps or damages parts: the same. An earlier run found that the port waited 60 seconds after a part had failed.
- 80,000 playlists, good and damaged, and the sizes chosen for 80,000 made-up moments of a network: the same.
- 200 seconds of 1080p by the clock, over a network that gives 20, 8, 3, 8 and 20 Mbit/s: both change the size of the picture at the same times, never wait and leave nothing out. `next` takes 8 us at most in 99 of 100 calls (Rust 6), and never more than 0.06 ms (Rust 0.09).
- 29 seconds of 1080p: 1.3 s by the Mac in both, 19.6 s with one thread (Rust 19.4), HEVC with 10 bits 50 s (Rust 56, while other programs ran). Memory: 31 MB by the Mac in both.
- Of 339 different breaks on purpose that compile, the tests notice 286. As far as reading tells, 40 of the others change nothing: limits, start values, counts for the log. 9 do, among them: a whole film that isn't closed or ends too early in the one but last part, a subtitle that is looked for in an MP4 after a seek, and sound with another number of channels than its header says. 4 weren't tried again after the last tests were added.

A reviewer found that a server could end the program with a size near 2^64. That is fixed and tested.

Different from Rust:

- A film in 4:4:4 fails with other words, and so does a connection that is cut off.
- The caller gives the time of each step, and runs the decoder in a task of its own (`Link.run`).

Kept from Rust, to fix once the Rust half is gone: when the sound ends before the pictures and has another rate than the device (44.1 kHz on 48 kHz), the last picture stays and the film never ends. The resampler keeps its last 32 frames, so the clock stops 0.7 ms before the end of the sound, and the end is only seen within 0.001 ms. In `Player.tick`, 5 ms would do. Rust's code says the same, which wasn't run.

`compare/plays.py`, `compare/streams.py` and `compare/lists.py` make the films, the server and the lists, and write down what Rust answers.

## On Linux
The server on an Atom x5-Z8350 with 4 GB of memory, NixOS and two USB hard disks, and the player on a Mac 255 ms of round trip away (01 and 02/01/2027):

- 116 films are read in 5.3 s when the system has them in memory, and in up to 170 s from a cold disk. A picture from a film takes 0.5 s, 1.8 s at most.
- All 3,482 videos of its library are read in 271 s, after which the server holds 58 MB (73 at most). None ends it.
- Films play. Blocks of 256 KiB, each with a connection of its own as in Rust, gave 1.2 Mbit/s: a film of 2 Mbit/s waited 25 times in a minute, and one of 6 Mbit/s didn't start. Blocks now grow to 4 MiB where that costs little time, which gives 11.7 Mbit/s: no wait in a minute of each of three films, which start after 6.7, 7.0 and 13.9 s. Of 7 others, in rarer formats and while the server was busy, 6 play, with 0 to 2 waits in 40 s. A block on its way is given up when the film goes on elsewhere. Near a server nothing changes.
- The line changes: the same 4 MiB took from 2.8 to 9 s.
- Of 27 breaks on purpose in how blocks are chosen, the tests notice 24. The others change nothing that is seen: learning from a shorter block too, and two checks that only save work.
- Films in H.264 of 10 bits (143 of them) play through the Mac's hardware but get no picture: `h264` takes 8 bits only, as in Rust. 15 videos don't play, as in Rust: 7 in Xvid, 6 in interlaced H.264, an AVI and a broadcast in MPEG-TS whose pictures aren't recognized. 3,315 of the others have a picture of their own. The rest are dark where pictures are looked for, have no index, or start as said under H.264.

There is no encoder. This machine decodes 1080p at 30 pictures a second for H.264 and 18 for H.265 of 10 bits, with 4 threads, and its chip doesn't decode the latter: too slow to make smaller films while one plays. Of its 3,502 videos, 557 have more than 3 Mbit/s and 76 more than 5, so few would gain.

- `service install` works there as a service of the user. NixOS needs `sudo loginctl enable-linger USER` once, so that it starts at boot.
- The list of the library came in 32 s, a page of 200 after the other. Now 8 pages at once: 11 s. Of 30 times with 16 at once, one timed out. The app shows it from then on without waiting. The server holds about 270 MB after such a list, and no more after 12 of them.
- Differences on purpose: an app that nobody answers asks once more, and then says so instead of "Nothing here yet", which Rust shows, also while the first list is on its way.
- The app shows the library of that server and plays from it: 238 pictures in 9.5 s, none dropped.

Formats that are missing, with the films they concern: `../ROADMAP.md`.

Not tried: other Linux machines.

## The interface
`trial` is Home on `pkg/ui` 0.0.25: 7 shelves of 24 made-up posters, the bar that blurs what is under it, tiles that grow under the pointer, and a film in the band or over the whole window, decoded by `platform` and drawn by `flicks_gpu` in a task of its own. `trial/meter.m` keeps its window off the screen, beats 120 times a second in place of the display, scrolls and points like a hand and measures. On an M1, whose own screen has 60 Hz, in a window of 1280 x 800 points at 2x, with a film of 3840 x 2160 in HDR playing meanwhile (31/12/2026):

| Motion, 120 beats a second | Beats, frames | Frames over 1.5 beats | Work of the program p50, p95 |
|---|---|---|---|
| The page, 1,500 points a second | 721, 721 | 0 | 0.9, 1.7 ms |
| A shelf, 1,500 points a second | 721, 721 | 0 | 1.2, 2.0 ms |
| The pointer over the tiles | 601, 601 | 0 | 1.1, 1.9 ms |

A beat has 8.3 ms. The other run with this film lost 3 frames of 2,041. The film shows 24 pictures a second. At rest without a film nothing is drawn. The app takes 15 to 30% of one core and 375 MB, of which 114 MB are the posters it keeps to send. For comparison, Rust and Rune took 1.2 to 2.8 ms (p95) at 60 Hz on an M5 Max, for other motions (`docs/perf.md`, FLK-48).

Not measured: a real screen of 120 Hz, sound, typing in fields, VoiceOver.

What `pkg/ui` 0.0.25 lacks, and what `trial` does instead. Only the second point is better in 0.0.29:

- No container scrolls sideways: the app keeps the place of each shelf (`shelf`).
- A window holds 256 pictures (1,024 in 0.0.29), and Flicks in Rust keeps 400. `trial` has 168.
- Tasks can't wake the window: while a film plays, the trial looks every 4 ms, as the Rust app does. `desktop` has a bell for it.
- Pictures from outside have 8 bits: HDR is turned into SDR first, as in Rust.
- `pkg/ui` needs Blood's own package `gpu`, so ours is called `flicks_gpu`. `audio` will need another name too.

```sh
blood build trial.main -o OUT --release   # OUT [film.mp4], Escape or a click leaves the film
clang -dynamiclib -fobjc-arc -O2 -framework Cocoa -framework Metal -framework QuartzCore -o meter.dylib trial/meter.m
FREE=1 HZ=120 METER=FOLDER DYLD_INSERT_LIBRARIES=./meter.dylib OUT film.mp4   # FOLDER gets pictures of the window
```

## The app
`screens` is every screen of the app as a state, messages and a drawing, without a window. Against `crates/ui`: 7,500 made-up people who each click, type, press keys and get news from servers 60 times see the same texts and ask for the same things, and 2,532 QR codes are the same.

`desktop` is the window, the network and the films (01/01/2027). It was driven by a script of clicks and keys against a real server on the same Mac: pairing, Home, a title, search, the four tabs of a server, a folder added, a film streamed and one played from its copy, pause, seek, subtitles of the film and of a dropped file, another size of the window, the end of a film, no server at all, and a server that stops while a film plays.

- A film of 1920 x 800 with 60 pictures a second, streamed, on the 60 Hz screen of an M1 (01/01/2027, display on): 1,744 shown and 1 left out in two runs, 16.7 ms apart (16.3 to 17.1 in 90 of 100).
- Processor while it plays, 12 seconds from the eighth on, three runs each in turn: 6.5, 9.3 and 12.5% of one core, Rust 5.6, 6.3 and 6.4%. So about 1.5 times as much, over the goal of 1.25; no single part stands out. Over the 20 seconds from the start both take 1.9 to 2.1 s.
- At rest neither takes any time. Memory: 170 MB at rest (Rust 175), 215 to 230 MB with the film (Rust 210 to 230).

Different from Rust to the eye, as `pkg/ui` has it:

- No space between letters, weights of 550, 650 and 800 are semibold, semibold and bold, and text is 1 to 3% narrower.
- Screens fade without growing, buttons don't shrink when pressed. A screen with tabs and the search leave at once.
- Dimmed tiles are a little darker (13 against 16 of 255).
- QR codes hold the link as bytes. Rust's may pack its digits.

Kept from Rust: a film waits for the library's refresh before it starts, up to 5 seconds when a server doesn't answer. The place in a film is lost when the app is closed while it plays, but for what was saved every 3 minutes. Subtitles inside a film aren't offered when the server streams it in several sizes. When a server stops and comes back, the film still ends once its loaded parts are over.

A reviewer found six mistakes, all fixed: a click on what was drawn before the library changed ended the app, a film that was closed while it waited for the one before could play unseen, the pairing link stayed on the clipboard when the app was closed within 5 minutes, the library was refreshed twice at the start, the controls stayed after a choice in a menu, and of several dropped files the last one counted. No test closes a film while it opens.

Of random breaks on purpose that compile, the tests of `desktop` notice 67 of 88 and those of `screens` 132 of 197; 10 of `screens` weren't tried again after the last tests were added. Most of what `screens` misses is a size, a margin or a colour, which is left to the eye: 52 breaks, with a few that do more, such as the controls that stay when a menu opens. `desktop` misses the fade of the intro's sound when it is skipped (7), the sign of a film that waits for data, and what only a log or a limit shows.

Three films can be open at once, each in a task of its own. When a server stalls, the third film opened after that one waits until it gives up; Rust has no such limit.

Until 01/01/2027 films played without sound: the player took its output from the caller, and the app gave none. All trials were silent on purpose, so none showed it. Now `Player.open` opens the Mac's output itself. Measured on what goes to the device, a note of 440 Hz in AAC at 48 kHz and in AC-3 at 44.1 kHz comes out at the peak that ffmpeg gives, and 288 of 288 pictures are shown.

Not judged yet: how it looks and sounds to a person, a screen of 120 Hz and VoiceOver.

```sh
blood build desktop -o OUT --release   # OUT opens the window, OUT --snap FILE.png SCENE draws one screen
scripts/app.sh --install               # makes Flicks.app and puts it in /Applications, signed for this Mac only
```
