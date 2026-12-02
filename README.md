# clemios-coding-tasks

Aubin's coding tasks for the Clemios programme, one folder per task.

| Task | Folder | What it is | Language |
|---|---|---|---|
| 4.2 | [section-4/4.2-ocpp-frame-parser](section-4/4.2-ocpp-frame-parser) | Parse OCPP-J frames (CALL, CALLRESULT, CALLERROR, and OCPP 2.1 SEND, CALLRESULTERROR) into Rust types, with named errors and no panics | Rust |

## Check a task (Rust)

```
cd section-4/4.2-ocpp-frame-parser
cargo test
cargo fmt --check
cargo clippy --all-targets -- -D warnings
```

Each task folder has:
- `NOTES.md`: how to test, what each test expects, and why each function borrows or owns;
- the recipe (`recipe-*.md`): every step used to build it, with the real outputs.
