//! Prints what the decoder makes of sounds, for comparison with `blood/compare`. `ac3 pack FILE` for the records of
//! `blood/compare/sounds.py`, `ac3 time FILE` for how long a file of frames takes.
use flicks_ac3::*;
use std::fmt::Write;
fn new() -> Decoder {
    let mut d = Decoder::new();
    d.set_drc(false);
    d
}
fn put_frame(o: &mut String, d: &mut Decoder, frame: &[u8]) {
    if let Ok(h) = parse_header(frame) {
        write!(
            o,
            "{} {} {} {} {} {} {} {} {} {} {}",
            h.sample_rate,
            h.bitrate_kbps,
            h.frame_bytes,
            h.bsid,
            h.acmod,
            h.lfeon as u8,
            h.blocks,
            h.strmtyp,
            h.substreamid,
            h.channels(),
            h.is_primary() as u8
        )
        .unwrap();
    }
    match d.decode(frame) {
        Ok(x) => {
            for c in x.channels {
                let sum = c.iter().fold(7u32, |s, v| s.wrapping_mul(31).wrapping_add(v.to_bits()));
                write!(o, " {}:{sum}", c.len()).unwrap();
            }
        }
        Err(e) => write!(o, " {e}").unwrap(),
    }
    o.push('\n');
}
fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let d = std::fs::read(&a[1]).unwrap();
    let mut o = String::new();
    if a[0] == "time" {
        for _ in 0..7 {
            let t = std::time::Instant::now();
            let (mut decoder, mut rest, mut count, mut sum) = (new(), &d[..], 0, 0.0);
            while let Ok(h) = parse_header(rest) {
                sum += decoder.decode(rest).unwrap().channels[0][0];
                rest = &rest[h.frame_bytes..];
                count += 1;
            }
            eprintln!("{count} frames in {} us ({sum})", t.elapsed().as_micros());
        }
    } else {
        let (mut at, mut decoder) = (0, new());
        while at + 4 <= d.len() {
            let n = u32::from_be_bytes(d[at..at + 4].try_into().unwrap()) as usize;
            let (kind, mut body) = (d[at + 4], &d[at + 5..at + 4 + n]);
            at += 4 + n;
            match kind {
                0 => decoder = new(),
                1 => put_frame(&mut o, &mut decoder, body),
                3 => decoder.reset(),
                _ => {
                    decoder = new();
                    while let Ok(h) = parse_header(body) {
                        put_frame(&mut o, &mut decoder, body);
                        body = body.get(h.frame_bytes..).unwrap_or_default();
                    }
                }
            }
        }
    }
    print!("{o}");
}
