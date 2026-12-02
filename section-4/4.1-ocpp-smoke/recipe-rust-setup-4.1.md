# RECIPE: Set up Rust and prove the quality checks work (task 4.1)

Your way to save knowledge: k-process, a procedure you follow and repeat.

## GOAL

Read the first Rust course units, install the pinned Rust version, and show that the three quality checks (formatting, linting, tests) catch mistakes in a small Cargo project and pass when the code is clean.

## EXPECTED OUTPUT | HOW TO CHECK THE WHOLE PROCESS WENT WELL

At the end, `my-section/work/` holds:

| File                                           | Done when                                                      |
| ---------------------------------------------- | -------------------------------------------------------------- |
| `NOTES.md`                                     | No `____` left                                                 |
| `my-smoke/`                                    | A Cargo crate. `./run-checks.sh` shows exit code 0 three times |
| `my-smoke/evidence/01-toolchain-versions.txt`  | 4 version lines                                                |
| `my-smoke/evidence/02-checks-pass-initial.txt` | 3 × `[exit code: 0]`                                           |
| `my-smoke/evidence/03-checks-fail.txt`         | fmt exit 1 and clippy exit 101                                 |
| `my-smoke/evidence/04-checks-pass-final.txt`   | 3 × `[exit code: 0]`, no line starting with `warning`          |

## USE CASES

- Task 4.1 of section 4 (Rust Gateway).
- Each time you start a new Rust project: pin the version, add the three checks.

## PREREQUISITES (INPUT K-UNITS / K-PROCESSES)

- **Can do:** open a terminal, `cd` into a folder, copy and paste a command.
- **Know:** nothing about Rust.
- **Ought to learn (this recipe teaches it):** create a Cargo crate, pin a toolchain, run fmt, clippy and test, and read their output.

## THE KIT (already made for you, in `my-section/kit/`)

| File                  | What it is                                                                                 |
| --------------------- | ------------------------------------------------------------------------------------------ |
| `NOTES-template.md`   | The deliverable with blanks `____`. Each blank says which step fills it, e.g. `[Step 10]`. |
| `rust-toolchain.toml` | The file that pins the Rust version                                                        |
| `run-checks.sh`       | Runs the three checks and prints each exit code                                            |
| `lib-step11.rs`       | The finished code of step 11, in case you get stuck                                        |

## SHORT FORMS AND WORDS

| Word                    | Meaning                                                                      |
| ----------------------- | ---------------------------------------------------------------------------- |
| The Book                | *The Rust Programming Language*, the official free course                    |
| rustc                   | The Rust compiler: turns `.rs` code into a program                           |
| Cargo                   | The Rust project tool: creates, builds, tests                                |
| Crate                   | A Rust project (one `Cargo.toml` + `src/`)                                   |
| Toolchain               | rustc + Cargo + rustfmt + Clippy, of one version                             |
| rustup                  | The installer that manages toolchains                                        |
| rustfmt / `cargo fmt`   | The formatter: one fixed layout for all code                                 |
| Clippy / `cargo clippy` | The linter: warns about code that works but is badly written                 |
| Lint                    | One Clippy rule, e.g. `needless_bool`                                        |
| `-D warnings`           | "Deny warnings": every warning becomes an error                              |
| Exit code               | The number a command returns: 0 = success, anything else = failure           |
| Pure function           | A function whose result depends only on its inputs, and changes nothing else |
| Unit test               | A small function marked `#[test]` that checks one function                   |
| Evidence                | A text file holding the real output of a command                             |

## STEPS

Every command below starts from your folder. Open a terminal and go there first:

```
cd ~/Downloads/ownMade/notionsPractices/clemios
cd program-chapter-and-delivrables-ordered
cd section-4_rust-gateway-engineering/sub-1_course-and-environment-setup/my-section
```

### Part A · Prepare (5 min)

### Step 1 · Make your work folder and your notes file (2 min)

**Action**

```
mkdir -p work
cp kit/NOTES-template.md work/NOTES.md
```

