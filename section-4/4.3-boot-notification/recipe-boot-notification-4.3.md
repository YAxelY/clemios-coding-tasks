# Recipe: Turn a BootNotification into Rust data, with clear errors

## Goal

Turn the payload of an OCPP 2.1 BootNotification into a typed Rust struct (`BootNotificationRequest`). When it goes wrong, the library returns one of exactly three named errors (`OcppError`): framing, deserialization, unsupported action, each keeping its cause. `anyhow` is used only in `src/main.rs`, to add context at the top.

## Check

**Plan (proposed; each step = at most 2 tests, then the code that passes them):**

- [x] 1. Start from your 4.2 crate (its `OcppFrame` parser works); run the tests once
- [x] 2. Fixture: one valid BootNotification CALL (`fixtures/valid_boot.json`)
- [x] 3. Test: the valid fixture gives a typed `BootNotificationRequest`
- [x] 4. Code: serde types, `OcppError` (framing, deserialization), `parse_boot_notification` (a: dependencies, b: types, c: error enum, d: function)
- [x] 5. Code: constants for the MessageTypeIds (`CALL_ID`, `CALL_RESULT_ID`, …) instead of 2–6
- [x] 6. Code: split `src/lib.rs` into modules (`frame.rs`, `boot_notification.rs`, `error.rs`); `lib.rs` keeps only `mod` + `pub use`
- [x] 7. Fixtures + test: malformed JSON, not an array → `Framing`
- [x] 8. Fixtures + test: missing `chargingStation.model`, wrong field type → `Deserialization`
- [x] 9. Fixture + test: unknown `reason` value → `Deserialization`
- [x] 10. Fixture + test: a CALL with another action (e.g. `Reset`) → `UnsupportedAction`
- [x] 11. Code: the `UnsupportedAction(String)` variant and the action check
- [x] 12. `src/main.rs`: read a fixture path, call the library, add context with `anyhow`; `cargo run` on the valid fixture and one invalid one, record the output
- [x] 13. Run the checks: `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test`; no `anyhow` in the library files (only in `src/main.rs`)
- [x] 14. Notes (`NOTES.md`)

Note:
a) code structure, updated as the code evolves:

└── ocpp-frame-parser/            ← your 4.2 project, copied
        ├── Cargo.toml
        ├── fixtures/
        │   └── valid_boot.json, malformed_json.json, not_an_array.json
        ├── src/
        │   ├── lib.rs                ← front desk: mod + pub use
        │   ├── frame.rs              ← the 4.2 frame parser
        │   ├── boot_notification.rs  ← serde types + parse_boot_notification
        │   └── error.rs              ← OcppError
        └── tests/
            ├── valid_frames.rs, invalid_frames.rs, borrowing.rs   ← from 4.2
            └── boot_notification.rs


b) where this code lives: the CSMS backend. Stations speak OCPP to the Rust Gateway; the Python Core owns the business rules and the database; the depot operator uses the React UI.

![CSMS overview](img/csms-overview.png)

c) one BootNotification through the CSMS: a bad frame, a bad payload, or a valid one that is logged, handed to the Core and answered.

![BootNotification journey](img/boot-journey.png)


## Steps

### Step 1 · Start from your 4.2 crate

From `sub-3_serde-thiserror-boot-notification/my-section/`:

```
mkdir work
cp -r ../../sub-2_ownership-borrowing-frame-parser/my-section/v2/work/ocpp-frame-parser work/
cd work/ocpp-frame-parser
rm NOTES.md
```

Run `cargo test`.

**Check** (real run, shortened):

```
     Running tests/borrowing.rs
test result: ok. 2 passed; 0 failed; …
     Running tests/invalid_frames.rs
test result: ok. 5 passed; 0 failed; …
     Running tests/valid_frames.rs
test result: ok. 5 passed; 0 failed; …
```

