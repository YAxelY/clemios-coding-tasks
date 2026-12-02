# Recipe: Parse OCPP frames with ownership, borrowing and Result

## Goal

Write a Rust function that turns the raw text of an OCPP message into a Rust value (`OcppFrame`), or into a clear error (`FrameError`) when the text is wrong. It must never crash (error instead of panicking), never copy text it does not need to copy, and every public function must say why it borrows or owns its input.

**Plan (proposed; each step = one test, then the code that passes it):**

- [x] 1. Create the library project
- [x] 2. Run the tests once
- [x] 3. Test: a Heartbeat CALL `[2, …]` gives `OcppFrame::Call`
- [x] 4. Code: `parse_frame` for CALL (a: serde_json, b: types, c: function)
- [x] 5. Test: a CALLRESULT `[3, id, {payload}]` gives `OcppFrame::CallResult`
- [x] 6. Code: `CallResult` type; read element 0 instead of skipping it
- [x] 7. Test: a CALLERROR `[4, id, code, description, {details}]` gives `OcppFrame::CallError`
- [x] 8. Code: `CallError` type and the `Some(4)` arm
- [x] 9. Test: OCPP 2.1 types: SEND `[6, …]` gives `OcppFrame::Send`, CALLRESULTERROR `[5, …]` gives `OcppFrame::CallResultError`
- [x] 10. Code: the two variants (no new struct) and the `2 | 6`, `4 | 5` arms
- [x] 11. Test: errors we already have (not JSON, not an array)
- [x] 12. Test: unknown type `[9, …]`
- [x] 13. Code: `UnknownMessageType`
- [x] 14. Test: too few / too many elements
- [x] 15. Code: `WrongLength`
- [x] 16. Test: read the message id from a borrowed `&[Value]`; the list is still usable after
- [x] 17. Code: `message_id(items: &[Value]) -> Option<&str>` (borrowed slice, simple lifetime)
- [x] 18. Run the checks: `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test`; no `unwrap` / `expect` / `clone` in `src/lib.rs`
- [x] 19. Notes (`NOTES.md`): what each test expects (one line per test) and, for each public function, why it borrows or owns

## Check



## Use cases

-

## Prerequisites


Note: 
a) code structure to be updated as the code evolves:

└── ocpp-frame-parser/         ← the Rust  project
        ├── Cargo.toml             ← the project's ID card: its name and the library it uses (serde_json, to read JSON)
        ├── Cargo.lock             ← the exact library versions used; don't touch it
        ├── rust-toolchain.toml    ← pins the Rust version (1.99.1) so results are the same every time
        ├── run-checks.sh          ← one command that runs all the checks at the end
        ├── src/
        │   └── lib.rs             ← THE file you write in: the types are ready, every function says 
        ├── tests/                 ← already written; they tell you what "working" means
        │   ├── valid_frames.rs    ← 7 good messages → must give the right OcppFrame
        │   ├── invalid_frames.rs  ← 15 bad messages → must give the right FrameError, never crash
        │   └── borrowing.rs       ← 2 tests: looking at a frame without taking ownership of it
        └── evidence/              ← empty; the test outputs from before and after go here


## Steps

### Step 1 · Create a new library project

Go to the work folder, then create the project:

```
cd my-section/v2/work
cargo new ocpp-frame-parser --lib
```

**Explanation:** this creates a new Rust **library** project named `ocpp-frame-parser`. `--lib` means a library, not a program: it has no `main()` and does not run by itself. Other code calls its functions; later, the Gateway will call our `parse_frame`.

**Expected output** (real run, cargo 1.99.1):

```
    Creating library `ocpp-frame-parser` package
note: see more `Cargo.toml` keys and their definitions at https://doc.rust-lang.org/cargo/reference/manifest.html
```

**Check:** you have the following folder structure:

