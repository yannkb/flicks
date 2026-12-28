//! Prints what the bit reader makes of a file, for comparison with `blood/compare`. `bits FILE` or `bits FILE time`.
use flicks_container::bitstream::*;
use std::fmt::Write;
fn show<T: std::fmt::Display>(out: &mut String, r: Result<T>) {
    match r {
        Ok(v) => write!(out, "{v} ").unwrap(),
        Err(e) => write!(out, "{e:?} ").unwrap(),
    }
}
fn main() {
    let a: Vec<String> = std::env::args().collect();
    let d = std::fs::read(&a[1]).unwrap();
    if a.len() > 2 {
        for round in 0..5 {
            let t = std::time::Instant::now();
            let (mut r, mut sum, mut n) = (BitReader::new(&d), 0u32, 0u32);
            while let Ok(v) = r.read_bits(n % 13 + 1) {
                sum = sum.wrapping_add(v);
                n = n.wrapping_add(1);
            }
            let bits = t.elapsed();
            let t = std::time::Instant::now();
            let (mut r, mut codes) = (BitReader::new(&d), 0u64);
            loop {
                match r.read_ue() {
                    Ok(v) => codes = codes.wrapping_add(v as u64),
                    Err(BitError::Eof) => break,
                    Err(_) => {}
                }
            }
            let ue = t.elapsed();
            let t = std::time::Instant::now();
            let esc = escape_rbsp(&d);
            let back = unescape_rbsp(&esc);
            let nals = annexb_nals(&esc).len();
            println!(
                "{round} bits {:.1} ms  codes {:.1} ms  escape {:.1} ms  | {sum} {codes} {} {} {nals}",
                bits.as_secs_f64() * 1e3,
                ue.as_secs_f64() * 1e3,
                t.elapsed().as_secs_f64() * 1e3,
                esc.len(),
                back.len()
            );
        }
        return;
    }
    let mut out = String::new();
    for c in d.as_chunks::<64>().0 {
        let (ops, data) = c.split_at(24);
        let mut r = BitReader::new(data);
        for o in ops.as_chunks::<2>().0 {
            let n = o[1] as u32 % 70;
            match o[0] % 10 {
                0 => show(&mut out, r.read_ue()),
                1 => show(&mut out, r.read_se()),
                2 => show(&mut out, r.read_te(n % 3)),
                3 => show(&mut out, r.read_bits(n)),
                4 => show(&mut out, r.read_bits_u64(n % 65)),
                5 => write!(out, "{} ", r.peek(n)).unwrap(),
                6 => show(&mut out, r.skip(n as usize).map(|_| 0)),
                7 => show(&mut out, r.read_ue_plus(n)),
                8 => {
                    r.byte_align();
                    write!(out, "{} ", r.position()).unwrap()
                }
                _ => write!(out, "{} {} ", r.more_rbsp_data() as u8, r.bits_left()).unwrap(),
            }
        }
        // Few different values, so that start codes and escapes come up.
        let low: Vec<u8> = c.iter().map(|b| b % 5).collect();
        for n in annexb_nals(&low) {
            write!(out, "{n:?} ").unwrap();
        }
        write!(out, "{:?} {:?} ", escape_rbsp(&low), unescape_rbsp(&low)).unwrap();
        match length_prefixed_nals(&low, (c[0] % 6) as usize) {
            Ok(all) => {
                for n in all {
                    write!(out, "{n:?} ").unwrap();
                }
            }
            Err(e) => write!(out, "{e:?} ").unwrap(),
        }
        let mut w = BitWriter::new();
        for o in ops.as_chunks::<2>().0 {
            let v = u32::from_be_bytes([o[0], o[1], o[1], o[0]]);
            match o[0] % 5 {
                0 => w.write_ue(v),
                1 => w.write_se(v as i32),
                2 => w.write_bytes(o),
                3 => w.rbsp_trailing(),
                _ => w.write_bits(v, o[1] as u32 % 70),
            }
        }
        writeln!(out, "{} {:?} {}", w.bit_len(), w.bytes(), crc32(&w.clone().finish())).unwrap();
    }
    print!("{out}");
}
