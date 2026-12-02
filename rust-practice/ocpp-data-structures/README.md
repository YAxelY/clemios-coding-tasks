# ocpp-data-structures

Rust variables and data structures (The Rust Programming Language, ch. 3, 5, 6, 8), with OCPP as the example domain.
It's the code behind Part 2 ("Rust from zero") of `presentations/2026-11-05_ocpp-versions_rust-data-structures/`.

```bash
cargo run --example 01_hello                # one small program per slide: 01_hello … 14_hashmap
cargo run                                   # guided tour: 6 concepts, printed one by one
cargo test                                  # 4 unit tests
cargo fmt --check && cargo clippy --all-targets -- -D warnings
```

| Concept | Where | OCPP example |
|---|---|---|
| `let`, `mut`, `const`, shadowing | `main.rs` §1 | heartbeat interval, `MAX_MESSAGE_ID_LEN = 36` |
| Scalar types | `main.rs` §2 | MessageTypeId as `u8`, energy as `f64` |
| Tuple, array | `main.rs` §3 | (status, retry interval), offered subprotocols |
| `struct`, `Option<T>` | `lib.rs` | `BootNotificationRequest`, `ChargingStation` |
| `enum`, `match` | `lib.rs` | `RegistrationStatus`, `MessageType`, `Frame` |
| `Vec`, `HashMap` | `lib.rs` | connectors, the CSMS station registry |

## Examples, one per slide (for a newcomer)

| Example | Idea |
|---|---|
| `01_hello` | a first program: `fn main`, `println!` |
| `02_variable` | `let`: a named box for a value |
| `03_mut` | immutable by default, `mut` to change |
| `04_const_shadowing` | `const`, and `let` again with the same name |
| `05_types` | every value has a type; guessed or written |
| `06_integers` | `i8`/`u8`/`u32`/`usize`: sizes and ranges |
| `07_other_scalars` | `f64`, `bool`, `char`, arithmetic |
| `08_tuple` | a few values grouped, `.0` `.1` |
| `09_array` | fixed row of the same type, `[0]` first |
| `10_struct` | own type with named fields |
| `11_enum_match` | one value out of a list, `match` every case |
| `12_option` | `Some(value)` or `None` |
| `13_vec` | a list that grows with `push` |
| `14_hashmap` | look a value up by its key |

Payloads are kept as raw JSON text on purpose: typed payloads with serde come in task 4.3.
