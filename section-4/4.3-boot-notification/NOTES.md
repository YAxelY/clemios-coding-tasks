# NOTES: BootNotification with serde and thiserror (task 4.3)

## How to test

Code: https://github.com/YAxelY/clemios-coding-tasks/tree/main/section-4/4.3-boot-notification

```
git clone https://github.com/YAxelY/clemios-coding-tasks.git
cd clemios-coding-tasks/section-4/4.3-boot-notification
cargo test
cargo fmt --check
cargo clippy --all-targets -- -D warnings
cargo run -- fixtures/valid_boot.json
cargo run -- fixtures/missing_model.json
```

Expected: `7 passed`, `2 passed`, `5 passed`, `5 passed` (19 tests, 0 failed); fmt and Clippy print no warning; the two runs print the output recorded below.

Data: OCPP 2.1 `BootNotificationRequest` (same fields and 9 reasons as 2.0.1). All fixture data is synthetic.

How it was built, step by step: [recipe-boot-notification-4.3.md](recipe-boot-notification-4.3.md).

## Which error each fixture triggers

| Fixture | What's in it | Result | Test |
|---|---|---|---|
| `valid_boot.json` | every field, `reason: PowerUp` | `Ok(BootNotificationRequest)` | `valid_boot_is_typed` |
| `malformed_json.json` | closing `}]` missing | `Framing(InvalidJson)` | `malformed_json_is_framing` |
| `not_an_array.json` | the payload alone, no `[2, id, action, …]` | `Framing(NotAnArray)` | `not_an_array_is_framing` |
| `missing_model.json` | `chargingStation` without `model` | `Deserialization` (``missing field `model` ``) | `missing_model_is_deserialization` |
| `wrong_type.json` | `"model": 22` (a number) | `Deserialization` (``invalid type: integer `22` ``) | `wrong_type_is_deserialization` |
| `unknown_reason.json` | `"reason": "Rebooted"` | `Deserialization` (``unknown variant `Rebooted` ``) | `unknown_reason_is_deserialization` |
| `reset_call.json` | a good CALL with action `Reset` | `UnsupportedAction("Reset")` | `other_action_is_unsupported` |

## `cargo run` output

```
$ cargo run -- fixtures/valid_boot.json
AubinCharge AC-22 booted: PowerUp
```

```
$ cargo run -- fixtures/missing_model.json
Error: fixtures/missing_model.json is not a valid BootNotification

Caused by:
    0: invalid BootNotification payload
    1: missing field `model`
```

## Why `anyhow` only in `main.rs`

- The library returns `OcppError` (`thiserror`): the Gateway can `match` each variant and pick its OCPP reply.
- `main.rs` returns `anyhow::Result`: its reader is a person, who needs one readable chain, not a type to match.
