//! Prints what the client makes of texts and answers, for comparison with `blood/compare`, on the records of
//! `blood/compare/answers.py`: `client text FILE`, `client sign FILE` for records to check on the other side,
//! `client serve FILE` for a server that gives them as answers, `client ask FILE PORT KEY` to read those,
//! `client time FILE`,
//! `client certificates ADDRESS AUTHORITY ..` for `blood/compare/certificates.py`.
use std::collections::{BTreeMap, HashMap};
use std::fmt::Write as _;
use std::sync::Arc;
use std::time::Duration;

use flicks_client::{Entry, Error, Progress, Server, auth, keys, merge, net, pair};
use http_body_util::Full;
use hyper::Request;
use p256::ecdsa::SigningKey;
use rustls::pki_types::PrivateKeyDer;
use serde::Deserialize;
use tokio::io::{AsyncReadExt, AsyncWriteExt};

fn hash(d: &[u8]) -> u32 {
    d.iter().fold(7u32, |s, &v| s.wrapping_mul(31).wrapping_add(v as u32))
}

fn hex(d: &[u8]) -> String {
    d.iter().map(|b| format!("{b:02x}")).collect()
}

/// Each has its length before it.
fn records(d: &[u8]) -> Vec<&[u8]> {
    let (mut out, mut at) = (Vec::new(), 0);
    while let Some(len) = d.get(at..at + 4) {
        let len = u32::from_be_bytes(len.try_into().unwrap()) as usize;
        let Some(x) = d.get(at + 4..at + 4 + len) else { break };
        out.push(x);
        at += 4 + len;
    }
    out
}

fn put(out: &mut Vec<u8>, record: &[u8]) {
    out.extend((record.len() as u32).to_be_bytes());
    out.extend(record);
}

#[derive(Deserialize)]
struct Catalogs {
    servers: Vec<Server>,
    catalogs: BTreeMap<String, Vec<Entry>>,
    latencies: BTreeMap<String, u64>,
}

fn merged(c: &Catalogs) -> Vec<merge::Title> {
    let latencies: HashMap<_, _> = c.latencies.iter().map(|(k, &ns)| (k.clone(), Duration::from_nanos(ns))).collect();
    merge::merge(&c.servers, &c.catalogs, &latencies)
}

fn progress(p: Option<Progress>) -> String {
    p.map_or("-".into(), |p| format!("{} {} {}", p.position, p.played, p.updated_at))
}

fn text(o: &mut String, d: &[u8]) {
    let (kind, d) = (d[0], &d[1..]);
    let s = || std::str::from_utf8(d).unwrap();
    match kind {
        0 => writeln!(o, "{}", pair::valid_name(s())),
        1 => writeln!(o, "{} {} {}", pair::valid_addr(s()), net::host(s()), net::host_header(s())),
        2 => match pair::parse_link(s()) {
            None => writeln!(o, "none"),
            Some(l) => {
                writeln!(o, "{} {} {}", hex(&keys::public_bytes(&l.server_key)), hex(&l.code), l.addrs.join("|"))
            }
        },
        3 => writeln!(o, "{}", keys::decode(s(), 64).map_or("none".into(), |b| hex(&b))),
        4 => match serde_json::from_slice::<Vec<Entry>>(d) {
            Err(_) => writeln!(o, "bad"),
            Ok(e) => writeln!(o, "{}", serde_json::to_string(&e).unwrap()),
        },
        5 => {
            let titles = merged(&serde_json::from_slice(d).unwrap());
            for t in titles {
                let best = merge::best_source(&t)
                    .map_or(-1, |b| t.sources.iter().position(|s| std::ptr::eq(s, b)).unwrap() as i64);
                write!(o, "{} {best} {} |", hash(&serde_json::to_vec(&t.item).unwrap()), progress(t.progress)).unwrap();
                for s in &t.sources {
                    write!(o, " {} {} {} {},", s.server, s.item.id, s.available, progress(s.progress)).unwrap();
                }
                writeln!(o).unwrap();
            }
            writeln!(o, "end")
        }
        6 => match <[u8; 32]>::try_from(d).ok().and_then(|d| SigningKey::from_slice(&d).ok()) {
            None => writeln!(o, "none"),
            Some(k) => writeln!(o, "{}", hex(&keys::public_bytes(k.verifying_key()))),
        },
        7 => writeln!(o, "{}", keys::parse_public(d).is_some()),
        8 => {
            let ok = keys::parse_public(&d[..33]).map(|k| keys::verify(&k, &d[97..], &d[33..97]));
            writeln!(o, "{ok:?}")
        }
        9 => {
            // Fields, for the messages and the proof.
            let f = records(d);
            let nonce: [u8; 16] = f[6].try_into().unwrap();
            let t = |i: usize| std::str::from_utf8(f[i]).unwrap();
            let at = u64::from_be_bytes(f[5].try_into().unwrap());
            let said = pair::transcript(f[0], f[4], t(1));
            let proof = pair::proof(f[0], &nonce, &said).unwrap();
            writeln!(
                o,
                "{} {} {} {} {}",
                hex(&auth::message(f[0], t(1), t(2), f[3], f[4], at, &nonce)),
                hex(&said),
                hex(&proof),
                hex(&pair::request_message(&said, &proof)),
                hex(&pair::ok_message(&said, t(2), at & 1 == 1))
            )
        }
        10 => writeln!(o, "{}", rustls::pki_types::DnsName::try_from(s()).is_ok()),
        _ => Ok(()),
    }
    .unwrap();
}

