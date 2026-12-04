use ocpp_frame_parser::{BootReasonEnumType, FrameError, OcppError, parse_boot_notification};
use std::error::Error;
#[test]
fn valid_boot_is_typed() {
    let text = include_str!("../fixtures/valid_boot.json");
    let boot = parse_boot_notification(text).unwrap();
    assert_eq!(boot.reason, BootReasonEnumType::PowerUp);
    assert_eq!(boot.charging_station.model, "AC-22");
}

#[test]
fn malformed_json_is_framing() {
    let text = include_str!("../fixtures/malformed_json.json");
    let err = parse_boot_notification(text).unwrap_err();
    assert!(matches!(
        err,
        OcppError::Framing(FrameError::InvalidJson(_))
    ));
}

#[test]
fn not_an_array_is_framing() {
    let text = include_str!("../fixtures/not_an_array.json");
    let err = parse_boot_notification(text).unwrap_err();
    assert!(matches!(err, OcppError::Framing(FrameError::NotAnArray)));
}

#[test]
fn missing_model_is_deserialization() {
    let text = include_str!("../fixtures/missing_model.json");
    let err = parse_boot_notification(text).unwrap_err();
    assert!(matches!(err, OcppError::Deserialization(_)));
    let cause = err.source().unwrap().to_string();
    assert!(cause.contains("missing field `model`"), "{cause}");
}
#[test]
fn wrong_type_is_deserialization() {
    let text = include_str!("../fixtures/wrong_type.json");
    let err = parse_boot_notification(text).unwrap_err();
    assert!(matches!(err, OcppError::Deserialization(_)));
    let cause = err.source().unwrap().to_string();
    assert!(cause.contains("invalid type: integer `22`"), "{cause}");
}

#[test]
fn unknown_reason_is_deserialization() {
    let text = include_str!("../fixtures/unknown_reason.json");
    let err = parse_boot_notification(text).unwrap_err();
    assert!(matches!(err, OcppError::Deserialization(_)));
    let cause = err.source().unwrap().to_string();
    assert!(cause.contains("unknown variant `Rebooted`"), "{cause}");
}

#[test]
fn other_action_is_unsupported() {
    let text = include_str!("../fixtures/reset_call.json");
    let err = parse_boot_notification(text).unwrap_err();
    let OcppError::UnsupportedAction(action) = err else {
        panic!("expected UnsupportedAction, got {err:?}");
    };
    assert_eq!(action, "Reset");
}
