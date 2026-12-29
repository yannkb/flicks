//! Prints what the decoder makes of films, for comparison with `blood/compare`. `vp9 pack FILE THREADS` for the records
//! of `blood/compare/frames.py`, `vp9 time FILE THREADS` for how long they take.
use flicks_vp9::*;
use std::fmt::Write;
fn hash(p: &Plane) -> u32 {
    (0..p.len()).fold(7u32, |s, i| s.wrapping_mul(31).wrapping_add(p.get(i) as u32))
}
fn put(o: &mut String, pictures: &[Picture]) {
    for p in pictures {
        let c = p.color;
        write!(o, "{} {} {} {} {} {} ", p.width, p.height, p.bit_depth, p.pts, c.color_space, c.full_range as u8)
            .unwrap();
        writeln!(o, "{} {} {}", hash(&p.y), hash(&p.u), hash(&p.v)).unwrap();
    }
}
fn main() {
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
            let pictures = match kind {
                0 => {
                    (decoder, n) = (Decoder::with_threads(threads), 0);
                    writeln!(o, "new").unwrap();
                    Ok(Vec::new())
                }
                1 => {
                    n += 1;
                    decoder.decode(body, n * 1000)
                }
                _ => Ok(decoder.flush()),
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
