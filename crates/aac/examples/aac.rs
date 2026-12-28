//! Prints what the decoder makes of sounds, for comparison with `blood/compare`. `aac pack FILE` for the records of
//! `blood/compare/sounds.py`, `aac time FILE` for how long an ADTS file takes.
use flicks_aac::*;
use std::fmt::Write;
fn put_config(o: &mut String, c: &AudioSpecificConfig) {
    let full = c.extension_sample_rate.map_or("-".into(), |x| x.to_string());
    write!(o, "{} {} {} {} {} {full}", c.object_type, c.sample_rate, c.channel_config, c.sbr as u8, c.ps as u8)
        .unwrap();
}
fn put_frame(o: &mut String, d: &mut Decoder, frame: &[u8]) {
    match d.decode(frame) {
        Ok(x) => {
            for c in x {
                write!(o, " {}", c.iter().fold(7u32, |s, v| s.wrapping_mul(31).wrapping_add(v.to_bits()))).unwrap();
            }
        }
        Err(e) => write!(o, " {e}").unwrap(),
    }
    write!(o, " {}", d.sbr() as u8).unwrap();
    for (part, tag) in d.layout() {
        write!(o, " {part:?}{tag}").unwrap();
    }
    o.push('\n');
}
fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let d = std::fs::read(&a[1]).unwrap();
    let mut o = String::new();
    if a[0] == "time" {
        for _ in 0..7 {
            let frames = split_adts(&d).unwrap();
            let t = std::time::Instant::now();
            let mut decoder = Decoder::from_adts(&frames[0].0).unwrap();
            let sum: f32 = frames.iter().map(|x| decoder.decode(x.1).unwrap()[0][0]).sum();
            eprintln!("{} frames in {} us ({sum})", frames.len(), t.elapsed().as_micros());
        }
    } else {
        let (mut at, mut decoder) = (0, None);
        while at + 4 <= d.len() {
            let n = u32::from_be_bytes(d[at..at + 4].try_into().unwrap()) as usize;
            let (kind, body) = (d[at + 4], &d[at + 5..at + 4 + n]);
            at += 4 + n;
            match kind {
                0 => {
                    decoder = None;
                    match AudioSpecificConfig::parse(body) {
                        Ok(c) => {
                            put_config(&mut o, &c);
                            match Decoder::from_config(c) {
                                Ok(d) => decoder = Some(d),
                                Err(e) => write!(o, " {e}").unwrap(),
                            }
                        }
                        Err(e) => write!(o, "{e}").unwrap(),
                    }
                    o.push('\n');
                }
                1 => {
                    if let Some(d) = &mut decoder {
                        put_frame(&mut o, d, body);
                    }
                }
                3 => {
                    if let Some(d) = &mut decoder {
                        d.reset();
                    }
                }
                _ => match split_adts(body) {
                    Ok(frames) => {
                        put_config(&mut o, &frames[0].0.to_asc());
                        writeln!(o, " {} frames", frames.len()).unwrap();
                        match Decoder::from_adts(&frames[0].0) {
                            Ok(mut d) => {
                                for x in &frames {
                                    put_frame(&mut o, &mut d, x.1);
                                }
                            }
                            Err(e) => writeln!(o, " {e}").unwrap(),
                        }
                    }
                    Err(e) => writeln!(o, "{e}").unwrap(),
                },
            }
        }
    }
    print!("{o}");
}