**Explanation:**
- The task's starter is "a crate with a working `OcppFrame` parser": that is your 4.2 crate. 4.2 stays as it was; we work on a copy.
- `rm NOTES.md`: it describes 4.2; a new one comes in step 14.

### Step 2 · Fixture: one valid BootNotification

Create `fixtures/valid_boot.json` (one line):

```json
[2, "boot-1", "BootNotification", {"reason": "PowerUp", "chargingStation": {"model": "AC-22", "vendorName": "AubinCharge", "serialNumber": "SN-0001", "firmwareVersion": "1.0.0", "modem": {"iccid": "8923700000000000001", "imsi": "624010000000001"}}}]
```

Run:

```
python3 -m json.tool fixtures/valid_boot.json
```

**Check:** it prints the message, one field per line (no `Expecting …` error = valid JSON).

**Explanation:** the OCPP 2.1 schema (`BootNotificationRequest.json`) says:

| Field | Type | Required |
|---|---|---|
| `reason` | one of `ApplicationReset`, `FirmwareUpdate`, `LocalReset`, `PowerUp`, `RemoteReset`, `ScheduledReset`, `Triggered`, `Unknown`, `Watchdog` | yes |
| `chargingStation.model` | text, ≤ 20 | yes |
| `chargingStation.vendorName` | text, ≤ 50 | yes |
| `chargingStation.serialNumber` | text, ≤ 25 | no |
| `chargingStation.firmwareVersion` | text, ≤ 50 | no |
| `chargingStation.modem.iccid` / `.imsi` | text, ≤ 20 | no |

- A **fixture** = a fixed sample input the tests read. All data is made up (synthetic); `624` in the IMSI is Cameroon's mobile country code.
- The fixture fills every field, so the test also exercises the optional ones.

### Step 3 · Test: the valid fixture gives a typed struct

Create `tests/boot_notification.rs`:

```rust
use ocpp_frame_parser::{BootReasonEnumType, parse_boot_notification};

#[test]
fn valid_boot_is_typed() {
    let text = include_str!("../fixtures/valid_boot.json");
    let boot = parse_boot_notification(text).unwrap();
    assert_eq!(boot.reason, BootReasonEnumType::PowerUp);
    assert_eq!(boot.charging_station.model, "AC-22");
}
```

Run `cargo test`.

**Check:** one compile error:

```
error[E0432]: unresolved imports `ocpp_frame_parser::BootReasonEnumType`, `ocpp_frame_parser::parse_boot_notification`
 --> tests/boot_notification.rs:1:25
```

**Explanation:**
- `include_str!("../fixtures/valid_boot.json")`: pastes the file's text into the test when it compiles. The path is relative to the test file.
- `boot.reason` is an enum value, not text: a typo like `"PowerUpp"` could not even be written here.


### Step 4 · Code: types, error enum, function

**a) Two libraries.** Run:

```
cargo add serde --features derive
cargo add thiserror
```

**Check:** `Cargo.toml` now has:

```toml
[dependencies]
serde = { version = "1.0.229", features = ["derive"] }
serde_json = "1.0.154"
thiserror = "2.0.21"
```

**Explanation:**
- `serde` with `derive`: lets a struct say "build me from JSON" with one line, `#[derive(Deserialize)]`.
- `thiserror`: writes the boring parts of an error type for us (its message, its cause).

**b) The payload types.** First line of `src/lib.rs` becomes two lines:

```rust
use serde::Deserialize;
use serde_json::{Map, Value};
```

Then, at the end of `src/lib.rs`:

