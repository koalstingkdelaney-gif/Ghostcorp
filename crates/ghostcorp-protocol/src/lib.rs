//! Bounded wire contracts shared by GhostCorp's Python control plane and Rust workers.
//!
//! This crate validates task metadata only. It does not execute commands,
//! grant permissions, access secrets, or authorize production operations.

use serde::{Deserialize, Serialize};
use std::fmt;

pub const MAX_TASK_ID_BYTES: usize = 128;
pub const MAX_PAYLOAD_BYTES: usize = 64 * 1024;
pub const MAX_TASK_TYPE_BYTES: usize = 64;
pub const MAX_DIVISION_BYTES: usize = 64;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum TaskKind {
    ResearchSummary,
    DependencyAudit,
    TestSuite,
    Documentation,
}

impl TaskKind {
    pub fn is_allowed_by_default(self) -> bool {
        matches!(
            self,
            Self::ResearchSummary | Self::DependencyAudit | Self::TestSuite | Self::Documentation
        )
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TaskEnvelope {
    pub schema_version: u16,
    pub task_id: String,
    pub kind: TaskKind,
    pub payload: serde_json::Value,
    pub idempotency_key: String,
}

/// Mirrors the leased task returned by app.agent_runtime.AgentRuntime.claim.
///
/// The lease token is a bearer secret: never log, display, or persist it outside
/// the worker's protected in-memory execution context.
#[derive(Clone, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct WorkerTask {
    pub task_id: u64,
    pub task_key: String,
    pub division: String,
    pub task_type: String,
    pub payload: serde_json::Value,
    pub lease_token: String,
    pub lease_expires_at: u64,
    pub attempt: u8,
    pub max_attempts: u8,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ValidationError {
    UnsupportedSchema(u16),
    EmptyTaskId,
    TaskIdTooLong,
    EmptyIdempotencyKey,
    PayloadTooLarge,
    InvalidWorkerTask(&'static str),
}

impl fmt::Display for ValidationError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::UnsupportedSchema(v) => write!(f, "unsupported schema version: {v}"),
            Self::EmptyTaskId => write!(f, "task_id must not be empty"),
            Self::TaskIdTooLong => write!(f, "task_id exceeds the byte limit"),
            Self::EmptyIdempotencyKey => write!(f, "idempotency_key must not be empty"),
            Self::PayloadTooLarge => write!(f, "payload exceeds the byte limit"),
            Self::InvalidWorkerTask(reason) => write!(f, "invalid worker task: {reason}"),
        }
    }
}

impl std::error::Error for ValidationError {}

impl TaskEnvelope {
    pub fn validate(&self) -> Result<(), ValidationError> {
        if self.schema_version != 1 {
            return Err(ValidationError::UnsupportedSchema(self.schema_version));
        }
        if self.task_id.trim().is_empty() {
            return Err(ValidationError::EmptyTaskId);
        }
        if self.task_id.len() > MAX_TASK_ID_BYTES {
            return Err(ValidationError::TaskIdTooLong);
        }
        if self.idempotency_key.trim().is_empty() {
            return Err(ValidationError::EmptyIdempotencyKey);
        }
        let payload = serde_json::to_vec(&self.payload)
            .expect("serializing a serde_json::Value is infallible");
        if payload.len() > MAX_PAYLOAD_BYTES {
            return Err(ValidationError::PayloadTooLarge);
        }
        Ok(())
    }
}

impl WorkerTask {
    pub fn validate(&self) -> Result<(), ValidationError> {
        if self.task_id == 0 {
            return Err(ValidationError::InvalidWorkerTask(
                "task_id must be positive",
            ));
        }
        if self.task_key.trim().is_empty() || self.task_key.len() > MAX_TASK_ID_BYTES {
            return Err(ValidationError::InvalidWorkerTask(
                "task_key is empty or too long",
            ));
        }
        if !valid_slug(&self.division, MAX_DIVISION_BYTES) {
            return Err(ValidationError::InvalidWorkerTask(
                "division slug is invalid",
            ));
        }
        if !valid_slug(&self.task_type, MAX_TASK_TYPE_BYTES) {
            return Err(ValidationError::InvalidWorkerTask("task_type is invalid"));
        }
        if !(32..=256).contains(&self.lease_token.len()) {
            return Err(ValidationError::InvalidWorkerTask(
                "lease token length is invalid",
            ));
        }
        if self.lease_expires_at == 0 {
            return Err(ValidationError::InvalidWorkerTask(
                "lease expiry is missing",
            ));
        }
        if self.max_attempts == 0
            || self.max_attempts > 20
            || self.attempt == 0
            || self.attempt > self.max_attempts
        {
            return Err(ValidationError::InvalidWorkerTask(
                "attempt counters are invalid",
            ));
        }
        let payload = serde_json::to_vec(&self.payload)
            .expect("serializing a serde_json::Value is infallible");
        if payload.len() > MAX_PAYLOAD_BYTES {
            return Err(ValidationError::PayloadTooLarge);
        }
        Ok(())
    }
}

fn valid_slug(value: &str, max_len: usize) -> bool {
    !value.is_empty()
        && value.len() <= max_len
        && value
            .bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-' || b == b'_')
}

