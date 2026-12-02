// Run with: cargo run --example 06_integers
fn main() {
    let message_type_id: u8 = 2; // u8: 0 to 255
    let temperature: i8 = -12; // i8: -128 to 127
    let energy_wh: u32 = 75_000; // _ only makes big numbers easier to read
    let connectors: usize = 2; // usize: for counts and positions
    println!("{message_type_id} {temperature} {energy_wh} {connectors}");
    println!("u8 goes from {} to {}", u8::MIN, u8::MAX);
}
