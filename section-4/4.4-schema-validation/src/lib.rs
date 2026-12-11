use jsonschema::error::ValidationErrorKind;
use serde::Deserialize;
use serde_json::Value;
use thiserror::Error;

const HEARTBEAT_SCHEMA: &str = include_str!("../schemas/HeartbeatRequest.json");
const STATUS_NOTIFICATION_SCHEMA: &str = include_str!("../schemas/StatusNotificationRequest.json");
#[derive(Debug, PartialEq, Error)]
pub enum SchemaError {
    #[error("our schema file is broken: {0}")]
    BrokenSchema(String),

    #[error("the payload breaks the rule {keyword} at path '{path}' (property: {property:?})")]
    BadPayload {
        keyword: String,
        path: String,
        property: Option<String>,
    },
    #[error("the payload follows the schema, but doesn't fit our struct: {0}")]
    BadConversion(String),
}

#[derive(Debug, PartialEq, Deserialize)]
pub enum ConnectorStatus {
    Available,
    Occupied,
    Reserved,
    Unavailable,
    Faulted,
}

#[derive(Debug, PartialEq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct StatusNotificationRequest {
    pub timestamp: String,
    pub connector_status: ConnectorStatus,
    pub evse_id: u32,
    pub connector_id: u32,
}

pub fn validate_heartbeat(payload: &Value) -> Result<(), SchemaError> {
    validate(payload, HEARTBEAT_SCHEMA)
}

#[derive(Debug, PartialEq, Deserialize)]
pub struct HeartbeatRequest {}

pub fn validate_status_notification(payload: &Value) -> Result<(), SchemaError> {
    validate(payload, STATUS_NOTIFICATION_SCHEMA)
}

pub fn parse_status_notification(
    payload: &Value,
) -> Result<StatusNotificationRequest, SchemaError> {
    validate_status_notification(payload)?;

    match StatusNotificationRequest::deserialize(payload) {
        Ok(request) => Ok(request),
        Err(err) => Err(SchemaError::BadConversion(err.to_string())),
    }
}

pub fn parse_heartbeat(payload: &Value) -> Result<HeartbeatRequest, SchemaError> {
    validate_heartbeat(payload)?;

    match HeartbeatRequest::deserialize(payload) {
        Ok(request) => Ok(request),
        Err(err) => Err(SchemaError::BadConversion(err.to_string())),
    }
}

fn validate(payload: &Value, schema_text: &str) -> Result<(), SchemaError> {
    let schema: Value = match serde_json::from_str(schema_text) {
        Ok(schema) => schema,
        Err(err) => return Err(SchemaError::BrokenSchema(err.to_string())),
    };

    let validator = match jsonschema::validator_for(&schema) {
        Ok(validator) => validator,
        Err(err) => return Err(SchemaError::BrokenSchema(err.to_string())),
    };

    match validator.validate(payload) {
        Ok(()) => Ok(()),
        Err(err) => Err(SchemaError::BadPayload {
            keyword: err.kind().keyword().to_string(),
            path: err.instance_path().to_string(),
            property: property_name(err.kind()),
        }),
    }
}

