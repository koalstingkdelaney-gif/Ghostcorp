//! Minimal authenticated worker transport.
//!
//! Only the non-sensitive worker_health_check task is executable. All other
//! task types are explicitly failed back to the existing Python queue. No
//! shell, filesystem, process, or arbitrary plugin execution is exposed.

use ghostcorp_protocol::decode_worker_task;
use reqwest::blocking::Client;
use reqwest::Url;
use serde_json::{json, Value};
use signal_hook::consts::signal::{SIGINT, SIGTERM};
use signal_hook::iterator::Signals;
use std::env;
use std::error::Error;
use std::io::Read;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::thread;
use std::time::Duration;

const DEFAULT_POLL_SECONDS: u64 = 5;
const LEASE_SECONDS: u64 = 120;
const MAX_API_RESPONSE_BYTES: u64 = 72 * 1024;

fn required_env(name: &str) -> Result<String, Box<dyn Error>> {
    let value = env::var(name)?;
    if value.trim().is_empty() {
        return Err(format!("{name} must not be empty").into());
    }
    Ok(value)
}

fn validate_base_url(raw: &str) -> Result<String, Box<dyn Error>> {
    let parsed = Url::parse(raw)?;
    let local = matches!(parsed.host_str(), Some("localhost" | "127.0.0.1" | "::1"));
    if parsed.scheme() != "https" && !(parsed.scheme() == "http" && local) {
        return Err("worker API URL must use HTTPS (HTTP is allowed only for loopback)".into());
    }
    if parsed.username() != ""
        || parsed.password().is_some()
        || parsed.query().is_some()
        || parsed.fragment().is_some()
    {
        return Err("worker API URL must not contain credentials, query, or fragment".into());
    }
    Ok(raw.trim_end_matches('/').to_string())
}

fn read_bounded<R: Read>(reader: R) -> Result<Vec<u8>, Box<dyn Error>> {
    let mut bytes = Vec::new();
    reader
        .take(MAX_API_RESPONSE_BYTES + 1)
        .read_to_end(&mut bytes)?;
    if bytes.len() as u64 > MAX_API_RESPONSE_BYTES {
        return Err("worker API response exceeds the configured size limit".into());
    }
    Ok(bytes)
}

fn post_json(
    client: &Client,
    url: &str,
    token: &str,
    body: &Value,
) -> Result<Value, Box<dyn Error>> {
    let mut response = client.post(url).bearer_auth(token).json(body).send()?;
    let status = response.status();
    if !status.is_success() {
        return Err(format!("worker API returned HTTP {}", status.as_u16()).into());
    }
    if response
        .content_length()
        .is_some_and(|length| length > MAX_API_RESPONSE_BYTES)
    {
        return Err("worker API response exceeds the configured size limit".into());
    }
    let bytes = read_bounded(response)?;
    Ok(serde_json::from_slice(&bytes)?)
}

fn is_supported_health_check(task_type: &str, payload: &Value) -> bool {
    task_type == "worker_health_check"
        && payload
            .as_object()
            .map(|value| value.is_empty())
            .unwrap_or(false)
}

fn process_one(
    client: &Client,
    base: &str,
    token: &str,
    shutting_down: &AtomicBool,
) -> Result<bool, Box<dyn Error>> {
    let claimed = post_json(
        client,
        &format!("{base}/api/runtime/tasks/claim"),
        token,
        &json!({"lease_seconds": LEASE_SECONDS, "task_type": "worker_health_check"}),
    )?;

    if claimed.get("outcome").and_then(Value::as_str) == Some("no_matching_task") {
        return Ok(false);
    }

    let encoded = serde_json::to_vec(&claimed)?;
    let task = match decode_worker_task(&encoded) {
        Ok(task) => task,
        Err(error) => {
            // A malformed response cannot be safely acknowledged because its
            // lease identity has not passed protocol validation.
            return Err(format!("claimed task failed protocol validation: {error}").into());
        }
    };

    if shutting_down.load(Ordering::SeqCst) {
        let released = post_json(
            client,
            &format!("{base}/api/runtime/tasks/{}/release", task.task_id),
            token,
            &json!({
                "lease_token": task.lease_token,
                "reason": "worker received shutdown signal; task safely returned to queue"
            }),
        )?;
        eprintln!(
            "Shutdown requested; in-flight task released: {}",
            released["outcome"]
        );
        return Ok(true);
    }

    if !is_supported_health_check(&task.task_type, &task.payload) {
        let failed = post_json(
            client,
            &format!("{base}/api/runtime/tasks/{}/fail", task.task_id),
            token,
            &json!({
                "lease_token": task.lease_token,
                "error": "unsupported task type or payload; worker accepts only an empty worker_health_check payload"
            }),
        )?;
        eprintln!(
            "Unsupported task safely returned to queue: {}",
            failed["outcome"]
        );
        return Ok(true);
    }

    if shutting_down.load(Ordering::SeqCst) {
        let released = post_json(
            client,
            &format!("{base}/api/runtime/tasks/{}/release", task.task_id),
            token,
            &json!({
                "lease_token": task.lease_token,
                "reason": "worker received shutdown signal before completion; task safely returned to queue"
            }),
        )?;
        eprintln!(
            "Shutdown requested; task released instead of completed: {}",
            released["outcome"]
        );
        return Ok(true);
    }

    let result = post_json(
        client,
        &format!("{base}/api/runtime/tasks/{}/complete", task.task_id),
        token,
        &json!({
            "lease_token": task.lease_token,
            "result": {
                "status": "ok",
                "worker": "ghostcorp-rust-worker",
                "protocol_version": 1
            }
        }),
    )?;
    eprintln!("Health-check task completed: {}", result["outcome"]);
    Ok(true)
}

