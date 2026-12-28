//! Prints all a film says, for comparison with `blood/compare`. `mp4 FILE...`, `mp4 pack FILE` for many small films in one
//! file, each after its length in 4 bytes, `mp4 time FILE`, or `mp4 write FILE...`, which writes each film again in every way.
use flicks_container::isobmff::*;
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
fn codec(o: &mut S, c: &CodecConfig) {
    write!(o, "  {} ", c.name()).unwrap();
    match c {
        CodecConfig::Avc(a) => {
            write!(o, "{} {} {} {} ", a.profile, a.compatibility, a.level, a.length_size).unwrap();
            for s in &a.sps {
                hex(o, s)
            }
            o.push_str("| ");
            for s in &a.pps {
                hex(o, s)
            }
            o.push_str("| ");
            hex(o, &a.ext)
        }
        CodecConfig::Hevc(h) => {
            write!(
                o,
                "{} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} ",
                h.general_profile_space,
                b(h.general_tier_flag),
                h.general_profile_idc,
                h.general_profile_compatibility_flags,
                h.general_constraint_indicator_flags,
                h.general_level_idc,
                h.min_spatial_segmentation_idc,
                h.parallelism_type,
                h.chroma_format_idc,
                h.bit_depth_luma,
                h.bit_depth_chroma,
                h.avg_frame_rate,
                h.constant_frame_rate,
                h.num_temporal_layers,
                b(h.temporal_id_nested),
                h.length_size
            )
            .unwrap();
            for a in &h.arrays {
                write!(o, "{} {} ", b(a.completeness), a.nal_type).unwrap();
                for n in &a.nalus {
                    hex(o, n)
                }
            }
        }
        CodecConfig::Av1(a) => {
            write!(
                o,
                "{} {} {} {} {} {} {} {} {} {} ",
                a.seq_profile,
                a.seq_level_idx_0,
                b(a.seq_tier_0),
                b(a.high_bitdepth),
                b(a.twelve_bit),
                b(a.monochrome),
                b(a.chroma_subsampling_x),
                b(a.chroma_subsampling_y),
                a.chroma_sample_position,
                a.initial_presentation_delay_minus_one.map_or(-1, |x| x as i32)
            )
            .unwrap();
            hex(o, &a.config_obus)
        }
        CodecConfig::Vp9(v) => {
            write!(
                o,
                "{} {} {} {} {} {} {} {} ",
                v.profile,
                v.level,
                v.bit_depth,
                v.chroma_subsampling,
                b(v.full_range),
                v.colour_primaries,
                v.transfer_characteristics,
                v.matrix_coefficients
            )
            .unwrap();
            hex(o, &v.codec_init)
        }
        CodecConfig::Apv(a) => {
            write!(
                o,
                "{} {} {} {} {} {} {} {} {} {} {} {} {} {} ",
                a.profile_idc,
                a.level_idc,
                a.band_idc,
                a.frame_width,
                a.frame_height,
                a.chroma_format_idc,
                a.bit_depth_minus8,
                a.capture_time_distance,
                b(a.capture_time_distance_ignored),
                b(a.color_description_present),
                a.color_primaries,
                a.transfer_characteristics,
                a.matrix_coefficients,
                b(a.full_range)
            )
            .unwrap();
            hex(o, &a.raw_record)
        }
        CodecConfig::Aac(a) => {
            hex(o, &a.asc);
            write!(
                o,
                "{} {} {} {} {} {} {} ",
                a.object_type,
                a.sample_rate,
                a.channel_config,
                a.channels(),
                a.max_bitrate,
                a.avg_bitrate,
                a.buffer_size
            )
            .unwrap()
        }
        CodecConfig::Pcm(p) => write!(
            o,
            "{} {} {} {} {} {} {} ",
            p.bits,
            b(p.float),
            b(p.big_endian),
            b(p.signed),
            p.channels,
            p.sample_rate.to_bits(),
            p.bytes_per_frame()
        )
        .unwrap(),
        CodecConfig::Alac { cookie } => hex(o, cookie),
        CodecConfig::Opus(x) => {
            write!(
                o,
                "{} {} {} {} {} ",
                x.output_channels, x.pre_skip, x.input_sample_rate, x.output_gain, x.channel_mapping_family
            )
            .unwrap();
            hex(o, &x.channel_mapping)
        }
        CodecConfig::Flac(f) => {
            hex(o, &f.metadata_blocks);
            write!(o, "{} {} {} {} ", f.sample_rate, f.channels, f.bits_per_sample, f.total_samples).unwrap()
        }
        CodecConfig::Ac3 { dac3 } => hex(o, dac3),
        CodecConfig::Eac3 { dec3 } => hex(o, dec3),
        CodecConfig::Timecode(t) => write!(
            o,
            "{} {} {} {} {} {} {} ",
            t.flags,
            t.timescale,
            t.frame_duration,
            t.frames_per_second,
            t.start_frame.map_or(-1, |x| x as i64),
            t.name.as_deref().unwrap_or("-"),
            t.format_frame(t.start_frame.unwrap_or(12345))
        )
        .unwrap(),
        CodecConfig::Unknown { raw, .. } => hex(o, raw),
        _ => {}
    }
    o.push('\n');
}
fn dump(o: &mut S, d: &[u8]) {
    let f = match open(d) {
        Ok(f) => f,
        Err(e) => {
            writeln!(o, "error {e}").unwrap();
            return;
        }
    };
    write!(
        o,
        "film {} {} {} {} {} {} {} {}",
        f.major_brand,
        f.minor_version,
        b(f.is_quicktime),
        f.timescale,
        f.duration,
        b(f.fragmented),
        f.moov_offset,
        f.fragment_count
    )
    .unwrap();
    for x in &f.compatible_brands {
        write!(o, " {x}").unwrap();
    }
    o.push('\n');
    for (k, v) in &f.metadata.entries {
        writeln!(o, " text {k}={v}").unwrap();
    }
    writeln!(o, " title {}", f.metadata.title().unwrap_or("-")).unwrap();
    for t in &f.tracks {
        writeln!(
            o,
            " track {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
            t.id,
            t.kind as u8,
            t.handler,
            t.handler_name,
            t.timescale,
            t.duration,
            t.tkhd_duration,
            t.language,
            t.width,
            t.height,
            b(t.enabled),
            t.alternate_group,
            t.volume,
            t.display_rotation().map_or(-1, |x| x as i32),
            t.edit_offset,
            b(t.pcm_chunked)
        )
        .unwrap();
        for m in t.matrix {
            write!(o, " {m}").unwrap();
        }
        for e in &t.edits {
            write!(o, " edit {} {} {}", e.segment_duration, e.media_time, e.media_rate).unwrap();
        }
        for (k, ids) in &t.references {
            write!(o, " ref {k}").unwrap();
            for i in ids {
                write!(o, " {i}").unwrap();
            }
        }
        o.push(' ');
        hex(o, &t.sdtp);
        for g in &t.sample_groups {
            write!(o, "group {}", g.grouping_type).unwrap();
            for r in &g.runs {
                write!(o, " {} {}", r.0, r.1).unwrap();
            }
            o.push(' ');
            for x in &g.descriptions {
                hex(o, x)
            }
        }
        o.push('\n');
        for e in &t.entries {
            write!(o, "  entry {} {}", e.format, e.data_reference_index).unwrap();
            if let Some(r) = e.bitrate {
                write!(o, " btrt {} {} {}", r.buffer_size, r.max_bitrate, r.avg_bitrate).unwrap();
            }
            if let Some(v) = &e.video {
                write!(
                    o,
                    " video {} {} {} {} {} {} {} {} {} {}",
                    v.width,
                    v.height,
                    v.horiz_resolution,
                    v.vert_resolution,
                    v.frame_count,
                    v.compressor_name,
                    v.depth,
                    v.vendor,
                    v.temporal_quality,
                    v.spatial_quality
                )
                .unwrap();
                match &v.color {
                    Some(ColorInfo::Nclx { primaries, transfer, matrix, full_range }) => {
                        write!(o, " nclx {primaries} {transfer} {matrix} {}", b(*full_range)).unwrap()
                    }
                    Some(ColorInfo::Nclc { primaries, transfer, matrix }) => {
                        write!(o, " nclc {primaries} {transfer} {matrix}").unwrap()
                    }
                    Some(ColorInfo::Icc { kind, profile }) => {
                        write!(o, " icc {kind} ").unwrap();
                        hex(o, profile)
                    }
                    None => {}
                }
                if let Some(p) = v.pixel_aspect {
                    write!(o, " pasp {} {}", p.0, p.1).unwrap();
                }
                if let Some(c) = v.clean_aperture {
                    write!(
                        o,
                        " clap {} {} {} {} {} {} {} {}",
                        c.width.0,
                        c.width.1,
                        c.height.0,
                        c.height.1,
                        c.horiz_offset.0,
                        c.horiz_offset.1,
                        c.vert_offset.0,
                        c.vert_offset.1
                    )
                    .unwrap();
                }
                if let Some(x) = v.field_info {
                    write!(o, " fiel {} {}", x.fields, x.detail).unwrap();
                }
                if let Some(x) = v.gamma {
                    write!(o, " gama {x}").unwrap();
                }
                if let Some(m) = v.mastering_display {
                    write!(o, " mdcv").unwrap();
                    for p in m.primaries {
                        write!(o, " {} {}", p.0, p.1).unwrap();
                    }
                    write!(o, " {} {} {} {}", m.white_point.0, m.white_point.1, m.max_luminance, m.min_luminance)
                        .unwrap();
                }
                if let Some(x) = v.content_light {
                    write!(o, " clli {} {}", x.0, x.1).unwrap();
                }
            }
            if let Some(a) = &e.audio {
                write!(
                    o,
                    " audio {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
                    a.qt_version,
                    a.channels,
                    a.sample_size,
                    a.sample_rate.to_bits(),
                    a.compression_id,
                    a.samples_per_packet,
                    a.bytes_per_packet,
                    a.bytes_per_frame,
                    a.bytes_per_sample,
                    a.const_bits_per_channel,
                    a.lpcm_flags,
                    a.const_bytes_per_packet,
                    a.const_frames_per_packet,
                    a.little_endian.map_or(-1, |x| x as i32)
                )
                .unwrap();
            }
            o.push('\n');
            codec(o, &e.codec);
        }
        for s in t.samples.iter() {
            writeln!(
                o,
                "   {} {} {} {} {} {} {}",
                s.offset,
                s.size,
                s.dts,
                s.pts,
                s.duration,
                b(s.is_sync),
                s.description_index
            )
            .unwrap();
        }
        for x in [i64::MIN, 0, 1000, 90000, 1_000_000, i64::MAX] {
            write!(
                o,
                " {} {}",
                t.sample_at_presentation_time(x).map_or(-1, |x| x as i64),
                t.sync_sample_before(x as usize)
            )
            .unwrap();
        }
        o.push('\n');
    }
}
fn put(o: &mut Vec<u8>, what: &str, r: Result<Vec<u8>>) {
    match r {
        Ok(d) => {
            o.extend(format!("{what} {}\n", d.len()).bytes());
            o.extend(d)
        }
        Err(e) => o.extend(format!("{what} error {e}\n").bytes()),
    }
}
fn rewrite(o: &mut Vec<u8>, d: &[u8]) {
    let Ok(f) = open(d) else { return };
    let data = |s: &Sample| d.get(s.offset as usize..s.offset as usize + s.size as usize).unwrap_or(&[]);
    for brand in [Brand::Mp4, Brand::Mov, Brand::Cmaf] {
        for way in 0..3 {
            let plan = WriterOptions { brand, movie_timescale: f.timescale, metadata: f.metadata.entries.clone() };
            let mut whole = Mp4Writer::new(std::io::Cursor::new(Vec::new()), plan.clone()).unwrap();
            let mut parts = FragmentedWriter::new(Vec::new(), plan);
            let mut ids = Vec::new();
            for t in &f.tracks {
                let Some(e) = t.entries.first() else { continue };
                let mut c = TrackConfig::new(e.clone(), t.timescale);
                c.language = t.language.clone();
                if way == 1 {
                    c.edits = t.edits.clone()
                } else {
                    c.media_start = t.edits.last().map(|e| e.media_time);
                    c.handler_name = Some(t.handler_name.clone())
                }
                let r = if way == 2 { parts.add_track(c) } else { whole.add_track(c) };
                match r {
                    Ok(i) => ids.push((i, t)),
                    Err(e) => o.extend(format!("track {e}\n").bytes()),
                }
            }
            if way == 0 && !ids.is_empty() {
                let r = whole.add_timecode_track(
                    0,
                    TimecodeConfig {
                        flags: 1,
                        timescale: 30000,
                        frame_duration: 1001,
                        frames_per_second: 30,
                        start_frame: None,
                        name: Some("reel".into()),
                    },
                    1000,
                );
                o.extend(format!("timecode {:?}\n", r.ok()).bytes());
            }
            for i in 0..ids.iter().map(|(_, t)| t.samples.len()).max().unwrap_or(0) {
                for (k, t) in &ids {
                    let Some(s) = t.samples.get(i) else { continue };
                    let x = WriteSample {
                        data: data(&s),
                        duration: s.duration,
                        composition_offset: (s.pts - s.dts) as i32,
                        is_sync: s.is_sync,
                    };
                    let r = if way == 2 { parts.write_sample(*k, x) } else { whole.write_sample(*k, x) };
                    if let Err(e) = r {
                        o.extend(format!("sample {e}\n").bytes())
                    }
                }
                if way == 2 && i % 10 == 9 {
                    parts.flush_fragment().unwrap()
                }
            }
            let r = match way {
                0 => whole.finish().map(|c| c.into_inner()),
                1 => whole.finish_faststart().map(|c| c.into_inner()),
                _ => parts.finish(),
            };
            put(o, "film", r);
        }
    }
    for t in &f.tracks {
        let Some(e) = t.entries.first() else { continue };
        let samples: Vec<Sample> = t.samples.iter().take(40).collect();
        let first = samples.first().map(&data).unwrap_or(&[]);
        for enhanced in [false, true] {
            let r = cmaf::dolby_config(first, enhanced);
            match r {
                Ok((c, rate, n)) => {
                    let mut s = S::new();
                    codec(&mut s, &c);
                    o.extend(format!("dolby {rate} {n}{s}").bytes())
                }
                Err(e) => o.extend(format!("dolby {e}\n").bytes()),
            }
        }
        let start = cmaf::write_init_segment(&[TrackConfig::new(e.clone(), t.timescale)]);
        if let Ok(d) = &start {
            match cmaf::read_init_segment(d) {
                Ok(t) => {
                    let mut s = S::new();
                    codec(&mut s, &t.entries[0].codec);
                    o.extend(format!("start {} {}{s}", t.id, t.timescale).bytes())
                }
                Err(e) => o.extend(format!("start {e}\n").bytes()),
            }
        }
        put(o, "start", start);
        if let CodecConfig::Hevc(c) = &e.codec {
            for s in &samples {
                put(o, "stripped", cmaf::hvc1_sample(c, data(s)))
            }
        }
        let ws: Vec<_> = samples
            .iter()
            .map(|s| WriteSample {
                data: data(s),
                duration: s.duration,
                composition_offset: (s.pts - s.dts) as i32,
                is_sync: s.is_sync,
            })
            .collect();
        let seg = cmaf::write_media_segment(7, samples.first().map_or(0, |s| s.dts as u64), &ws);
        if let Ok(d) = &seg {
            match cmaf::read_media_segment(d, 7) {
                Ok(l) => {
                    for s in l {
                        o.extend(
                            format!("{} {} {} {} {} {}\n", s.offset, s.size, s.dts, s.pts, s.duration, b(s.is_sync))
                                .bytes(),
                        )
                    }
                }
                Err(e) => o.extend(format!("segment {e}\n").bytes()),
            }
        }
        put(o, "segment", seg);
        for (i, s) in samples.iter().enumerate() {
            match cmaf::timing::timestamp(t.edit_offset, s.pts, i, s.duration, 2) {
                Ok((a, b)) => o.extend(format!("time {a} {b}\n").bytes()),
                Err(e) => o.extend(format!("time {e}\n").bytes()),
            }
        }
    }
}
fn main() {
    let a: Vec<S> = std::env::args().skip(1).collect();
    let mut o = S::new();
    if a[0] == "time" {
        for _ in 0..7 {
            let file = std::fs::File::open(&a[1]).unwrap();
            let t = std::time::Instant::now();
            let f = open(&file).unwrap();
            let opened = t.elapsed();
            let (mut n, mut sum) = (0u64, 0u64);
            for t in &f.tracks {
                for s in t.samples.iter() {
                    n += 1;
                    sum = sum.wrapping_add(s.offset ^ s.pts as u64);
                }
            }
            println!(
                "open {:.2} ms, open and list {:.2} ms, {n} samples, {sum}",
                opened.as_secs_f64() * 1e3,
                t.elapsed().as_secs_f64() * 1e3
            );
        }
        return;
    }
    if a[0] == "write" || a[0] == "writepack" {
        use std::io::Write;
        let mut o = Vec::new();
        let d = std::fs::read(&a[1]).unwrap();
        if a[0] == "write" {
            for f in &a[1..] {
                rewrite(&mut o, &std::fs::read(f).unwrap())
            }
        } else {
            let mut at = 0;
            while at + 4 <= d.len() {
                let n = u32::from_be_bytes(d[at..at + 4].try_into().unwrap()) as usize;
                rewrite(&mut o, &d[at + 4..at + 4 + n]);
                at += 4 + n;
            }
        }
        return std::io::stdout().write_all(&o).unwrap();
    }
    if a[0] == "pack" {
        let d = std::fs::read(&a[1]).unwrap();
        let mut at = 0;
        while at + 4 <= d.len() {
            let n = u32::from_be_bytes(d[at..at + 4].try_into().unwrap()) as usize;
            dump(&mut o, &d[at + 4..at + 4 + n]);
            at += 4 + n;
        }
    } else {
        for f in &a {
            dump(&mut o, &std::fs::read(f).unwrap())
        }
    }
    print!("{o}");
}