```rust
/// Why the station booted (OCPP 2.1 BootReasonEnumType).
#[derive(Debug, PartialEq, Deserialize)]
pub enum BootReasonEnumType {
    ApplicationReset,
    FirmwareUpdate,
    LocalReset,
    PowerUp,
    RemoteReset,
    ScheduledReset,
    Triggered,
    Unknown,
    Watchdog,
}

/// The station's SIM modem (OCPP 2.1 ModemType); both fields optional.
#[derive(Debug, PartialEq, Deserialize)]
pub struct ModemType {
    pub iccid: Option<String>,
    pub imsi: Option<String>,
}

/// The station itself (OCPP 2.1 ChargingStationType); model and vendorName are required.
#[derive(Debug, PartialEq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ChargingStationType {
    pub serial_number: Option<String>,
    pub model: String,
    pub vendor_name: String,
    pub firmware_version: Option<String>,
    pub modem: Option<ModemType>,
}

/// The BootNotification payload (OCPP 2.1 BootNotificationRequest).
#[derive(Debug, PartialEq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct BootNotificationRequest {
    pub charging_station: ChargingStationType,
    pub reason: BootReasonEnumType,
}
```

Run `cargo test`.

**Check:** the error now names only the function:

```
error[E0432]: unresolved import `ocpp_frame_parser::parse_boot_notification`
 --> tests/boot_notification.rs:1:45
```

**Explanation:**
- `Option<String>` = optional field: missing in the JSON → `None`. `String` alone = required: missing → error.
- `#[serde(rename_all = "camelCase")]`: Rust names use `snake_case` (`vendor_name`), OCPP uses `camelCase` (`vendorName`); this maps one to the other. `ModemType` doesn't need it: `iccid` and `imsi` are the same in both.
- Enum variants are written exactly like the schema's values (`PowerUp`), so serde matches them as they are. Any other text → error.

**c) The error enum**, at the end of `src/lib.rs`:

```rust
/// Why a BootNotification was refused. Each variant keeps its cause.
#[derive(Debug, thiserror::Error)]
pub enum OcppError {
    #[error("framing error: {0:?}")]
    Framing(FrameError),
    #[error("invalid BootNotification payload")]
    Deserialization(#[source] serde_json::Error),
}
```

Run `cargo test`.

**Check:** same single error as in b) (the function is still missing).

**Explanation:**
- `#[derive(thiserror::Error)]` makes `OcppError` a real Rust error type.
- `#[error("…")]`: the message shown for that variant. `{0:?}` = the variant's content, printed with `Debug`.
- `Framing(FrameError)`: keeps the 4.2 frame error as the cause. `Deserialization(#[source] serde_json::Error)`: keeps serde's error as the **source**, the "caused by" that step 12 prints.
- The third variant, `UnsupportedAction`, comes in step 11, when a test needs it.

**d) The function**, at the end of `src/lib.rs`:

```rust
/// Reads one BootNotification CALL: frame first, then the typed payload.
pub fn parse_boot_notification(text: &str) -> Result<BootNotificationRequest, OcppError> {
    let frame = match parse_frame(text) {
        Ok(frame) => frame,
        Err(e) => return Err(OcppError::Framing(e)),
    };
    let OcppFrame::Call(call) = frame else {
        return Err(OcppError::Framing(FrameError::WrongShape));
    };
    match serde_json::from_value(Value::Object(call.payload)) {
        Ok(boot) => Ok(boot),
        Err(e) => Err(OcppError::Deserialization(e)),
    }
}
```

Run `cargo test`.

**Check:** `boot_notification`: `1 passed; 0 failed` (and the 4.2 tests still `2` + `5` + `5 passed`).

**Explanation:**
- First the 4.2 parser checks the frame; its error goes into `Framing`.
- `let OcppFrame::Call(call) = frame else`: a BootNotification is always a CALL; anything else is the wrong shape.
- `serde_json::from_value(Value::Object(call.payload))`: builds the struct from the payload. The payload is **moved** in, no copy. Rust knows which struct to build from the function's return type.

### Step 5 · Code: name the MessageTypeIds

**a) Add the constants** in `src/lib.rs`, just above parse_frame function:

```rust
/// OCPP-J MessageTypeIds (OCPP 2.1 Part 4).
const CALL_ID: u64 = 2;
const CALL_RESULT_ID: u64 = 3;
const CALL_ERROR_ID: u64 = 4;
const CALL_RESULT_ERROR_ID: u64 = 5;
const SEND_ID: u64 = 6;
```

