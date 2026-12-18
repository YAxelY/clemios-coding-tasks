# RECIPE: A training PostgreSQL workflow with sqlx (task 4.5)

*Your way to save knowledge (k-process or k-unit)*

## GOAL

Use sqlx with a training PostgreSQL database in Docker: a migration that can
be applied and undone, a module that inserts and reads a synthetic record, one
transaction, and clear errors. Then explain why, in the real CSMS, the Rust
Gateway does **not** write to PostgreSQL: the Python Core owns it, and the
Gateway writes to its own local inbound log before RabbitMQ.

## CHECK (whole process)

- [x] The migration applies, rolls back and applies again; the output is recorded
- [x] No credentials in the code, no raw station identifiers anywhere
- [x] 4 integration tests pass: committed transaction, rolled-back transaction, duplicate key, unreachable database
- [x] cargo fmt --check, cargo clippy --all-targets -- -D warnings and cargo test pass; container stopped
- [x] The boundary note (Gateway-local log vs Core SQL) is written

**Plan** (proposed; change it as you like; each step = at most 2 tests):

- [x] Step 1: New crate with its 5 libraries
- [x] Step 2: PostgreSQL in Docker: compose.yaml, .env template, start it
- [x] Step 3: Install sqlx-cli; write the first migration (up and down)
- [x] Step 4: Run, revert, run the migration; record the output
- [x] Step 5: Config: read DATABASE_URL and connect (no credentials in code)
- [x] Step 6: Error type: connection, query, duplicate key (thiserror)
- [x] Step 7: Module: struct, insert and read a training record (opaque station reference)
- [x] Step 8: Tests: duplicate key, unreachable database
- [x] Step 9: Code: one transaction with two writes
- [x] Step 10: Tests: committed transaction, second write fails and the first is rolled back
- [x] Step 11: main.rs with anyhow
- [x] Step 12: Run the checks, stop the container
- [x] Step 13: Note: Gateway-local inbound log vs Core canonical SQL

## PREREQUISITES

- **Can do (processes):** task 4.3 and 4.4 (modules, thiserror, tests, anyhow in main); start a container with Docker
- **Know (pure facts):** a SQL table has rows and columns; a **migration** is a SQL file that changes the database structure, with an "up" part and a "down" part that undoes it

## STEPS

---

### Step 1: New crate with its 5 libraries

**1.1** From `sub-5_sqlx-postgres-training/my-section/`, run:

```bash
cargo new sqlx-training --lib
cd sqlx-training
cargo add sqlx --features runtime-tokio,postgres
cargo add tokio --features macros,rt-multi-thread
cargo add serde --features derive
cargo add thiserror anyhow
```

**check:** `Cargo.toml` ends with (patch numbers may be newer):

```toml
[dependencies]
anyhow = "1.0.105"
serde = { version = "1.0.230", features = ["derive"] }
sqlx = { version = "0.9.1", features = ["runtime-tokio", "postgres"] }
thiserror = "2.0.21"
tokio = { version = "1.54.2", features = ["macros", "rt-multi-thread"] }
```

**why:** these are the libraries the task asks for (sqlx, serde, thiserror,
anyhow), plus tokio, which sqlx needs to run.

**explanation:**
- `sqlx` talks to the database. `postgres` = which database;
  `runtime-tokio` = sqlx waits for the database with tokio.
- `tokio` runs `async` code. `macros` gives `#[tokio::main]` and
  `#[tokio::test]`; `rt-multi-thread` is the engine behind them.
- `serde`, `thiserror`, `anyhow`: as in tasks 4.3 and 4.4.
- If a download fails with "transfer too slow", run the same `cargo add`
  again.

---

### Step 2: PostgreSQL in Docker: compose.yaml, .env template, start it

**2.1** In `sqlx-training/` (next to `Cargo.toml`), create `compose.yaml`:

```yaml
services:
  db:
    image: postgres:17
    environment:
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: ${POSTGRES_DB}
    ports:
      - "5433:5432"
```

**2.2** Create `.env.example` (the configuration template):

```text
# Copy this file to .env and choose your own password.
# .env is never committed (see .gitignore).
POSTGRES_USER=training
POSTGRES_PASSWORD=change-me
POSTGRES_DB=sqlx_training
DATABASE_URL=postgres://training:change-me@localhost:5433/sqlx_training
```

