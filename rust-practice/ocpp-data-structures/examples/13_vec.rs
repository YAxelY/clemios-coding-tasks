// Run with: cargo run --example 13_vec
fn main() {
    let mut connectors = vec!["Available", "Available"]; // a list with 2 values
    connectors.push("Faulted"); // the list grows: now 3
    connectors[0] = "Occupied"; // change one value (needs mut)
    println!("{} connectors: {connectors:?}", connectors.len());
    for (position, status) in connectors.iter().enumerate() {
        println!("[{position}] {status}");
    }
}
