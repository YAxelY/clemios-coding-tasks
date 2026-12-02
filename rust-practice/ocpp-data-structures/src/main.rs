//! A guided tour: `cargo run` prints each concept with an OCPP example.
use ocpp_data_structures::*;

fn main() {
    // 1. Variables: immutable by default -------------------------------------
    let interval = 300; // type inferred: i32
    // interval = 60;   // compile error: cannot assign twice to immutable variable
    let mut retries = 0; // `mut` = allowed to change
    retries += 1;
    println!("1. interval = {interval} s, retries = {retries}");

    // Shadowing: a NEW variable with the same name (may even change type)
    let interval = interval / 60; // now in minutes
    let interval = format!("{interval} min");
    println!("   shadowed interval = {interval}");
    println!("   constant MAX_MESSAGE_ID_LEN = {MAX_MESSAGE_ID_LEN}");

    // 2. Scalar types ---------------------------------------------------------
    let message_type_id: u8 = 2; // 0..=255, enough for 2..=6
    let energy_kwh: f64 = 12.75;
    let charging: bool = true;
    let phase: char = 'L';
    println!("2. u8 {message_type_id}, f64 {energy_kwh}, bool {charging}, char {phase}1");

    // 3. Compound types: tuple (mixed types) and array (fixed length, one type)
    let answer: (RegistrationStatus, u32) = (RegistrationStatus::Pending, 5);
    let (status, retry_in) = answer; // destructuring
    let offered: [&str; 3] = ["ocpp2.1", "ocpp2.0.1", "ocpp1.6"];
    println!(
        "3. tuple -> {status:?} retry in {retry_in}s; array[0] = {} of {}",
        offered[0],
        offered.len()
    );

    // 4. Struct -----------------------------------------------------------------
    let request = BootNotificationRequest {
        charging_station: ChargingStation {
            vendor_name: "AubinCharge".to_string(),
            model: "AC-22".to_string(),
            serial_number: Some("SN-0001".to_string()),
            firmware_version: None, // optional field left out
        },
        reason: BootReason::PowerUp,
    };
    println!(
        "4. {} {} booted ({:?})",
        request.charging_station.vendor_name, request.charging_station.model, request.reason
    );
    match &request.charging_station.firmware_version {
        Some(version) => println!("   firmware {version}"),
        None => println!("   firmware not reported (Option = None)"),
    }

    // 5. Enum with data + match ---------------------------------------------------
    let frame = Frame::Call {
        id: "19223201".to_string(),
        action: "BootNotification".to_string(),
        payload: r#"{"reason":"PowerUp"}"#.to_string(),
    };
    println!("5. frame {:?} with id {}", frame.message_type(), frame.id());
    match MessageType::from_id(7) {
        Some(t) => println!("   type {t:?}"),
        None => println!("   7 is not a known MessageTypeId (None, no crash)"),
    }

    // 6. Collections: Vec and HashMap ----------------------------------------------
    let mut registry = Registry::new();
    let first = handle_boot(&mut registry, "CS-001", 2);
    let second = handle_boot(&mut registry, "CS-001", 2);
    handle_boot(&mut registry, "CS-002", 1);
    println!("6. CS-001: {:?} then {:?}", first.status, second.status);
    if let Some(record) = registry.get_mut("CS-001") {
        record.connectors[1] = ConnectorStatus::Occupied; // Vec index starts at 0
    }
    let mut ids: Vec<&String> = registry.keys().collect();
    ids.sort();
    for id in ids {
        let r = &registry[id];
        println!(
            "   {id}: {:?}, boots {}, connectors {:?}",
            r.status, r.boots, r.connectors
        );
    }
}
