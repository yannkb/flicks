//! Scans folders for the comparison with the port in `blood/library`. The other half is `blood/compare/library.blood`,
//! and `blood/compare/folders.py` runs both.
//!
//! `library DB ART` reads commands from standard input, one a line with tabs between its words.
use std::io::{self, BufRead};
use std::path::PathBuf;
use std::time::Duration;

use flicks_library::{ScanReport, Scanner, StreamKind, item, keyframes, migrate, resolve, retain_roots, streams};
use flicks_metadata::{Error, Tmdb};
use rusqlite::Connection;

fn fnv(s: &str) -> u64 {
    s.bytes().fold(0xcbf2_9ce4_8422_2325, |h, b| (h ^ u64::from(b)).wrapping_mul(0x0100_0000_01b3))
}

/// An answer for every address, which depends on nothing but the address.
fn answer(url: &str) -> Result<Vec<u8>, Error> {
    println!("asked {url}");
    let h = fnv(url) >> 8;
    if url.contains("image.tmdb.org") {
        return match h % 12 {
            0 => Err(Error::NotFound),
            1 => Ok(b"junk".to_vec()),
            _ if url.contains("/w500/") => Ok(b"\x89PNG\r\n\x1a\n\0".to_vec()),
            _ => Ok(vec![0xFF, 0xD8, 0xFF, 1]),
        };
    }
    if h.is_multiple_of(60) {
        return Err(Error::Http("503".into()));
    }
    if url.contains("/episode/") {
        return match h % 5 {
            0 => Err(Error::NotFound),
            1 => Ok(b"{}".to_vec()),
            k => Ok(format!(r#"{{"still_path":"/e{}.jpg","name":"Part {k}","overview":"What happens in {h}."}}"#, h % 40).into_bytes()),
        };
    }
    if url.contains("/search/") {
        let name = url.split("query=").nth(1).and_then(|s| s.split('&').next()).unwrap_or("").replace("%20", " ").replace('+', " ");
        let year = 1990 + h % 35;
        return match h % 6 {
            0 => Ok(br#"{"results":[]}"#.to_vec()),
            k => Ok(format!(
                r#"{{"results":[{{"id":{},"title":"{name}","name":"{name}","release_date":"{year}-01-02","first_air_date":"{year}-01-02","poster_path":"/p{}.jpg","backdrop_path":{}}}]}}"#,
                h % 90 + 1,
                h % 30,
                if k == 1 { "null".into() } else { format!("\"/b{}.jpg\"", h % 30) }
            )
            .into_bytes()),
        };
    }
    match h % 4 {
        0 => Err(Error::NotFound),
        _ => Ok(format!(r#"{{"overview":"About {h}","images":{{"logos":[{{"file_path":"/l{}.png","iso_639_1":"en"}}]}}}}"#, h % 9).into_bytes()),
    }
}

fn report(r: Result<ScanReport, flicks_library::Error>) {
    match r {
        Ok(r) => println!(
            "listed {} opened {} added {} updated {} removed {} failed {}",
            r.listed, r.opened, r.added, r.updated, r.removed, r.failed
        ),
        Err(_) => println!("error"),
    }
}

fn o<T: std::fmt::Display>(v: Option<T>) -> String {
    v.map_or_else(|| "-".into(), |v| format!("+{v}"))
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = std::env::args().collect();
    let mut conn = Connection::open(&args[1])?;
    conn.busy_timeout(Duration::from_secs(5))?;
    conn.pragma_update(None, "journal_mode", "wal")?;
    let art = PathBuf::from(&args[2]);
    for line in io::stdin().lock().lines() {
        let line = line?;
        let c: Vec<&str> = line.split('\t').collect();
        let paths = |from: usize| c[from..].iter().map(PathBuf::from).collect::<Vec<_>>();
        println!("> {}", c[0]);
        match c[0] {
            "migrate" => println!("{}", if migrate(&conn).is_ok() { "ok" } else { "error" }),
            "scan" => report(Scanner::new(None, art.clone()).scan(&mut conn, c[1].as_ref())),
            "match" => report(Scanner::new(Some(Tmdb::new("k", answer)), art.clone()).scan(&mut conn, c[1].as_ref())),
            // How many of the paths are folders of the library, then all paths.
            "changed" => {
                let n: usize = c[1].parse()?;
                let all = paths(2);
                report(Scanner::new(None, art.clone()).scan_changed(&mut conn, &all[..n], &all[n..]));
            }
            "retain" => println!("{}", if retain_roots(&mut conn, &paths(1)).is_ok() { "ok" } else { "error" }),
            "resolve" => println!("{}", o(resolve(c[1].as_ref(), c[2].as_ref()).map(|p| p.display().to_string()))),
            "items" => {
                for id in 1..c[1].parse::<i64>()? {
                    let Ok(it) = item(&conn, id) else {
                        println!("{id} error");
                        continue;
                    };
                    let Some(i) = it else { continue };
                    println!(
                        "{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}",
                        i.id, i.path, i.root, i.size, i.oshash, i.container, o(i.duration_ms), o(i.video_codec), o(i.width),
                        o(i.height), o(i.hdr), i.title, o(i.year), o(i.season), o(i.episode), o(i.episode_end), o(i.edition),
                        o(i.tmdb_id), o(i.tmdb_media), o(i.poster), o(i.backdrop), o(i.still), o(i.overview), o(i.logo),
                        o(i.episode_title), o(i.episode_overview), o(i.category), i.tags.join(","), i.manual_override, i.media_type
                    );
                    for s in streams(&conn, id)? {
                        println!("  {}|{}|{}|{}|{}|{}|{}", if s.kind == StreamKind::Audio { "audio" } else { "subtitle" }, s.codec, s.language, s.title, s.channels, s.default, s.forced);
                    }
                    let keys: Vec<String> = keyframes(&conn, id)?.iter().map(|k| format!("{}@{}", k.time_ms, k.offset)).collect();
                    println!("  {}", keys.join(" "));
                }
            }
            _ => println!("?"),
        }
    }
    Ok(())
}
