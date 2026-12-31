//! What this crate makes of names and of answers of TMDB, to hold against the same program in Blood
//! (`blood/compare/metadata.blood`).

use flicks_metadata::{ArtworkKind, Details, Episode, Match, Media, Tmdb, cache_artwork, normalize, parse};

fn records(d: &[u8]) -> Vec<&[u8]> {
    let (mut out, mut d) = (Vec::new(), d);
    while d.len() >= 4 {
        let n = u32::from_be_bytes([d[0], d[1], d[2], d[3]]) as usize;
        out.push(&d[4..4 + n]);
        d = &d[4 + n..];
    }
    out
}

fn o(s: &Option<String>) -> String {
    s.as_ref().map_or("-".into(), |s| format!("+{s}"))
}

fn n(v: Option<u16>) -> String {
    v.map_or("-".into(), |v| v.to_string())
}

fn matched(m: &Match) -> String {
    let Match { id, media, title, year, poster, backdrop, details: Details { overview, logo }, episode } = m;
    let Episode { still, title: name, overview: story } = episode;
    let media = media.as_str();
    format!(
        "{id}|{media}|{title}|{}|{}|{}|{}|{}|{}|{}|{}",
        n(*year),
        o(poster),
        o(backdrop),
        o(overview),
        o(logo),
        o(still),
        o(name),
        o(story)
    )
}

fn text(d: &[u8]) {
    let (kind, d) = (d[0], &d[1..]);
    if kind == 0 {
        let s = String::from_utf8_lossy(d);
        let p = parse(&s);
        println!(
            "{}|{}|{}|{}|{}|{}|{}",
            p.title,
            n(p.year),
            n(p.season),
            n(p.episode),
            n(p.episode_end),
            o(&p.edition),
            normalize(&s)
        );
    } else if kind == 1 {
        // The year of the name, the name, and what TMDB says.
        let year = Some(u16::from_be_bytes([d[0], d[1]])).filter(|y| *y > 0);
        let (name, body) = d[3..].split_at(usize::from(d[2]));
        let (name, body) = (String::from_utf8_lossy(name), body.to_vec());
        let tmdb = Tmdb::new("k", move |url| {
            println!("{url}");
            Ok(body.clone())
        });
        let mut p = parse("");
        (p.title, p.year) = (name.to_string(), year);
        for media in [Media::Movie, Media::Tv] {
            match tmdb.find_as(&p, media) {
                Ok(m) => println!("{}", m.map_or("none".into(), |m| matched(&m))),
                Err(_) => println!("bad"),
            }
            match tmdb.fetch_by_id(42, media, Some(1), year) {
                Ok(m) => println!("{}", matched(&m)),
                Err(e) => println!("{}", if matches!(e, flicks_metadata::Error::NotFound) { "none" } else { "bad" }),
            }
        }
        for media in [None, Some(Media::Movie), Some(Media::Tv)] {
            let Ok(list) = tmdb.search_candidates(&name, media, year) else {
                println!("bad");
                continue;
            };
            for c in list {
                println!(
                    "{}|{}|{}|{}|{}|{}|{}",
                    c.tmdb_id,
                    c.media.as_str(),
                    c.title,
                    n(c.year),
                    o(&c.overview),
                    o(&c.poster_path),
                    o(&c.backdrop_path)
                );
            }
        }
    } else {
        let path = String::from_utf8_lossy(d).to_string();
        let dir = std::env::temp_dir().join("flicks-metadata-pictures");
        for kind in [ArtworkKind::Poster, ArtworkKind::Backdrop, ArtworkKind::LargeBackdrop, ArtworkKind::Logo] {
            let image: &[u8] = if kind == ArtworkKind::Logo { b"\x89PNG\r\n\x1a\n" } else { &[0xFF, 0xD8, 0xFF] };
            let tmdb = Tmdb::new("k", move |_| Ok(image.to_vec()));
            match cache_artwork(&tmdb, &dir, kind, &path) {
                Ok(p) => println!("{}", p.file_name().unwrap().to_str().unwrap()),
                Err(_) => println!("bad"),
            }
        }
        let _ = std::fs::remove_dir_all(dir);
    }
}

fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let d = std::fs::read(&a[1]).unwrap();
    let r = records(&d);
    if a[0] == "text" {
        r.iter().for_each(|d| text(d));
        return;
    }
    let names: Vec<_> = r.iter().filter(|d| d[0] == 0).map(|d| String::from_utf8_lossy(&d[1..])).collect();
    let start = std::time::Instant::now();
    let titles: usize = names.iter().map(|s| parse(s).title.len()).sum();
    println!("{} names in {} us, {titles} bytes of titles", names.len(), start.elapsed().as_micros());
}