Run `cargo test`.

**Check:** tests still pass, plus 5 warnings:

```
warning: constant `CALL_ID` is never used
  --> src/lib.rs:96:7
…
warning: constant `SEND_ID` is never used
```

**Explanation:** `const` = a name for a value fixed at compile time; no memory cost, the compiler pastes the value where it is used. Rust warns until we use them.

**b) Use them** in `parse_frame`, five replacements:

| Before | After |
|---|---|
| `Some(2 \| 6) => {` | `Some(CALL_ID \| SEND_ID) => {` |
| `type_id.as_u64() == Some(2)` | `type_id.as_u64() == Some(CALL_ID)` |
| `Some(3) => {` | `Some(CALL_RESULT_ID) => {` |
| `Some(4 \| 5) => {` | `Some(CALL_ERROR_ID \| CALL_RESULT_ERROR_ID) => {` |
| `type_id.as_u64() == Some(4)` | `type_id.as_u64() == Some(CALL_ERROR_ID)` |

Run `cargo test`.

**Check:** no warning; `1` + `2` + `5` + `5 passed`.

**Explanation:**
- A constant can be used inside a `match` pattern: `Some(CALL_ID | SEND_ID)` reads like the spec.
- The lengths (`found != 4`, …) stay numbers: they count elements, they are not type ids.

### Step 6 · Code: split `lib.rs` into modules

One piece moves per sub-step; the tests must stay green after each.

**a) The error enum → `src/error.rs`.** Create `src/error.rs`:

```rust
use crate::FrameError;

/// Why a BootNotification was refused. Each variant keeps its cause.
#[derive(Debug, thiserror::Error)]
pub enum OcppError {
    #[error("framing error: {0:?}")]
    Framing(FrameError),
    #[error("invalid BootNotification payload")]
    Deserialization(#[source] serde_json::Error),
}
```

In `src/lib.rs`, delete the `OcppError` block (doc comment included) and add at the very top:

```rust
mod error;
pub use error::OcppError;

```

Run `cargo test`.

**Check:** `1` + `2` + `5` + `5 passed`, no warning.

**Explanation:**
- `mod error;` tells Rust: "there is a module in `src/error.rs`". Without it, the file is ignored.
- `pub use error::OcppError;` puts `OcppError` back at the top of the crate: `ocpp_frame_parser::OcppError` still works, so nothing else changes.
- `use crate::FrameError;`: `crate` = the top of our own crate (`lib.rs`).

**b) The BootNotification code → `src/boot_notification.rs`.** Create `src/boot_notification.rs` with these lines at the top:

```rust
use serde::Deserialize;
use serde_json::Value;

use crate::{FrameError, OcppError, OcppFrame, parse_frame};

```

then **move** (cut from `lib.rs`, paste below) the four types `BootReasonEnumType`, `ModemType`, `ChargingStationType`, `BootNotificationRequest` and the function `parse_boot_notification`, with their doc comments.

In `src/lib.rs`: delete `use serde::Deserialize;`, and under `pub use error::OcppError;` add:

```rust

mod boot_notification;
pub use boot_notification::{
    BootNotificationRequest, BootReasonEnumType, ChargingStationType, ModemType,
    parse_boot_notification,
};
```

Run `cargo test`.

**Check:** `1` + `2` + `5` + `5 passed`, no warning.

**c) The frame parser → `src/frame.rs`.** Create `src/frame.rs` and move into it **everything left** in `lib.rs` below the `pub use` lines: `use serde_json::{Map, Value};`, `message_id`, `Call`, `CallResult`, `CallError`, `OcppFrame`, `FrameError`, the constants and `parse_frame`.

`src/lib.rs` is now only (replace its whole content):

