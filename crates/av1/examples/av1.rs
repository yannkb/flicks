//! Prints what the decoder makes of films, for comparison with `blood/compare`. `av1 pack FILE THREADS` for the records
//! of `blood/compare/frames.py`, `av1 time FILE THREADS` for how long they take.
use flicks_av1::*;
use std::fmt::Write;
use std::panic::{AssertUnwindSafe, catch_unwind};
fn hash(p: &[u16]) -> u32 {
    p.iter().fold(7u32, |s, &v| s.wrapping_mul(31).wrapping_add(v as u32))
}
fn put(o: &mut String, pictures: &[Picture]) {
    for p in pictures {
        write!(o, "{} {} {} {} ", p.width, p.height, p.bit_depth, p.pts).unwrap();
        write!(o, "{} {} {} ", p.color_primaries, p.transfer_characteristics, p.matrix_coefficients).unwrap();
        write!(o, "{} ", p.full_range as u8).unwrap();
        writeln!(o, "{} {} {}", hash(&p.planes[0]), hash(&p.planes[1]), hash(&p.planes[2])).unwrap();
    }
}
fn main() {
    std::panic::set_hook(Box::new(|_| {}));
    let a: Vec<String> = std::env::args().skip(1).collect();
    let d = std::fs::read(&a[1]).unwrap();
    let threads: usize = a[2].parse().unwrap();
    for _ in 0..if a[0] == "time" { 5 } else { 1 } {
        let (mut o, mut at, mut n, mut count) = (String::new(), 0, 0, 0);
        let mut decoder = Decoder::with_threads(threads);
        let t = std::time::Instant::now();
        while at + 4 <= d.len() {
            let size = u32::from_be_bytes(d[at..at + 4].try_into().unwrap()) as usize;
            let (kind, body) = (d[at + 4], &d[at + 5..at + 4 + size]);
            at += 4 + size;
            let pictures = match catch_unwind(AssertUnwindSafe(|| match kind {
                0 => {
                    (decoder, n) = (Decoder::with_threads(threads), 0);
                    writeln!(o, "new").unwrap();
                    Ok(Vec::new())
                }
                1 => {
                    n += 1;
                    decoder.decode_pts(body, n * 1000)
                }
                _ => decoder.flush_result(),
            })) {
                Ok(p) => p,
                // The port doesn't: what comes after can't be compared.
                Err(_) => {
                    decoder = Decoder::with_threads(threads);
                    writeln!(o, "panic").unwrap();
                    continue;
                }
            };
            match pictures {
                Ok(p) if a[0] == "time" => count += p.len(),
                Ok(p) => put(&mut o, &p),
                Err(e) => writeln!(o, "{e}").unwrap(),
            }
        }
        if a[0] == "time" { eprintln!("{count} pictures in {} us", t.elapsed().as_micros()) } else { print!("{o}") }
    }
}
