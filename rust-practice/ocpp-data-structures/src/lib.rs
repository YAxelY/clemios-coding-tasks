//! Variables and data structures in Rust, with OCPP as the example domain.
//!
//! Each OCPP idea maps to one Rust building block:
//!
//! | OCPP / JSON schema            | Rust                         |
//! |-------------------------------|------------------------------|
//! | `"type": "object"`            | `struct`                     |
//! | `"enum": [...]`               | `enum`                       |
//! | field not in `"required"`     | `Option<T>`                  |
//! | `"type": "array"`             | `Vec<T>`                     |
//! | `"type": "string"`            | `String`                     |
//! | `"type": "integer"`           | `i32` / `u32` / ...          |
//! | the three frame shapes        | `enum` whose variants carry data |

use std::collections::HashMap;

/// A constant: fixed at compile time, never changes, type always written.
/// OCPP-J limits a message id to 36 characters (Part 4).
pub const MAX_MESSAGE_ID_LEN: usize = 36;

// ---------------------------------------------------------------------------
// Enums: "exactly one of a fixed list"
// ---------------------------------------------------------------------------

/// The first element of every OCPP-J frame. Explicit numbers = the wire values.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MessageType {
    Call = 2,
    CallResult = 3,
    CallError = 4,
}

impl MessageType {
    /// Unknown numbers become `None` instead of crashing.
    pub fn from_id(id: u8) -> Option<MessageType> {
        match id {
            2 => Some(MessageType::Call),
            3 => Some(MessageType::CallResult),
            4 => Some(MessageType::CallError),
            _ => None,
        }
    }
}

/// `RegistrationStatusEnumType` in the BootNotificationResponse schema.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RegistrationStatus {
    Accepted,
    Pending,
    Rejected,
}

/// A few values of `BootReasonEnumType` (the schema lists nine).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BootReason {
    PowerUp,
    RemoteReset,
    Watchdog,
}

/// Status of one connector, as sent in StatusNotification.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ConnectorStatus {
    Available,
    Occupied,
    Faulted,
}

// ---------------------------------------------------------------------------
// Structs: "a group of named fields"
// ---------------------------------------------------------------------------

/// `ChargingStationType` from the BootNotificationRequest schema.
/// Required fields are plain types; optional fields are `Option<...>`.
#[derive(Debug, Clone, PartialEq)]
pub struct ChargingStation {
    pub vendor_name: String,
    pub model: String,
    pub serial_number: Option<String>,
    pub firmware_version: Option<String>,
}

#[derive(Debug, Clone, PartialEq)]
pub struct BootNotificationRequest {
    pub charging_station: ChargingStation,
    pub reason: BootReason,
}

#[derive(Debug, Clone, PartialEq)]
pub struct BootNotificationResponse {
    pub current_time: String,
    pub interval: u32,
    pub status: RegistrationStatus,
}

// ---------------------------------------------------------------------------
// Enum variants that carry data: one variant per frame shape
// ---------------------------------------------------------------------------

/// Payloads stay as raw JSON text for now; typed payloads come with serde (task 4.3).
#[derive(Debug, Clone, PartialEq)]
pub enum Frame {
    Call {
        id: String,
        action: String,
        payload: String,
    },
    CallResult {
        id: String,
        payload: String,
    },
    CallError {
        id: String,
        code: String,
        description: String,
    },
}

impl Frame {
    /// Every frame has an id. `match` must handle every variant, or it doesn't compile.
    pub fn id(&self) -> &str {
        match self {
            Frame::Call { id, .. } | Frame::CallResult { id, .. } | Frame::CallError { id, .. } => id,
        }
    }

    pub fn message_type(&self) -> MessageType {
        match self {
            Frame::Call { .. } => MessageType::Call,
            Frame::CallResult { .. } => MessageType::CallResult,
            Frame::CallError { .. } => MessageType::CallError,
        }
    }
}

// ---------------------------------------------------------------------------
// Collections: Vec (an ordered list) and HashMap (a lookup by key)
// ---------------------------------------------------------------------------

/// What the CSMS remembers about one station.
#[derive(Debug, Clone, PartialEq)]
pub struct StationRecord {
    pub status: RegistrationStatus,
    pub boots: u32,
    pub connectors: Vec<ConnectorStatus>,
}

/// All stations the CSMS knows, keyed by the identity in the WebSocket URL.
pub type Registry = HashMap<String, StationRecord>;

/// Playground-style policy: the first boot gets Pending, later boots get Accepted.
pub fn handle_boot(registry: &mut Registry, station_id: &str, connectors: usize) -> BootNotificationResponse {
    let record = registry.entry(station_id.to_string()).or_insert(StationRecord {
        status: RegistrationStatus::Pending,
        boots: 0,
        connectors: vec![ConnectorStatus::Available; connectors],
    });
    record.boots += 1;
    if record.boots > 1 {
        record.status = RegistrationStatus::Accepted;
    }
    let interval = match record.status {
        RegistrationStatus::Accepted => 300,
        RegistrationStatus::Pending | RegistrationStatus::Rejected => 5,
    };
    BootNotificationResponse {
        current_time: "2026-11-05T09:00:00Z".to_string(),
        interval,
        status: record.status,
    }
}

/// A message id is valid if it is 1 to 36 characters long.
pub fn valid_message_id(id: &str) -> bool {
    !id.is_empty() && id.chars().count() <= MAX_MESSAGE_ID_LEN
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn known_and_unknown_message_types() {
        assert_eq!(MessageType::from_id(2), Some(MessageType::Call));
        assert_eq!(MessageType::from_id(4), Some(MessageType::CallError));
        assert_eq!(MessageType::from_id(9), None);
        assert_eq!(MessageType::CallResult as u8, 3);
    }

    #[test]
    fn every_frame_variant_has_an_id() {
        let frames = [
            Frame::Call {
                id: "19223201".into(),
                action: "Heartbeat".into(),
                payload: "{}".into(),
            },
            Frame::CallResult {
                id: "19223201".into(),
                payload: "{}".into(),
            },
            Frame::CallError {
                id: "-1".into(),
                code: "RpcFrameworkError".into(),
                description: String::new(),
            },
        ];
        let ids: Vec<&str> = frames.iter().map(|f| f.id()).collect();
        assert_eq!(ids, ["19223201", "19223201", "-1"]);
        assert_eq!(frames[1].message_type(), MessageType::CallResult);
    }

    #[test]
    fn first_boot_pending_then_accepted() {
        let mut registry = Registry::new();
        let first = handle_boot(&mut registry, "CS-001", 2);
        assert_eq!((first.status, first.interval), (RegistrationStatus::Pending, 5));
        let second = handle_boot(&mut registry, "CS-001", 2);
        assert_eq!((second.status, second.interval), (RegistrationStatus::Accepted, 300));
        assert_eq!(registry["CS-001"].connectors.len(), 2);
        assert_eq!(registry["CS-001"].boots, 2);
    }

    #[test]
    fn message_id_length_limit() {
        assert!(valid_message_id("19223201"));
        assert!(!valid_message_id(""));
        assert!(!valid_message_id(&"x".repeat(37)));
    }
}
