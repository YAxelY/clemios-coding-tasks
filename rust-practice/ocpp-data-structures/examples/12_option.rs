// Run with: cargo run --example 12_option
fn main() {
    let serial_number: Option<String> = Some(String::from("SN-0001"));
    let firmware_version: Option<String> = None; // the station did not send it

    match serial_number {
        Some(value) => println!("serial: {value}"),
        None => println!("serial: not sent"),
    }
    match firmware_version {
        Some(value) => println!("firmware: {value}"),
        None => println!("firmware: not sent"),
    }
}
