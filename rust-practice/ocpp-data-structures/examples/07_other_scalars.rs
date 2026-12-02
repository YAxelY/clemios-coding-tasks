// Run with: cargo run --example 07_other_scalars
fn main() {
    let energy_kwh: f64 = 12.75; // decimal number
    let charging: bool = true; // true or false
    let phase: char = 'L'; // one character, single quotes
    println!("{energy_kwh} kWh, charging: {charging}, phase {phase}1");

    println!("7 / 2   = {}", 7 / 2); // whole numbers: the decimals are dropped
    println!("7.0 / 2.0 = {}", 7.0 / 2.0); // decimals kept
    println!("7 % 2   = {}", 7 % 2); // remainder
}
