use serde_json::{Map, Value};

/// Reads the message id without taking the frame: borrows `items`, returns text that lives inside it
pub fn message_id(items: &[Value]) -> Option<&str> {
    match items.get(1) {
        Some(Value::String(id)) => Some(id.as_str()),
        _ => None,
    }
}
/// A CALL: a request, like [2, "hb-1", "Heartbeat", {}].
#[derive(Debug, PartialEq)]
pub struct Call {
    pub message_id: String,
    pub action: String,
    pub payload: Map<String, Value>,
}
/// A CALLRESULT: the answer to a CALL, like [3, "boot-1", {"status": "Accepted"}].
#[derive(Debug, PartialEq)]
pub struct CallResult {
    pub message_id: String,
    pub payload: Map<String, Value>,
}

/// A CALLERROR: the answer to a CALL, like [4,"boot-1", "Not supported", "Not implemented",{}].
#[derive(Debug, PartialEq)]
pub struct CallError {
    pub message_id: String,
    pub error_code: String,
    pub error_description: String,
    pub error_details: Map<String, Value>,
}

/// One parsed OCPP frame.  CALL, CALLRESULT   for now.
#[derive(Debug, PartialEq)]
pub enum OcppFrame {
    Call(Call),
    CallResult(CallResult),
    CallError(CallError),
    Send(Call),
    CallResultError(CallError),
}

/// Why a frame was refused.
#[derive(Debug, PartialEq)]
pub enum FrameError {
    InvalidJson(String),
    NotAnArray,
    WrongShape,
    UnknownMessageType(u64),
    WrongLength { expected: usize, found: usize },
}

/// OCPP-J MessageTypeIds (OCPP 2.1 Part 4).
const CALL_ID: u64 = 2;
const CALL_RESULT_ID: u64 = 3;
const CALL_ERROR_ID: u64 = 4;
const CALL_RESULT_ERROR_ID: u64 = 5;
const SEND_ID: u64 = 6;

/// Turns the raw text of one OCPP message into an OcppFrame, or a FrameError.
pub fn parse_frame(text: &str) -> Result<OcppFrame, FrameError> {
    let value: Value = match serde_json::from_str(text) {
        Ok(v) => v,
        Err(e) => return Err(FrameError::InvalidJson(e.to_string())),
    };
    let Value::Array(items) = value else {
        return Err(FrameError::NotAnArray);
    };
    let found = items.len();
    let mut items = items.into_iter();
    let Some(Value::Number(type_id)) = items.next() else {
        return Err(FrameError::WrongShape);
    };
    let Some(Value::String(message_id)) = items.next() else {
        return Err(FrameError::WrongShape);
    };
    match type_id.as_u64() {
        Some(CALL_ID | SEND_ID) => {
            if found != 4 {
                return Err(FrameError::WrongLength { expected: 4, found });
            }
            let (Some(Value::String(action)), Some(Value::Object(payload))) =
                (items.next(), items.next())
            else {
                return Err(FrameError::WrongShape);
            };

            let call = Call {
                message_id,
                action,
                payload,
            };
            if type_id.as_u64() == Some(CALL_ID) {
                Ok(OcppFrame::Call(call))
            } else {
                Ok(OcppFrame::Send(call))
            }
        }
        Some(CALL_RESULT_ID) => {
            if found != 3 {
                return Err(FrameError::WrongLength { expected: 3, found });
            }
            let Some(Value::Object(payload)) = items.next() else {
                return Err(FrameError::WrongShape);
            };
            Ok(OcppFrame::CallResult(CallResult {
                message_id,
                payload,
            }))
        }
        Some(CALL_ERROR_ID | CALL_RESULT_ERROR_ID) => {
            if found != 5 {
                return Err(FrameError::WrongLength { expected: 5, found });
            }
            let (
                Some(Value::String(error_code)),
                Some(Value::String(error_description)),
                Some(Value::Object(error_details)),
            ) = (items.next(), items.next(), items.next())
            else {
                return Err(FrameError::WrongShape);
            };
            let call_error = CallError {
                message_id,
                error_code,
                error_description,
                error_details,
            };
            if type_id.as_u64() == Some(CALL_ERROR_ID) {
                Ok(OcppFrame::CallError(call_error))
            } else {
                Ok(OcppFrame::CallResultError(call_error))
            }
        }
        Some(other) => Err(FrameError::UnknownMessageType(other)),
        None => Err(FrameError::WrongShape),
    }
}
