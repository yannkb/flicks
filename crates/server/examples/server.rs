//! `DATA PORT [WEB]`: a server to ask the same things as `blood/compare/server.blood`. `blood/compare/requests.py` does.
use std::path::{Path, PathBuf};
use std::sync::Arc;

#[tokio::main]
async fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args[1] == "--still-worker" {
        if std::env::var_os("FLICKS_NO_STILLS").is_some() {
            std::process::exit(1);
        }
        flicks_server::stills::worker().unwrap();
        return;
    }
    let listener = tokio::net::TcpListener::bind(("::", args[2].parse().unwrap())).await.unwrap();
    let mut state = flicks_server::server::State::open(Path::new(&args[1]), listener.local_addr().unwrap().port()).unwrap();
    state.name = "Den".into();
    state.web = args.get(3).map(|w| PathBuf::from(w).canonicalize().unwrap());
    let state = Arc::new(state);
    flicks_server::api::start(&state).await.unwrap();
    println!("ready");
    flicks_server::server::run(listener, state).await.unwrap();
}