```
└── ocpp-frame-parser/
    ├── Cargo.toml     ← the project's ID card: name, version, edition, libraries used (none yet)
    ├── .gitignore     ← tells Git to ignore target/ (the build output)
    ├── .git/          ← an empty Git repository, made by cargo new
    └── src/
        └── lib.rs     ← the library code: for now an example add() function and one test
```


**The files, explained**

`Cargo.toml`:

```toml
[package]
name = "ocpp-frame-parser"   # the project's name (in code it becomes ocpp_frame_parser)
version = "0.1.0"            # its version number
edition = "2024"             # which set of Rust rules applies

[dependencies]               # outside libraries; empty for now (serde_json comes here later)
```

`src/lib.rs`, the example cargo writes:

```rust
pub fn add(left: u64, right: u64) -> u64 {   // pub = other code may call it; u64 = whole number ≥ 0
    left + right                              // no ; = this is the value returned
}

#[cfg(test)]          // compile what follows only when testing
mod tests {           // a small module (a box of code) for the tests
    use super::*;     // bring add() from the file above into this box

    #[test]           // marks the next function as a test
    fn it_works() {
        let result = add(2, 2);
        assert_eq!(result, 4);   // test fails if the two values differ
    }
}
```

`.gitignore` holds one line, `/target`: the build output is never saved in Git.

### Step 2 · Run the tests once

```
cd ocpp-frame-parser
cargo test
```

**Explanation:** `cargo test` compiles the library and runs every function marked `#[test]`. Here there is only `it_works`. It proves the project builds and the tools work before we write any code of our own.

**Expected output** (real run, cargo 1.99.1):

```
   Compiling ocpp-frame-parser v0.1.0 (…/work/ocpp-frame-parser)
    Finished `test` profile [unoptimized + debuginfo] target(s) in 0.16s
     Running unittests src/lib.rs (target/debug/deps/ocpp_frame_parser-…)

running 1 test
test tests::it_works ... ok

test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

   Doc-tests ocpp_frame_parser

running 0 tests

test result: ok. 0 passed; 0 failed; …
```

`Doc-tests` are code examples written inside `///` comments; there are none yet, so 0 is normal.

**Check:** `1 passed; 0 failed`, and two new items in the folder:

```
ocpp-frame-parser/
    ├── Cargo.lock     ← NEW: the exact versions of every library used; written by cargo, don't edit it
    ├── target/        ← NEW: the build output (compiled files); safe to delete, cargo rebuilds it
    ├── Cargo.toml
    ├── .gitignore
    ├── .git/
    └── src/
        └── lib.rs
```

### Step 3 · Write the first test

Create the folder `tests/` and the file `tests/valid_frames.rs`:

```rust
use ocpp_frame_parser::{OcppFrame, parse_frame};

#[test]
fn heartbeat_is_a_call() {
    let frame = parse_frame(r#"[2, "hb-1", "Heartbeat", {}]"#);
    assert!(matches!(frame, Ok(OcppFrame::Call(_))));
}
```

Then run `cargo test`.

**Explanation:** we write the test before the code: it says what "working" means. A Heartbeat request must come back as `Ok(OcppFrame::Call(…))`. Files in `tests/` use the library from outside, like the Gateway will. `r#"…"#` is a raw string: the `"` inside need no escaping.

**Expected output** (real run): it does not compile, because `parse_frame` and `OcppFrame` do not exist yet.

```
error[E0432]: unresolved imports `ocpp_frame_parser::OcppFrame`, `ocpp_frame_parser::parse_frame`
 --> tests/valid_frames.rs:1:25
  |
1 | use ocpp_frame_parser::{OcppFrame, parse_frame};
  |                         ^^^^^^^^^  ^^^^^^^^^^^ no `parse_frame` in the root
  |                         |
  |                         no `OcppFrame` in the root
```

**Check:** this error. Step 4 makes it go away.

### Step 4 · Write the function that passes the test

**a) Add serde_json** (the library that reads JSON text):

```
cargo add serde_json
```

**Check:** `Cargo.toml` now ends with:

```toml
[dependencies]
serde_json = "1.0.154"
```

