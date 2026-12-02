// Run with: cargo run --example 10_struct
#[derive(Debug)] // lets us print the whole struct with {:?}
struct ChargingStation {
    vendor_name: String,
    model: String,
    connectors: u8,
}

fn main() {
    let station = ChargingStation {
        vendor_name: String::from("AubinCharge"),
        model: String::from("AC-22"),
        connectors: 2,
    };
    println!(
        "{} {} has {} connectors",
        station.vendor_name, station.model, station.connectors
    );
    println!("{station:?}");
}