pub fn decode_envelope(input: &[u8]) -> Result<TaskEnvelope, DecodeError> {
    if input.len() > MAX_PAYLOAD_BYTES + 4096 {
        return Err(DecodeError::InputTooLarge);
    }
    let envelope: TaskEnvelope = serde_json::from_slice(input).map_err(DecodeError::InvalidJson)?;
    envelope.validate().map_err(DecodeError::InvalidEnvelope)?;
    Ok(envelope)
}

pub fn decode_worker_task(input: &[u8]) -> Result<WorkerTask, DecodeError> {
    if input.len() > MAX_PAYLOAD_BYTES + 4096 {
        return Err(DecodeError::InputTooLarge);
    }
    let task: WorkerTask = serde_json::from_slice(input).map_err(DecodeError::InvalidJson)?;
    task.validate().map_err(DecodeError::InvalidEnvelope)?;
    Ok(task)
}

#[derive(Debug)]
pub enum DecodeError {
    InputTooLarge,
    InvalidJson(serde_json::Error),
    InvalidEnvelope(ValidationError),
}

impl fmt::Display for DecodeError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InputTooLarge => write!(f, "encoded envelope exceeds the input limit"),
            Self::InvalidJson(e) => write!(f, "invalid envelope JSON: {e}"),
            Self::InvalidEnvelope(e) => write!(f, "invalid envelope: {e}"),
        }
    }
}

impl std::error::Error for DecodeError {}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn envelope() -> TaskEnvelope {
        TaskEnvelope {
            schema_version: 1,
            task_id: "task-123".into(),
            kind: TaskKind::TestSuite,
            payload: json!({"suite": "unit"}),
            idempotency_key: "once-123".into(),
        }
    }

    fn worker_task() -> WorkerTask {
        WorkerTask {
            task_id: 7,
            task_key: "research-7".into(),
            division: "research-lab".into(),
            task_type: "customer-research".into(),
            payload: json!({"topic": "open standards"}),
            lease_token: "x".repeat(43),
            lease_expires_at: 1_800_000_000,
            attempt: 1,
            max_attempts: 5,
        }
    }

    #[test]
    fn accepts_valid_envelope_and_round_trips() {
        let original = envelope();
        let encoded = serde_json::to_vec(&original).unwrap();
        let decoded = decode_envelope(&encoded).unwrap();
        assert!(decoded == original);
    }

    #[test]
    fn rejects_unknown_schema() {
        let mut value = envelope();
        value.schema_version = 2;
        assert_eq!(value.validate(), Err(ValidationError::UnsupportedSchema(2)));
    }

    #[test]
    fn rejects_blank_identifiers() {
        let mut value = envelope();
        value.task_id = "  ".into();
        assert_eq!(value.validate(), Err(ValidationError::EmptyTaskId));
        value = envelope();
        value.idempotency_key.clear();
        assert_eq!(value.validate(), Err(ValidationError::EmptyIdempotencyKey));
    }

    #[test]
    fn rejects_oversized_task_id() {
        let mut value = envelope();
        value.task_id = "x".repeat(MAX_TASK_ID_BYTES + 1);
        assert_eq!(value.validate(), Err(ValidationError::TaskIdTooLong));
    }

    #[test]
    fn rejects_oversized_payload() {
        let mut value = envelope();
        value.payload = json!({"data": "x".repeat(MAX_PAYLOAD_BYTES)});
        assert_eq!(value.validate(), Err(ValidationError::PayloadTooLarge));
    }

    #[test]
    fn rejects_oversized_encoded_input() {
        let bytes = vec![b' '; MAX_PAYLOAD_BYTES + 4097];
        assert!(matches!(
            decode_envelope(&bytes),
            Err(DecodeError::InputTooLarge)
        ));
    }

    #[test]
    fn default_task_policy_is_explicit() {
        assert!(TaskKind::TestSuite.is_allowed_by_default());
    }

    #[test]
    fn accepts_existing_python_agent_runtime_claim_shape() {
        let original = worker_task();
        let encoded = serde_json::to_vec(&original).unwrap();
        let decoded = decode_worker_task(&encoded).unwrap();
        assert!(decoded == original);
    }

    #[test]
    fn rejects_worker_task_with_invalid_lease_or_attempt() {
        let mut value = worker_task();
        value.lease_token.clear();
        assert!(value.validate().is_err());
        value = worker_task();
        value.attempt = 6;
        assert!(value.validate().is_err());
    }

    #[test]
    fn accepts_shared_python_worker_fixture() {
        let fixture = include_str!("../../../tests/fixtures/worker_task_v1.json");
        let decoded = decode_worker_task(fixture.as_bytes()).unwrap();
        assert_eq!(decoded.task_id, 7);
        assert_eq!(decoded.division, "research-lab");
        assert_eq!(decoded.task_type, "customer-research");
    }

    #[test]
    fn rejects_unknown_worker_task_fields() {
        let mut value = serde_json::to_value(worker_task()).unwrap();
        value["unexpected"] = json!(true);
        let encoded = serde_json::to_vec(&value).unwrap();
        assert!(decode_worker_task(&encoded).is_err());
    }
}
