# Section 4.1: Course and environment setup (deliverable)

**Trainee:** Aubin · **Date:** 2026-11-04 ·  Mentor: Mr. Dave.  **Status:** Training / Proposed 

| Deliverable item                          | Where                                                                  |
| ----------------------------------------- | ---------------------------------------------------------------------- |
| Course completion note                    | section 1 below                                                        |
| Recorded toolchain versions               | `ocpp-smoke/evidence/01-toolchain-versions.txt` (summary in section 2) |
| Captured failing and passing check output | `ocpp-smoke/evidence/02…05-*.txt` (summary in section 3)               |
| Clean Cargo crate                         | `ocpp-smoke/` (`rust-toolchain.toml`, `src/lib.rs`, `run-checks.sh`)   |

---

## 1. Course completion note: *The Rust Programming Language* ("the Book")

The starter kit's approved unit list wasn't in the folder. I used the Book chapters that cover **setup, basic types and
ownership**, which is what step 1 describes (time limit: 4 hours).

| Chapter | Topic                                  | Done   | One thing to remember                                                                                                 |
| ------- | -------------------------------------- | ------ | --------------------------------------------------------------------------------------------------------------------- |
| 1.1–1.3 | Installation, Hello World, Hello Cargo | yes(y) | `cargo new / build / run / check`. `Cargo.toml` is the manifest                                                       |
| 2       | Guessing game                          | y      | `match`, `Result` + `expect`, adding a crate dependency                                                               |
| 3.1     | Variables & mutability                 | y      | immutable by default, `mut`, shadowing, `const`                                                                       |
| 3.2     | Data types                             | y      | scalars (`u8`, `i32`, `f64`, `bool`, `char`), tuples, arrays. Integer overflow panics in debug builds                 |
| 3.3–3.5 | Functions, comments, control flow      | y      | expressions vs statements (no `;` = return value), `if` is an expression, `loop/while/for`                            |
| 4.1     | What is ownership                      | y      | each value has **one owner**; when the owner goes out of scope, the value is dropped; assignment **moves** a `String` |
| 4.2     | References & borrowing                 | y      | `&T` = borrow to read (many allowed); `&mut T` = borrow to change (only one at a time)                                |
| 4.3     | Slices                                 | y      | `&str` / `&[T]` = a view into data you don't own (needed again in task 4.2: parse frames without copying)             |

**Why this matters for the Gateway:** the OCPP frame parser in 4.2 receives the raw text of a message. With
**borrowing** (`&str`), it can inspect that text without copying it. With **enums + `Option`/`Result`**, an unknown
MessageTypeId becomes `None`/`Err` instead of a crash. The smoke crate's `message_type_name` is the first step towards that.

**Open question (step 1):**

When a function only needs to read an OCPP frame, should it take `&str` or `String`? And who should own the frame
after the Gateway parses it: the parser, or the struct it returns?

---

## 2. Toolchain versions (step 2)

| Command                  | Output                                          |
| ------------------------ | ----------------------------------------------- |
| `rustc --version`        | `rustc 1.99.1 (58cf8f9c3 2026-10-13)`           |
| `cargo --version`        | `cargo 1.99.1 (5f94df478 2026-08-27)`           |
| `rustfmt --version`      | `rustfmt 1.10.0-stable (58cf8f9c35 2026-10-13)` |
| `cargo clippy --version` | `clippy 0.1.99 (58cf8f9c35 2026-10-13)`         |

`rust-toolchain.toml` pins `channel = "1.99.1"` with the `rustfmt` and `clippy` components.

- 

---

## 3. Quality checks (steps 2–3)

The three checks, run with `./run-checks.sh`:

| Check                                       | What it guards                                                     |
| ------------------------------------------- | ------------------------------------------------------------------ |
| `cargo fmt --check`                         | formatting matches `rustfmt` exactly; fails instead of rewriting   |
| `cargo clippy --all-targets -- -D warnings` | lints in code **and** tests; any warning becomes an error          |
| `cargo test`                                | unit tests (the smoke test plus the tests for `message_type_name`) |

| Evidence file                         | What it shows                                            | Result              |
| ------------------------------------- | -------------------------------------------------------- | ------------------- |
| `evidence/02-checks-pass-initial.txt` | clean crate: all three checks                            | ✅ pass              |
| `evidence/03-fmt-fail.txt`            | deliberate formatting issue → `cargo fmt --check`        | ❌ fails as expected |
| `evidence/04-clippy-fail.txt`         | deliberate Clippy warning → `cargo clippy … -D warnings` | ❌ fails as expected |
| `evidence/05-checks-pass-final.txt`   | both fixed, all three re-run                             | ✅ pass, 0 warnings  |

The deliberate defects, and how each was fixed, are described in section 4.

## 4. Deliberate defects (step 3)

| #   | Defect introduced                                                                      | Check that caught it                                                                          | How it was fixed                                                                    |
| --- | -------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| 1   | Formatting: `2=>Some( "CALL" ),` in `message_type_name`                                | `cargo fmt --check` → prints the diff, **exit 1**                                             | `cargo fmt` (rewrote it as `2 => Some("CALL"),`)                                    |
| 2   | Clippy: a new helper `is_known_message_type` written as `let known = …; return known;` | `cargo clippy … -D warnings` → `clippy::needless_return` raised to an **error**, **exit 101** | return the expression directly: `message_type_name(id).is_some()`, plus a unit test |

Final state: `fmt` ✅, `clippy` ✅ (0 warnings), `test` ✅ **4 passed** (`evidence/05-checks-pass-final.txt`).

**What I learned:** `--check` turns rustfmt into a gate (it reports, it doesn't fix). `-D warnings` turns every Clippy
warning into a build error, so CI can't merge "just a warning". `--all-targets` lints the test code too.

**Note on the toolchain pin:** pinning `channel = "1.99.1"` made rustup **auto-install** a toolchain named `1.99.1`, even
though the same compiler was already installed as `stable` (see the first lines of `evidence/01-toolchain-versions.txt`).
That's the point of pinning: every machine and the CI get exactly this version, not whatever "stable" means on that day.

## 5. Reproduce

```bash
cd ocpp-smoke
./run-checks.sh          # runs the three checks, prints each exit code
```
