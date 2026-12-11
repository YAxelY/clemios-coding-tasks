# RECIPE: Reject bad OCPP payloads with the official JSON schema (task 4.4)

*Your way to save knowledge (k-process or k-unit)*

## GOAL

Check every incoming OCPP payload against its official JSON schema **before**
serde turns it into a Rust struct. A payload that breaks the schema is
rejected with an error that says which rule broke (the schema keyword), where
(the instance path) and, when it applies, which property.
Messages: HeartbeatRequest and StatusNotificationRequest.

## CHECK (whole process)

- [x] Every invalid fixture is rejected before typed deserialization
- [x] Each test asserts the schema keyword and the instance path (and the property name for required / additionalProperties)
- [x] The HeartbeatRequest schema note is written (why only one failure case exists)
- [x] The protocol-versus-policy note (2 sentences, 1 example) is written
- [x] cargo fmt --check, cargo clippy --all-targets -- -D warnings and cargo test pass

**Plan** (proposed; change it as you like; each step = at most 2 tests):

- [x] Step 1: New crate with the 4 libraries, copy the two schemas
- [x] Step 2: Fixtures: HeartbeatRequest valid + additional property, and the note
- [x] Step 3: Fixtures: StatusNotificationRequest valid + missing required field
- [x] Step 4: Fixtures: StatusNotificationRequest wrong type, unknown connectorStatus, additional property
- [x] Step 5: Test + code: validate a Heartbeat payload against its schema
- [x] Step 6: Test + code: the error type (keyword, instance path, property)
- [x] Step 7: Tests: StatusNotificationRequest valid, missing required field
- [x] Step 8: Tests: wrong type, unknown connectorStatus
- [x] Step 9: Test: additional property (StatusNotificationRequest)
- [x] Step 10: Code: typed structs, built only after validation succeeds
- [x] Step 11: Test: an invalid payload never reaches serde
- [x] Step 12: Note: protocol schema (Gateway) vs business policy (Core)
- [x] Step 13: Run the checks

## PREREQUISITES

- **Can do (processes):** task 4.3 (fixtures, serde structs, thiserror, one test per fixture); rung 2 (`serde_json::Value`)
- **Know (pure facts):** an OCPP CALL is `[2, id, action, payload]`; the payload is the JSON object at position 3, and that object is what the schema checks

## STEPS

---

### Step 1: Create the crate with its 4 libraries, copy the two schemas

**1.1** From `sub-4_json-schema-validation/my-section/`, run:

```bash
cargo new ocpp-schema-validation --lib
cd ocpp-schema-validation
cargo add serde --features derive
cargo add serde_json thiserror
cargo add jsonschema --no-default-features
```

**check:** `Cargo.toml` ends with:

```toml
[dependencies]
jsonschema = { version = "0.65.0", default-features = false }
serde = { version = "1.0.230", features = ["derive"] }
serde_json = "1.0.157"
thiserror = "2.0.21"
```

