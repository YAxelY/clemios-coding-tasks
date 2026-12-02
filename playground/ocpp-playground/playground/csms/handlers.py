"""CSMS-side message handlers: requests a charging station sends to the CSMS.

    CsmsCommon      registration decision, token check, transaction bookkeeping (version-independent)
    CsmsHandlers2x  OCPP 2.0.1 / 2.1 messages (TransactionEvent, NotifyReport, 2.1 streams…)
    CsmsHandlers16  OCPP 1.6 messages (StartTransaction / MeterValues / StopTransaction…)

`csms_class(version)` combines the right mixin with the library's ChargePoint for that version.
`self.R` is the version's call_result module. The gatekeeper has already validated each request.
"""
from __future__ import annotations

import itertools
import time
from collections import deque
from datetime import datetime, timezone

import asyncio
from datetime import timedelta

from ocpp.routing import after, on

from ..protocol.versions import OcppVersion
from .state import Transaction

_tx_ids_16 = itertools.count(1001)        # 1.6: the CSMS generates transaction ids (integers)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class CsmsCommon:
    R = None
    csms = None
    rec = None

    def decide_registration(self, model: str, vendor: str, firmware: str, reason: str | None):
        rec, policy = self.rec, self.csms.policy
        rec.boots += 1
        rec.model, rec.vendor, rec.firmware = model, vendor, firmware or ""
        mode, left = policy.registration_mode, None
        if mode in ("accept", "reject", "pending"):
            status = {"accept": "Accepted", "reject": "Rejected", "pending": "Pending"}[mode]
        else:                                   # Pending for `pending_for` s, then the final answer
            if rec.pending_since is None:
                rec.pending_since = time.time()
                status = "Pending"
            elif time.time() - rec.pending_since < policy.pending_for:
                status = "Pending"
            else:
                status = "Accepted" if mode == "pending_then_accept" else "Rejected"
            if status == "Pending":
                left = max(0, policy.pending_for - (time.time() - rec.pending_since))
        rec.registration = status
        if status == "Accepted":
            rec.allowed_once.clear()
        if status != "Pending":
            rec.pending_flow = False
        interval = policy.heartbeat_interval if status == "Accepted" else policy.retry_interval
        ref = "1.6 §4.2" if self.version.name == "1.6" else {"Accepted": "B01", "Pending": "B02", "Rejected": "B03"}[status]
        extra = f" · the CSMS keeps it Pending {left:.0f} s more" if left is not None else ""
        self.csms.bus.note(rec.id, f"BootNotification{f' (reason {reason})' if reason else ''} → {status}, "
                                   f"interval {interval} s{extra}", ref=ref)
        self.csms.bus.changed()
        return status, interval

    def register(self, tx, value: float, evse) -> None:
        """Energy register of a transaction: energy = last - first. Checks J02.FR.16 (never decreasing) and
        J02.FR.17 (a transaction starts where the previous one on the same EVSE ended)."""
        v16, rec = self.version.name == "1.6", self.rec
        if tx.start_wh is None:
            tx.start_wh = value
            prev = rec.registers.get(evse)
            if prev is not None:
                if abs(value - prev) > 1:
                    self.csms.bus.note(rec.id, f"Transaction {tx.id} starts at {value:.0f} Wh, the previous one on "
                                       f"{'connector' if v16 else 'EVSE'} {evse} ended at {prev:.0f} Wh: "
                                       f"{value - prev:+.0f} Wh unaccounted", "warn", "J02.FR.17")
                else:
                    self.csms.bus.note(rec.id, f"Transaction {tx.id} starts at {value:.0f} Wh, where the previous one "
                                       "ended", ref="1.6 §4.7" if v16 else "J02.FR.17")
        elif tx.register_wh is not None and value < tx.register_wh:
            self.csms.bus.note(rec.id, f"Transaction {tx.id}: energy register went down {tx.register_wh:.0f} → "
                               f"{value:.0f} Wh", "warn", "J02.FR.16")
        tx.register_wh, tx.energy_wh = value, value - tx.start_wh
        if evse is not None:
            rec.registers[evse] = value

    def token_status(self, token: str) -> str:
        status = self.csms.policy.tokens.get(token, "Invalid")
        if self.csms.policy.authorize_detail == "accepted_or_invalid" and status != "Accepted":
            status = "Invalid"
        return status

    def token_info(self, token: str, expiry_field: str, evse: int | None = None,
                   note: bool = True) -> dict:
        """idTokenInfo (2.x) / idTagInfo (1.6): status, group, allowed EVSEs and the optional cache expiry.

        2.x: groupIdToken (C01.FR.06), evseId list (C01.FR.20) or NotAtThisLocation (C01.FR.22).
        1.6: parentIdTag (§7.27); 1.6 cannot name EVSEs in Authorize.conf, so the CSMS can only refuse the card
        in StartTransaction.conf for a connector it may not use (playground decision)."""
        policy, v16 = self.csms.policy, self.version.name == "1.6"
        status = self.token_status(token)
        info = {"status": status}
        evses = policy.token_evses.get(token) if status == "Accepted" else None
        if evses is not None:
            if not evses:
                info["status"] = "Invalid" if v16 else "NotAtThisLocation"
                note and self.csms.bus.note(self.rec.id, f"Card {token} may not charge at this station → {info['status']}",
                                   ref="1.6 §7.2 (no NotAtThisLocation)" if v16 else "C01.FR.22")
            elif v16:
                if evse is not None and evse not in evses:
                    info["status"] = "Invalid"
                    note and self.csms.bus.note(self.rec.id, f"Card {token} may only charge on connector(s) "
                                       f"{', '.join(map(str, evses))} → Invalid for connector {evse}", "warn",
                                       "playground decision (1.6 has no evseId)")
                elif evse is None:
                    note and self.csms.bus.note(self.rec.id, f"Card {token} may only charge on connector(s) "
                                       f"{', '.join(map(str, evses))}: 1.6 Authorize.conf cannot say so → Accepted",
                                       ref="1.6 §6.2 · §7.27")
            else:
                info["evse_id"] = list(evses)
                note and self.csms.bus.note(self.rec.id, f"Card {token} allowed on EVSE {', '.join(map(str, evses))} only "
                                   "→ evseId list", ref="C01.FR.20")
        group = policy.token_groups.get(token)
        if group and info["status"] == "Accepted":
            if v16:
                info["parent_id_tag"] = group
            else:
                info["group_id_token"] = {"id_token": group, "type": "Central"}
            note and self.csms.bus.note(self.rec.id, f"Card {token} belongs to group {group} → "
                               f"{'parentIdTag' if v16 else 'groupIdToken'}", ref="1.6 §7.27" if v16 else "C01.FR.06")
        minutes = self.csms.policy.cache_expiry_minutes
        if minutes:
            info[expiry_field] = (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat(
                timespec="seconds").replace("+00:00", "Z")
        return info

    def after_boot(self, status: str) -> None:
        """Optional CSMS actions after answering a BootNotification (all allowed, none required)."""
        policy, rec = self.csms.policy, self.rec
        if status == "Pending" and not rec.pending_flow and policy.pending_actions:
            rec.pending_flow = True
            asyncio.ensure_future(self.pending_flow())
        elif status == "Accepted" and policy.report_after_accept:
            async def report():
                from . import commands
                await asyncio.sleep(1)
                await commands.run(self.csms, rec.id, "full_report", {})
            asyncio.ensure_future(report())

    async def pending_flow(self) -> None:
        """B02.FR.01 / 1.6 §4.2: while Pending the CSMS MAY read / change the station, then ask for a new boot."""
        from . import commands
        policy, rec, sid = self.csms.policy, self.rec, self.rec.id
        v16 = self.version.name == "1.6"
        steps = {"get_variables": ("read_variables", {}, "reads some settings", "1.6 §4.2" if v16 else "B02.FR.01 · B06"),
                 "get_base_report": ("full_report", {}, "asks for the full configuration", "1.6 §4.2" if v16 else "B02.FR.01 · B07"),
                 "set_variables": ("set_heartbeat", {"value": str(policy.heartbeat_interval)},
                                   "changes a setting (heartbeat interval)", "1.6 §4.2" if v16 else "B02.FR.01 · B05")}
        await asyncio.sleep(policy.pending_action_delay)
        for action in [a for a in policy.pending_actions if a in steps]:
            if rec.registration != "Pending":
                return
            name, args, what, ref = steps[action]
            self.csms.bus.note(sid, f"While Pending, the CSMS {what}", ref=ref)
            await commands.run(self.csms, sid, name, args)
            await asyncio.sleep(1)
        if "trigger_boot" in policy.pending_actions and policy.registration_mode.startswith("pending_then"):
            wait = (rec.pending_since or time.time()) + policy.pending_for - time.time()
            await asyncio.sleep(max(0, wait))
            if rec.registration == "Pending":
                self.csms.bus.note(sid, "Pending time is over: the CSMS asks for a new BootNotification now",
                                   ref="1.6 §5.17" if v16 else "B02.FR.04 · F06")
                await commands.run(self.csms, sid, "trigger", {"message": "BootNotification"})

    def tx(self, tx_id: str, **init) -> Transaction:
        tx = self.rec.transactions.get(tx_id)
        if tx is None:
            tx = self.rec.transactions[tx_id] = Transaction(id=tx_id, **init)
        return tx


class CsmsHandlers2x(CsmsCommon):
    @on("BootNotification")
    def on_boot_notification(self, charging_station, reason, **_):
        status, interval = self.decide_registration(charging_station.get("model", ""),
                                                    charging_station.get("vendor_name", ""),
                                                    charging_station.get("firmware_version", ""), reason)
        return self.R.BootNotification(current_time=now_iso(), interval=interval, status=status)

    @after("BootNotification")
    def after_boot_notification(self, **_):
        self.after_boot(self.rec.registration)

    @on("Heartbeat")
    def on_heartbeat(self, **_):
        return self.R.Heartbeat(current_time=now_iso())

    @on("StatusNotification")
    def on_status_notification(self, timestamp, connector_status, evse_id, connector_id, **_):
        if self.version.name == "2.1" and not self.rec.deprecated_noted:
            self.rec.deprecated_noted = True
            self.csms.bus.note(self.rec.id, "StatusNotification is deprecated in 2.1 (NotifyEvent AvailabilityState is "
                                            "preferred) but still accepted", ref="2.1 G01 remarks")
        self.rec.connectors[f"{evse_id}/{connector_id}"] = connector_status
        self.csms.bus.changed()
        return self.R.StatusNotification()

    @on("Authorize")
    def on_authorize(self, id_token, **_):
        return self.R.Authorize(id_token_info=self.token_info(id_token["id_token"], "cache_expiry_date_time"))

    @on("TransactionEvent")
    def on_transaction_event(self, event_type, timestamp, trigger_reason, seq_no, transaction_info,
                             id_token=None, evse=None, meter_value=None, offline=False, **_):
        tx = self.tx(transaction_info["transaction_id"], started_at=timestamp)
        if tx.last_seq >= 0 and seq_no != tx.last_seq + 1:
            tx.seq_gaps += 1
            self.csms.bus.note(self.rec.id, f"Transaction {tx.id}: seqNo jumped {tx.last_seq} → {seq_no}", "warn",
                               "2.0.1 Part 0 §2.8.2")
        tx.last_seq, tx.state = seq_no, event_type
        tx.charging_state = transaction_info.get("charging_state", tx.charging_state)
        if evse:
            tx.evse_id = evse.get("id", tx.evse_id)
        tx.offline_events += bool(offline)
        if transaction_info.get("remote_start_id") is not None:
            self.csms.bus.note(self.rec.id, f"remoteStartId {transaction_info['remote_start_id']} → transaction {tx.id}",
                               ref="F01 Figure 64 · F02.FR.01")
        for mv in meter_value or []:
            for sv in mv.get("sampled_value", []):
                if sv.get("measurand", "Energy.Active.Import.Register") == "Energy.Active.Import.Register":
                    self.register(tx, float(sv["value"]), tx.evse_id)
        if event_type == "Ended":
            tx.ended_at, tx.stopped_reason = timestamp, transaction_info.get("stopped_reason", "Local")
            if "stopped_reason" not in transaction_info:
                self.csms.bus.note(self.rec.id, f"Transaction {tx.id} ended without stoppedReason → read as Local",
                                   ref="E06.FR.09 · E07.FR.04")
        response = {}
        if id_token:
            tx.id_token = id_token["id_token"]
            response["id_token_info"] = self.token_info(id_token["id_token"], "cache_expiry_date_time", note=False)
        self.csms.bus.changed()
        return self.R.TransactionEvent(**response)

    @on("NotifyReport")
    def on_notify_report(self, request_id, generated_at, seq_no, report_data=None, tbc=False, **_):
        """B07: collect the parts of one report (same requestId, seqNo 0, 1, …) until tbc = false; answer each part."""
        parts = self.rec.reports.setdefault(request_id, {"parts": 0, "items": 0, "next": 0})
        if seq_no != parts["next"]:
            self.csms.bus.note(self.rec.id, f"Report {request_id}: part seqNo {seq_no}, expected {parts['next']}", "warn",
                               "B07.FR.10")
        parts["parts"] += 1
        parts["items"] += len(report_data or [])
        parts["next"] = seq_no + 1
        for item in report_data or []:
            attrs = item.get("variable_attribute") or [{}]
            comp = item["component"]
            where = "".join(f"[{v}]" for v in (comp.get("evse") or {}).values())
            inst = item["variable"].get("instance")
            self.rec.variables[f"{comp['name']}{where}.{item['variable']['name']}{f'[{inst}]' if inst else ''}"] = \
                attrs[0].get("value")
        if not tbc:
            self.csms.bus.note(self.rec.id, f"Report {request_id} complete: {parts['items']} variables in "
                                            f"{parts['parts']} part(s)", ref="B07.FR.03 / FR.10")
        self.csms.bus.changed()
        return self.R.NotifyReport()

    @on("NotifyEvent")
    def on_notify_event(self, generated_at, seq_no, event_data, **_):
        for ev in event_data:
            comp, var, value = ev["component"], ev["variable"]["name"], ev.get("actual_value")
            evse = comp.get("evse") or {}
            if var == "AvailabilityState" and comp["name"] == "Connector":      # 2.1 G01 / B01.FR.05
                self.rec.connectors[f"{evse.get('id')}/{evse.get('connector_id', 1)}"] = value
            elif var == "AvailabilityState":
                self.rec.availability[comp["name"] + (f" {evse['id']}" if evse else "")] = value
            else:
                self.csms.bus.note(self.rec.id, f"NotifyEvent {comp['name']}{' ' + str(evse.get('id')) if evse else ''}."
                                                f"{var} = {value} ({ev.get('trigger')})")
        self.csms.bus.changed()
        return self.R.NotifyEvent()

    @on("SecurityEventNotification")
    def on_security_event(self, type, timestamp, **_):
        self.rec.security_events.append(f"{timestamp} {type}")             # A04.FR.03: confirm receipt
        self.csms.bus.note(self.rec.id, f"Security event: {type}", ref="A04")
        self.csms.bus.changed()
        return self.R.SecurityEventNotification()

    @on("MeterValues")
    def on_meter_values(self, evse_id, meter_value, **_):
        values = [f"{sv.get('measurand', 'Energy.Active.Import.Register')}={sv['value']}"
                  for mv in meter_value for sv in mv.get("sampled_value", [])]
        self.csms.bus.note(self.rec.id, f"MeterValues EVSE {evse_id}: {', '.join(values)}", ref="J01")
        return self.R.MeterValues()

    @on("DataTransfer")
    def on_data_transfer(self, vendor_id, **_):
        return self.R.DataTransfer(status="UnknownVendorId")       # 2.0.1 Part 0 §4: be able to reject

    @on("LogStatusNotification")
    def on_log_status(self, status, **_):
        self.csms.bus.note(self.rec.id, f"Log upload status: {status}", ref="N01 · F06.FR.14/15")
        return self.R.LogStatusNotification()

    @on("FirmwareStatusNotification")
    def on_firmware_status_2x(self, status, **_):
        self.csms.bus.note(self.rec.id, f"Firmware status: {status}", ref="L01 · F06.FR.16")
        return self.R.FirmwareStatusNotification()

    # 2.1 only (the gatekeeper answers NotImplemented to these on 2.0.1: they don't exist there)
    @on("OpenPeriodicEventStream")
    def on_open_stream(self, constant_stream_data, **_):
        self.rec.streams[constant_stream_data["id"]] = {"meta": constant_stream_data, "values": deque(maxlen=300)}
        self.csms.bus.changed()
        return self.R.OpenPeriodicEventStream(status="Accepted")

    @on("ClosePeriodicEventStream")
    def on_close_stream(self, id, **_):
        self.rec.streams.pop(id, None)
        self.csms.bus.changed()
        return self.R.ClosePeriodicEventStream()


class CsmsHandlers16(CsmsCommon):
    @on("BootNotification")
    def on_boot_notification(self, charge_point_vendor, charge_point_model, firmware_version=None, **_):
        status, interval = self.decide_registration(charge_point_model, charge_point_vendor, firmware_version, None)
        return self.R.BootNotification(current_time=now_iso(), interval=interval, status=status)

    @after("BootNotification")
    def after_boot_notification(self, **_):
        self.after_boot(self.rec.registration)

    @on("Heartbeat")
    def on_heartbeat(self, **_):
        return self.R.Heartbeat(current_time=now_iso())

    @on("StatusNotification")
    def on_status_notification(self, connector_id, error_code, status, **_):
        self.rec.connectors[str(connector_id)] = status if error_code == "NoError" else f"{status} ({error_code})"
        self.csms.bus.changed()
        return self.R.StatusNotification()

    @on("Authorize")
    def on_authorize(self, id_tag, **_):
        return self.R.Authorize(id_tag_info=self.token_info(id_tag, "expiry_date"))

    @on("StartTransaction")
    def on_start_transaction(self, connector_id, id_tag, meter_start, timestamp, **_):
        tx_id = next(_tx_ids_16)                    # 1.6 §4.8: the Central System assigns the id
        tx = self.tx(str(tx_id), started_at=timestamp, evse_id=connector_id)
        tx.state, tx.charging_state, tx.id_token = "Started", "Charging", id_tag
        self.register(tx, float(meter_start), connector_id)
        status = self.token_status(id_tag)
        self.csms.bus.note(self.rec.id, f"StartTransaction → CSMS assigns transactionId {tx_id}", ref="1.6 §4.8")
        self.csms.bus.changed()
        return self.R.StartTransaction(transaction_id=tx_id, id_tag_info=self.token_info(id_tag, "expiry_date", connector_id))

    @on("MeterValues")
    def on_meter_values(self, connector_id, meter_value, transaction_id=None, **_):
        contexts = {sv.get("context", "Sample.Periodic") for mv in meter_value for sv in mv.get("sampled_value", [])}
        if "Sample.Clock" in contexts:
            self.csms.bus.note(self.rec.id, f"Clock-aligned MeterValues for connector {connector_id}", ref="1.6 §4.7")
        if transaction_id is not None and str(transaction_id) in self.rec.transactions:
            tx = self.rec.transactions[str(transaction_id)]
            tx.state = "Updated"
            for mv in meter_value:
                for sv in mv.get("sampled_value", []):
                    if sv.get("measurand", "Energy.Active.Import.Register") == "Energy.Active.Import.Register":
                        self.register(tx, float(sv["value"]), connector_id)
            self.csms.bus.changed()
        return self.R.MeterValues()

    @on("StopTransaction")
    def on_stop_transaction(self, meter_stop, timestamp, transaction_id, reason=None, id_tag=None, **_):
        tx = self.tx(str(transaction_id), started_at=None)
        tx.state, tx.charging_state = "Ended", "Finishing"
        self.register(tx, float(meter_stop), tx.evse_id)
        tx.ended_at, tx.stopped_reason = timestamp, reason or "Local"     # 1.6 §4.10: missing reason = Local
        if reason is None:
            self.csms.bus.note(self.rec.id, f"StopTransaction {transaction_id} without reason → read as Local",
                               ref="1.6 §4.10")
        self.csms.bus.changed()
        return self.R.StopTransaction(**({"id_tag_info": self.token_info(id_tag, "expiry_date", note=False)} if id_tag else {}))

    @on("DataTransfer")
    def on_data_transfer(self, vendor_id, **_):
        return self.R.DataTransfer(status="UnknownVendorId")

    @on("DiagnosticsStatusNotification")
    def on_diagnostics_status(self, status, **_):
        return self.R.DiagnosticsStatusNotification()

    @on("FirmwareStatusNotification")
    def on_firmware_status(self, status, **_):
        return self.R.FirmwareStatusNotification()


def csms_class(version: OcppVersion):
    """A ChargePoint class for the CSMS end of a connection speaking `version`."""
    mixin = CsmsHandlers2x if version.is_2x else CsmsHandlers16
    return type(f"CsmsConnection_{version.name.replace('.', '_')}", (mixin, version.ChargePoint),
                {"R": version.call_result})


def handled_actions(cls) -> set[str]:
    return {getattr(getattr(cls, name), "_on_action") for name in dir(cls)
            if hasattr(getattr(cls, name, None), "_on_action")}