```rust
mod boot_notification;
mod error;
mod frame;

pub use boot_notification::{
    BootNotificationRequest, BootReasonEnumType, ChargingStationType, ModemType,
    parse_boot_notification,
};
pub use error::OcppError;
pub use frame::{Call, CallError, CallResult, FrameError, OcppFrame, message_id, parse_frame};
```

Run `cargo test`.

**Check:** `1` + `2` + `5` + `5 passed`, no warning.

**Explanation:**
- `lib.rs` is now the crate's **front desk**: 10 lines that list what the crate offers. The `mod` lines are private, so the file layout stays our business.
- `boot_notification.rs` and `error.rs` keep `use crate::…`: those names still exist at the top, thanks to `pub use`.
- The constants stay private in `frame.rs`: only `parse_frame` needs them.

**d) Tidy the layout.** Run:

```
cargo fmt
cargo fmt --check
```

**Check:** the second command prints nothing.

**Explanation:** moving code around leaves odd blank lines and spacing; `cargo fmt` fixes them all at once.

### Step 7 · Fixtures + test: bad frames → `Framing`

**a) Two fixtures.** Create `fixtures/malformed_json.json` (cut off: the closing `}]` is missing):

```json
[2, "boot-2", "BootNotification", {"reason": "PowerUp"
```

and `fixtures/not_an_array.json` (only the payload, no `[2, id, action, …]` around it):

```json
{"reason": "PowerUp", "chargingStation": {"model": "AC-22", "vendorName": "AubinCharge"}}
```

Run:

```
python3 -m json.tool fixtures/malformed_json.json
python3 -m json.tool fixtures/not_an_array.json
```

**Check:** the first prints `Expecting ',' delimiter: line 2 column 1 (char 55)`; the second prints the object.

**Explanation:**
- One fixture per way the **frame** can break: not JSON at all, and JSON but not an array.
- The second one is valid JSON on purpose: the error must come from our parser, not from the JSON library.

**b) Two tests.** In `tests/boot_notification.rs`, change the `use` line to:

```rust
use ocpp_frame_parser::{BootReasonEnumType, FrameError, OcppError, parse_boot_notification};
```

and add at the end:

```rust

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
```

Run `cargo test`.

**Check:** `boot_notification.rs` now shows `3 passed` (others unchanged: `2`, `5`, `5`).

**Explanation:**
- Green at once: step 4's `OcppError::Framing(e)` already wraps every `FrameError`. These tests lock that in, so a later change can't break it silently.
- `unwrap_err()`: the opposite of `unwrap()`; takes the error out, and fails the test if the result was `Ok`.
- `matches!` instead of `assert_eq!`: `OcppError` can't be compared with `==` (`serde_json::Error` inside it has no `PartialEq`). `matches!` only checks the shape; `_` = "any text inside".

### Step 8 · Fixtures + test: bad payloads → `Deserialization`

**a) Two fixtures.** Create `fixtures/missing_model.json` (no `model` in `chargingStation`):

```json
[2, "boot-3", "BootNotification", {"reason": "PowerUp", "chargingStation": {"vendorName": "AubinCharge"}}]
```

and `fixtures/wrong_type.json` (`model` is a number, not text):

```json
[2, "boot-4", "BootNotification", {"reason": "PowerUp", "chargingStation": {"model": 22, "vendorName": "AubinCharge"}}]
```

Run:

```
python3 -m json.tool fixtures/missing_model.json
python3 -m json.tool fixtures/wrong_type.json
```

**Check:** both print the message, one field per line.

**Explanation:**
- Both are good frames (`[2, id, action, {…}]`): this time the **payload** breaks the OCPP 2.1 schema.
- `model` is required (step 2's table), and it must be text.

**b) Two tests.** In `tests/boot_notification.rs`, add above the first `use` line:

```rust
use std::error::Error;

```

and add at the end:

```rust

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
```

Run `cargo test`.

