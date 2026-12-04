use serde::Deserialize;
use serde_json::Value;

use crate::{FrameError, OcppError, OcppFrame, parse_frame};

/// The OCPP 2.1 action name this module reads.
const BOOT_NOTIFICATION: &str = "BootNotification";

/// Why the station booted (OCPP 2.1 BootReasonEnumType).
#[derive(Debug, PartialEq, Deserialize)]
pub enum BootReasonEnumType {
    ApplicationReset,
    FirmwareUpdate,
    LocalReset,
    PowerUp,
    RemoteReset,
    ScheduledReset,
    Triggered,
    Unknown,
    Watchdog,
}

/// The BootNotification payload (OCPP 2.1 BootNotificationRequest).
#[derive(Debug, PartialEq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct BootNotificationRequest {
    pub charging_station: ChargingStationType,
    pub reason: BootReasonEnumType,
}

/// The station's SIM modem (OCPP 2.1 ModemType); both fields optional.
#[derive(Debug, PartialEq, Deserialize)]
pub struct ModemType {
    pub iccid: Option<String>,
    pub imsi: Option<String>,
}

/// The station itself (OCPP 2.1 ChargingStationType); model and vendorName are required.
#[derive(Debug, PartialEq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ChargingStationType {
    pub serial_number: Option<String>,
    pub model: String,
    pub vendor_name: String,
    pub firmware_version: Option<String>,
    pub modem: Option<ModemType>,
}

/// Reads one BootNotification CALL: frame first, then the typed payload.
pub fn parse_boot_notification(text: &str) -> Result<BootNotificationRequest, OcppError> {
    let frame = match parse_frame(text) {
        Ok(frame) => frame,
        Err(e) => return Err(OcppError::Framing(e)),
    };
    let OcppFrame::Call(call) = frame else {
        return Err(OcppError::Framing(FrameError::WrongShape));
    };

    if call.action != BOOT_NOTIFICATION {
        return Err(OcppError::UnsupportedAction(call.action));
    }
    match serde_json::from_value(Value::Object(call.payload)) {
        Ok(boot) => Ok(boot),
        Err(e) => Err(OcppError::Deserialization(e)),
    }
}