**b) Add the types** at the end of `src/lib.rs`:

```rust
use serde_json::{Map, Value};

/// A CALL: a request, like [2, "hb-1", "Heartbeat", {}].
#[derive(Debug, PartialEq)]
pub struct Call {
    pub message_id: String,
    pub action: String,
    pub payload: Map<String, Value>,
}

/// One parsed OCPP frame. Only CALL for now.
#[derive(Debug, PartialEq)]
pub enum OcppFrame {
    Call(Call),
}

/// Why a frame was refused.
#[derive(Debug, PartialEq)]
pub enum FrameError {
    InvalidJson(String),
    NotAnArray,
    WrongShape,
}
```

**Explanation:** `Call` is a **struct**: named fields together. `OcppFrame` is an **enum**: a frame is one of several kinds (only `Call` for now). `FrameError` lists what can go wrong. `Value` is serde_json's type for any piece of JSON; `Map` is a JSON object `{…}`.

`#[derive(Debug, PartialEq)]` asks the compiler to write two abilities for the type: `Debug` = it can be printed with `{:?}`, `PartialEq` = it can be compared with `==`; `assert_eq!` in tests needs both.

**c) Add `parse_frame`** below the types:

```rust
/// Turns the raw text of one OCPP message into an OcppFrame, or a FrameError.
pub fn parse_frame(text: &str) -> Result<OcppFrame, FrameError> {
    let value: Value = match serde_json::from_str(text) {
        Ok(v) => v,
        Err(e) => return Err(FrameError::InvalidJson(e.to_string())),
    };
    let Value::Array(items) = value else {
        return Err(FrameError::NotAnArray);
    };
    let mut items = items.into_iter().skip(1);
    let (
        Some(Value::String(message_id)),
        Some(Value::String(action)),
        Some(Value::Object(payload)),
    ) = (items.next(), items.next(), items.next())
    else {
        return Err(FrameError::WrongShape);
    };
    Ok(OcppFrame::Call(Call {
        message_id,
        action,
        payload,
    }))
}
```

**Explanation:**
- `text: &str` **borrows** the text: the function only reads it.
- `from_str` reads the JSON and gives a `Result`: `Ok(v)` → keep the `Value`; `Err(e)` → stop and `return` our own error, `InvalidJson`, with serde_json's message as text.
- `let … else`: if it is not an array, return `NotAnArray`.
- `into_iter()` gives the elements away one by one (**moves**, no copy); `skip(1)` jumps over the `2`.
- The next three elements must be text, text, object; if not, `WrongShape`. Each one is moved into the `Call`: no `clone()`.

Then run `cargo test`.

**Expected output** (real run, shortened):

```
   Compiling serde_json v1.0.154
   Compiling ocpp-frame-parser v0.1.0 (…/work/ocpp-frame-parser)
test result: ok. 0 passed; 0 failed; …
test heartbeat_is_a_call ... ok
test result: ok. 1 passed; 0 failed; …
```

**Check:** `heartbeat_is_a_call ... ok`. The folder now has:

```
ocpp-frame-parser/
    ├── tests/
    │   └── valid_frames.rs   ← NEW (step 3): the tests, run from outside the library
    ├── Cargo.toml            ← now lists serde_json
    └── src/
        └── lib.rs            ← now has Call, OcppFrame, FrameError and parse_frame
```

### Step 5 · Test: a CALLRESULT

Add at the end of `tests/valid_frames.rs`:

```rust
#[test]
fn boot_answer_is_a_call_result() {
    let frame = parse_frame(r#"[3, "19223201", {"status": "Accepted"}]"#);
    assert!(matches!(frame, Ok(OcppFrame::CallResult(_))));
}
```

Then run `cargo test`.

**Explanation:** a CALLRESULT is the answer to a CALL: `3`, the same id as the CALL, and a payload. It has no action.

**Expected output** (real run): it does not compile, because `OcppFrame` has no `CallResult` yet.