**Check:** `boot_notification.rs` now shows `5 passed` (others unchanged: `2`, `5`, `5`).

**Explanation:**
- `err` prints only `invalid BootNotification payload`; `err.source()` gives the serde cause kept by `#[source]`: ``missing field `model` `` and ``invalid type: integer `22`, expected a string`` (real output).
- `source()` comes from the `Error` trait: `use std::error::Error;` brings it into scope.
- `"{cause}"` after the condition: if the test fails, it prints the real cause instead of only `assertion failed`.

### Step 9 · Fixture + test: unknown `reason` → `Deserialization`

**a) One fixture.** Create `fixtures/unknown_reason.json` (`Rebooted` is not one of the 9 reasons):

```json
[2, "boot-5", "BootNotification", {"reason": "Rebooted", "chargingStation": {"model": "AC-22", "vendorName": "AubinCharge"}}]
```

Run:

```
python3 -m json.tool fixtures/unknown_reason.json
```

**Check:** it prints the message, one field per line.

**Explanation:** `reason` is text in JSON, but OCPP 2.1 allows only the 9 values of step 2's table. A station on a newer or buggy firmware could send another one.

**b) One test.** In `tests/boot_notification.rs`, add at the end:

```rust

#[test]
fn unknown_reason_is_deserialization() {
    let text = include_str!("../fixtures/unknown_reason.json");
    let err = parse_boot_notification(text).unwrap_err();
    assert!(matches!(err, OcppError::Deserialization(_)));
    let cause = err.source().unwrap().to_string();
    assert!(cause.contains("unknown variant `Rebooted`"), "{cause}");
}
```

Run `cargo test`.

**Check:** `boot_notification.rs` now shows `6 passed` (others unchanged: `2`, `5`, `5`).

**Explanation:**
- No extra code: `BootReasonEnumType` is an enum, so serde accepts only its 9 variant names. The real cause:
  ``unknown variant `Rebooted`, expected one of `ApplicationReset`, `FirmwareUpdate`, … `Watchdog` ``
- With `reason: String`, `"Rebooted"` would pass silently and every later check would have to compare text.

### Step 10 · Fixture + test: another action → `UnsupportedAction`

**a) One fixture.** Create `fixtures/reset_call.json` (a good CALL, but the action is `Reset`):

```json
[2, "reset-1", "Reset", {"type": "Immediate"}]
```

Run:

```
python3 -m json.tool fixtures/reset_call.json
```

**Check:** it prints the message, one field per line.

**Explanation:** a `Reset` is a valid OCPP 2.1 message, just not a BootNotification. Today `parse_boot_notification` never looks at the action: it would try to read `{"type": "Immediate"}` as a BootNotification and return `Deserialization` (missing `chargingStation`), which hides the real problem.

**b) One test.** In `tests/boot_notification.rs`, add at the end:

```rust

#[test]
fn other_action_is_unsupported() {
    let text = include_str!("../fixtures/reset_call.json");
    let err = parse_boot_notification(text).unwrap_err();
    let OcppError::UnsupportedAction(action) = err else {
        panic!("expected UnsupportedAction, got {err:?}");
    };
    assert_eq!(action, "Reset");
}
```

Run `cargo test`.

**Check:** one compile error (red, on purpose):

```
error[E0599]: no variant, associated function, or constant named `UnsupportedAction` found for enum `OcppError` in the current scope
```

**Explanation:**
- The variant doesn't exist yet: step 11 adds it, with the action check.
- `let … else` takes the action text out of the error; `panic!` fails the test with the error it got instead.
- The test checks the text too: the Gateway can then answer "`Reset` is not supported here", not just "bad message".

### Step 11 · Code: the `UnsupportedAction` variant and the action check

**a) The variant.** In `src/error.rs`, add under the `Deserialization` line:

```rust
    #[error("unsupported action: {0}")]
    UnsupportedAction(String),
```

Run `cargo test`.

**Check:** it compiles now, but the test fails (still red):

