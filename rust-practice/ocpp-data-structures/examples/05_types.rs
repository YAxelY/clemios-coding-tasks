// Run with: cargo run --example 05_types
fn main() {
    let interval = 300; // Rust guesses the type: i32
    let heartbeat: u32 = 300; // we write the type ourselves
    let parsed: u32 = "42".parse().expect("not a number"); // Rust needs to know which type to make
    println!("{interval} {heartbeat} {parsed}");
}
