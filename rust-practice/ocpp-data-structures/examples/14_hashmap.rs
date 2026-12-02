// Run with: cargo run --example 14_hashmap
use std::collections::HashMap;

fn main() {
    let mut stations = HashMap::new(); // key -> value
    stations.insert("CS-001", "Accepted");
    stations.insert("CS-002", "Pending");

    match stations.get("CS-001") {
        Some(status) => println!("CS-001 is {status}"),
        None => println!("CS-001 unknown"),
    }
    match stations.get("CS-999") {
        Some(status) => println!("CS-999 is {status}"),
        None => println!("CS-999 unknown"),
    }
    println!("{} stations known", stations.len());
}
