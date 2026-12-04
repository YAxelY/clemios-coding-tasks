use crate::FrameError;

/// Why a BootNotification was refused. Each variant keeps its cause.
#[derive(Debug, thiserror::Error)]
pub enum OcppError {
    #[error("framing error: {0:?}")]
    Framing(FrameError),
    #[error("invalid BootNotification payload")]
    Deserialization(#[source] serde_json::Error),
    #[error("unsupported action: {0}")]
    UnsupportedAction(String),
}
