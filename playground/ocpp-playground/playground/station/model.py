"""The simulated station's hardware model: EVSEs/connectors, transactions and configuration."""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

from .options import OPTIONS


@dataclass
class TxState:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:16])   # local id (2.x: sent to the CSMS)
    server_id: int | None = None      # 1.6: the transactionId the CSMS assigned in StartTransaction.conf
    seq: int = -1                     # 2.x seqNo; the first event gets 0
    token: str | None = None
    charging: bool = False
    energy_wh: float = 0.0
    remote_start_id: int | None = None
    started: float = field(default_factory=time.time)
    begin: list | None = None         # 1.6: Transaction.Begin values for StopTransaction.transactionData
    stop_reason: str | None = None    # 2.x: the driver (Local) or the CSMS (Remote) ended it; the tx waits for the unplug

    def next_seq(self) -> int:
        self.seq += 1
        return self.seq

    @property
    def shown_id(self) -> str:
        return str(self.server_id) if self.server_id is not None else self.id


@dataclass
class Evse:
    """One EVSE with one connector (2.x: evseId N / connectorId 1; 1.6: connectorId N)."""
    id: int
    status: str = "Available"         # last status reported (version-specific vocabulary)
    own_operative: bool = True        # the EVSE's own availability (ChangeAvailability with an evse / connector)
    station_on: bool = True           # the whole station's availability (ChangeAvailability without evse, 1.6 connector 0)
    cable: bool = False
    fault: bool = False
    tx: TxState | None = None
    auth_token: str | None = None     # the card / remote start currently authorizing this EVSE
    auth_since: float | None = None   # when it was authorized (for EVConnectionTimeOut / ConnectionTimeOut)
    ev_suspended: bool = False        # the car paused charging (SuspendedEV)
    evse_suspended: bool = False      # the station stopped the energy (SuspendedEVSE, e.g. invalid id)
    finishing: bool = False           # 1.6: transaction stopped, cable still in
    changed_while_offline: bool = False
    pending_operative: bool | None = None    # ChangeAvailability "Scheduled" until the transaction ends (EVSE level)
    pending_station: bool | None = None      # the same, station level (G04.FR.06)
    pending_reset: bool = False              # 2.x Reset OnIdle of this EVSE, done when its transaction ends
    register_wh: float = 0.0          # the meter's lifetime energy register: never reset (J02.FR.16/17)
    @property
    def operative(self) -> bool:
        """Operative only if both levels are: the levels are separate states (G03 / G04 Note 1)."""
        return self.own_operative and self.station_on

    @operative.setter
    def operative(self, value: bool) -> None:
        self.own_operative = value

    ev_side_off: bool = False         # 2.x E10: unplugged at the car, cable still locked in the station
    remote_pending: int | None = None # 2.x F02: remoteStartId of an accepted remote start, until its transaction starts


def status_2x(e: Evse) -> str:
    """ConnectorStatusEnumType (2.0.1/2.1): Available, Occupied, Reserved, Unavailable, Faulted."""
    if e.fault:
        return "Faulted"
    if not e.operative:
        return "Unavailable"
    return "Occupied" if e.cable or e.ev_side_off else "Available"


def status_16(e: Evse) -> str:
    """ChargePointStatus (1.6 §4.9): Available, Preparing, Charging, SuspendedEV/EVSE, Finishing, Reserved, Unavailable, Faulted."""
    if e.fault:
        return "Faulted"
    if not e.operative and not e.tx:
        return "Unavailable"
    if e.tx:
        if e.tx.charging:
            return "Charging"
        if e.evse_suspended:
            return "SuspendedEVSE"                  # C5: e.g. invalid id with StopTransactionOnInvalidId = false
        return "SuspendedEV"                        # C4: the car paused, or unplugged on the EV side (key = false)
    if e.finishing and e.cable:
        return "Finishing"
    if e.cable or e.auth_token:
        return "Preparing"
    return "Available"


# Device model (2.x) and configuration keys (1.6) share one store: "Component.Variable" -> [value, mutability].
def default_variables(heartbeat: int = 10) -> dict:
    variables = {
        "OCPPCommCtrlr.HeartbeatInterval": [heartbeat, "ReadWrite"],
        "OCPPCommCtrlr.OfflineThreshold": [20, "ReadWrite"],
        "OCPPCommCtrlr.MessageTimeout[Default]": [10, "ReadOnly"],       # Part 2 §2.1.3 DefaultMessageTimeout
        "OCPPCommCtrlr.RetryBackOffWaitMinimum": [2, "ReadWrite"],
        "OCPPCommCtrlr.RetryBackOffRandomRange": [2, "ReadWrite"],
        "OCPPCommCtrlr.RetryBackOffRepeatTimes": [3, "ReadWrite"],
        "SampledDataCtrlr.TxUpdatedInterval": [5, "ReadWrite"],
        "ChargingStation.Model": ["Playground-1", "ReadOnly"],
        "ChargingStation.VendorName": ["OCPP Playground", "ReadOnly"],
        # Required by 2.0.1 Part 2 §2.1.17-22: variable ItemsPerMessage / BytesPerMessage, instance = the message
        "DeviceDataCtrlr.ItemsPerMessage[GetVariables]": [8, "ReadOnly"],   # B06.FR.05 / FR.16
        "DeviceDataCtrlr.ItemsPerMessage[SetVariables]": [8, "ReadOnly"],   # B05.FR.11
        "DeviceDataCtrlr.ItemsPerMessage[GetReport]": [10, "ReadOnly"],
        "DeviceDataCtrlr.BytesPerMessage[GetVariables]": [8000, "ReadOnly"],
        "DeviceDataCtrlr.BytesPerMessage[SetVariables]": [8000, "ReadOnly"],
        "DeviceDataCtrlr.BytesPerMessage[GetReport]": [8000, "ReadOnly"],
        "DeviceDataCtrlr.ItemsPerMessage[SendLocalList]": [10, "ReadOnly"],   # D01.FR.11
        "LocalAuthListCtrlr.Entries": [0, "ReadOnly"],                        # D01.FR.12: current number of entries
    }
    for option in OPTIONS:                      # the optional behaviours that are Device Model variables
        if option.dm:
            variables[option.key] = [option.default, "ReadWrite"]
    return variables


# 1.6 configuration keys (1.6 §9 Standard Configuration Key Names) → where the value lives.
# A string target is a variable / option key; a tuple is a fixed read-only value.
CONFIG_16 = {
    "HeartbeatInterval": "OCPPCommCtrlr.HeartbeatInterval",
    "MeterValueSampleInterval": "SampledDataCtrlr.TxUpdatedInterval",
    "SupportedFeatureProfiles": ("Core,RemoteTrigger",),
    "GetConfigurationMaxKeys": ("20",),
    "LocalAuthListMaxLength": ("100",),                     # 1.6 §9.4: Local Auth List Management profile
    "SendLocalListMaxLength": ("10",),                     # 1.6 §9.1.11: keys per GetConfiguration.req
    **{option.key16: option.key for option in OPTIONS if option.key16},
}
