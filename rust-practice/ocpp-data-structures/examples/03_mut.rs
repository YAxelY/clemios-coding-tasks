// Run with: cargo run --example 03_mut
#[allow(clippy::assign_op_pattern)] // on purpose: show the long form first
fn main() {
    let mut retries = 0;
    println!("retries = {retries}");
    retries = retries + 1;
    retries += 1; // same as: retries = retries + 1
    println!("retries = {retries}");
}
