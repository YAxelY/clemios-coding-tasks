# clemios-coding-tasks

Aubin's coding work for the Clemios programme.

## Tasks

| Task | Folder | What it is | Language |
|---|---|---|---|
| 4.1 | [section-4/4.1-ocpp-smoke](section-4/4.1-ocpp-smoke) | Rust toolchain set up; a first crate that passes `fmt`, Clippy and tests, with before/after evidence | Rust |
| 4.2 | [section-4/4.2-ocpp-frame-parser](section-4/4.2-ocpp-frame-parser) | Parse OCPP-J frames (CALL, CALLRESULT, CALLERROR, and OCPP 2.1 SEND, CALLRESULTERROR) into Rust types, with named errors and no panics | Rust |
| 4.3 | [section-4/4.3-boot-notification](section-4/4.3-boot-notification) | Turn an OCPP 2.1 BootNotification into typed Rust structs (serde); three named library errors with `thiserror`; `anyhow` only in `main.rs` | Rust |
| 4.4 | [section-4/4.4-schema-validation](section-4/4.4-schema-validation) | Check OCPP 2.1 HeartbeatRequest and StatusNotificationRequest payloads against the official JSON schemas before serde; errors keep the keyword, path and property | Rust |
| 4.5 | [section-4/4.5-sqlx-postgres](section-4/4.5-sqlx-postgres) | Training PostgreSQL (Docker) with sqlx: reversible migration, repository module, one transaction, `thiserror` errors (connection, query, duplicate key), 4 integration tests, and the Gateway-log vs Core-SQL boundary note | Rust |

Each task folder has:
- `NOTES.md`: how to test, what each test expects, and design choices;
- the recipe (`recipe-*.md`): every step used to build it, with the real outputs.

Check a Rust task:

```
cd section-4/4.2-ocpp-frame-parser
cargo test
cargo fmt --check
cargo clippy --all-targets -- -D warnings
```

## Playground

[playground/ocpp-playground](playground/ocpp-playground): a mini CSMS, simulated charging stations and a live dashboard for OCPP 1.6, 2.0.1 and 2.1 (Python). Used for the use-case lessons and demo videos.

```
cd playground/ocpp-playground
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m playground        # CSMS on :9000, dashboard on http://localhost:8000
python -m unittest          # 137 tests
```

## Rust practice

| Folder | What it is |
|---|---|
| [rust-practice/ocpp-data-structures](rust-practice/ocpp-data-structures) | The Rust Programming Language ch. 3, 5, 6, 8 with OCPP examples: 14 small example programs + tests |
| [rust-practice/book-exercises](rust-practice/book-exercises) | First exercises from the book: hello world, guessing game, variables |