```
test other_action_is_unsupported ... FAILED
expected UnsupportedAction, got Deserialization(Error("missing field `chargingStation`", line: 0, column: 0))
test result: FAILED. 6 passed; 1 failed; …
```

**Explanation:**
- The variant exists, but nothing returns it yet: the `Reset` payload still goes to serde, as step 10 predicted.
- `{0}` prints the text inside, e.g. `unsupported action: Reset`.

**b) The check.** In `src/boot_notification.rs`, add above `/// Reads one BootNotification CALL…`:

```rust
/// The OCPP 2.1 action name this module reads.
const BOOT_NOTIFICATION: &str = "BootNotification";

```

then, in `parse_boot_notification`, add right after the `let OcppFrame::Call(call) = frame else { … };` block:

```rust
    if call.action != BOOT_NOTIFICATION {
        return Err(OcppError::UnsupportedAction(call.action));
    }
```

Run `cargo test`.

**Check:** `boot_notification.rs` shows `7 passed` (others unchanged: `2`, `5`, `5`).

**Explanation:**
- Order matters: frame → action → payload. Each error names the first thing that's wrong.
- `BOOT_NOTIFICATION` (like step 5's `CALL_ID`): a typo in a text literal still compiles; a typo in a constant's name doesn't. Private: only this function uses it.
- `call.action` **moves** into the error: no clone. On that path we return, so nothing uses `call` again; on the other path `call.payload` is still ours.
- `OcppError` now has the task's three variants: framing, deserialization, unsupported action.

### Step 12 · `src/main.rs`: a small program with `anyhow`

**a) The dependency.** Run:

```
cargo add anyhow
```

**Check:** `Cargo.toml` now has `anyhow = "1.0.105"` under `[dependencies]` (version may differ).

**Explanation:** `anyhow` is for **programs** (the top, where errors get printed); `thiserror` is for **libraries** (named errors a caller can `match`). Same crate, two roles: `lib.rs` is the library, `main.rs` the program.

**b) The program.** Create `src/main.rs`:

```rust
use anyhow::{Context, Result};
use ocpp_frame_parser::parse_boot_notification;

fn main() -> Result<()> {
    let path = std::env::args()
        .nth(1)
        .context("usage: cargo run -- <fixture.json>")?;
    let text = std::fs::read_to_string(&path).with_context(|| format!("cannot read {path}"))?;
    let boot = parse_boot_notification(&text)
        .with_context(|| format!("{path} is not a valid BootNotification"))?;
    println!(
        "{} {} booted: {:?}",
        boot.charging_station.vendor_name, boot.charging_station.model, boot.reason
    );
    Ok(())
}
```

Run:

```
cargo run -- fixtures/valid_boot.json
```

**Check:** the last line is `AubinCharge AC-22 booted: PowerUp`.

**Explanation:**
- `anyhow::Result<()>` accepts any error: an I/O error from `read_to_string`, our `OcppError`, a missing argument. One `?` for all of them.
- `.context("…")` / `.with_context(|| …)` wrap the error in a sentence about **what we were doing**. `with_context` takes a closure, so `format!` only runs when there is an error.
- `std::env::args().nth(1)`: the first word after `cargo run --`. `nth(0)` is the program's own path.

**c) Two bad inputs.** Run:

```
cargo run -- fixtures/missing_model.json
cargo run -- fixtures/reset_call.json
```

**Check** (real output):

```
Error: fixtures/missing_model.json is not a valid BootNotification

Caused by:
    0: invalid BootNotification payload
    1: missing field `model`
```

```
Error: fixtures/reset_call.json is not a valid BootNotification

Caused by:
    unsupported action: Reset
```

**Explanation:**
- `main` returned `Err`: `anyhow` prints the whole chain, top to bottom: our context → `OcppError`'s `#[error]` text → its `#[source]` (serde's cause). That's step 4's `#[source]` paying off.
- The program exits with code 1 (`echo $?` prints `1`): scripts and CI can see it failed.
- `cargo test` now also shows one more `0 passed` line: `main.rs` is compiled as a binary with no unit tests.