```
error[E0599]: no variant, associated function, or constant named `CallResult` found for enum `OcppFrame` in the current scope
  --> tests/valid_frames.rs:11:43
   |
11 |     assert!(matches!(frame, Ok(OcppFrame::CallResult(_))));
   |                                           ^^^^^^^^^^ variant, associated function, or constant not found in `OcppFrame`
```

**Check:** this error.

### Step 6 · Code: CALLRESULT

**a) Add the `CallResult` type** in `src/lib.rs`, and its variant in `OcppFrame`:

```rust
/// A CALLRESULT: the answer to a CALL, like [3, "hb-1", {"currentTime": "…"}].
#[derive(Debug, PartialEq)]
pub struct CallResult {
    pub message_id: String,
    pub payload: Map<String, Value>,
}

/// One parsed OCPP frame.
#[derive(Debug, PartialEq)]
pub enum OcppFrame {
    Call(Call),
    CallResult(CallResult),
}
```

**b) Read element 0 instead of skipping it.** In `parse_frame`, replace everything from `let mut items = items.into_iter().skip(1);` to the end of the function with:

```rust
    let mut items = items.into_iter();
    let Some(Value::Number(type_id)) = items.next() else {
        return Err(FrameError::WrongShape);
    };
    let Some(Value::String(message_id)) = items.next() else {
        return Err(FrameError::WrongShape);
    };
    match type_id.as_u64() {
        Some(2) => {
            let (Some(Value::String(action)), Some(Value::Object(payload))) =
                (items.next(), items.next())
            else {
                return Err(FrameError::WrongShape);
            };
            Ok(OcppFrame::Call(Call {
                message_id,
                action,
                payload,
            }))
        }
        Some(3) => {
            let Some(Value::Object(payload)) = items.next() else {
                return Err(FrameError::WrongShape);
            };
            Ok(OcppFrame::CallResult(CallResult {
                message_id,
                payload,
            }))
        }
        _ => Err(FrameError::WrongShape),
    }
}
```

**Explanation:**
- Element 0 now decides the kind of frame, so we read it instead of skipping it.
- Elements 0 and 1 are the same for every kind: a number (the type) and a string (the id). They are read once, before the `match`.
- `type_id.as_u64()` turns the JSON number into a whole number, as an `Option`: `Some(2)`, `Some(3)`, or `None` if it is not a whole number (e.g. `2.5`).
- `match` picks the rest by type: `2` → action + payload, `3` → payload only.
- `_` means "anything else": for now `WrongShape` (steps 13 and 15 give precise names).
- The `match` is the last expression, with no `;`: its value is what the function returns.

Then run `cargo test`.

**Expected output** (real run, shortened):

```
test result: ok. 0 passed; 0 failed; …
test boot_answer_is_a_call_result ... ok
test heartbeat_is_a_call ... ok
test result: ok. 2 passed; 0 failed; …
```

**Check:** `2 passed; 0 failed`.

### Step 7 · Test: a CALLERROR

Add at the end of `tests/valid_frames.rs`:

```rust
#[test]
fn not_supported_is_a_call_error() {
    let frame = parse_frame(r#"[4, "boot-1", "NotSupported", "Not implemented", {}]"#);
    assert!(matches!(frame, Ok(OcppFrame::CallError(_))));
}
```

Then run `cargo test`.

**Explanation:** a CALLERROR is the answer when a CALL could not be handled: `4`, the CALL's id, an error code, a description, and details. Five elements.

**Expected output** (real run): it does not compile, because `OcppFrame` has no `CallError` yet.

```
error[E0599]: no variant, associated function, or constant named `CallError` found for enum `OcppFrame` in the current scope
  --> tests/valid_frames.rs:18:43
   |
18 |     assert!(matches!(frame, Ok(OcppFrame::CallError(_))));
   |                                           ^^^^^^^^^ variant, associated function, or constant not found in `OcppFrame`
```

**Check:** this error.

### Step 8 · Code: CALLERROR

**a) Add the `CallError` type** in `src/lib.rs`, above `OcppFrame`, and its variant:

```rust
/// A CALLERROR: the CALL could not be handled, like [4, "boot-1", "NotSupported", "…", {}].
#[derive(Debug, PartialEq)]
pub struct CallError {
    pub message_id: String,
    pub error_code: String,
    pub error_description: String,
    pub error_details: Map<String, Value>,
}
```

and in `OcppFrame`, under `CallResult(CallResult),`:

```rust
    CallError(CallError),
```

Then run `cargo test`.

**Expected output** (real run): it compiles, but the new test fails: there is no `Some(4)` arm yet, so a `4` falls into `_ => Err(FrameError::WrongShape)`.

```
test not_supported_is_a_call_error ... FAILED
thread 'not_supported_is_a_call_error' (…) panicked at tests/valid_frames.rs:18:5:
test result: FAILED. 2 passed; 1 failed; …
```

**Check:** `2 passed; 1 failed`.

**b) Add the `Some(4)` arm** in the `match`, just above `_ => Err(FrameError::WrongShape),`:

```rust
        Some(4) => {
            let (
                Some(Value::String(error_code)),
                Some(Value::String(error_description)),
                Some(Value::Object(error_details)),
            ) = (items.next(), items.next(), items.next())
            else {
                return Err(FrameError::WrongShape);
            };
            Ok(OcppFrame::CallError(CallError {
                message_id,
                error_code,
                error_description,
                error_details,
            }))
        }
```

**Explanation:** same pattern as `Some(2)`, with three elements after the id: text, text, object. Each is moved into the `CallError`.

Then run `cargo test`.

**Expected output** (real run, shortened):

```
test boot_answer_is_a_call_result ... ok
test heartbeat_is_a_call ... ok
test not_supported_is_a_call_error ... ok
test result: ok. 3 passed; 0 failed; …
```

**Check:** `3 passed; 0 failed`.

### Step 9 · Test: the OCPP 2.1 types

Add at the end of `tests/valid_frames.rs`:

```rust
#[test]
fn notify_stream_is_a_send() {
    let frame = parse_frame(r#"[6, "ev-1", "NotifyPeriodicEventStream", {"id": 1}]"#);
    assert!(matches!(frame, Ok(OcppFrame::Send(_))));
}

#[test]
fn bad_answer_is_a_call_result_error() {
    let frame = parse_frame(r#"[5, "boot-1", "FormatViolation", "Missing currentTime", {}]"#);
    assert!(matches!(frame, Ok(OcppFrame::CallResultError(_))));
}
```

Then run `cargo test`.

**Explanation:** OCPP 2.1 adds two types:
- `6` SEND: a message that expects **no answer**. Same elements as a CALL: id, action, payload.
- `5` CALLRESULTERROR: "I could not use your CALLRESULT". Same elements as a CALLERROR: id, code, description, details. It is not answered either.

**Expected output** (real run, shortened): it does not compile, because `OcppFrame` has neither variant yet.

```
error[E0599]: no variant, associated function, or constant named `Send` found for enum `OcppFrame` in the current scope
  --> tests/valid_frames.rs:24:43
error[E0599]: no variant, associated function, or constant named `CallResultError` found for enum `OcppFrame` in the current scope
  --> tests/valid_frames.rs:30:43
```

**Check:** these two errors.

### Step 10 · Code: SEND and CALLRESULTERROR

**a) Add the two variants** in `OcppFrame`, under `CallError(CallError),`:

```rust
    CallResultError(CallError),
    Send(Call),
```

**Explanation:** no new struct. A SEND holds exactly what a CALL holds, so it reuses `Call`; a CALLRESULTERROR reuses `CallError`. The **variant** says what the frame means; the **struct** says what is inside.

Then run `cargo test`.

**Expected output** (real run): it compiles; the two new tests fail, because `5` and `6` still fall into `_ => Err(FrameError::WrongShape)`.

```
test bad_answer_is_a_call_result_error ... FAILED
test notify_stream_is_a_send ... FAILED
test result: FAILED. 3 passed; 2 failed; …
```