Open `work/NOTES.md`. Write today's date in the first line.

**Why** `NOTES.md` is the deliverable. You fill it as you go, so nothing is left to write at the end.

**Check** `ls work` shows `NOTES.md`.

### Step 2 · Open the course and fix the unit list (3 min)

**Action**

1. Run `rustup doc --book`. The Book opens in your browser, from your disk (no internet needed).
2. The approved unit list is not in the folder. Send Dave this message:

```
Hi Dave, for task 4.1 I don't have the approved unit list.
Unless you say otherwise, I'll read Book chapters 1 to 4 (setup, basic types, ownership).
```

3. In `NOTES.md`, fill in `Unit list: ____ [Step 2]`:

```
Book chapters 1–4 (approved list not received; Dave informed on <date>)
```

**Why** The task asks for "approved" units. Saying which ones you used, and that Dave knows, removes any doubt.

### Part B · The course (4 h maximum)

Each step is one reading block. After it, write one line in the NOTES table (2 min). Do the code examples of each chapter in a scratch folder (`~/rust-scratch/`), not in `work/`.

### Step 3 · Chapter 1: getting started (reading 30 min, writing 2 min)

**Read** 1.1 Installation, 1.2 Hello World, 1.3 Hello Cargo.

**Fill in** the chapter 1 row, as `yes | <one thing>`.

**Example** `yes | cargo new / build / run / check; Cargo.toml describes the crate`

### Step 4 · Chapter 2: the guessing game (reading 45 min, writing 2 min)

**Read** and type the whole program.

**Example** `yes | match on a Result; a dependency (rand) is added in Cargo.toml`

### Step 5 · Chapter 3: common concepts (reading 60 min, writing 2 min)

**Read** 3.1 variables, 3.2 data types, 3.3 functions, 3.4 comments, 3.5 control flow.

**Example** `yes | variables are immutable unless "mut"; a block without ";" at the end returns a value`

### Step 6 · Chapter 4: ownership (reading 60 min, writing 2 min)

**Read** 4.1 ownership, 4.2 references and borrowing, 4.3 slices.

**Example** `yes | one owner per value; &T = read-only borrow (many), &mut T = write borrow (one at a time)`

**Why** Ownership is what makes Rust different. The Gateway will parse OCPP frames by borrowing the text (`&str`) instead of copying it.

### Step 7 · Write one open question, and your time (3 min)

**Action** Fill in `Open question: ____` and `Time spent: ____ h`. Pick something you really did not understand.

**Template**

```
In chapter <n>, I don't understand <what>. Example: <code or case>.
```

**Example** `In chapter 4, I don't understand when a function should take &str or String. Example: a function that only reads an OCPP frame.`

### Part C · Install and record the toolchain

### Step 8 · Create the crate (2 min)

**Action**

```
cd work
cargo new --lib my-smoke
cd my-smoke
```

**Why** `cargo new --lib` makes the starter template: `Cargo.toml`, `src/lib.rs` with one function `add` and one test `it_works` (the smoke test).

**Check** `ls` shows `Cargo.toml` and `src`.

From now on, every command runs inside `work/my-smoke`.

### Step 9 · Pin the toolchain (2 min)

**Action**

```
cp ../../kit/rust-toolchain.toml .
cat rust-toolchain.toml
```

Fill in `channel = "____"` in NOTES section 2: `1.99.1`.

**Why** Without the pin, each machine uses whatever "stable" means that day. With it, you, the reviewer and the CI all use exactly 1.99.1. On a machine without it, rustup downloads it automatically.

### Step 10 · Record the four versions (3 min)

**Action**

```
mkdir -p evidence
rustc --version         >  evidence/01-toolchain-versions.txt
cargo --version         >> evidence/01-toolchain-versions.txt
rustfmt --version       >> evidence/01-toolchain-versions.txt
cargo clippy --version  >> evidence/01-toolchain-versions.txt
cat evidence/01-toolchain-versions.txt
```

Copy each line into the table in NOTES section 2.

