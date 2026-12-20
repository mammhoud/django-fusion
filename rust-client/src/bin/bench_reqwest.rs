//! Standalone diagnostic: fetch a URL with the same reqwest config as the
//! extension module, to isolate reqwest behaviour from the PyO3 integration.

use std::time::Duration;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let url = args.get(1).cloned().unwrap_or_else(|| "http://127.0.0.1:9/".to_string());
    let rt = tokio::runtime::Runtime::new().expect("runtime");
    let result = rt.block_on(async {
        let client = reqwest::Client::builder()
            .timeout(Duration::from_secs_f64(5.0))
            .build()
            .map_err(|e| format!("build: {e}"))?;
        let resp = client
            .get(&url)
            .send()
            .await
            .map_err(|e| {
                let mut m = format!("send: {e}");
                let mut s = std::error::Error::source(&e);
                while let Some(err) = s {
                    m.push_str(&format!(" <- {err}"));
                    s = err.source();
                }
                m
            })?;
        let status = resp.status().as_u16();
        let bytes = resp.bytes().await.map_err(|e| format!("body: {e}"))?;
        Ok::<(u16, usize), String>((status, bytes.len()))
    });
    match result {
        Ok((status, len)) => println!("OK status={status} bytes={len}"),
        Err(e) => println!("ERR {e}"),
    }
}