(the version numbers may be a little newer; that's fine.)

**1.2** Copy the two official OCPP 2.1 schemas into a `schemas/` folder. Run
this as one line:

```bash
mkdir schemas && unzip -j ../../../../../ocpp-documentation/OCPP-2.1_all_files/OCPP-2.1_part3_JSON_schemas.zip 'OCPP-2.1_part3_JSON_schemas/HeartbeatRequest.json' 'OCPP-2.1_part3_JSON_schemas/StatusNotificationRequest.json' -d schemas
```

then:

```bash
ls schemas
```

**check:**

```text
HeartbeatRequest.json  StatusNotificationRequest.json
```

**1.3** Empty `src/lib.rs`, save, run `cargo test`.

**check** (the first build takes about a minute):

```text
test result: ok. 0 passed; 0 failed; …
```

**why:** the task's starter kit is missing, so this step builds it: a crate
with the four libraries the task names, and the two official schemas next
to the code, so every test checks against the real OCA files.

**explanation:**
- `jsonschema` checks a JSON value against a schema; `serde` / `serde_json`
  read JSON and build structs; `thiserror` names our errors (as in 4.3).
- `--no-default-features`: by default jsonschema can also download schemas
  from the internet, which pulls in about 120 more packages. Our schemas
  are local files, so we switch that off.
- `unzip -j` takes only the two files out of the zip, without its folders.
  The `../../../../../` goes from your crate up to the `clemios/` folder,
  where `ocpp-documentation/` lives.
- We use OCPP 2.1, as in 4.3. HeartbeatRequest is identical in 2.0.1;
  StatusNotificationRequest only adds `"minimum": 0` on `evseId` and
  `connectorId`.

**error:** `unzip: cannot find or open …zip` → you are not in
`my-section/ocpp-schema-validation/`. Run `pwd`, then `cd` there.

---

### Step 2: Fixtures: HeartbeatRequest valid + additional property, and the note

**2.1** Open `schemas/HeartbeatRequest.json` and read only lines 21–27:

```json
    "type": "object",
    "additionalProperties": false,
    "properties": {
        "customData": {
            "$ref": "#/definitions/CustomDataType"
        }
    }
```

**check:** you can say these three rules out loud:

| In the schema                   | In plain words                                |
|---------------------------------|-----------------------------------------------|
| `"type": "object"`              | the payload must be `{ … }`                   |
| `"additionalProperties": false` | no field is allowed except those listed below |
| `"properties": { "customData" }`| the only listed field is `customData`         |

**2.2** From `ocpp-schema-validation/`, run `mkdir fixtures`. Then create two
files in it.

`fixtures/heartbeat_valid.json`:

```json
{}
```

`fixtures/heartbeat_additional_property.json`:

```json
{"batteryLevel": 80}
```

Then run:

```bash
python3 -m json.tool fixtures/heartbeat_valid.json
python3 -m json.tool fixtures/heartbeat_additional_property.json
```

**check:** no error:

```text
{}
{
    "batteryLevel": 80
}
```

**2.3** Create `fixtures/README.md` with the fixture list and the note:

```markdown
# Fixtures (synthetic data, OCPP 2.1)

| File                                 | Expected result                              |
|--------------------------------------|----------------------------------------------|
| heartbeat_valid.json                 | accepted                                     |
| heartbeat_additional_property.json   | rejected: additionalProperties, batteryLevel |

## Why HeartbeatRequest has only one invalid fixture

HeartbeatRequest has no required fields and no enum, and it defines no
field of its own (only the optional customData, which every message has).
So a missing field, a wrong field type and an unknown value cannot occur:
the only mistake left is adding a field that is not in the schema.
```

**check:** `ls fixtures` shows 3 files.

**why:** the fixtures are the inputs of all our tests, so they come first.
The task also asks for this note, because HeartbeatRequest gets one invalid
fixture where StatusNotificationRequest gets four.

**explanation:**
- A fixture here is only the **payload**, not the whole frame
  `[2, id, action, payload]`: the schema describes the payload alone.
- `{}` is valid because no field is required.
- `batteryLevel` is an invented field. It is good JSON, but the schema
  doesn't list it, so `additionalProperties: false` rejects it.

---

### Step 3: Fixtures: StatusNotificationRequest valid + missing required field

**3.1** Open `schemas/StatusNotificationRequest.json` and read lines 34–64.

**check:** you can fill this table from the file:

| Field             | Type in the schema            | Required? |
|-------------------|-------------------------------|-----------|
| `timestamp`       | string (a date and time)      | yes       |
| `connectorStatus` | one of a fixed list (an enum) | yes       |
| `evseId`          | integer, 0 or more            | yes       |
| `connectorId`     | integer, 0 or more            | yes       |
| `customData`      | object                        | no        |

**3.2** Create two files in `fixtures/`.

`fixtures/status_notification_valid.json`:

```json
{
    "timestamp": "2026-12-11T10:00:00Z",
    "connectorStatus": "Available",
    "evseId": 1,
    "connectorId": 1
}
```

`fixtures/status_notification_missing_required.json` (the same, without
`connectorId`):

```json
{
    "timestamp": "2026-12-11T10:00:00Z",
    "connectorStatus": "Available",
    "evseId": 1
}
```

Then run:

```bash
python3 -m json.tool fixtures/status_notification_valid.json
python3 -m json.tool fixtures/status_notification_missing_required.json
```

**check:** both files are printed back, with no error.

**3.3** In `fixtures/README.md`, add two lines at the end of the table:

```markdown
| status_notification_valid.json            | accepted                        |
| status_notification_missing_required.json | rejected: required, connectorId |
```

**check:** the table has 4 fixtures.

**why:** we start from one payload that is right, then break it in one place
only. If it is rejected, we know exactly which rule rejected it.

**explanation:**
- The `required` list (lines 59–64) names the four fields that must be there.
- The second file is good JSON; only the schema knows that a field is missing.

**error:** `Expecting property name enclosed in double quotes` → there is a
comma after the last field. Remove it.

---

### Step 4: Fixtures: StatusNotificationRequest wrong type, unknown connectorStatus, additional property

**4.1** In `schemas/StatusNotificationRequest.json`, read lines 11–17, 35 and 47.

**check:** you can say which rule each bad value breaks:

| Bad value                       | Rule in the schema                             | Keyword                |
|---------------------------------|------------------------------------------------|------------------------|
| `"evseId": "one"`               | line 47: `evseId` is an integer                | `type`                 |
| `"connectorStatus": "Charging"` | lines 11–17: `Charging` is not in the list     | `enum`                 |
| `"color": "red"`                | line 35: no field except those listed          | `additionalProperties` |

**4.2** Create three files in `fixtures/`. Each one is the valid payload with
one thing changed.

`fixtures/status_notification_wrong_type.json`:

```json
{
    "timestamp": "2026-12-11T10:00:00Z",
    "connectorStatus": "Available",
    "evseId": "one",
    "connectorId": 1
}
```

`fixtures/status_notification_unknown_status.json`:

```json
{
    "timestamp": "2026-12-11T10:00:00Z",
    "connectorStatus": "Charging",
    "evseId": 1,
    "connectorId": 1
}
```

`fixtures/status_notification_additional_property.json`:

```json
{
    "timestamp": "2026-12-11T10:00:00Z",
    "connectorStatus": "Available",
    "evseId": 1,
    "connectorId": 1,
    "color": "red"
}
```

Then run:

```bash
python3 -m json.tool fixtures/status_notification_wrong_type.json
python3 -m json.tool fixtures/status_notification_unknown_status.json
python3 -m json.tool fixtures/status_notification_additional_property.json
```

**check:** the three files are printed back, with no error.

**4.3** In `fixtures/README.md`, add three lines at the end of the table:

```markdown
| status_notification_wrong_type.json | rejected: type, /evseId |
| status_notification_unknown_status.json | rejected: enum, /connectorStatus |
| status_notification_additional_property.json | rejected: additionalProperties, color |
```

**check:** the table has 7 fixtures.

**why:** the task asks for four invalid StatusNotificationRequest payloads,
one per kind of mistake. Step 3 made the first; these are the other three.

**explanation:**
- `/evseId` is the **instance path**: the place in the payload where the rule
  broke. The `/` at the start means "from the top of the payload".
- `Charging` was a real connector status in OCPP 1.6. In 2.1 it isn't in the
  list, so an old charger could really send this mistake.

---

### Step 5: Test + code: validate a Heartbeat payload against its schema

**5.1** Test first. In `src/lib.rs`, write:

```rust
use serde_json::Value;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn heartbeat_valid_is_accepted() {
        let text = include_str!("../fixtures/heartbeat_valid.json");
        let payload: Value = serde_json::from_str(text).unwrap();

        assert!(is_valid_heartbeat(&payload));
    }
}
```

Run `cargo test`.

**check:** it fails, because the function doesn't exist yet:

```text
error[E0425]: cannot find function `is_valid_heartbeat` in this scope
```

**5.2** The code. Between `use serde_json::Value;` and `#[cfg(test)]`, add:

```rust
const HEARTBEAT_SCHEMA: &str = include_str!("../schemas/HeartbeatRequest.json");

pub fn is_valid_heartbeat(payload: &Value) -> bool {
    let schema: Value =
        serde_json::from_str(HEARTBEAT_SCHEMA).expect("the schema file is good JSON");
    let validator = jsonschema::validator_for(&schema).expect("the schema file is a good schema");

    validator.is_valid(payload)
}
```

Run `cargo test`.

**check:**

```text
test tests::heartbeat_valid_is_accepted ... ok
test result: ok. 1 passed; 0 failed; …
```

**5.3** Second test. Inside `mod tests`, under the first test, add:

```rust
    #[test]
    fn heartbeat_additional_property_is_rejected() {
        let text = include_str!("../fixtures/heartbeat_additional_property.json");
        let payload: Value = serde_json::from_str(text).unwrap();

        assert!(!is_valid_heartbeat(&payload));
    }
```

Run `cargo test`.

**check:**

```text
test result: ok. 2 passed; 0 failed; …
```

**why:** this is the heart of the task: the official schema, not our own
code, decides if a payload is accepted. We start with Heartbeat because it
is the smallest message.

**explanation:**
- `include_str!("…")` puts the text of a file into the program when it is
  compiled. The path starts from `src/`, so `../` goes up to the crate.
- `payload` is a `Value` (any JSON), not a struct. So the schema check
  happens **before** any typed struct.
- The function works in three moves: read the schema text as JSON, build a
  **validator** from it (`validator_for`), ask the validator if the payload
  follows the schema (`is_valid` → `true` or `false`).
- `.expect("…")` crashes the program with that message if it fails. In the
  Gateway's code we avoid it (as in 4.2): here it is only a first version.
- `assert!(!…)`: the `!` means "not". The test passes when the payload is
  **not** valid.

**error:**
- `couldn't read …: No such file or directory` → the file name in
  `include_str!` is wrong. Compare it with `ls fixtures schemas`.
- `E0308 … expected &Value, found Value` → the `&` before `payload` is missing.

---

### Step 6: Test + code: the error type (keyword, instance path, property)

**6.1** The error type. In `src/lib.rs`, under `use serde_json::Value;`, add:

```rust
use thiserror::Error;
```

Then, just above `pub fn is_valid_heartbeat`, add:

```rust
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
}
```

Run `cargo test`.

**check:** nothing changed yet:

```text
test result: ok. 2 passed; 0 failed; …
```

**6.2** The tests. Replace only the `assert!` line of each test.

In `heartbeat_valid_is_accepted`:

```rust
        assert_eq!(validate_heartbeat(&payload), Ok(()));
```

In `heartbeat_additional_property_is_rejected`:

```rust
        let expected = SchemaError::BadPayload {
            keyword: "additionalProperties".to_string(),
            path: "".to_string(),
            property: Some("batteryLevel".to_string()),
        };
        assert_eq!(validate_heartbeat(&payload), Err(expected));
```

Run `cargo test`.

**check:** it fails, because the new function doesn't exist yet (don't follow
the compiler's suggestion to use `is_valid_heartbeat`):

```text
error[E0425]: cannot find function `validate_heartbeat` in this scope
```

**6.3** The code. At the top of the file, add:

```rust
use jsonschema::error::ValidationErrorKind;
```

Then delete the whole function `is_valid_heartbeat` and write these two in
its place:

```rust
pub fn validate_heartbeat(payload: &Value) -> Result<(), SchemaError> {
    let schema: Value = match serde_json::from_str(HEARTBEAT_SCHEMA) {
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
        _ => None,
    }
}
```

Run `cargo test`.

**check:**

```text
test result: ok. 2 passed; 0 failed; …
```

**why:** `false` only says "no". The task wants the error to say which rule
broke, where, and which property. It also tells a charger's mistake apart
from our own, and no `expect` is left to crash the Gateway.

**explanation:**
- `SchemaError` has two variants: `BrokenSchema` (our own schema file is wrong)
  and `BadPayload` (the charger's payload is wrong).
- `Result<(), SchemaError>`: `Ok(())` means "valid, nothing more to say";
  `Err(…)` carries the reason.
- `validator.validate(payload)` gives the first rule that broke:
  - `err.kind().keyword()` → which rule: `additionalProperties`
  - `err.instance_path()` → where: `""` means the top of the payload
- The path can't say which field is wrong here: it points to the object that
  contains it. So `property_name` takes the name from the error itself.
- `unexpected` is the list of fields that aren't allowed. `.first()` takes the
  first one, and `.cloned()` copies it so that our error owns it.
- `_ => None`: for any other rule, we keep no property name.

**error:**
- `E0425` / `E0433 … ValidationErrorKind` → the `use` line of 6.3 is missing.
- `E0369: binary operation == cannot be applied` → `PartialEq` is missing in
  the `derive`: `assert_eq!` needs it to compare two errors.
- `left: … property: None` and `right: … property: Some("batteryLevel")` → the
  test ran, but `property_name` didn't return the name. Compare it with 6.3.

---

### Step 7: Tests: StatusNotificationRequest valid, missing required field

**7.1** Prepare the code for a second message. In `src/lib.rs`, replace the
first two lines of `validate_heartbeat`:

```rust
pub fn validate_heartbeat(payload: &Value) -> Result<(), SchemaError> {
    let schema: Value = match serde_json::from_str(HEARTBEAT_SCHEMA) {
```

with:

```rust
pub fn validate_heartbeat(payload: &Value) -> Result<(), SchemaError> {
    validate(payload, HEARTBEAT_SCHEMA)
}

fn validate(payload: &Value, schema_text: &str) -> Result<(), SchemaError> {
    let schema: Value = match serde_json::from_str(schema_text) {
```

The rest of the old function stays as it is: it is now the rest of `validate`.

Run `cargo test`.

**check:** nothing changed yet:

```text
test result: ok. 2 passed; 0 failed; …
```

**7.2** First test. At the end of `mod tests`, add:

```rust
    #[test]
    fn status_notification_valid_is_accepted() {
        let text = include_str!("../fixtures/status_notification_valid.json");
        let payload: Value = serde_json::from_str(text).unwrap();

        assert_eq!(validate_status_notification(&payload), Ok(()));
    }
```

Run `cargo test`.

**check:** it fails:

```text
error[E0425]: cannot find function `validate_status_notification` in this scope
```

Now the code. Under the line `const HEARTBEAT_SCHEMA …`, add:

```rust
const STATUS_NOTIFICATION_SCHEMA: &str = include_str!("../schemas/StatusNotificationRequest.json");
```

and under `validate_heartbeat`, add:

```rust
pub fn validate_status_notification(payload: &Value) -> Result<(), SchemaError> {
    validate(payload, STATUS_NOTIFICATION_SCHEMA)
}
```

Run `cargo test`.

**check:**

```text
test result: ok. 3 passed; 0 failed; …
```

**7.3** Second test. At the end of `mod tests`, add:

```rust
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
```

Run `cargo test`.

**check:** it fails. The keyword and the path are right, but the property is
missing:

```text
  left: Err(BadPayload { keyword: "required", path: "", property: None })
 right: Err(BadPayload { keyword: "required", path: "", property: Some("connectorId") })
```

Now the code. In `property_name`, just above `_ => None,`, add:

```rust
        ValidationErrorKind::Required { property } => property.as_str().map(String::from),
```

Run `cargo test`.

**check:**

```text
test result: ok. 4 passed; 0 failed; …
```

**why:** both messages are checked the same way; only the schema changes. So
we write the check once (`validate`) and give each message a small function
that picks its schema.

**explanation:**
- `validate` has no `pub`: only this file can call it. The other code calls
  the two `pub` functions, so nobody can pass the wrong schema.
- The path is `""` because the missing field isn't there to point to. The path
  points to the object that should contain it, so we need the property name.
- `property` is a JSON `Value`, not a `String`. `.as_str()` gives `Some("connectorId")`
  if it is a text, and `.map(String::from)` turns the text inside the `Some`
  into a `String` that our error owns.

**error:** `property: Some("\"connectorId\"")` (extra quotes) → you used
`property.to_string()`, which prints the value as JSON, with its quotes. Use
`.as_str()`.

---

### Step 8: Tests: wrong type, unknown connectorStatus

**8.1** First test. In `src/lib.rs`, at the end of `mod tests`, add:

```rust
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
```

Run `cargo test`.

**check:** it passes at once, with no new code:

```text
test result: ok. 5 passed; 0 failed; …
```

**8.2** Prove that this test can fail. In it, change `"/evseId"` to `""` and
run `cargo test`.

**check:** it fails:

```text
  left: Err(BadPayload { keyword: "type", path: "/evseId", property: None })
 right: Err(BadPayload { keyword: "type", path: "", property: None })
```

Put `"/evseId"` back and run `cargo test`: `5 passed` again.

**8.3** Second test. At the end of `mod tests`, add:

```rust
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
```

Run `cargo test`.

**check:**

```text
test result: ok. 6 passed; 0 failed; …
```

**why:** the task wants one test per fixture, and each test must check the
keyword and the path. These are two more of the invalid payloads.

**explanation:**
- No new code is needed: `validate` already copies the keyword and the path
  from any rule that breaks.
- When a test passes at once, we break it on purpose (8.2) to be sure it
  really checks something.
- In the failure message, `left` is what our code returned and `right` is
  what the test expected.
- Here the bad field **is** in the payload, so the path points right at it
  (`/evseId`). The path already names the field, so `property` is `None`.

---

### Step 9: Test: additional property (StatusNotificationRequest)

**9.1** In `src/lib.rs`, at the end of `mod tests`, add:

```rust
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
```

Run `cargo test`.

**check:**

```text
test result: ok. 7 passed; 0 failed; …
```

**9.2** Tidy the file. Run:

```bash
cargo fmt
cargo fmt --check
```

**check:** the second command prints nothing.

**why:** this is the last invalid payload. Now each of the 7 fixtures has its
own test, as the task asks.

**explanation:**
- It is the same mistake as `batteryLevel` in Heartbeat, so `property_name`
  already knows how to read the name. That is why no new code is needed.
- `cargo fmt` fixes the layout of the code; `cargo fmt --check` only says if
  something is left to fix.

---

### Step 10: Code: typed structs, built only after validation succeeds

**10.1** The struct. In `src/lib.rs`, above `use serde_json::Value;`, add:

```rust
use serde::Deserialize;
```

Then, just above `pub fn validate_heartbeat`, add:

```rust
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
```

Run `cargo test`.

**check:** nothing changed yet:

```text
test result: ok. 7 passed; 0 failed; …
```

**10.2** First test. At the end of `mod tests`, add:

```rust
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
```

Run `cargo test`.

**check:** it fails:

```text
error[E0425]: cannot find function `parse_status_notification` in this scope
```

Now the code. In `SchemaError`, after the `BadPayload { … },` variant, add a
third variant:

```rust
    #[error("the payload follows the schema, but doesn't fit our struct: {0}")]
    BadConversion(String),
```

and just above `fn validate(payload`, add:

```rust
pub fn parse_status_notification(
    payload: &Value,
) -> Result<StatusNotificationRequest, SchemaError> {
    validate_status_notification(payload)?;

    match StatusNotificationRequest::deserialize(payload) {
        Ok(request) => Ok(request),
        Err(err) => Err(SchemaError::BadConversion(err.to_string())),
    }
}
```

Run `cargo test`.

**check:**

```text
test result: ok. 8 passed; 0 failed; …
```

**10.3** The same for Heartbeat. At the end of `mod tests`, add:

```rust
    #[test]
    fn heartbeat_valid_becomes_a_struct() {
        let text = include_str!("../fixtures/heartbeat_valid.json");
        let payload: Value = serde_json::from_str(text).unwrap();

        assert_eq!(parse_heartbeat(&payload), Ok(HeartbeatRequest {}));
    }
```

Run `cargo test`.

**check:** it fails:

```text
error[E0425]: cannot find function `parse_heartbeat` in this scope
```

Now the code. Just above `ConnectorStatus` and its `derive`, add:

```rust
#[derive(Debug, PartialEq, Deserialize)]
pub struct HeartbeatRequest {}
```

and just above `fn validate(payload`, add:

```rust
pub fn parse_heartbeat(payload: &Value) -> Result<HeartbeatRequest, SchemaError> {
    validate_heartbeat(payload)?;

    match HeartbeatRequest::deserialize(payload) {
        Ok(request) => Ok(request),
        Err(err) => Err(SchemaError::BadConversion(err.to_string())),
    }
}
```

Run `cargo test`.

**check:**

```text
test result: ok. 9 passed; 0 failed; …
```

**why:** the rest of the Gateway wants a real struct (`request.evse_id`), not
a loose `Value`. The task says: build it only **after** the schema accepts.

**explanation:**
- The line with `?` is the gate. If the schema says no, `?` returns the error
  at once, and the next line (serde) never runs.
- `deserialize(payload)` is the serde step: it turns the `Value` into the struct.
- `rename_all = "camelCase"` links `evseId` (JSON) to `evse_id` (Rust), as in 4.3.
- `BadConversion` is rare but possible: the schema allows any integer, so it
  accepts `"evseId": 5000000000`, but that is too big for a `u32`.
- `HeartbeatRequest {}` has no field, because the message carries no data.

**error:**
- `cannot find derive macro Deserialize` → the `use` line of 10.1 is missing.
- ``BadConversion("missing field `connector_status`")`` → the `rename_all` line
  is missing above the struct.

---

### Step 11: Test: an invalid payload never reaches serde

**11.1** First test. In `src/lib.rs`, at the end of `mod tests`, add:

```rust
    #[test]
    fn extra_field_is_stopped_by_the_schema_not_by_serde() {
        let text = include_str!("../fixtures/status_notification_additional_property.json");
        let payload: Value = serde_json::from_str(text).unwrap();

        assert!(StatusNotificationRequest::deserialize(&payload).is_ok());

        let result = parse_status_notification(&payload);
        assert!(matches!(result, Err(SchemaError::BadPayload { .. })));
    }
```

Run `cargo test`.

**check:**

```text
test result: ok. 10 passed; 0 failed; …
```

**11.2** Second test. At the end of `mod tests`, add:

```rust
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
```

Run `cargo test`.

**check:**

```text
test result: ok. 11 passed; 0 failed; …
```

**11.3** Prove that these tests can fail. In `parse_status_notification`, put
`//` in front of the gate:

```rust
    // validate_status_notification(payload)?;
```

Run `cargo test`.

**check:** the two new tests fail:

```text
test result: FAILED. 9 passed; 2 failed; …
```

Remove the `//` and run `cargo test`: `11 passed` again.

**why:** the task is done only when every invalid fixture is rejected
**before** serde. The earlier tests showed the schema says no; these show that
the functions that build the structs really ask the schema first.

**explanation:**
- In 11.1, serde alone **accepts** the payload with `color`: it just ignores a
  field it doesn't know. So if `parse_status_notification` refuses it, only
  the schema can have said no.
- The error's variant tells who refused: `BadPayload` comes from the schema,
  `BadConversion` comes from serde.
- `BadPayload { .. }`: the `..` means "whatever the fields contain". The exact
  keyword and path are already checked by the tests of steps 6 to 9.
- `for text in texts` runs the same three lines for each text in the list.

---

### Step 12: Note: protocol schema (Gateway) vs business policy (Core)

**12.1** Say the difference out loud, with the field `connectorStatus`:

| The charger sends               | Who reacts              | What happens                                     |
|---------------------------------|-------------------------|--------------------------------------------------|
| `"connectorStatus": "Charging"` | the Gateway (schema)    | rejected: not in the OCPP 2.1 list               |
| `"connectorStatus": "Faulted"`  | the Python Core (policy)| the message is fine; what do **we** do about it? |

**check:** you can say why the Gateway lets `Faulted` through: it is in the
list of the schema.

**12.2** In `ocpp-schema-validation/`, create `NOTES.md` (use your own words
if you like, but keep two sentences):

```markdown
# Notes (task 4.4)

## Protocol schema validation vs business policy

Protocol schema validation, in the Gateway, checks that a message has the
form OCPP requires: a StatusNotificationRequest with
`"connectorStatus": "Charging"` is rejected, because that value is not in
the OCPP 2.1 list. Business policy, in the Python Core, decides what to do
with a message that has the right form: `"connectorStatus": "Faulted"` is
accepted, and the Core decides, for example, to alert a technician.
```

**check:** two sentences, and one example: the field `connectorStatus`.

**why:** the task asks for this note. It also tells us where a new rule must
go: a rule about the **form** of a message goes in the Gateway; a rule about
what **our company** wants goes in the Core.

**explanation:**
- The schema is the same for every company that uses OCPP. The policy is
  ours: another company could ignore the fault, or send an SMS.
- The schema looks at one message alone. The Core also knows the charger, its
  reservations and its customers.

---

### Step 13: Run the checks

**13.1** From `ocpp-schema-validation/`, run these one at a time:

```bash
cargo fmt --check
cargo clippy --all-targets -- -D warnings
cargo test
```

**check:**

| Command        | What you must see                                |
|----------------|--------------------------------------------------|
| `cargo fmt`    | nothing                                          |
| `cargo clippy` | `Finished …`, with no `warning` and no `error`   |
| `cargo test`   | `test result: ok. 11 passed; 0 failed; …`        |

**13.2** Go back to the **CHECK (whole process)** list at the top of this
recipe. For each line, find the proof, then tick it:

| Line in the list                          | Where the proof is                                        |
|-------------------------------------------|-----------------------------------------------------------|
| every invalid fixture rejected before serde | the test `every_invalid_payload_is_stopped_before_serde` |
| keyword, path and property asserted       | the 5 tests that end with `_is_rejected`                  |
| HeartbeatRequest note                     | `fixtures/README.md`                                      |
| protocol-versus-policy note               | `NOTES.md`                                                |
| fmt, clippy and test pass                 | 13.1                                                      |

**check:** the 5 boxes are ticked.

**why:** these five lines are the "Done when" of the task. When each one has
its proof, the task is done.

**explanation:**
- `cargo fmt --check` looks at the layout, `cargo clippy` looks for bad habits,
  and `cargo test` looks for wrong behaviour.
- `-D warnings` turns every warning into an error, so nothing is missed.
- `--all-targets` makes clippy read the tests too.

---

LAST TESTED: 2026-12-11, stuck at: none (steps 1–13)
