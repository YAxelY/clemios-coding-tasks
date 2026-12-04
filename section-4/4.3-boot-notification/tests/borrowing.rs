use ocpp_frame_parser::message_id;
use serde_json::Value;

#[test]
fn message_id_is_borrowed() {
    let frame = r#"[2, "hb-1", "Heartbeat", {}]"#;
    let items: Vec<Value> = serde_json::from_str(frame).unwrap();
    let id = message_id(&items);
    assert_eq!(id, Some("hb-1"));
    assert_eq!(items.len(), 4); // Ensure the parsed frame still has 4 elements
}

#[test]
fn no_message_id_gives_none() {
    let items: Vec<Value> = serde_json::from_str(r#"[2]"#).unwrap();
    let id = message_id(&items);
    assert_eq!(id, None);
}
