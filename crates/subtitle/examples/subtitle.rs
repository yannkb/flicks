//! What this crate makes of subtitles, to hold against the same program in Blood (`blood/compare/subtitle.blood`).

use flicks_subtitle::{Cue, Track, parse_srt, parse_webvtt};

fn records(d: &[u8]) -> Vec<&[u8]> {
    let (mut out, mut d) = (Vec::new(), d);
    while d.len() >= 4 {
        let n = u32::from_be_bytes([d[0], d[1], d[2], d[3]]) as usize;
        out.push(&d[4..4 + n]);
        d = &d[4 + n..];
    }
    out
}

fn show(o: &mut String, c: &Cue) {
    *o += &format!("{} {}", c.start_ms, c.end_ms);
    for line in &c.lines {
        *o += " /";
        for s in line {
            *o += &format!(" {}{}{}[{}]", u8::from(s.italic), u8::from(s.bold), u8::from(s.underline), s.text);
        }
    }
    *o += "\n";
}

fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let d = std::fs::read(&a[1]).unwrap();
    let r = records(&d);
    if a[0] == "time" {
        let start = std::time::Instant::now();
        let n: usize = r.iter().filter(|r| r[0] == 0).map(|r| parse_srt(&r[1..]).map_or(0, |t| t.cues().len())).sum();
        println!("{n} cues in {} us", start.elapsed().as_micros());
        return;
    }
    let mut o = String::new();
    for d in r {
        let (kind, d) = (d[0], &d[1..]);
        if kind == 2 {
            match Cue::from_payload(u64::from(d[0]), u64::from(d[1]), &d[2..]) {
                Some(c) => show(&mut o, &c),
                None => o += "none\n",
            }
            continue;
        }
        let t: Track = match if kind == 0 { parse_srt(d) } else { parse_webvtt(d) } {
            Ok(t) => t,
            Err(e) => {
                o += &format!("{e:?}\n");
                continue;
            }
        };
        o += &format!("{} cues\n", t.cues().len());
        t.cues().iter().for_each(|c| show(&mut o, c));
        for c in t.cues().iter().step_by(t.cues().len() / 40 + 1) {
            for ms in [c.start_ms, c.end_ms - 1, c.end_ms] {
                let at: Vec<String> = t.active_at(ms).iter().map(|c| c.start_ms.to_string()).collect();
                o += &format!("{ms}: {}\n", at.join(" "));
            }
        }
    }
    print!("{o}");
}