**Check:** `3 passed; 2 failed`.

**b) Let the CALL arm also take 6.** Change `Some(2) => {` to `Some(2 | 6) => {`, and replace its last part, `Ok(OcppFrame::Call(Call { … }))`, with:

```rust
            let call = Call {
                message_id,
                action,
                payload,
            };
            if type_id.as_u64() == Some(2) {
                Ok(OcppFrame::Call(call))
            } else {
                Ok(OcppFrame::Send(call))
            }
```

**Explanation:** `2 | 6` means "2 or 6": both have the same elements, so one arm reads them. Then `if` picks the variant: `2` → `Call`, otherwise (`6`) → `Send`. The `if … else` is the last expression of the arm, so its value is what the arm gives.

Then run `cargo test`.

**Expected output** (real run): `notify_stream_is_a_send ... ok`, and `4 passed; 1 failed`.

**c) Same for the CALLERROR arm and 5.** Change `Some(4) => {` to `Some(4 | 5) => {`, and replace its last part, `Ok(OcppFrame::CallError(CallError { … }))`, with:

```rust
            let error = CallError {
                message_id,
                error_code,
                error_description,
                error_details,
            };
            if type_id.as_u64() == Some(4) {
                Ok(OcppFrame::CallError(error))
            } else {
                Ok(OcppFrame::CallResultError(error))
            }
```

Then run `cargo test`.

**Expected output** (real run, shortened):

```
test bad_answer_is_a_call_result_error ... ok
test heartbeat_is_a_call ... ok
test boot_answer_is_a_call_result ... ok
test not_supported_is_a_call_error ... ok
test notify_stream_is_a_send ... ok
test result: ok. 5 passed; 0 failed; …
```

**Check:** `5 passed; 0 failed`.

### Step 11 · Test: the errors we already have

Create a new file `tests/invalid_frames.rs`:

```rust
use ocpp_frame_parser::{FrameError, parse_frame};

#[test]
fn not_json_is_invalid() {
    let frame = parse_frame(r#"[2, "hb-1""#);
    assert!(matches!(frame, Err(FrameError::InvalidJson(_))));
}

#[test]
fn object_is_not_an_array() {
    let frame = parse_frame(r#"{"id": 2}"#);
    assert_eq!(frame, Err(FrameError::NotAnArray));
}
```

Run `cargo test`.

**Check:** `invalid_frames`: `2 passed; 0 failed` (they pass at once: `parse_frame` already returns these errors).

**Explanation:**
- First line imports `FrameError`, not `OcppFrame`: this file only checks errors.
- `assert_eq!(a, b)`: "a must equal b". For `InvalidJson` we use `matches!`: the serde_json message inside doesn't matter.

### Step 12 · Test: an unknown type

Add at the end of `tests/invalid_frames.rs`:

```rust
#[test]
fn type_9_is_unknown() {
    let frame = parse_frame(r#"[9, "x-1", {}]"#);
    assert_eq!(frame, Err(FrameError::UnknownMessageType(9)));
}
```

Run `cargo test`.

**Check:** one compile error:

```
error[E0599]: no variant, associated function, or constant named `UnknownMessageType` found for enum `FrameError` in the current scope
  --> tests/invalid_frames.rs:18:39
```

### Step 13 · Code: `UnknownMessageType`

**a)** In `FrameError`, under `WrongShape,`, add:

```rust
    UnknownMessageType(u64),
```

Run `cargo test`.

**Check:** `type_9_is_unknown ... FAILED`, `2 passed; 1 failed` (a `9` still falls into `_ => WrongShape`).

**b)** Replace the last arm, `_ => Err(FrameError::WrongShape),`, with:

```rust
        Some(other) => Err(FrameError::UnknownMessageType(other)),
        None => Err(FrameError::WrongShape),
```

Run `cargo test`.

**Check:** `invalid_frames`: `3 passed; 0 failed`.

