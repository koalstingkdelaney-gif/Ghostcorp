//! Shared, bounded task-envelope contract for GhostCorp workers.
//!
//! This crate validates task metadata only. It does not execute commands,
//! grant permissions, access secrets, or authorize production operations.

use serde::{Deserialize, Serialize};
use std::fmt;

pub const MAX_TASK_ID_BYTES: usize = 128;
pub const MAX_PAYLOAD_BYTES: usize = 64 * 1024;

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

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ValidationError {
    UnsupportedSchema(u16),
    EmptyTaskId,
    TaskIdTooLong,
    EmptyIdempotencyKey,
    PayloadTooLarge,
}

impl fmt::Display for ValidationError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::UnsupportedSchema(v) => write!(f, "unsupported schema version: {v}"),
            Self::EmptyTaskId => write!(f, "task_id must not be empty"),
            Self::TaskIdTooLong => write!(f, "task_id exceeds the byte limit"),
            Self::EmptyIdempotencyKey => write!(f, "idempotency_key must not be empty"),
            Self::PayloadTooLarge => write!(f, "payload exceeds the byte limit"),
        }
    }
}

impl std::error::Error for ValidationError {}

impl TaskEnvelope {
    /// Validate a decoded envelope before it crosses a worker boundary.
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

/// Decode and validate a bounded JSON envelope.
pub fn decode_envelope(input: &[u8]) -> Result<TaskEnvelope, DecodeError> {
    if input.len() > MAX_PAYLOAD_BYTES + 4096 {
        return Err(DecodeError::InputTooLarge);
    }
    let envelope: TaskEnvelope =
        serde_json::from_slice(input).map_err(DecodeError::InvalidJson)?;
    envelope.validate().map_err(DecodeError::InvalidEnvelope)?;
    Ok(envelope)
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

    #[test]
    fn accepts_valid_envelope_and_round_trips() {
        let original = envelope();
        let encoded = serde_json::to_vec(&original).unwrap();
        let decoded = decode_envelope(&encoded).unwrap();
        assert_eq!(decoded, original);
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
        assert!(matches!(decode_envelope(&bytes), Err(DecodeError::InputTooLarge)));
    }

    #[test]
    fn default_task_policy_is_explicit() {
        assert!(TaskKind::TestSuite.is_allowed_by_default());
    }
}