fn main() -> Result<(), Box<dyn Error>> {
    let raw_url = required_env("GHOSTCORP_WORKER_API_URL")?;
    let base = validate_base_url(&raw_url)?;
    let token = required_env("GHOSTCORP_MACHINE_TOKEN")?;
    if token.len() < 32 || token.len() > 4096 {
        return Err("machine token length is outside the accepted range".into());
    }
    let poll_seconds = env::var("GHOSTCORP_WORKER_POLL_SECONDS")
        .ok()
        .and_then(|v| v.parse::<u64>().ok())
        .filter(|v| (1..=60).contains(v))
        .unwrap_or(DEFAULT_POLL_SECONDS);

    let client = Client::builder()
        .connect_timeout(Duration::from_secs(10))
        .timeout(Duration::from_secs(20))
        .https_only(false)
        .redirect(reqwest::redirect::Policy::none())
        .build()?;

    let shutting_down = Arc::new(AtomicBool::new(false));
    let signal_flag = Arc::clone(&shutting_down);
    let mut signals = Signals::new(&[SIGINT, SIGTERM])?;
    thread::spawn(move || {
        if signals.forever().next().is_some() {
            signal_flag.store(true, Ordering::SeqCst);
        }
    });

    eprintln!("GhostCorp Rust worker started; polling the authenticated task API.");
    eprintln!("SIGINT/SIGTERM requests a graceful stop and releases a claimed task.");
    while !shutting_down.load(Ordering::SeqCst) {
        match process_one(&client, &base, &token, &shutting_down) {
            Ok(true) => {}
            Ok(false) => {
                // Short sleeps make shutdown responsive without busy-waiting.
                for _ in 0..(poll_seconds * 10) {
                    if shutting_down.load(Ordering::SeqCst) {
                        break;
                    }
                    thread::sleep(Duration::from_millis(100));
                }
            }
            Err(error) => {
                // Do not print request headers, response bodies, or credentials.
                eprintln!("Worker cycle failed: {error}");
                for _ in 0..30 {
                    if shutting_down.load(Ordering::SeqCst) {
                        break;
                    }
                    thread::sleep(Duration::from_millis(100));
                }
            }
        }
    }
    eprintln!("GhostCorp Rust worker stopped cleanly.");
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::{
        is_supported_health_check, read_bounded, validate_base_url, MAX_API_RESPONSE_BYTES,
    };
    use serde_json::json;

    #[test]
    fn response_reader_enforces_the_byte_limit() {
        let small = vec![b'a'; 32];
        assert_eq!(read_bounded(small.as_slice()).unwrap().len(), 32);

        let oversized = vec![b'a'; MAX_API_RESPONSE_BYTES as usize + 1];
        assert!(read_bounded(oversized.as_slice()).is_err());
    }

    #[test]
    fn health_check_requires_exact_type_and_empty_object_payload() {
        assert!(is_supported_health_check("worker_health_check", &json!({})));
        assert!(!is_supported_health_check("research_summary", &json!({})));
        assert!(!is_supported_health_check(
            "worker_health_check",
            &json!({"command": "ignored"})
        ));
        assert!(!is_supported_health_check(
            "worker_health_check",
            &json!("not-an-object")
        ));
    }

    #[test]
    fn requires_https_except_for_loopback() {
        assert!(validate_base_url("https://ghostcorp.example").is_ok());
        assert!(validate_base_url("http://localhost:8791").is_ok());
        assert!(validate_base_url("http://example.com").is_err());
    }

    #[test]
    fn rejects_credentials_and_url_overrides() {
        assert!(validate_base_url("https://user:secret@example.com").is_err());
        assert!(validate_base_url("https://example.com?token=secret").is_err());
        assert!(validate_base_url("https://example.com/#fragment").is_err());
    }
}
