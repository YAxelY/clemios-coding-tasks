use ocpp_frame_parser::{OcppFrame, parse_frame};

#[test]
fn heartbeat_is_a_call() {
    let frame = parse_frame(r#"[2, "hb-1", "Heartbeat", {}]"#);
    assert!(matches!(frame, Ok(OcppFrame::Call(_))));
}

#[test]
fn boot_answer_is_a_call_result() {
    let frame = parse_frame(r#"[3, "boot-1", {"status": "Accepted"}]"#);
    assert!(matches!(frame, Ok(OcppFrame::CallResult(_))));
}

#[test]
fn not_supported_is_a_call_error() {
    let frame = parse_frame(r#"[4,"boot-1", "NotSupported", "Not implemented",{}]"#);
    assert!(matches!(frame, Ok(OcppFrame::CallError(_))));
}

#[test]
fn notify_stream_is_a_send() {
    let frame = parse_frame(r#"[6,"ev-1", "NotifyPeriodicEventStream", {"id": 1}]"#);
    assert!(matches!(frame, Ok(OcppFrame::Send(_))));
}

#[test]
fn bad_answer_is_a_call_result_error() {
    let frame = parse_frame(r#"[5,"boot-1", "FormatViolation", "Missing currentTime",{}]"#);
    assert!(matches!(frame, Ok(OcppFrame::CallResultError(_))));
}