**Example (this machine, 20 Nov 2026)**

```
rustc 1.99.1 (58cf8f9c3 2026-10-13)
cargo 1.99.1 (5f94df478 2026-08-27)
rustfmt 1.10.0-stable (58cf8f9c35 2026-10-13)
clippy 0.1.99 (58cf8f9c35 2026-10-13)
```

**Why** `>` creates the file, `>>` adds a line to it. "Exact output" proves which version you tested with. Run it inside `my-smoke`, so the pin applies.

**Common error** Running it in another folder: you may record a different version.

### Part D · Add a function and run the checks

### Step 11 · Add one pure function and its test (5 min)

**Action** Open `src/lib.rs`. Below `add`, add the function. Inside `mod tests`, add the test.

```rust
/// True when `seq_no` follows `last_seq_no` (OCPP seqNo).
pub fn is_next_seq_no(last_seq_no: u32, seq_no: u32) -> bool {
    last_seq_no.checked_add(1) == Some(seq_no)
}
```

```rust
    #[test]
    fn next_seq_no_is_in_order() {
        assert!(is_next_seq_no(4, 5));
        assert!(!is_next_seq_no(4, 6));
        assert!(!is_next_seq_no(u32::MAX, 0));
    }
```

Stuck? Compare with `../../kit/lib-step11.rs`.

Fill in NOTES section 3: function `is_next_seq_no`, "checks that a TransactionEvent seqNo follows the previous one", test `next_seq_no_is_in_order`.

**Why** The function is pure: same inputs, same answer, nothing else changes. That makes it easy to test. `checked_add` avoids a crash when `last_seq_no` is the largest possible number. The third assert tests exactly that case.

### Step 12 · Run the three checks and save them (3 min)

**Action**

```
cp ../../kit/run-checks.sh .
./run-checks.sh > evidence/02-checks-pass-initial.txt 2>&1
grep "exit code" evidence/02-checks-pass-initial.txt
```

**Expected**

```
[exit code: 0]
[exit code: 0]
[exit code: 0]
```

Fill in the row `02` in NOTES section 3: `fmt pass · clippy pass · test pass`.

**Why** You need proof that the clean crate passes before you break it. Otherwise, a failure later could come from something else.

| Check                                       | What it guards                                                        |
| ------------------------------------------- | --------------------------------------------------------------------- |
| `cargo fmt --check`                         | Layout matches rustfmt. It only reports, it does not change your file |
| `cargo clippy --all-targets -- -D warnings` | No lint warning, in the code **and** the tests                        |
| `cargo test`                                | All tests pass                                                        |

**If an exit code is not 0**, open the file and read the first `error` line. Usually it is a typo from step 11.

### Part E · Break it on purpose, then fix it

### Step 13 · Break the formatting (2 min)

**Action** In `src/lib.rs`, remove the spaces in the function's first line:

```rust
pub fn is_next_seq_no(last_seq_no:u32,seq_no:u32)->bool{
```

Fill in NOTES defect 1: `` `is_next_seq_no(last_seq_no:u32,seq_no:u32)->bool{` (spaces removed) ``.

**Why** The code still compiles. Only the formatter sees the problem. That shows why the fmt check is needed.

### Step 14 · Add a Clippy warning (2 min)

**Action** Replace the function body with a long `if` that returns `true` or `false`:

```rust
    if last_seq_no.checked_add(1) == Some(seq_no) {
        true
    } else {
        false
    }
```

Fill in NOTES defect 2: "if/else returning true or false".

**Why** It works and the tests still pass, but it says in 5 lines what one line says. Clippy calls this `needless_bool`.

### Step 15 · Run the checks and save the failure (2 min)

**Action**

```
./run-checks.sh > evidence/03-checks-fail.txt 2>&1
grep -E "exit code|^error|^-pub|^\+pub" evidence/03-checks-fail.txt
```

**Expected (from the test run)**