**Explanation:**
- `Some(other)`: any other number (1, 7, 9…); `other` holds it, and goes into the error.
- `None`: not a whole number ≥ 0 (e.g. `-1`, `2.5`), so `WrongShape`.

### Step 14 · Test: wrong number of elements

Add at the end of `tests/invalid_frames.rs`:

```rust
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
```

Run `cargo test`.

**Check:** two compile errors:

```
error[E0599]: no variant named `WrongLength` found for enum `FrameError`
  --> tests/invalid_frames.rs:26:25
error[E0599]: no variant named `WrongLength` found for enum `FrameError`
  --> tests/invalid_frames.rs:38:25
```

**Explanation:** today the 5-element CALL is **accepted**: the parser reads 4 elements and silently ignores the rest. The test asks to refuse it.

### Step 15 · Code: `WrongLength`

**a)** In `FrameError`, under `UnknownMessageType(u64),`, add:

```rust
    WrongLength { expected: usize, found: usize },
```

Run `cargo test`.

**Check:** the two new tests FAILED, `3 passed; 2 failed`.

**Explanation:** named fields, like a small struct inside the enum: `expected: 4, found: 3` reads better than `(4, 3)`. `usize` = Rust's type for counts (what `len()` gives).

**b)** Just above `let mut items = items.into_iter();`, add:

```rust
    let found = items.len();
```

and as the first lines inside `Some(2 | 6) => {`, add:

```rust
            if found != 4 {
                return Err(FrameError::WrongLength { expected: 4, found });
            }
```

Run `cargo test`.

**Check:** `invalid_frames`: `5 passed; 0 failed`.

**Explanation:**
- `len()` is read **before** `into_iter()`: after that, each `next()` takes an element out.
- `found` alone = `found: found` (same name, written once).

**c)** Same check in the two other arms: first lines inside `Some(3) => {`:

```rust
            if found != 3 {
                return Err(FrameError::WrongLength { expected: 3, found });
            }
```

and inside `Some(4 | 5) => {`:

```rust
            if found != 5 {
                return Err(FrameError::WrongLength { expected: 5, found });
            }
```

Run `cargo test`.

**Check:** still `5 passed` in `invalid_frames` and `5 passed` in `valid_frames`, 0 failed.

### Step 16 · Test: look at a frame without owning it

**Why:** a charger sends `[2, "hb-1", "Heartbeat"]` (one element short). `parse_frame` refuses it, but the Gateway must still answer `[4, "hb-1", "FormatViolation", …]`, so it needs `"hb-1"`. `message_id` reads it from the list without taking or copying anything.

Create a new file `tests/borrowing.rs`:

```rust
use ocpp_frame_parser::message_id;
use serde_json::Value;

#[test]
fn message_id_is_borrowed() {
    let items: Vec<Value> = serde_json::from_str(r#"[2, "hb-1", "Heartbeat", {}]"#).unwrap();
    assert_eq!(message_id(&items), Some("hb-1"));
    assert_eq!(items.len(), 4);
}

#[test]
fn no_message_id_gives_none() {
    let items: Vec<Value> = serde_json::from_str("[2]").unwrap();
    assert_eq!(message_id(&items), None);
}
```

Run `cargo test`.

**Check:** one compile error:

```
error[E0432]: unresolved import `ocpp_frame_parser::message_id`
 --> tests/borrowing.rs:1:5
```

**Explanation:**
- `message_id(&items)`: the `&` lends `items`; the function looks, and gives it back.
- `items.len()` after the call proves it: `items` is still ours. Without `&` (a move), that line would not compile.
- `unwrap()` is fine in tests: if it fails, the test fails. Never in `src/lib.rs`.

### Step 17 · Code: `message_id`

At the end of `src/lib.rs`, add:

```rust
/// Reads the message id without taking the frame: borrows `items`, returns text that lives inside it.
pub fn message_id(items: &[Value]) -> Option<&str> {
    match items.get(1) {
        Some(Value::String(id)) => Some(id.as_str()),
        _ => None,
    }
}
```