fn kind(e: &Error) -> &'static str {
    match e {
        Error::Io(_) => "io",
        Error::Http(_) => "http",
        Error::BadResponse => "large",
        Error::BadAddress => "address",
        _ => "other",
    }
}

/// Answers the request for `/N` with record N. Its first byte tells how many bytes at once, its second whether the
/// connection ends without a word.
async fn serve(records: Vec<Vec<u8>>) {
    let key = rcgen::KeyPair::generate().unwrap();
    let cert = rcgen::CertificateParams::new(vec!["flicks".to_string()]).unwrap().self_signed(&key).unwrap();
    let config = rustls::ServerConfig::builder_with_provider(Arc::new(rustls::crypto::ring::default_provider()))
        .with_safe_default_protocol_versions()
        .unwrap()
        .with_no_client_auth()
        .with_single_cert(vec![cert.der().clone()], PrivateKeyDer::Pkcs8(key.serialize_der().into()))
        .unwrap();
    let acceptor = tokio_rustls::TlsAcceptor::from(Arc::new(config));
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let point = p256::PublicKey::from_sec1_bytes(key.public_key_raw()).unwrap();
    println!("{} {}", listener.local_addr().unwrap().port(), keys::encode(&keys::public_bytes(&point.into())));
    let records = Arc::new(records);
    loop {
        let (tcp, _) = listener.accept().await.unwrap();
        let _ = tcp.set_nodelay(true);
        let (acceptor, records) = (acceptor.clone(), records.clone());
        tokio::spawn(async move {
            let Ok(mut tls) = acceptor.accept(tcp).await else { return };
            let mut head = Vec::new();
            while !head.ends_with(b"\r\n\r\n") {
                let Ok(b) = tls.read_u8().await else { return };
                head.push(b);
            }
            let n: usize = std::str::from_utf8(&head[5..]).unwrap().split(' ').next().unwrap().parse().unwrap();
            let r = &records[n];
            for piece in r[2..].chunks(if r[0] == 0 { usize::MAX } else { r[0] as usize }) {
                if tls.write_all(piece).await.is_err() || tls.flush().await.is_err() {
                    return;
                }
            }
            if r[1] == 0 {
                let _ = tls.shutdown().await;
            }
        });
    }
}

async fn ask(n: usize, port: &str, key: &str) {
    let key = keys::parse_public(&keys::decode(key, 33).unwrap()).unwrap();
    let tls = Arc::new(net::client_config(&key, net::web_verifier(&[]).unwrap()).unwrap());
    for i in 0..n {
        let request = Request::get(format!("/{i}")).header("host", "x").body(Full::default()).unwrap();
        match net::send(&format!("127.0.0.1:{port}"), tls.clone(), request).await {
            Ok(r) => println!("{i} {} {} {}", r.status.as_u16(), r.body.len(), hash(&r.body)),
            Err(e) => println!("{i} {}", kind(&e)),
        }
    }
}

/// Whether the certificates of servers are taken: an address and the file of an authority for each.
async fn certificates(a: &[String]) {
    for pair in a.chunks(2) {
        let root = std::fs::read(&pair[1]).unwrap().into();
        let web = match net::web_verifier(&[root]) {
            Ok(web) => web,
            Err(e) => {
                println!("refused {e}");
                continue;
            }
        };
        let tls = net::client_config(keys::generate().unwrap().verifying_key(), web).unwrap();
        let request = Request::get("/").header("host", net::host(&pair[0])).body(Full::default()).unwrap();
        match net::send(&pair[0], Arc::new(tls), request).await {
            Ok(_) | Err(Error::Http(_)) => println!("taken"),
            Err(e) => println!("refused {e}"),
        }
    }
}

#[tokio::main]
async fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    if a[0] == "certificates" {
        return certificates(&a[1..]).await;
    }
    let d = std::fs::read(&a[1]).unwrap();
    let r = records(&d);
    match a[0].as_str() {
        "text" => {
            let mut o = String::new();
            r.iter().for_each(|d| text(&mut o, d));
            print!("{o}");
        }
        "sign" => {
            let mut out = Vec::new();
            for m in r.iter().filter(|r| r[0] == 0) {
                let key = keys::generate().unwrap();
                put(&mut out, &[&[8], &keys::public_bytes(key.verifying_key())[..], &keys::sign(&key, m), m].concat());
            }
            std::fs::write(&a[2], out).unwrap();
        }
        "serve" => serve(r.iter().map(|r| r.to_vec()).collect()).await,
        "ask" => ask(r.len(), &a[2], &a[3]).await,
        "time" => {
            for d in r.iter().filter(|r| r[0] == 5) {
                let start = std::time::Instant::now();
                let c: Catalogs = serde_json::from_slice(&d[1..]).unwrap();
                let read = start.elapsed();
                let start = std::time::Instant::now();
                let n = merged(&c).len();
                println!("read in {} us, merged {n} titles in {} us", read.as_micros(), start.elapsed().as_micros());
            }
        }
        _ => {}
    }
}
