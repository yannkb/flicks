//! Prints all a Matroska or WebM film says, for comparison with `blood/compare`. `mkv FILE...`, `mkv pack FILE` for many
//! small films in one file, each after its length in 4 bytes, `mkv time FILE`, `mkv write FILE...` or `mkv writepack FILE`,
//! which write each film again in every way.
use flicks_container::matroska::*;
use std::fmt::Write;
type S = String;
fn hex(o: &mut S, b: &[u8]) {
    for x in b {
        write!(o, "{x:02x}").unwrap();
    }
    o.push(' ');
}
fn b(x: bool) -> u8 {
    x as u8
}
fn n<T: std::fmt::Display>(x: Option<T>) -> S {
    x.map_or("-".into(), |x| x.to_string())
}
fn err(e: &Error) -> S {
    match e {
        Error::Io(_) => "io".into(),
        Error::NotMatroska(s) if s.starts_with("DocType") => "kind".into(),
        e => e.to_string(),
    }
}
fn sum(d: &[u8]) -> u32 {
    ebml::crc32(d)
}
fn codec(o: &mut S, c: &Codec) {
    write!(o, "  {} ", c.name()).unwrap();
    match c {
        Codec::Avc { avcc: x }
        | Codec::Hevc { hvcc: x }
        | Codec::Vp9 { private: x }
        | Codec::Av1 { av1c: x }
        | Codec::Apv { apvc: x }
        | Codec::Aac { asc: x }
        | Codec::Opus { head: x }
        | Codec::Flac { private: x } => hex(o, x),
        Codec::ProRes { fourcc } => hex(o, fourcc.as_ref().map_or(&[], |x| &x[..])),
        Codec::VfwFourcc { fourcc, bitmap_info_header } => {
            hex(o, fourcc);
            hex(o, bitmap_info_header)
        }
        Codec::Vorbis { headers } => {
            for h in headers {
                hex(o, h)
            }
        }
        Codec::Pcm { float, big_endian, bits } => write!(o, "{} {} {bits}", b(*float), b(*big_endian)).unwrap(),
        Codec::Ass { header, ssa } => {
            write!(o, "{} ", b(*ssa)).unwrap();
            hex(o, header)
        }
        _ => {}
    }
    o.push('\n');
}
fn chapter(o: &mut S, c: &Chapter) {
    write!(
        o,
        " ( {} {} {} {} {} {}",
        c.uid,
        n(c.string_uid.as_ref()),
        c.start_ns,
        n(c.end_ns),
        b(c.hidden),
        b(c.enabled)
    )
    .unwrap();
    for d in &c.displays {
        write!(
            o,
            " [{} {} {} {}]",
            d.string,
            d.languages.join(","),
            d.languages_bcp47.join(","),
            d.countries.join(",")
        )
        .unwrap();
    }
    for x in &c.children {
        chapter(o, x)
    }
    o.push_str(" )");
}
fn tag(o: &mut S, t: &SimpleTag) {
    write!(o, " ( {} {} {} {} ", t.name, t.language, b(t.default), n(t.string.as_ref())).unwrap();
    hex(o, t.binary.as_deref().unwrap_or(&[]));
    for x in &t.children {
        tag(o, x)
    }
    o.push_str(" )");
}
fn list(o: &mut S, l: &[u64]) {
    for x in l {
        write!(o, " {x}").unwrap();
    }
    o.push('|');
}
fn film(o: &mut S, f: &MkvFile) {
    let i = &f.info;
    writeln!(
        o,
        "film {} {} {} {} {} {} {} {} {} {}",
        f.doc_type,
        f.doc_type_version,
        f.doc_type_read_version,
        f.segment_data_start,
        f.segment_end,
        b(f.live),
        n(f.first_cluster),
        b(f.indexed),
        f.crc_checked,
        n(f.duration_ns())
    )
    .unwrap();
    write!(
        o,
        " info {} {} {} {} {} {} ",
        i.timestamp_scale,
        n(i.duration.map(f64::to_bits)),
        n(i.title.as_ref()),
        i.muxing_app,
        i.writing_app,
        n(i.date_utc)
    )
    .unwrap();
    hex(o, i.segment_uuid.as_ref().map_or(&[], |x| &x[..]));
    o.push('\n');
    for x in &f.crc_errors {
        writeln!(o, " bad {x}").unwrap();
    }
    for x in &f.warnings {
        writeln!(o, " warning {x}").unwrap();
    }
    for x in &f.seek_head {
        writeln!(o, " seek {} {}", x.id, x.position).unwrap();
    }
    for c in &f.cues {
        write!(o, " cue {}", c.time).unwrap();
        for p in &c.positions {
            write!(
                o,
                " {} {} {} {} {}",
                p.track,
                p.cluster_position,
                n(p.relative_position),
                n(p.block_number),
                n(p.duration)
            )
            .unwrap();
        }
        o.push('\n');
    }
    for c in &f.clusters {
        writeln!(o, " cluster {} {} {} {}", c.offset, c.data_start, c.end, c.timestamp).unwrap();
    }
    for e in &f.chapters {
        write!(o, " edition {} {} {} {}", n(e.uid), b(e.hidden), b(e.default), b(e.ordered)).unwrap();
        for c in &e.chapters {
            chapter(o, c)
        }
        o.push('\n');
    }
    for t in &f.tags {
        write!(o, " tag {} {}", t.targets.type_value, n(t.targets.type_name.as_ref())).unwrap();
        for l in [&t.targets.track_uids, &t.targets.edition_uids, &t.targets.chapter_uids, &t.targets.attachment_uids] {
            list(o, l)
        }
        for s in &t.simple {
            tag(o, s)
        }
        o.push('\n');
    }
    for a in &f.attachments {
        writeln!(
            o,
            " file {} {} {} {} {} {}",
            a.uid,
            a.name,
            a.media_type,
            n(a.description.as_ref()),
            a.data_offset,
            a.data_size
        )
        .unwrap();
    }
    for (ti, t) in f.tracks.iter().enumerate() {
        let kind = match t.kind {
            TrackKind::Video => 1,
            TrackKind::Audio => 2,
            TrackKind::Complex => 3,
            TrackKind::Logo => 0x10,
            TrackKind::Subtitle => 0x11,
            TrackKind::Buttons => 0x12,
            TrackKind::Control => 0x20,
            TrackKind::Metadata => 0x21,
            TrackKind::Other(n) => n as u64,
        };
        writeln!(
            o,
            " track {} {} {kind} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
            t.number,
            t.uid,
            b(t.enabled),
            b(t.default),
            b(t.forced),
            b(t.hearing_impaired),
            b(t.lacing),
            n(t.default_duration_ns),
            t.name,
            t.language,
            n(t.language_bcp47.as_ref()),
            t.codec_id,
            t.codec_name,
            t.codec_delay_ns,
            t.seek_pre_roll_ns,
            t.timebase.0,
            t.timebase.1,
            b(t.frames_readable()),
            t.frame_prefix_len()
        )
        .unwrap();
        hex(o, &t.codec_private);
        hex(o, &t.frame_prefix(1000));
        codec(o, &t.codec);
        for e in &t.encodings {
            match e {
                ContentEncoding::HeaderStripping { bytes, scope } => {
                    write!(o, " stripped {scope} ").unwrap();
                    hex(o, bytes)
                }
                ContentEncoding::Compression { algo, settings, scope } => {
                    write!(o, " compressed {algo} {scope} ").unwrap();
                    hex(o, settings)
                }
                ContentEncoding::Encryption { scope } => write!(o, " encrypted {scope} ").unwrap(),
            }
        }
        if let Some(v) = &t.video {
            write!(
                o,
                "  video {} {} {} {} {} {} {} {} {} {} {} {} {} ",
                v.pixel_width,
                v.pixel_height,
                n(v.display_width),
                n(v.display_height),
                v.display_unit,
                v.crop.0,
                v.crop.1,
                v.crop.2,
                v.crop.3,
                v.flag_interlaced,
                n(v.field_order),
                n(v.stereo_mode),
                v.alpha_mode
            )
            .unwrap();
            hex(o, v.color_space.as_ref().map_or(&[], |x| &x[..]));
            write!(o, "{} {} {}", n(v.display_rotation()), v.pixel_aspect().0, v.pixel_aspect().1).unwrap();
            if let Some(c) = &v.color {
                write!(o, " color").unwrap();
                for x in [
                    c.matrix_coefficients,
                    c.bits_per_channel,
                    c.chroma_subsampling_horz,
                    c.chroma_subsampling_vert,
                    c.cb_subsampling_horz,
                    c.cb_subsampling_vert,
                    c.chroma_siting_horz,
                    c.chroma_siting_vert,
                    c.range,
                    c.transfer_characteristics,
                    c.primaries,
                    c.max_cll,
                    c.max_fall,
                ] {
                    write!(o, " {}", n(x)).unwrap();
                }
                if let Some(m) = &c.mastering {
                    for x in [
                        m.primaries[0].0,
                        m.primaries[0].1,
                        m.primaries[1].0,
                        m.primaries[1].1,
                        m.primaries[2].0,
                        m.primaries[2].1,
                        m.white_point.0,
                        m.white_point.1,
                        m.luminance_max,
                        m.luminance_min,
                    ] {
                        write!(o, " {}", x.to_bits()).unwrap();
                    }
                }
            }
            if let Some(p) = &v.projection {
                write!(
                    o,
                    " projection {} {} {} {}",
                    p.projection_type,
                    p.yaw.to_bits(),
                    p.pitch.to_bits(),
                    p.roll.to_bits()
                )
                .unwrap();
            }
            o.push('\n');
        }
        if let Some(a) = &t.audio {
            writeln!(
                o,
                "  audio {} {} {} {}",
                a.sampling_frequency.to_bits(),
                n(a.output_sampling_frequency.map(f64::to_bits)),
                a.channels,
                n(a.bit_depth)
            )
            .unwrap();
        }
        for s in &t.samples {
            writeln!(
                o,
                "   {} {} {} {} {} {} {} {} {}",
                s.offset,
                s.size,
                s.pts,
                s.duration,
                b(s.keyframe),
                s.cluster,
                s.block_offset,
                s.lace,
                s.addition.map_or("-".into(), |a| format!("{} {}", a.0, a.1))
            )
            .unwrap();
        }
        if ti < 8 {
            for x in [i64::MIN, -1, 0, 500_000_000, 1_000_000_000, i64::MAX] {
                write!(
                    o,
                    " {} {} {} {} {}",
                    t.ns_to_ticks(x),
                    t.ticks_to_ns(x),
                    n(t.sample_at_pts(t.ns_to_ticks(x))),
                    n(f.keyframe_before(ti, x)),
                    t.sync_sample_before(x as u32 as usize)
                )
                .unwrap();
            }
            o.push('\n');
        }
    }
}
fn packet(o: &mut S, p: &Packet) {
    writeln!(
        o,
        "  {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
        p.track,
        p.track_number,
        p.pts,
        p.pts_ns,
        p.duration,
        p.duration_ns,
        b(p.keyframe),
        b(p.discardable),
        b(p.invisible),
        n(p.discard_padding_ns),
        p.offset,
        p.lace,
        p.data.len(),
        sum(&p.data)
    )
    .unwrap();
}
fn next(o: &mut S, d: &mut Demuxer<&[u8]>, most: usize) {
    for _ in 0..most {
        match d.next_packet() {
            Ok(Some(p)) => packet(o, &p),
            Ok(None) => {
                o.push_str("  end\n");
                break;
            }
            Err(e) => {
                writeln!(o, "  error {}", err(&e)).unwrap();
                break;
            }
        }
    }
}
fn bytes(o: &mut S, r: Result<Vec<u8>>) {
    match r {
        Ok(d) => writeln!(o, "  bytes {} {}", d.len(), sum(&d)).unwrap(),
        Err(e) => writeln!(o, "  error {}", err(&e)).unwrap(),
    }
}
fn dump(o: &mut S, d: &[u8]) {
    match open_with(d, &OpenOptions { index: true, verify_crc: true }) {
        Ok(f) => {
            film(o, &f);
            for (ti, t) in f.tracks.iter().enumerate().take(8) {
                let l = t.samples.len();
                for i in [0, l / 2, l.saturating_sub(1), l] {
                    bytes(o, f.read_sample(d, ti, i));
                    match f.read_sample_addition(d, ti, i) {
                        Ok(None) => o.push_str("  none\n"),
                        Ok(Some(x)) => bytes(o, Ok(x)),
                        Err(e) => bytes(o, Err(e)),
                    }
                }
            }
        }
        Err(e) => writeln!(o, "error {}", err(&e)).unwrap(),
    }
    let mut x = match Demuxer::from_slice(d) {
        Ok(x) => x,
        Err(e) => {
            writeln!(o, "error {}", err(&e)).unwrap();
            return;
        }
    };
    film(o, x.file());
    next(o, &mut x, 10000);
    let tracks = x.tracks().len();
    for t in 0..tracks.min(8) {
        for k in x.file().cue_keyframes(t) {
            writeln!(o, " key {} {} {} {}", k.pts, k.pts_ns, k.cluster_offset, n(k.relative_position)).unwrap();
        }
        for (i, time) in [0, 700_000_000, i64::MIN, 1_300_000_000, i64::MAX, 400_000_000, -5].into_iter().enumerate() {
            let r = if i < 4 { x.seek_cue(t, time, 1000) } else { x.seek(t, time).map(Some) };
            match r {
                Ok(Some(p)) => writeln!(
                    o,
                    " at {} {} {} {} {} {}",
                    p.track,
                    p.pts,
                    p.pts_ns,
                    n(p.sample),
                    p.cluster_offset,
                    p.block_offset
                )
                .unwrap(),
                Ok(None) => o.push_str(" nowhere\n"),
                Err(e) => writeln!(o, " error {}", err(&e)).unwrap(),
            }
            next(o, &mut x, 3);
        }
        match x.keyframe_index(t) {
            Ok(l) => {
                for k in l {
                    writeln!(
                        o,
                        " key {} {} {} {} {}",
                        k.pts,
                        k.pts_ns,
                        k.cluster_offset,
                        n(k.sample),
                        n(k.block_offset)
                    )
                    .unwrap();
                }
            }
            Err(e) => writeln!(o, " error {}", err(&e)).unwrap(),
        }
    }
    x.rewind();
    next(o, &mut x, 2);
    for w in &x.file().warnings {
        writeln!(o, " warning {w}").unwrap();
    }
    // An index in the middle of a block.
    let mut y = Demuxer::from_slice(d).unwrap();
    for _ in 0..6 {
        next(o, &mut y, 1);
        if let Err(e) = y.build_index() {
            return writeln!(o, "error {}", err(&e)).unwrap();
        }
    }
    match y.seek(0, 900_000_000) {
        Ok(p) => writeln!(o, " at {}", p.pts).unwrap(),
        Err(e) => writeln!(o, " error {}", err(&e)).unwrap(),
    }
}
const FAR: i64 = 1 << 60;
fn rewrite(o: &mut Vec<u8>, d: &[u8]) {
    let Ok(x) = Demuxer::from_slice(d) else { return };
    let f = x.file().clone();
    let packets: Vec<Packet> = x
        .take(3000)
        .map_while(|p| p.ok())
        .filter(|p| p.pts_ns.abs() < FAR && p.duration_ns < FAR as u64 && f.tracks[p.track].codec_delay_ns < FAR as u64)
        .collect();
    for way in 0..8usize {
        let specs = f
            .tracks
            .iter()
            .map(|t| {
                let mut s = TrackSpec::new(t.kind, t.codec_id.clone());
                s.codec_private = t.codec_private.clone();
                s.default_duration_ns = t
                    .default_duration_ns
                    .or((way >= 4 && t.kind == TrackKind::Audio).then_some(23_000_000))
                    .filter(|d| *d < FAR as u64);
                if way % 2 == 0 {
                    s.language = Some(t.language.clone());
                    s.name = Some(t.name.clone());
                }
                s.video_size = t.video.as_ref().map(|v| (v.pixel_width, v.pixel_height));
                s.audio = t.audio.as_ref().map(|a| (a.sampling_frequency, a.channels, a.bit_depth));
                s.codec_delay_ns = t.codec_delay_ns;
                s.seek_pre_roll_ns = t.seek_pre_roll_ns;
                s
            })
            .collect();
        let lacing = [LacingMode::None, LacingMode::Xiph, LacingMode::Ebml, LacingMode::FixedOrEbml][way % 4];
        let plan = MuxOptions {
            doc_type: f.doc_type.clone(),
            timestamp_scale: if way == 5 { 1_000 } else { f.info.timestamp_scale },
            cluster_duration_ns: [1_000_000_000, 1, 200_000_000][way % 3],
            lacing,
            max_lace_frames: [8, 300, 0, 3][way / 2],
            title: f.info.title.clone(),
            writing_app: "me".into(),
        };
        let mut w = match MkvWriter::new(std::io::Cursor::new(Vec::new()), specs, plan) {
            Ok(w) => w,
            Err(e) => {
                o.extend(format!("film {}\n", err(&e)).bytes());
                continue;
            }
        };
        for p in &packets {
            if let Err(e) = w.write_frame(
                p.track,
                p.pts_ns,
                p.keyframe,
                &p.data,
                (way % 3 == 1 && p.duration_ns > 0).then_some(p.duration_ns),
            ) {
                o.extend(format!("frame {}\n", err(&e)).bytes())
            }
        }
        let d = w.finish().unwrap().into_inner();
        o.extend(format!("film {}\n", d.len()).bytes());
        o.extend(d);
    }
}
fn each(d: &[u8], mut f: impl FnMut(&[u8])) {
    let mut at = 0;
    while at + 4 <= d.len() {
        let n = u32::from_be_bytes(d[at..at + 4].try_into().unwrap()) as usize;
        f(&d[at + 4..at + 4 + n]);
        at += 4 + n;
    }
}
fn main() {
    use std::io::Write;
    let a: Vec<S> = std::env::args().skip(1).collect();
    let (mut o, mut w) = (S::new(), Vec::new());
    match a[0].as_str() {
        "time" => {
            for _ in 0..7 {
                let file = std::fs::File::open(&a[1]).unwrap();
                let t = std::time::Instant::now();
                open(&file).unwrap();
                let opened = t.elapsed();
                let t = std::time::Instant::now();
                let f = open_with(&file, &OpenOptions { index: true, verify_crc: false }).unwrap();
                let indexed = t.elapsed();
                let (mut n, mut sum) = (0u64, 0u64);
                for t in &f.tracks {
                    for s in &t.samples {
                        n += 1;
                        sum = sum.wrapping_add(s.offset ^ s.pts as u64);
                    }
                }
                let t = std::time::Instant::now();
                let mut bytes = 0;
                for p in Demuxer::new(&file).unwrap() {
                    bytes += p.unwrap().data.len();
                }
                println!(
                    "open {} us, index {} us, read all {} us, {n} frames, {bytes} bytes, {sum}",
                    opened.as_micros(),
                    indexed.as_micros(),
                    t.elapsed().as_micros()
                );
            }
        }
        "pack" => each(&std::fs::read(&a[1]).unwrap(), |d| dump(&mut o, d)),
        "writepack" => each(&std::fs::read(&a[1]).unwrap(), |d| rewrite(&mut w, d)),
        "write" => {
            for f in &a[1..] {
                rewrite(&mut w, &std::fs::read(f).unwrap())
            }
        }
        _ => {
            for f in &a {
                dump(&mut o, &std::fs::read(f).unwrap())
            }
        }
    }
    std::io::stdout().write_all(o.as_bytes()).unwrap();
    std::io::stdout().write_all(&w).unwrap();
}