```
-pub fn is_next_seq_no(last_seq_no:u32,seq_no:u32)->bool{
+pub fn is_next_seq_no(last_seq_no: u32, seq_no: u32) -> bool {
[exit code: 1]
error: this if-then-else expression returns a bool literal
error: could not compile `my-smoke` (lib) due to 1 previous error
error: could not compile `my-smoke` (lib test) due to 1 previous error
[exit code: 101]
[exit code: 0]
```

Fill in NOTES: defect 1, fmt exit `1`; defect 2, lint `needless_bool`, exit `101`; row `03`: `fmt fail · clippy fail`.

**Why** This is the "failing-check evidence" the task asks for. `cargo test` still gives 0: the code is correct, and only style and lint fail. That's exactly why the other two checks exist.

### Step 16 · Fix both (3 min)

**Action**

1. Run `cargo fmt`. It rewrites the first line with the right spaces.
2. Replace the `if` block with the one line Clippy suggests: `last_seq_no.checked_add(1) == Some(seq_no)`.

Fill in NOTES "How I fixed it": defect 1, "ran `cargo fmt`"; defect 2, "returned the comparison directly, as Clippy suggested".

### Step 17 · Run the checks again and save (2 min)

**Action**

```
./run-checks.sh > evidence/04-checks-pass-final.txt 2>&1
grep -E "exit code|test result|^warning" evidence/04-checks-pass-final.txt
```

**Expected** Three `[exit code: 0]`, `test result: ok. 2 passed` (a second line with "0 passed" is for doc tests, that's normal), and no line starting with `warning`.

Fill in row `04`: `fmt pass · clippy pass · test pass (2 passed)`.

### Step 18 · Finish NOTES (5 min)

**Action**

1. Fill in "What I learned" with this template:

```
fmt --check reports without changing the file; -D warnings turns every Clippy warning
into an error; --all-targets also checks the tests; a toolchain pin gives everyone
the same version.
```

2. Search `NOTES.md` for `____`. There must be none left.
3. Delete the comment line `<!-- … -->`.
4. Run `./run-checks.sh` one last time. You should see three `[exit code: 0]`.

**Check** Go through the EXPECTED OUTPUT table at the top: every row is true.

## REAL RUN EXAMPLES

**20 Nov 2026, by Claude, to test this recipe** (in a scratch folder, not in `work/`): steps 8–17.

- Versions: rustc 1.99.1, cargo 1.99.1, rustfmt 1.10.0-stable, clippy 0.1.99.
- Step 12: 3 × exit 0, 2 tests passed.
- Step 15: fmt exit 1 (diff shown), clippy exit 101 (`needless_bool`), test exit 0.
- Step 17: 3 × exit 0, no warning.

Earlier version of this task: `sub-1_course-and-environment-setup/delivrables/` (do not edit it). It used another function (`message_type_name`) and another lint (`needless_return`).

## COMMON ERRORS FOR THE WHOLE PROCESS

| Error                        | Why it happens                 | Prevention                           |
| ---------------------------- | ------------------------------ | ------------------------------------ |
| `could not find Cargo.toml`  | Command run outside `my-smoke` | `pwd` must end in `work/my-smoke`    |
| Versions differ from the pin | Recorded in another folder     | Step 10 inside `my-smoke`            |
| Evidence file empty          | Forgot `2>&1`                  | Copy the commands as written         |
| Clippy passes in step 15     | `-D warnings` left out         | Use `run-checks.sh`                  |
| Reading takes over 4 h       | Doing every exercise           | Stop at 4 h; note it in "Time spent" |

## SOURCES

- *The Rust Programming Language*, chapters 1–4 (`rustup doc --book`, or doc.rust-lang.org/book).
- Clippy lint list: rust-lang.github.io/rust-clippy (lint `needless_bool`).
- Task text: `sub-1_course-and-environment-setup/info.md`.

&nbsp;

Last tested: 20 November 2026 by Claude, steps 8–17 in a scratch crate. Stuck at: none. Steps 1–7 and 18 not tested (reading and writing). Not yet run by Aubin.
