//! Prints what the decoder makes of sounds, for comparison with `blood/compare`. `opus pack FILE` for the records of
//! `blood/compare/sounds.py`, `opus time FILE` for how long they take, `opus raw FILE` for the samples themselves.
use flicks_opus::{Decoder, Error, OpusHead};
use std::fmt::Write;
fn new(head: &[u8]) -> Result<Decoder, Error> {
    Decoder::new(head)
}
fn put_head(o: &mut String, h: Result<OpusHead, Error>) {
    match h {
        Ok(h) => writeln!(
            o,
            "{} {} {} {} {} {} {} {:?} {:?}",
            h.channels,
            h.pre_skip,
            h.input_sample_rate,
            h.output_gain,
            h.mapping_family,
            h.streams,
            h.coupled_streams,
            h.mapping,
            h.to_bytes()
        )
        .unwrap(),
        Err(e) => writeln!(o, "{e}").unwrap(),
    }
}
fn records(d: &[u8]) -> Vec<(u8, &[u8])> {
    let (mut at, mut out) = (0, Vec::new());
    while at + 4 <= d.len() {
        let n = u32::from_be_bytes(d[at..at + 4].try_into().unwrap()) as usize;
        out.push((d[at + 4], &d[at + 5..at + 4 + n]));
        at += 4 + n;
    }
    out
}
fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let d = std::fs::read(&a[1]).unwrap();
    let records = records(&d);
    if a[0] == "time" {
        for _ in 0..7 {
            let t = std::time::Instant::now();
            let (mut decoder, mut count, mut sum) = (None, 0, 0.0);
            for &(kind, body) in &records {
                match (kind, &mut decoder) {
                    (0, _) => decoder = new(body).ok(),
                    (_, Some(d)) => {
                        sum += d.decode(Some(body)).unwrap()[0][0];
                        count += 1;
                    }
                    _ => {}
                }
            }
            eprintln!("{count} packets in {} us ({sum})", t.elapsed().as_micros());
        }
        return;
    }
    let (mut o, mut decoder, mut raw) = (String::new(), None, Vec::new());
    for (kind, body) in records {
        match (kind, &mut decoder) {
            (0, _) => {
                put_head(&mut o, OpusHead::parse(body));
                decoder = new(body).ok();
            }
            (2, _) => put_head(&mut o, OpusHead::from_dops(body)),
            (_, Some(d)) => match d.decode(Some(body)) {
                Ok(x) => {
                    write!(o, "{}", d.final_range()).unwrap();
                    for c in x {
                        let sum = c.iter().fold(7u32, |s, v| s.wrapping_mul(31).wrapping_add(v.to_bits()));
                        write!(o, " {}:{sum}", c.len()).unwrap();
                        raw.extend(c.iter().flat_map(|v| v.to_le_bytes()));
                    }
                    o.push('\n');
                }
                Err(e) => writeln!(o, "{e}").unwrap(),
            },
            _ => {}
        }
    }
    if a[0] == "raw" {
        std::io::Write::write_all(&mut std::io::stdout(), &raw).unwrap();
    } else {
        print!("{o}");
    }
}
