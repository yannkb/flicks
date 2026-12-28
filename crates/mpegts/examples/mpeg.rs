//! Prints all a transport or program stream says, for comparison with `blood/compare`. `mpeg FILE...`, `mpeg pack FILE`
//! for many small films in one file, each after its length in 4 bytes, `mpeg heads FILE` for the heads of frames of sound
//! in 10 bytes each, or `mpeg time FILE`.
use flicks_mpegts::*;
use std::fmt::Write;
fn n<T: std::fmt::Display>(x: Option<T>) -> String {
    x.map_or("-".into(), |x| x.to_string())
}
fn b(x: bool) -> u8 {
    x as u8
}
fn sum(d: &[u8]) -> u32 {
    d.iter().fold(7, |s: u32, b| s.wrapping_mul(31).wrapping_add(*b as u32))
}
fn message(e: &Error) -> String {
    match e {
        Error::Io(_) => "io".into(),
        e => e.to_string().replace("invalid stream", "invalid data"),
    }
}
fn dump(o: &mut String, d: &[u8]) {
    let f = match open(d) {
        Ok(f) => f,
        Err(e) => return writeln!(o, "error {}", message(&e)).unwrap(),
    };
    let r = f.pcr_range.map_or("-".into(), |r| format!("{} {}", r.0, r.1));
    writeln!(
        o,
        "film {} {} {r} {:?} {:?}",
        f.format.name(),
        n(f.program),
        f.find(Kind::Video, |_| true),
        f.find(Kind::Audio, |_| true)
    )
    .unwrap();
    for w in &f.warnings {
        writeln!(o, " warning {w}").unwrap();
    }
    for (i, s) in f.streams.iter().enumerate() {
        let id = match s.id {
            StreamId::Pid(p) => p.to_string(),
            StreamId::Ps { stream_id, sub_id } => format!("{stream_id}/{}", n(sub_id)),
        };
        let pcm = s.lpcm.map_or("-".into(), |p| format!("{} {} {}", p.sample_rate, p.channels, p.bits));
        let range = s.pts_range().map_or("-".into(), |r| format!("{} {}", r.0, r.1));
        writeln!(
            o,
            " stream {id} {} {} {} {pcm} {} {} {range}",
            s.stream_type,
            s.codec.name(),
            n(s.language.as_ref()),
            s.pes_packets,
            s.skipped_bytes
        )
        .unwrap();
        let count = s.units.len();
        for (k, u) in s.units.iter().enumerate() {
            write!(o, "  {} {} {} {} {}", n(u.pts), n(u.dts), b(u.key), b(u.disposable), u.size).unwrap();
            if let Some(p) = u.picture {
                write!(
                    o,
                    " {} {} {} {} {} {} {} {} {} {}",
                    p.coding_type,
                    p.temporal_reference,
                    p.structure,
                    b(p.top_field_first),
                    b(p.repeat_first_field),
                    b(p.progressive_frame),
                    b(p.sequence_header),
                    b(p.gop),
                    b(p.closed_gop),
                    b(p.broken_link)
                )
                .unwrap();
            }
            if k < 12 || k + 4 > count || k % 16 == 0 {
                match f.read_unit(d, i, k) {
                    Ok(x) => {
                        write!(o, " {}", sum(&x)).unwrap();
                        if let Some(h) = frame_info(&s.codec, &x) {
                            write!(o, " {} {} {} {}", h.sample_rate, h.channels, h.samples, h.variant).unwrap();
                        }
                    }
                    Err(e) => write!(o, " {}", message(&e)).unwrap(),
                }
            }
            o.push('\n');
        }
        if let Err(e) = f.read_unit(d, i, count) {
            writeln!(o, "  {}", message(&e)).unwrap();
        }
    }
}
fn heads(o: &mut String, d: &[u8]) {
    for x in d.as_chunks::<10>().0 {
        let (mut x, codec) = (
            *x,
            [Codec::MpegAudio, Codec::AacAdts, Codec::AacLatm, Codec::Ac3, Codec::Eac3][x[9] as usize % 5].clone(),
        );
        match codec {
            Codec::MpegAudio => (x[0], x[1]) = (0xFF, x[1] | 0xE0),
            Codec::AacAdts => (x[0], x[1]) = (0xFF, x[1] & 0x0F | 0xF0),
            Codec::AacLatm => (x[0], x[1]) = (0x56, x[1] | 0xE0),
            _ => (x[0], x[1]) = (0x0B, 0x77),
        }
        let x = &x[..x[8] as usize % 9];
        write!(o, "{}", n(frame_bytes(&codec, x))).unwrap();
        if let Some(h) = frame_info(&codec, x) {
            write!(o, " {} {} {} {}", h.sample_rate, h.channels, h.samples, h.variant).unwrap();
        }
        o.push('\n');
    }
}
struct OnDisk(std::fs::File, u64);
impl ByteSource for OnDisk {
    fn len(&self) -> u64 {
        self.1
    }
    fn read_at(&self, offset: u64, buf: &mut [u8]) -> std::io::Result<()> {
        std::os::unix::fs::FileExt::read_exact_at(&self.0, buf, offset)
    }
}
fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let mut o = String::new();
    match a[0].as_str() {
        "time" => {
            for _ in 0..7 {
                let file = std::fs::File::open(&a[1]).unwrap();
                let size = file.metadata().unwrap().len();
                let d = OnDisk(file, size);
                let t = std::time::Instant::now();
                let f = open(&d).unwrap();
                let opened = t.elapsed();
                let t = std::time::Instant::now();
                let (mut units, mut bytes) = (0, 0);
                for (i, s) in f.streams.iter().enumerate() {
                    units += s.units.len();
                    for k in (0..s.units.len()).step_by(100) {
                        bytes += f.read_unit(&d, i, k).unwrap().len();
                    }
                }
                println!(
                    "open {} us, read 1 in 100 {} us, {units} units, {bytes} bytes",
                    opened.as_micros(),
                    t.elapsed().as_micros()
                );
            }
        }
        "heads" => heads(&mut o, &std::fs::read(&a[1]).unwrap()),
        "pack" => {
            let (d, mut at) = (std::fs::read(&a[1]).unwrap(), 0);
            while at + 4 <= d.len() {
                let n = u32::from_be_bytes(d[at..at + 4].try_into().unwrap()) as usize;
                dump(&mut o, &d[at + 4..at + 4 + n]);
                at += 4 + n;
            }
        }
        _ => {
            for f in &a {
                dump(&mut o, &std::fs::read(f).unwrap());
            }
        }
    }
    print!("{o}");
}
