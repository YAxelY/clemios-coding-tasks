use anyhow::{Context, Result};
use ocpp_frame_parser::parse_boot_notification;

fn main() -> Result<()> {
    let path = std::env::args()
        .nth(1)
        .context("usage: cargo run -- <fixture.json>")?;
    let text = std::fs::read_to_string(&path).with_context(|| format!("cannot read {path}"))?;
    let boot = parse_boot_notification(&text)
        .with_context(|| format!("{path} is not a valid BootNotification"))?;
    println!(
        "{} {} booted: {:?}",
        boot.charging_station.vendor_name, boot.charging_station.model, boot.reason
    );
    Ok(())
}