### Step 13 · Run the checks

**a) Format.** Run:

```
cargo fmt
cargo fmt --check
```

**Check:** the second command prints nothing.

**Explanation:** `cargo fmt` fixes the small things left over (missing final newline, spaces after commas); `--check` only reports, so CI can use it.

**b) Lint.** Run:

```
cargo clippy --all-targets -- -D warnings
```

**Check:** it ends with `Finished`, no `warning` or `error` line.

**Explanation:** `--all-targets` = library, `main.rs` and tests; `-D warnings` turns every warning into an error, so nothing slips through.

**c) Tests.** Run `cargo test`.

**Check** (real run, shortened):

```
     Running unittests src/lib.rs
test result: ok. 0 passed; …
     Running unittests src/main.rs
test result: ok. 0 passed; …
     Running tests/boot_notification.rs
test result: ok. 7 passed; …
     Running tests/borrowing.rs
test result: ok. 2 passed; …
     Running tests/invalid_frames.rs
test result: ok. 5 passed; …
     Running tests/valid_frames.rs
test result: ok. 5 passed; …
```

**Explanation:** 19 tests: 12 from 4.2 still pass after the split into modules, plus 7 new ones for BootNotification.

**d) No `anyhow` in the library.** Run:

```
grep -n anyhow src/lib.rs src/frame.rs src/boot_notification.rs src/error.rs
grep -n anyhow src/main.rs
```

**Check:** the first prints nothing; the second prints `1:use anyhow::{Context, Result};`.

**Explanation:** the task's rule: library files use only `thiserror` (named errors the Gateway can `match`); `anyhow` stays at the top, in `main.rs`.

### Step 14 · Notes

**a) Which error each fixture triggers.** In `ocpp-frame-parser/`, create `NOTES.md`:

```markdown
# NOTES: BootNotification with serde and thiserror (task 4.3)

## Which error each fixture triggers

| Fixture | What's in it | Result | Test |
|---|---|---|---|
| `valid_boot.json` | every field, `reason: PowerUp` | `Ok(BootNotificationRequest)` | `valid_boot_is_typed` |
| `malformed_json.json` | closing `}]` missing | `Framing(InvalidJson)` | `malformed_json_is_framing` |
```

Add one row per remaining fixture, same pattern. Take the result from the test's `matches!` / `assert_eq!` line.

Then, inside `ocpp-frame-parser/`, run:

```
for f in fixtures/*.json; do grep -q "$(basename $f)" NOTES.md || echo "missing: $(basename $f)"; done
```

**Check:** it prints nothing. (With only the two rows above, it lists 5: `missing_model.json`, `not_an_array.json`, `reset_call.json`, `unknown_reason.json`, `wrong_type.json`.)

**Explanation:** the task asks for each fixture to be "assigned to exactly one error variant": this table is that assignment, in one place.

**b) The recorded `cargo run` output.** Add at the end of `NOTES.md`:

````markdown

## `cargo run` output

```
$ cargo run -- fixtures/valid_boot.json
AubinCharge AC-22 booted: PowerUp
```

## Why `anyhow` only in `main.rs`

- The library returns `OcppError` (`thiserror`): the Gateway can `match` each variant and pick its OCPP reply.
- `main.rs` returns `anyhow::Result`: its reader is a person, who needs one readable chain, not a type to match.
````

Then run `cargo run -- fixtures/missing_model.json` and paste the command and its whole output into the `` `cargo run` output `` section, in its own code block under the first one.

Run:

```
grep -c "Caused by" NOTES.md
```

**Check:** `1`.

**Explanation:** the task asks to "record the output" for the valid fixture and one invalid one; `Caused by` shows the chain from step 12 (context → `OcppError` → serde cause) made it in.
