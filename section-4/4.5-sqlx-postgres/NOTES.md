# NOTES: Training PostgreSQL workflow with sqlx (task 4.5)

## How to test

Code: https://github.com/YAxelY/clemios-coding-tasks/tree/main/section-4/4.5-sqlx-postgres

Needs Docker and sqlx-cli 0.9.1 (same version as the sqlx library):

```
cargo install sqlx-cli --version 0.9.1 --locked --no-default-features --features postgres
git clone https://github.com/YAxelY/clemios-coding-tasks.git
cd clemios-coding-tasks/section-4/4.5-sqlx-postgres
cp .env.example .env              # then choose your own password in .env
docker compose up -d              # PostgreSQL 17 on localhost:5433
set -a; source .env; set +a       # DATABASE_URL for sqlx-cli and the tests
sqlx migrate run
cargo test
cargo fmt --check
cargo clippy --all-targets -- -D warnings
docker compose down
```

Expected: `9 passed; 0 failed` in total; fmt prints nothing and Clippy gives no warning.

Port 5433 because another PostgreSQL already uses 5432 on the training machine; change it in `compose.yaml` and `.env` if needed.

How it was built, step by step: [recipe-sqlx-postgres-4.5.md](recipe-sqlx-postgres-4.5.md).

## Configuration: no credentials in the code

| File | Committed | Holds |
|---|---|---|
| `.env.example` | yes | the configuration template: variable names and a fake password |
| `.env` | **no** (`.gitignore`) | the real password and `DATABASE_URL` |
| `compose.yaml` | yes | `${POSTGRES_USER}`, `${POSTGRES_PASSWORD}`, `${POSTGRES_DB}`, read from `.env` |
| `src/config.rs` | yes | `database_url()` reads `DATABASE_URL` from the environment |

The only database address in the code is the unreachable one used by a test, `postgres://127.0.0.1:1/nowhere` (no user, no password).

## Reversible migration

`migrations/20261216125900_create_training_readings.{up,down}.sql`: the up file creates `training_readings` (`id`, `station_ref`, `message_id UNIQUE`, `energy_wh`); the down file drops it.

Recorded output ([evidence/migrations.txt](evidence/migrations.txt)):

```
== sqlx migrate run
Applied 20261216125900/migrate create training readings (9.586207ms)
== sqlx migrate revert
Applied 20261216125900/revert create training readings (7.349058ms)
== sqlx migrate run
Applied 20261216125900/migrate create training readings (3.959343ms)
== sqlx migrate info
20261216125900/installed create training readings
```

## Module layout

| File | Role |
|---|---|
| `src/config.rs` | reads `DATABASE_URL` |
| `src/error.rs` | `DbError` and the mapping from `sqlx::Error` |
| `src/repo.rs` | `Reading` struct; `connect`, `insert_reading`, `find_reading`, `insert_pair` (the transaction) |
| `src/main.rs` | training binary: the only place that uses `anyhow` |

Station references are opaque (`st_9f2c4e1a`, standing for a keyed HMAC); no raw station identifier appears anywhere. All data is synthetic.

## The three errors (`DbError`)

| Variant | Comes from (`sqlx::Error`) | Meaning |
|---|---|---|
| `Connection` | `Io`, `PoolTimedOut`, `PoolClosed` | the database can't be reached |
| `Duplicate { constraint }` | `Database` with `is_unique_violation()` | a `UNIQUE` rule refused the row; keeps the rule's name |
| `Query` | anything else (e.g. `RowNotFound`) | any other database error |

## The four integration tests the task asks for

Each `#[sqlx::test]` runs in a new, empty test database with the migrations applied, so tests never see each other's rows.

| Task requirement | Test | What it asserts |
|---|---|---|
| committed transaction | `both_writes_are_committed` (`tests/transaction.rs`) | after `insert_pair` with `msg-001` and `msg-002`, both rows are found |
| second write fails, first rolled back | `second_write_fails_so_first_is_rolled_back` (`tests/transaction.rs`) | `insert_pair` with `msg-001` twice gives `Duplicate`, and `count(*)` is `0` |
| duplicate-key insert | `same_message_id_twice_is_a_duplicate` (`tests/errors.rs`) | the second insert gives `Duplicate { constraint: "training_readings_message_id_key" }` |
| unreachable database | `unreachable_database_is_a_connection_error` (`tests/errors.rs`) | `connect("postgres://127.0.0.1:1/nowhere")` gives `Connection` (after a 2-second timeout) |

Five more tests: `pool_timeout_is_a_connection_error`, `row_not_found_is_a_query_error` (mapping, no database), `connects_with_database_url`, `insert_then_find`, `find_unknown_gives_none`. Full output: [evidence/tests.txt](evidence/tests.txt).

## Persistence boundary: Gateway-local inbound log vs Core SQL

The PostgreSQL in this task is a training database, only to practise sqlx.
In the project CSMS it is neither the Gateway's inbound log nor the Core's
database.

In the project CSMS, the Python Core owns the canonical PostgreSQL data: it
applies the business rules, and it is the only part allowed to write SQL.
The Rust Gateway faces the charging stations, so it is the most exposed
part; it holds no SQL credentials, so a compromised Gateway can't read or
change the canonical data. Instead, the Gateway first writes each protected
record (opaque station reference, never a raw identifier) to its own
durable inbound log, so nothing is lost if RabbitMQ or the Core is down,
and then hands the normalized message to RabbitMQ for the Core.
