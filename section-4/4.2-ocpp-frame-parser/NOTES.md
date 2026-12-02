# NOTES: OCPP frame parser (task 4.2)

## How to test

Code: https://github.com/YAxelY/clemios-coding-tasks/tree/main/section-4/4.2-ocpp-frame-parser

```
git clone https://github.com/YAxelY/clemios-coding-tasks.git
cd clemios-coding-tasks/section-4/4.2-ocpp-frame-parser
cargo test
cargo fmt --check
cargo clippy --all-targets -- -D warnings
```

Expected: `2 passed`, `5 passed`, `5 passed` (12 tests, 0 failed); fmt and Clippy print no warning.

How it was built, step by step: [recipe-frame-parser-4.2.md](recipe-frame-parser-4.2.md).

## What each test expects

**valid_frames.rs**

- `heartbeat_is_a_call`: `[2, "hb-1", "Heartbeat", {}]` → `Ok(OcppFrame::Call)`
- `boot_answer_is_a_call_result`: `[3, "boot-1", {"status": "Accepted"}]` → `Ok(OcppFrame::CallResult)`
- `not_supported_is_a_call_error`: `[4, "boot-1", "NotSupported", "Not implemented", {}]` → `Ok(OcppFrame::CallError)`
- `notify_stream_is_a_send`: `[6, "ev-1", "NotifyPeriodicEventStream", {"id": 1}]` → `Ok(OcppFrame::Send)` (OCPP 2.1)
- `bad_answer_is_a_call_result_error`: `[5, "boot-1", "FormatViolation", "Missing currentTime", {}]` → `Ok(OcppFrame::CallResultError)` (OCPP 2.1)

**invalid_frames.rs**

- `not_json_is_invalid`: `[2, "hb-1"` (not finished) → `Err(FrameError::InvalidJson)`
- `object_is_not_an_array`: `{"id": 2}` → `Err(FrameError::NotAnArray)`
- `type_9_is_unknow`: `[9, "x-1", {}]` → `Err(FrameError::UnknownMessageType(9))`
- `call_with_3_elements_is_too_short`: `[2, "hb-1", "Heartbeat"]` → `Err(FrameError::WrongLength { expected: 4, found: 3 })`
- `call_with_5_elements_is_too_long`: `[2, "hb-1", "Heartbeat", {}, {}]` → `Err(FrameError::WrongLength { expected: 4, found: 5 })`

**borrowing.rs**

- `message_id_is_borrowed`: `[2, "hb-1", "Heartbeat", {}]` → `Some("hb-1")`, and the list still has its 4 elements after the call
- `no_message_id_gives_none`: `[2]` → `None` (no crash)

## Why each public function borrows or owns

- `parse_frame(text: &str)`: **borrows** the text: it only reads it. **Returns owned** values: the strings are moved out of the JSON into the `Call`, so the caller keeps the frame after the text is gone. No copy.
- `message_id(items: &[Value])`: **borrows** the list: it only looks at element 1. **Returns `&str`** pointing inside the list, no copy; it can't outlive the list. Why: on a bad frame, the Gateway reads the id to answer `FormatViolation`, and still has the list to log it.
