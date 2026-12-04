use ocpp_frame_parser::{FrameError, parse_frame};

#[test]
fn not_json_is_invalid() {
    let frame = parse_frame(r#"[2, "hb-1""#);
    assert!(matches!(frame, Err(FrameError::InvalidJson(_))));
}

#[test]
fn object_is_not_an_array() {
    let frame = parse_frame(r#"{"id": 2}"#);
    assert!(matches!(frame, Err(FrameError::NotAnArray)));
}

#[test]
fn type_9_is_unknow() {
    let frame = parse_frame(r#"[9, "x-1", {}]"#);
    assert_eq!(frame, Err(FrameError::UnknownMessageType(9)));
}

#[test]
fn call_with_3_elements_is_too_short() {
    let frame = parse_frame(r#"[2, "hb-1", "Heartbeat"]"#);
    assert_eq!(
        frame,
        Err(FrameError::WrongLength {
            expected: 4,
            found: 3
        })
    );
}

#[test]
fn call_with_5_elements_is_too_long() {
    let frame = parse_frame(r#"[2, "hb-1", "Heartbeat", {}, {}]"#);
    assert_eq!(
        frame,
        Err(FrameError::WrongLength {
            expected: 4,
            found: 5
        })
    );
}
