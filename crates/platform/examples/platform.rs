//! Prints what the Mac makes of films, for comparison with `blood/compare`, on the records of `blood/compare/hardware.py`:
//! `platform check FILE` for what is read before the Mac gets it, `platform decode FILE`, `platform encode FILE`,
//! `platform sound FILE` for 32-bit samples, `platform time FILE`.
#[cfg(target_os = "macos")]
#[path = "../src/config.rs"]
mod config;
#[cfg(target_os = "macos")]
use flicks_platform::*;

#[cfg(target_os = "macos")]
fn main() {
    use flicks_container::isobmff::ColorInfo as Tagged;
    let a: Vec<String> = std::env::args().skip(1).collect();
    let d = std::fs::read(&a[1]).unwrap();
    let hash = |d: &[u8]| d.iter().fold(7u32, |s, &v| s.wrapping_mul(31).wrapping_add(v as u32));
    let describe = |i: &FrameInfo| {
        let (c, s) = (i.crop, i.color);
        let ten = (i.pixel_format == PixelFormat::P010) as u8;
        format!(
            "{} {} {} {} {} {} {ten} {} {} {} {} {} {}",
            i.width,
            i.height,
            c.0,
            c.1,
            c.2,
            c.3,
            s.full_range as u8,
            s.primaries,
            s.transfer,
            s.matrix,
            i.sar.0,
            i.sar.1
        )
    };
    if a[0] == "sound" {
        for rate in [8000, 11025, 22050, 44100, 48000, 96000] {
            let pcm: Vec<f32> = d.as_chunks::<4>().0.iter().map(|b| f32::from_le_bytes(*b)).collect();
            match AacEncoder::new(rate) {
                Err(e) => println!("{e}"),
                Ok(e) => {
                    println!("{rate} {}", e.priming_frames());
                    match e.encode(&pcm) {
                        Err(e) => println!("{e}"),
                        Ok(p) => p.iter().for_each(|p| println!("{} {}", p.len(), hash(p))),
                    }
                }
            }
        }
        return;
    }
    let show = |f: &Frame| match f.copy_planes() {
        Ok([y, c]) => println!("{} {} {} {}", f.pts, describe(&f.info), hash(&y), hash(&c)),
        Err(e) => println!("{e}"),
    };
    // The encoder puts a number of its own that differs each time in the first NAL unit (SEI).
    let same = |mut d: &[u8]| {
        let mut out = Vec::new();
        while d.len() > 4 {
            let n = 4 + u32::from_be_bytes(d[..4].try_into().unwrap()) as usize;
            if d[4] & 31 != 6 {
                out.extend_from_slice(&d[..n]);
            }
            d = &d[n..];
        }
        out
    };
    let encode = |frames: &[Frame], n: usize| -> Result<()> {
        let sizes = [(160u16, 122u16), (640, 360), (1280, 720), (2, 2), (1920, 1080), (1921, 10)];
        let (w, h) = sizes[n % sizes.len()];
        let mut e = H264Encoder::new(w, h, 600_000 + n as u32 * 400_000, 41667)?;
        for (i, f) in frames.iter().enumerate() {
            e.encode(f.pixel_buffer(), i as i64 * 41667 + f.pts % 1000, i % 9 == 5)?;
        }
        let out = e.finish()?;
        println!("avcC {:?}", out.avcc);
        for s in &out.samples {
            println!("{} {} {} {}", s.pts_us, s.idr as u8, s.data.len(), hash(&same(&s.data)));
        }
        Ok(())
    };
    let (mut at, mut decoder, mut stream, mut runs) = (0, None, None, 0);
    let mut frames = Vec::new();
    let t = std::time::Instant::now();
    let mut count = 0;
    while at + 4 <= d.len() {
        let size = u32::from_be_bytes(d[at..at + 4].try_into().unwrap()) as usize;
        let (kind, body) = (d[at + 4], &d[at + 5..at + 4 + size]);
        at += 4 + size;
        match kind {
            0 => {
                let codec = if body[0] & 1 == 0 { Codec::H264 } else { Codec::Hevc };
                (frames, runs) = (Vec::new(), runs + 1);
                let config = &body[8..];
                let [p, t, m] = [2, 4, 6].map(|i| u16::from_be_bytes([body[i], body[i + 1]]));
                let color = match body[1] {
                    1 => Some(Tagged::Nclc { primaries: p, transfer: t, matrix: m }),
                    2 | 3 => Some(Tagged::Nclx { primaries: p, transfer: t, matrix: m, full_range: body[1] == 3 }),
                    _ => None,
                };
                if a[0] == "check" {
                    stream = match config::StreamInfo::parse(codec, config) {
                        Ok(s) => {
                            println!(
                                "new {} {} {} {}",
                                describe(&s.frame),
                                s.length_size,
                                s.reorder,
                                s.parameter_sets.len()
                            );
                            Some(s)
                        }
                        Err(e) => {
                            println!("new {e}");
                            None
                        }
                    };
                    match Decoder::transcode_format(codec, config) {
                        Ok(f) => println!("{}", describe(&f)),
                        Err(e) => println!("{e}"),
                    }
                    continue;
                }
                let new = if body[1] < 4 {
                    Decoder::for_transcode(codec, config, color.as_ref())
                } else {
                    Decoder::new(codec, config)
                };
                decoder = new.map_err(|e| println!("new {e}")).ok();
                if decoder.is_some() && a[0] != "time" {
                    println!("new");
                }
            }
            1 => {
                let (pts, data) = (i64::from_be_bytes(body[..8].try_into().unwrap()), &body[8..]);
                if let Some(s) = &stream {
                    match s.validate_sample(data) {
                        Ok(k) => println!("{k:?}"),
                        Err(e) => println!("{e}"),
                    }
                    match s.h264_intra(data) {
                        Ok(k) => println!("{k}"),
                        Err(e) => println!("{e}"),
                    }
                }
                let Some(d) = &mut decoder else { continue };
                match d.decode(data, pts) {
                    Ok(f) if a[0] == "time" => count += f.len(),
                    Ok(f) => frames.extend(f),
                    Err(e) => {
                        frames.iter().for_each(show);
                        println!("{e}");
                        decoder = None;
                    }
                }
            }
            _ => {
                let Some(mut d) = decoder.take() else { continue };
                match d.flush() {
                    Ok(f) if a[0] == "time" => count += f.len(),
                    Ok(f) => {
                        frames.extend(f);
                        if a[0] == "encode" {
                            encode(&frames, runs).unwrap_or_else(|e| println!("{e}"));
                        } else {
                            frames.iter().for_each(show);
                        }
                    }
                    Err(e) => {
                        frames.iter().for_each(show);
                        println!("{e}");
                    }
                }
            }
        }
    }
    if a[0] == "time" {
        println!("{count} pictures in {} us", t.elapsed().as_micros());
    }
}

#[cfg(not(target_os = "macos"))]
fn main() {}
