// Run with: cargo run --example 09_array
fn main() {
    let offered = ["ocpp2.1", "ocpp2.0.1", "ocpp1.6"]; // 3 values, same type
    println!("first = {}", offered[0]); // positions start at 0
    println!("count = {}", offered.len());
    for version in offered {
        println!("- {version}");
    }
}
