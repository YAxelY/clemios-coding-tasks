//! Smoke-test crate for Section 4.1: one small pure function plus its tests.
//!
//! The function maps the first element of an OCPP-J frame (the MessageTypeId)
//! to its name. Source: OCPP 2.0.1 Part 4 (OCPP-J), section 4.1.3, "Message types".

/// Returns the frame-type name for an OCPP-J MessageTypeId, or `None` for an unknown id.
///
/// `2` is a request (CALL), `3` a normal answer (CALLRESULT), `4` an error answer (CALLERROR).
pub fn message_type_name(message_type_id: u8) -> Option<&'static str> {
    match message_type_id {
        2 => Some("CALL"),
        3 => Some("CALLRESULT"),
        4 => Some("CALLERROR"),
        _ => None,
    }
}

/// True when the MessageTypeId is one of the three OCPP-J frame types.
///
/// (Step 3: this held a deliberate `let` + `return` Clippy defect; fixed by returning the expression.)
pub fn is_known_message_type(message_type_id: u8) -> bool {
    message_type_name(message_type_id).is_some()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn smoke_test() {
        assert_eq!(2 + 2, 4);
    }

    #[test]
    fn known_message_types_have_names() {
        assert_eq!(message_type_name(2), Some("CALL"));
        assert_eq!(message_type_name(3), Some("CALLRESULT"));
        assert_eq!(message_type_name(4), Some("CALLERROR"));
    }

    #[test]
    fn unknown_message_types_return_none() {
        assert_eq!(message_type_name(0), None);
        assert_eq!(message_type_name(1), None);
        assert_eq!(message_type_name(5), None);
    }

    #[test]
    fn is_known_message_type_matches_names() {
        assert!(is_known_message_type(2));
        assert!(!is_known_message_type(9));
    }
}