Run `cargo test`.

**Check:** `borrowing`: `2 passed; 0 failed` (and still `5 passed` twice).

**Explanation:**
- `&[Value]`: a **borrowed slice**, a view on a list of values. A `&Vec<Value>` is accepted too.
- `items.get(1)` gives `None` when there is no element 1; `items[1]` would panic.
- `&str` points **inside** `items`, no copy. Rust reads the signature as `fn message_id<'a>(items: &'a [Value]) -> Option<&'a str>`: the **lifetime** `'a` says "the result lives no longer than `items`". It is that obvious, so Rust lets us not write it (Clippy even refuses it).

### Step 18 · Run the checks

Four commands, one at a time, inside `ocpp-frame-parser/`.

**a) Layout**

```
cargo fmt --check
```

**Check:** it prints nothing. (If it shows a diff: run `cargo fmt`, then check again.)

**Explanation:** `fmt` = the official Rust layout (4-space indent, spaces, line breaks). `--check` only looks; without it, it rewrites the files.

**b) Lint**

```
cargo clippy --all-targets -- -D warnings
```

**Check:** no `error` or `warning`, only:

```
    Checking ocpp-frame-parser v0.1.0 (…)
    Finished `dev` profile [unoptimized + debuginfo] target(s) in 0.20s
```

**Explanation:** Clippy = Rust's code reviewer (e.g. it caught `found: found`). `--all-targets` = tests too; `-D warnings` = every warning counts as an error.

**c) Tests**

```
cargo test
```

**Check** (real run, shortened):

```
     Running tests/borrowing.rs
test result: ok. 2 passed; 0 failed; …
     Running tests/invalid_frames.rs
test result: ok. 5 passed; 0 failed; …
     Running tests/valid_frames.rs
test result: ok. 5 passed; 0 failed; …
```

**d) No crash shortcuts, no copies**

```
grep -nE "\.(unwrap|expect|clone)" src/lib.rs
```

**Check:** it prints nothing.

**Explanation:**
- `unwrap()` / `expect()` crash on `None` / `Err`; `clone()` copies. None belongs in `src/lib.rs` (tests may use `unwrap()`).
- The `\.` (a dot before the name) keeps it from matching the word `expected` in `WrongLength`.

### Step 19 · Notes

**a) What each test expects.** In `ocpp-frame-parser/`, create `NOTES.md`:

```markdown
# NOTES: OCPP frame parser (task 4.2)

## What each test expects

- `heartbeat_is_a_call`: `[2, "hb-1", "Heartbeat", {}]` → `Ok(OcppFrame::Call)`
- `not_json_is_invalid`: `[2, "hb-1"` (not finished) → `Err(FrameError::InvalidJson)`
```

Add one line per remaining test, same pattern: `` `test name`: `input` → expected result ``. Copy the input from the test file.

Then, inside `ocpp-frame-parser/`, run:

```
for t in $(grep -ho "^fn [a-z0-9_]*" tests/*.rs | cut -d' ' -f2); do grep -q "$t" NOTES.md || echo "missing: $t"; done
```

**Check:** it prints nothing. (Each forgotten test shows as `missing: <name>`; with only the two lines above, it lists 10.)

**Explanation:** the loop takes every `fn` name in `tests/` and looks for it in `NOTES.md`.

**b) Why each public function borrows or owns.** Add at the end of `NOTES.md`:

```markdown

## Why each public function borrows or owns

- `parse_frame(text: &str)`: **borrows** the text: it only reads it. **Returns owned** values: the strings are moved out of the JSON into the `Call`, so the caller keeps the frame after the text is gone. No copy.
```

Then write the line for `message_id(items: &[Value])` yourself, same pattern: borrows or owns? what does it return, and where does that live? why (the Gateway example of step 16)?

Run:

```
grep -o "^- \`[a-z_]*(" NOTES.md
```

**Check:** two lines:

```
- `parse_frame(
- `message_id(
```