fn property_name(kind: &ValidationErrorKind) -> Option<String> {
    match kind {
        ValidationErrorKind::AdditionalProperties { unexpected } => unexpected.first().cloned(),
        ValidationErrorKind::Required { property } => property.as_str().map(String::from),
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn heartbeat_valid_is_accepted() {
        let text = include_str!("../fixtures/heartbeat_valid.json");
        let payload: Value = serde_json::from_str(text).unwrap();

        assert_eq!(validate_heartbeat(&payload), Ok(()));
    }

    #[test]
    fn heartbeat_additional_property_is_rejected() {
        let text = include_str!("../fixtures/heartbeat_additional_property.json");
        let payload: Value = serde_json::from_str(text).unwrap();

        let expected = SchemaError::BadPayload {
            keyword: "additionalProperties".to_string(),
            path: "".to_string(),
            property: Some("batteryLevel".to_string()),
        };

        assert_eq!(validate_heartbeat(&payload), Err(expected));
    }

    #[test]
    fn status_notification_valid_is_accepted() {
        let text = include_str!("../fixtures/status_notification_valid.json");
        let payload: Value = serde_json::from_str(text).unwrap();

        assert_eq!(validate_status_notification(&payload), Ok(()));
    }

    #[test]
    fn status_notification_missing_required_is_rejected() {
        let text = include_str!("../fixtures/status_notification_missing_required.json");
        let payload: Value = serde_json::from_str(text).unwrap();

        let expected = SchemaError::BadPayload {
            keyword: "required".to_string(),
            path: "".to_string(),
            property: Some("connectorId".to_string()),
        };

        assert_eq!(validate_status_notification(&payload), Err(expected));
    }

    #[test]
    fn status_notification_wrong_type_is_rejected() {
        let text = include_str!("../fixtures/status_notification_wrong_type.json");
        let payload: Value = serde_json::from_str(text).unwrap();

        let expected = SchemaError::BadPayload {
            keyword: "type".to_string(),
            path: "/evseId".to_string(),
            property: None,
        };

        assert_eq!(validate_status_notification(&payload), Err(expected));
    }

    #[test]
    fn status_notification_unknown_status_is_rejected() {
        let text = include_str!("../fixtures/status_notification_unknown_status.json");
        let payload: Value = serde_json::from_str(text).unwrap();

        let expected = SchemaError::BadPayload {
            keyword: "enum".to_string(),
            path: "/connectorStatus".to_string(),
            property: None,
        };

        assert_eq!(validate_status_notification(&payload), Err(expected));
    }

    #[test]
    fn status_notification_additional_property_is_rejected() {
        let text = include_str!("../fixtures/status_notification_additional_property.json");
        let payload: Value = serde_json::from_str(text).unwrap();

        let expected = SchemaError::BadPayload {
            keyword: "additionalProperties".to_string(),
            path: "".to_string(),
            property: Some("color".to_string()),
        };

        assert_eq!(validate_status_notification(&payload), Err(expected));
    }

    #[test]
    fn status_notification_valid_becomes_a_struct() {
        let text = include_str!("../fixtures/status_notification_valid.json");
        let payload: Value = serde_json::from_str(text).unwrap();

        let expected = StatusNotificationRequest {
            timestamp: "2026-12-11T10:00:00Z".to_string(),
            connector_status: ConnectorStatus::Available,
            evse_id: 1,
            connector_id: 1,
        };

        assert_eq!(parse_status_notification(&payload), Ok(expected));
    }

    #[test]
    fn heartbeat_valid_becomes_a_struct() {
        let text = include_str!("../fixtures/heartbeat_valid.json");
        let payload: Value = serde_json::from_str(text).unwrap();

        assert_eq!(parse_heartbeat(&payload), Ok(HeartbeatRequest {}));
    }

    #[test]
    fn extra_field_is_stopped_by_the_schema_not_by_serde() {
        let text = include_str!("../fixtures/status_notification_additional_property.json");
        let payload: Value = serde_json::from_str(text).unwrap();

        assert!(StatusNotificationRequest::deserialize(&payload).is_ok());

        let result = parse_status_notification(&payload);
        assert!(matches!(result, Err(SchemaError::BadPayload { .. })));
    }

    #[test]
    fn every_invalid_payload_is_stopped_before_serde() {
        let texts = [
            include_str!("../fixtures/status_notification_missing_required.json"),
            include_str!("../fixtures/status_notification_wrong_type.json"),
            include_str!("../fixtures/status_notification_unknown_status.json"),
            include_str!("../fixtures/status_notification_additional_property.json"),
        ];

        for text in texts {
            let payload: Value = serde_json::from_str(text).unwrap();
            let result = parse_status_notification(&payload);
            assert!(matches!(result, Err(SchemaError::BadPayload { .. })));
        }

        let text = include_str!("../fixtures/heartbeat_additional_property.json");
        let payload: Value = serde_json::from_str(text).unwrap();
        let result = parse_heartbeat(&payload);
        assert!(matches!(result, Err(SchemaError::BadPayload { .. })));
    }
}