**2.3** Make your own `.env` from it, and tell git to ignore it:

```bash
cp .env.example .env
echo ".env" >> .gitignore
git status --short
```

**check:** `.env` is **not** in the list:

```text
?? .env.example
?? .gitignore
?? Cargo.lock
?? Cargo.toml
?? compose.yaml
?? src/
```

**2.4** Start PostgreSQL and ask it its database name:

```bash
docker compose up -d
docker compose ps
docker compose exec db psql -U training -d sqlx_training -c "SELECT current_database();"
```

**check:** the container is `Up` on port 5433, and PostgreSQL answers:

```text
NAME                 IMAGE         …   STATUS         PORTS
sqlx-training-db-1   postgres:17   …   Up 4 seconds   0.0.0.0:5433->5432/tcp, …
 current_database
------------------
 sqlx_training
(1 row)
```

**error:** if `psql` says this, PostgreSQL is still starting (the container
is up, the database inside isn't ready yet). Wait 3 seconds and run the
`psql` line again:

```text
psql: error: connection to server on socket "/var/run/postgresql/.s.PGSQL.5432" failed: No such file or directory
        Is the server running locally and accepting connections on that socket?
```

Leave it running for the next steps.

**why:** the task needs a training database you can start and throw away,
with the password kept out of the code.

**explanation:**
- `compose.yaml` describes one container, `db`, made from the official
  `postgres:17` image.
- `${POSTGRES_USER}` etc. are read from `.env`, which Docker Compose loads by
  itself. So the password is only in `.env`, and `.env` is never committed.
- `.env.example` is the template you commit: same names, a fake password.
- `"5433:5432"`: PostgreSQL listens on 5432 inside the container. Port 5432
  is already taken on this machine (another PostgreSQL), so the outside port
  is 5433.
- `DATABASE_URL` is the address sqlx will use: user, password, host, port,
  database.
- `-d` runs the container in the background. `docker compose exec db psql …`
  runs the PostgreSQL client inside the container.

---

### Step 3: Install sqlx-cli; write the first migration (up and down)

**3.1** Install sqlx-cli, the same version as the sqlx library, with
PostgreSQL only (it compiles for about 2 minutes):

```bash
cargo install sqlx-cli --version 0.9.1 --locked \
  --no-default-features --features postgres
sqlx --version
```

**check:**

```text
sqlx-cli 0.9.1
```

**3.2** In `sqlx-training/`, create a migration that can be undone:

```bash
sqlx migrate add -r create_training_readings
```

**check:** two new empty files (your number is the date and time, so it will
differ):

```text
Creating migrations/20261216123736_create_training_readings.up.sql
Creating migrations/20261216123736_create_training_readings.down.sql
```

**3.3** Replace everything in the `.up.sql` file with:

```sql
-- Training table (task 4.5): one synthetic meter reading per row.
-- station_ref is an opaque reference (keyed HMAC), never a raw station id.
CREATE TABLE training_readings (
    id          BIGSERIAL PRIMARY KEY,
    station_ref TEXT   NOT NULL,
    message_id  TEXT   NOT NULL UNIQUE,
    energy_wh   BIGINT NOT NULL
);
```

**3.4** Replace everything in the `.down.sql` file with:

```sql
-- Undo the up migration: remove the training table.
DROP TABLE training_readings;
```

**3.5** Ask sqlx which migrations the database has:

```bash
sqlx migrate info
```

**check:** yours is waiting, not applied yet:

```text
20261216123736/pending create training readings
```

**why:** the task wants one migration that can be applied **and** undone.
"up" builds the table, "down" removes it.

**explanation:**
- `-r` = reversible: sqlx makes an `.up.sql` and a `.down.sql` file instead
  of one file.
- `sqlx migrate info` found the database by itself: it reads `DATABASE_URL`
  from your `.env`.
- `BIGSERIAL PRIMARY KEY`: PostgreSQL gives each row a number, 1, 2, 3, …
- `NOT NULL`: the column must have a value.
- `message_id … UNIQUE`: two rows can't have the same `message_id`;
  PostgreSQL refuses the second one.
- `station_ref`: the station is never stored by its real name, only by an
  opaque reference (made with a keyed HMAC), as the task requires.
- `--locked` installs with the exact library versions sqlx-cli was released
  with.

---

### Step 4: Run, revert, run the migration; record the output

**4.1** In `sqlx-training/`, apply the migration, then list the tables:

```bash
sqlx migrate run
docker compose exec db psql -U training -d sqlx_training -c '\dt'
```

**check:** (your number and times differ)

```text
Applied 20261216123736/migrate create training readings (18.240129ms)
               List of relations
 Schema |       Name        | Type  |  Owner
--------+-------------------+-------+----------
 public | _sqlx_migrations  | table | training
 public | training_readings | table | training
(2 rows)
```

**4.2** Undo it, then list the tables again:

```bash
sqlx migrate revert
docker compose exec db psql -U training -d sqlx_training -c '\dt'
```

**check:** `training_readings` is gone:

```text
Applied 20261216123736/revert create training readings (20.588915ms)
              List of relations
 Schema |       Name       | Type  |  Owner
--------+------------------+-------+----------
 public | _sqlx_migrations | table | training
(1 row)
```

**4.3** Record the proof: run, revert, run again, and save everything in a
file:

```bash
mkdir -p evidence
{
  echo "== sqlx migrate run";    sqlx migrate run
  echo "== sqlx migrate revert"; sqlx migrate revert
  echo "== sqlx migrate run";    sqlx migrate run
  echo "== sqlx migrate info";   sqlx migrate info
} 2>&1 | tee evidence/migrations.txt
```

**check:** the same lines on screen and in `evidence/migrations.txt`; the
last one says `installed`:

```text
== sqlx migrate run
Applied 20261216123736/migrate create training readings (18.240129ms)
== sqlx migrate revert
Applied 20261216123736/revert create training readings (8.571541ms)
== sqlx migrate run
Applied 20261216123736/migrate create training readings (6.075447ms)
== sqlx migrate info
20261216123736/installed create training readings
```

**why:** the task asks for proof that the migration can be applied, undone
and applied again. `evidence/migrations.txt` is that proof.

**explanation:**
- `sqlx migrate run` runs every `pending` `.up.sql` file.
- `sqlx migrate revert` runs the `.down.sql` file of the last applied
  migration.
- `_sqlx_migrations` is the table where sqlx-cli writes down which
  migrations are applied. It stays after a revert; only its row for your
  migration is removed.
- `'\dt'` asks `psql` to list the tables.
- `{ … }` groups the commands so their output goes to one place. `2>&1`
  also sends the error messages there. `tee` shows the output **and** writes
  it to the file.

---

### Step 5: Config: read DATABASE_URL and connect (no credentials in code)

**5.1** Replace everything in `src/lib.rs` with:

```rust
pub mod config;
```

**5.2** Create `src/config.rs`:

```rust
//! Configuration: read from the environment, never written in the code.

use std::env;

/// The database address, from the DATABASE_URL environment variable.
pub fn database_url() -> Result<String, env::VarError> {
    env::var("DATABASE_URL")
}
```

**5.3** Create the folder `tests/` (next to `src/`) and the file
`tests/connect.rs`:

```rust
use sqlx::PgPool;
use sqlx_training::config;

#[tokio::test]
async fn connects_with_database_url() {
    let url = config::database_url().expect("DATABASE_URL is not set");
    let pool = PgPool::connect(&url).await.expect("cannot connect");

    let one: i32 = sqlx::query_scalar("SELECT 1")
        .fetch_one(&pool)
        .await
        .expect("query failed");
    assert_eq!(one, 1);
}
```

Run `cargo test` (the first build compiles sqlx: about 1 minute).

**check:** it fails, because this terminal doesn't know `DATABASE_URL` yet:

```text
test connects_with_database_url ... FAILED
…
thread 'connects_with_database_url' (…) panicked at tests/connect.rs:6:38:
DATABASE_URL is not set: NotPresent
```

**5.4** Load `.env` into this terminal, then test again:

```bash
set -a; source .env; set +a
cargo test
```

**check:**

```text
     Running tests/connect.rs (…)
test connects_with_database_url ... ok
test result: ok. 1 passed; 0 failed; …
```

**why:** the program must find the database without the password being
written in the code. It reads the address from the environment, and the
environment gets it from `.env`.

**explanation:**
- `env::var("DATABASE_URL")` reads a variable of the terminal the program
  runs in. It gives `Err(NotPresent)` if the variable isn't there, as in 5.3.
- `source .env` reads `.env` into the terminal. `set -a` … `set +a` makes
  every variable it reads visible to the programs you start (`cargo test`).
  Do it again in every new terminal.
- `tests/connect.rs` is an **integration test**: it uses your crate from
  outside, like another program would (`use sqlx_training::config`).
- `#[tokio::test]` is `#[test]` for `async` code. `.await` waits for the
  database's answer.
- `PgPool::connect` opens a **pool**: a few connections to PostgreSQL that
  your code shares.
- `query_scalar("SELECT 1")` asks PostgreSQL for one value. Getting `1`
  back proves the connection works.
- `expect` is fine in a test: a panic is how a test fails.

---

### Step 6: Error type: connection, query, duplicate key (thiserror)

**6.1** Add one line to `src/lib.rs`, so it reads:

```rust
pub mod config;
pub mod error;
```

**6.2** Create `src/error.rs`:

```rust
//! The errors of this crate: every sqlx error becomes one of these 3.

use thiserror::Error;

#[derive(Debug, Error)]
pub enum DbError {
    #[error("cannot reach the database: {0}")]
    Connection(sqlx::Error),

    #[error("duplicate key, constraint {constraint}")]
    Duplicate { constraint: String },

    #[error("query failed: {0}")]
    Query(sqlx::Error),
}

impl From<sqlx::Error> for DbError {
    fn from(err: sqlx::Error) -> Self {
        match err {
            sqlx::Error::Io(_) | sqlx::Error::PoolTimedOut | sqlx::Error::PoolClosed => {
                DbError::Connection(err)
            }
            sqlx::Error::Database(ref db_err) if db_err.is_unique_violation() => {
                DbError::Duplicate {
                    constraint: db_err.constraint().unwrap_or("unknown").to_string(),
                }
            }
            _ => DbError::Query(err),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pool_timeout_is_a_connection_error() {
        let err = DbError::from(sqlx::Error::PoolTimedOut);
        assert!(matches!(err, DbError::Connection(_)));
    }

    #[test]
    fn row_not_found_is_a_query_error() {
        let err = DbError::from(sqlx::Error::RowNotFound);
        assert!(matches!(err, DbError::Query(_)));
    }
}
```

Run `cargo test` (in a new terminal, first `set -a; source .env; set +a`).

**check:** 2 new tests pass, and Step 5's test still passes:

```text
test error::tests::pool_timeout_is_a_connection_error ... ok
test error::tests::row_not_found_is_a_query_error ... ok
test result: ok. 2 passed; 0 failed; …
test connects_with_database_url ... ok
test result: ok. 1 passed; 0 failed; …
```

**why:** the task wants 3 explicit kinds of database error in the library,
so the code that calls it can react to each kind (retry, refuse a duplicate,
report a bug).

**explanation:**
- sqlx has one big error type, `sqlx::Error`, with many variants. `DbError`
  sorts them into the 3 kinds the task names.
- `Connection`: the database can't be reached. `Io` = the network failed;
  `PoolTimedOut` = no connection came in time; `PoolClosed` = the pool was
  shut down.
- `Duplicate`: PostgreSQL refused a row because of a `UNIQUE` rule.
  `is_unique_violation()` checks that; `constraint()` gives the rule's name.
- `Query`: every other error (`_`), for example `RowNotFound`.
- `ref db_err` looks inside `err` without moving it out, so `err` can still
  be used in the last arm.
- `impl From<sqlx::Error> for DbError` lets `?` do the conversion by itself,
  as in task 4.3.
- The 2 tests build a `sqlx::Error` by hand, so they don't need the database.

---

### Step 7: Module: struct, insert and read a training record (opaque station reference)

**7.1** Add one line to `src/lib.rs`, so it reads:

```rust
pub mod config;
pub mod error;
pub mod repo;
```

**7.2** Create `src/repo.rs`:

```rust
//! Repository: the only place that writes SQL for training_readings.

use sqlx::PgPool;

use crate::error::DbError;

/// One synthetic meter reading, as stored in the table.
#[derive(Debug, PartialEq, sqlx::FromRow)]
pub struct Reading {
    pub station_ref: String,
    pub message_id: String,
    pub energy_wh: i64,
}

/// Insert one reading; returns the id PostgreSQL gave it.
pub async fn insert_reading(pool: &PgPool, reading: &Reading) -> Result<i64, DbError> {
    let id = sqlx::query_scalar(
        "INSERT INTO training_readings (station_ref, message_id, energy_wh)
         VALUES ($1, $2, $3)
         RETURNING id",
    )
    .bind(&reading.station_ref)
    .bind(&reading.message_id)
    .bind(reading.energy_wh)
    .fetch_one(pool)
    .await?;
    Ok(id)
}

/// Find a reading by its message id; `None` if there is no such row.
pub async fn find_reading(pool: &PgPool, message_id: &str) -> Result<Option<Reading>, DbError> {
    let reading = sqlx::query_as(
        "SELECT station_ref, message_id, energy_wh
         FROM training_readings
         WHERE message_id = $1",
    )
    .bind(message_id)
    .fetch_optional(pool)
    .await?;
    Ok(reading)
}
```

**7.3** Create `tests/repo.rs`:

```rust
use sqlx::PgPool;
use sqlx_training::repo::{self, Reading};

fn sample() -> Reading {
    Reading {
        station_ref: "st_9f2c4e1a".to_string(),
        message_id: "msg-001".to_string(),
        energy_wh: 12400,
    }
}

#[sqlx::test]
async fn insert_then_find(pool: PgPool) {
    let id = repo::insert_reading(&pool, &sample()).await.unwrap();
    assert!(id > 0);

    let found = repo::find_reading(&pool, "msg-001").await.unwrap();
    assert_eq!(found, Some(sample()));
}

#[sqlx::test]
async fn find_unknown_gives_none(pool: PgPool) {
    let found = repo::find_reading(&pool, "msg-404").await.unwrap();
    assert_eq!(found, None);
}
```

Run `cargo test`.

**check:** the 2 new tests pass (the other 3 still pass too):

```text
test find_unknown_gives_none ... ok
test insert_then_find ... ok
test result: ok. 2 passed; 0 failed; …
```

Run `cargo test` a second time.

**check:** it passes again, with no duplicate-key error, although
`insert_then_find` inserts `msg-001` each time.

**why:** the task wants the database code in one dedicated module, with a
struct for the record and functions to insert and read it.

**explanation:**
- `Reading` is the Rust side of one row. `sqlx::FromRow` lets sqlx fill it
  from a row: each column goes into the field with the same name.
- `$1, $2, $3` are placeholders. `.bind(…)` gives their values, in order.
  sqlx sends the values apart from the SQL text, so a value can never change
  the SQL.
- `RETURNING id` makes the `INSERT` give back the id PostgreSQL chose;
  `query_scalar` reads that one value.
- `query_as` turns each row into a `Reading`. `fetch_optional` gives
  `Some(reading)` or `None` if no row matches.
- `?` turns a `sqlx::Error` into your `DbError` (the `From` from Step 6).
- `"st_9f2c4e1a"` stands for an opaque reference: in a real system it would
  be a keyed HMAC of the station id. The real station id is never stored.
- `#[sqlx::test]` creates a **new, empty test database** for each test, runs
  your migrations in it, and passes its `pool` to the test. That's why the
  second run doesn't hit a duplicate: every run starts from an empty table.
  It finds PostgreSQL through `DATABASE_URL`.
- `.unwrap()` is fine in a test: a panic is how a test fails.

---

### Step 8: Tests: duplicate key, unreachable database

**8.1** In `src/repo.rs`, replace the `use` lines at the top with these, and
add the `connect` function under them:

```rust
use std::time::Duration;

use sqlx::PgPool;
use sqlx::postgres::PgPoolOptions;

use crate::error::DbError;

/// Open a pool to the database; gives up after 2 seconds.
pub async fn connect(url: &str) -> Result<PgPool, DbError> {
    let pool = PgPoolOptions::new()
        .acquire_timeout(Duration::from_secs(2))
        .connect(url)
        .await?;
    Ok(pool)
}
```

**8.2** Create `tests/errors.rs`:

```rust
use sqlx::PgPool;
use sqlx_training::error::DbError;
use sqlx_training::repo::{self, Reading};

fn sample() -> Reading {
    Reading {
        station_ref: "st_9f2c4e1a".to_string(),
        message_id: "msg-001".to_string(),
        energy_wh: 12400,
    }
}

#[sqlx::test]
async fn same_message_id_twice_is_a_duplicate(pool: PgPool) {
    repo::insert_reading(&pool, &sample()).await.unwrap();

    let err = repo::insert_reading(&pool, &sample()).await.unwrap_err();
    match err {
        DbError::Duplicate { constraint } => {
            assert_eq!(constraint, "training_readings_message_id_key")
        }
        other => panic!("expected Duplicate, got {other:?}"),
    }
}

#[tokio::test]
async fn unreachable_database_is_a_connection_error() {
    let err = repo::connect("postgres://127.0.0.1:1/nowhere")
        .await
        .unwrap_err();
    assert!(matches!(err, DbError::Connection(_)));
}
```

Run `cargo test --test errors`.

**check:** (the second test takes 2 seconds: it waits, then gives up)

```text
     Running tests/errors.rs (…)
test same_message_id_twice_is_a_duplicate ... ok
test unreachable_database_is_a_connection_error ... ok
test result: ok. 2 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 2.00s
```

**why:** these are 2 of the 4 integration tests the task asks for. They prove
that a real duplicate and a real unreachable database end up in the right
`DbError` variant.

**explanation:**
- `connect` uses `PgPoolOptions` to choose how long to wait for a
  connection: 2 seconds instead of the default 30. When the time runs out,
  sqlx gives `PoolTimedOut`, which Step 6 turns into `DbError::Connection`.
- `127.0.0.1:1`: port 1 on your own machine, where no database listens. The
  URL has no user or password, so no credentials are in the code.
- The first test inserts `msg-001` twice. PostgreSQL refuses the second row
  because of `UNIQUE`, and Step 6 turns that into `DbError::Duplicate`.
- `training_readings_message_id_key` is the name PostgreSQL gave the
  `UNIQUE` rule: table name, column name, `key`.
- `.unwrap_err()` is the opposite of `.unwrap()`: it gives the error, and
  panics if there was none.
- `--test errors` runs only `tests/errors.rs`.

---

### Step 9: Code: one transaction with two writes

**9.1** At the end of `src/repo.rs`, add:

```rust
/// Insert two readings in one transaction: both are saved, or none.
pub async fn insert_pair(pool: &PgPool, first: &Reading, second: &Reading) -> Result<(), DbError> {
    let mut tx = pool.begin().await?;

    for reading in [first, second] {
        sqlx::query(
            "INSERT INTO training_readings (station_ref, message_id, energy_wh)
             VALUES ($1, $2, $3)",
        )
        .bind(&reading.station_ref)
        .bind(&reading.message_id)
        .bind(reading.energy_wh)
        .execute(&mut *tx)
        .await?;
    }

    tx.commit().await?;
    Ok(())
}
```

Run:

```bash
cargo clippy --all-targets -- -D warnings
```

**check:** no warning, no error:

```text
    Checking sqlx-training v0.1.0 (…)
    Finished `dev` profile [unoptimized + debuginfo] target(s) in 0.44s
```

**why:** the task wants one write of several steps that is **atomic**: all
steps are saved, or none of them.

**explanation:**
- `pool.begin()` starts a **transaction** on one connection. Everything
  sent through `tx` is kept aside until `commit`.
- `.execute(&mut *tx)` runs the `INSERT` inside the transaction. `*tx`
  reaches the connection inside `tx`; `&mut` lends it to `execute`.
- `tx.commit()` saves both rows at once.
- If the second `INSERT` fails, `?` returns the error at once and `commit`
  is never reached. `tx` is then dropped, and sqlx **rolls back**: the first
  row is undone too.
- `query` (not `query_scalar`) because this `INSERT` gives nothing back;
  `execute` just runs it.
- `for reading in [first, second]` runs the same `INSERT` for each reading.

---

### Step 10: Tests: committed transaction, second write fails and the first is rolled back

**10.1** If the computer was restarted since Step 2, the container is
stopped. In `sqlx-training/`, start it again and load `.env`:

```bash
docker compose up -d
set -a; source .env; set +a
```

**error:** without this, the database tests wait 30 seconds and fail:
`test connects_with_database_url ... FAILED`.

**10.2** Create `tests/transaction.rs`:

```rust
use sqlx::PgPool;
use sqlx_training::error::DbError;
use sqlx_training::repo::{self, Reading};

fn reading(message_id: &str) -> Reading {
    Reading {
        station_ref: "st_9f2c4e1a".to_string(),
        message_id: message_id.to_string(),
        energy_wh: 12400,
    }
}

#[sqlx::test]
async fn both_writes_are_committed(pool: PgPool) {
    repo::insert_pair(&pool, &reading("msg-001"), &reading("msg-002"))
        .await
        .unwrap();

    let first = repo::find_reading(&pool, "msg-001").await.unwrap();
    let second = repo::find_reading(&pool, "msg-002").await.unwrap();
    assert!(first.is_some());
    assert!(second.is_some());
}

#[sqlx::test]
async fn second_write_fails_so_first_is_rolled_back(pool: PgPool) {
    let err = repo::insert_pair(&pool, &reading("msg-001"), &reading("msg-001"))
        .await
        .unwrap_err();
    assert!(matches!(err, DbError::Duplicate { .. }));

    let count: i64 = sqlx::query_scalar("SELECT count(*) FROM training_readings")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(count, 0);
}
```

Run `cargo test --test transaction`.

**check:**

```text
test second_write_fails_so_first_is_rolled_back ... ok
test both_writes_are_committed ... ok
test result: ok. 2 passed; 0 failed; …
```

**why:** these are the last 2 of the 4 integration tests the task asks for.
They prove the transaction is atomic: both rows are saved, or none.

**explanation:**
- `reading("msg-001")` builds a `Reading` with the `message_id` you give;
  the other fields stay the same.
- First test: two different ids, so both `INSERT`s work, `commit` runs, and
  both rows can be found.
- Second test: the same id twice. The first `INSERT` works **inside** the
  transaction; the second breaks the `UNIQUE` rule. `?` returns before
  `commit`, so the first row is rolled back.
- `DbError::Duplicate { .. }`: `..` means "any value inside"; only the
  variant is checked here.
- `SELECT count(*)` counts the rows in the table. `0` proves the first row
  is gone. PostgreSQL gives the count as a `BIGINT`, so it's read as `i64`.

---

### Step 11: main.rs with anyhow

**11.1** Create `src/main.rs` (next to `lib.rs`):

```rust
//! Training binary: anyhow is used here only, never in the library.

use anyhow::Context;
use sqlx_training::config;
use sqlx_training::repo::{self, Reading};

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    let url = config::database_url().context("DATABASE_URL is not set (load .env first)")?;
    let pool = repo::connect(&url)
        .await
        .context("cannot connect to the training database")?;

    let reading = Reading {
        station_ref: "st_9f2c4e1a".to_string(),
        message_id: "demo-001".to_string(),
        energy_wh: 12400,
    };
    let id = repo::insert_reading(&pool, &reading)
        .await
        .context("cannot save the demo reading")?;
    println!("saved demo-001 with id {id}");

    Ok(())
}
```

Run `cargo run` (the container is up and `.env` is loaded, as in 10.1).

**check:** (your id may differ)

```text
saved demo-001 with id 1
```

**11.2** Run `cargo run` a second time.

**check:** it stops with an error, on purpose: `demo-001` is already in the
table:

```text
Error: cannot save the demo reading

Caused by:
    duplicate key, constraint training_readings_message_id_key
```

**11.3** Run it once more, but hide `DATABASE_URL` from it:

```bash
env -u DATABASE_URL cargo run
```

**check:**

```text
Error: DATABASE_URL is not set (load .env first)

Caused by:
    environment variable not found
```

**why:** the task wants anyhow only in the training binary's `main`. The
library keeps its own precise `DbError`; `main` just adds a sentence for
the human and prints the whole chain.

**explanation:**
- `src/main.rs` next to `src/lib.rs` makes a program that uses your library,
  like the tests do (`use sqlx_training::…`).
- `#[tokio::main]` lets `main` be `async`, so it can `.await` the database.
- `anyhow::Result<()>`: `main` can return any error. When it does, Rust
  prints `Error: …` and the program ends with a failure code.
- `.context("…")` puts a sentence on top of the error. The first line is
  your sentence; `Caused by:` shows the error under it (here your
  `DbError::Duplicate` message, or the `env::VarError`).
- This row is written in **your** training table, not in a test database,
  so it's still there on the second run.
- `env -u DATABASE_URL` runs one command without that variable.

---

### Step 12: Run the checks, stop the container

Do this in `sqlx-training/`, with the container up and `.env` loaded (as
in 10.1).

**12.1** Let rustfmt fix the layout, then check it:

```bash
cargo fmt
cargo fmt --check
```

**check:** `cargo fmt --check` prints nothing.

**12.2** Run clippy:

```bash
cargo clippy --all-targets -- -D warnings
```

**check:** no warning, the last line is:

```text
    Finished `dev` profile [unoptimized + debuginfo] target(s) in …
```

**12.3** Run every test and keep the output as proof:

```bash
cargo test 2>&1 | tee evidence/tests.txt
```

**check:** 9 tests pass, 0 fail (in this order, among other lines):

```text
test error::tests::pool_timeout_is_a_connection_error ... ok
test error::tests::row_not_found_is_a_query_error ... ok
test connects_with_database_url ... ok
test same_message_id_twice_is_a_duplicate ... ok
test unreachable_database_is_a_connection_error ... ok
test find_unknown_gives_none ... ok
test insert_then_find ... ok
test second_write_fails_so_first_is_rolled_back ... ok
test both_writes_are_committed ... ok
```

**12.4** Check that no credentials would be committed:

```bash
git status --short
grep -rn "postgres://" src tests migrations
```

**check:** `.env` is not in the `git status` list, and the only database
address in the code is the unreachable one, with no user or password:

```text
tests/errors.rs:28:    let err = repo::connect("postgres://127.0.0.1:1/nowhere")
```

**12.5** Stop the container:

```bash
docker compose down
```

**check:**

```text
 Container sqlx-training-db-1 Stopping
 Container sqlx-training-db-1 Stopped
 Container sqlx-training-db-1 Removing
 Container sqlx-training-db-1 Removed
 Network sqlx-training_default Removing
 Network sqlx-training_default Removed
```

**why:** the task is done only when these three checks pass against the
training container, no credentials are committed, and the container is
stopped.

**explanation:**
- `cargo fmt` rewrites your files in the standard layout (blank lines,
  order of `use` lines); `--check` only reports what it would change.
- `-D warnings` turns every clippy warning into an error, so "no error"
  means "no warning".
- `tee evidence/tests.txt` shows the test output and saves it, as in 4.3.
- `grep -rn "postgres://" src tests migrations` searches every file in
  those folders for a database address; `-n` adds the line number.
- `docker compose down` stops **and removes** the container. The training
  data goes with it: after the next `docker compose up -d`, run
  `sqlx migrate run` again before testing.

---

### Step 13: Note: Gateway-local inbound log vs Core canonical SQL

**13.1** Read the persistence-boundary summary (no starter kit came with the
task, so here it is; sources: `sub-0_training-objective/objective.md` and the
diagram `sub-0_training-objective/architecture/csms-overview.png`):

```text
PERSISTENCE BOUNDARY IN THE PROJECT CSMS (summary)

Python Core
  - owns PostgreSQL: the canonical data (stations, transactions, ...)
  - is the only part with SQL credentials for it
  - applies the business rules before it writes

Rust Gateway
  - talks to the charging stations (OCPP over WebSocket), so it faces the outside
  - has NO credentials for the Core's PostgreSQL
  - writes each protected record (opaque station reference, no raw id)
    to its own durable inbound log, on its own machine, FIRST
  - then hands the normalized message to RabbitMQ; the Core reads it from there

This task's PostgreSQL
  - a throwaway training database, only to practise sqlx
  - it is neither the inbound log nor the Core's database
```

**13.2** In `sqlx-training/`, create `BOUNDARY.md` with your note. Use this
one, or say the same in your own words:

```markdown
# Persistence boundary: Gateway-local inbound log vs Core SQL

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
```

**check:** your note answers these 4 questions:
- Who owns the canonical PostgreSQL data? (the Python Core)
- Why does the Gateway hold no SQL credentials? (it's the exposed part)
- Why does the Gateway write to its local log first? (nothing is lost if RabbitMQ or the Core is down)
- Is this task's database one of them? (no, training only)

**why:** the task's goal is to tell this SQL exercise apart from the real
CSMS boundary. The note says it in words a reviewer can check.

**explanation:**
- **canonical** = the one true copy of the data, the one every other copy
  must agree with.
- **credentials** = user and password (like the ones in your `.env`). No
  credentials means no way in.
- **durable** = still there after a crash or a restart, because it's
  written to disk.
- **RabbitMQ** = a message queue: the Gateway puts messages in, the Core
  takes them out, and neither waits for the other.
- The diagram's handoff arrow says "queue or API: not fixed yet"; the task
  text fixes it: RabbitMQ.

---

LAST TESTED: 2026-12-18, stuck at: none (all 13 steps done)
