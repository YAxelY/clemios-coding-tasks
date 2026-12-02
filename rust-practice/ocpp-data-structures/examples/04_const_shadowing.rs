// Run with: cargo run --example 04_const_shadowing
const MAX_MESSAGE_ID_LEN: usize = 36;

fn main() {
    println!("A message id has at most {MAX_MESSAGE_ID_LEN} characters");

    let interval = 300; // a number
    let interval = interval / 60; // a new variable, still a number
    let interval = format!("{interval} min"); // a new variable, now text
    println!("interval = {interval}");
}
