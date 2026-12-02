"""Station-side handlers: how the simulated station answers CSMS-initiated requests.

    StationHandlers2x   GetVariables, SetVariables, GetBaseReport, ChangeAvailability, Reset,
                        RequestStart/StopTransaction, TriggerMessage, UnlockConnector
    StationHandlers16   GetConfiguration, ChangeConfiguration, ChangeAvailability, Reset,
                        RemoteStart/StopTransaction, TriggerMessage, UnlockConnector, ClearCache

`@after` handlers run once the response has been sent (e.g. reboot after answering Reset).
"""
from __future__ import annotations

import asyncio

from ocpp.exceptions import OccurrenceConstraintViolationError
from ocpp.routing import after, on

from ..protocol.versions import OcppVersion
from .model import CONFIG_16
from .options import text as option_text


class StationCommon:
    R = None
    station = None

    def _availability(self, targets, operative: bool, station_level: bool = False) -> str:
        """G03 / G04 (1.6 §5.2): the station and each EVSE keep separate states (Note 1). A busy EVSE gets the change
        when its transaction ends (Scheduled, G03.FR.05 / G04.FR.06); asking for the current state is Accepted (FR.03)."""
        st, busy = self.station, []
        level = "station_on" if station_level else "own_operative"
        pending = "pending_station" if station_level else "pending_operative"
        for e in targets:
            if getattr(e, level) == operative and getattr(e, pending) is None:
                continue                                 # already in that state: nothing to do (G03.FR.03 / G04.FR.04)
            if e.tx:
                setattr(e, pending, operative)           # applied when the transaction ends
                busy.append(e)
            else:
                setattr(e, level, operative)
                setattr(e, pending, None)
        if station_level:
            st.station_operative = operative
        asyncio.ensure_future(st.report([e for e in targets if not e.tx]))
        if busy:
            st.bus.note(st.id, f"ChangeAvailability: transaction running on {', '.join(str(e.id) for e in busy)} → Scheduled",
                        ref="G03.FR.05 / G04.FR.06" if st.version.is_2x else "1.6 §5.2")
        return "Scheduled" if busy else "Accepted"


class StationHandlers2x(StationCommon):
    def _lookup(self, item) -> tuple[str, str | None]:
        """Status of one component/variable/attributeType (B05.FR.04-06, B06.FR.06-08) and its key."""
        st, comp, var = self.station, item["component"]["name"], item["variable"]["name"]
        instance = item["variable"].get("instance")
        key = f"{comp}.{var}" + (f"[{instance}]" if instance else "")          # B06.FR.14 / 15
        if not any(k.startswith(comp + ".") for k in st.variables):
            return "UnknownComponent", None
        if key not in st.variables:
            return "UnknownVariable", None
        if item.get("attribute_type", "Actual") != "Actual":    # the playground keeps only Actual values
            return "NotSupportedAttributeType", None
        return "Accepted", key

    @on("GetVariables")
    def on_get_variables(self, get_variable_data, **_):
        st = self.station
        limit = st.var("DeviceDataCtrlr.ItemsPerMessage[GetVariables]")
        if len(get_variable_data) > limit:                      # B06.FR.16: MAY refuse the whole request
            st.bus.note(st.id, f"GetVariables with {len(get_variable_data)} items > ItemsPerMessage[GetVariables] "
                               f"({limit}) → CALLERROR", "warn", "B06.FR.16")
            raise OccurrenceConstraintViolationError(description=f"at most {limit} GetVariableData")
        results = []
        for item in get_variable_data:
            status, key = self._lookup(item)
            result = {"attribute_status": status, "attribute_type": item.get("attribute_type", "Actual"),
                      "component": item["component"], "variable": item["variable"]}           # B06.FR.02/03/11
            if key:
                result["attribute_value"] = option_text(st.variables[key][0])                   # B06.FR.04/10
            results.append(result)
        return self.R.GetVariables(get_variable_result=results)

    @on("SetVariables")
    def on_set_variables(self, set_variable_data, **_):
        results = []
        for item in set_variable_data:
            status, key = self._lookup(item)
            if key:
                status = self.station.set_variable(key, item["attribute_value"])        # Rejected: ReadOnly / bad value
            results.append({"attribute_status": status, "attribute_type": item.get("attribute_type", "Actual"),
                            "component": item["component"], "variable": item["variable"]})   # B05.FR.01-03/12
        return self.R.SetVariables(set_variable_result=results)

    @on("GetBaseReport")
    def on_get_base_report(self, request_id, report_base, **_):
        return self.R.GetBaseReport(status="Accepted")          # B07.FR.01: all three report bases are supported

    @after("GetBaseReport")
    async def after_get_base_report(self, request_id, report_base, **_):
        await self.station.send_report(self, request_id, report_base)

    @on("ChangeAvailability")
    def on_change_availability(self, operational_status, evse=None, **_):
        st = self.station
        if evse and evse.get("id") not in st.evses:
            return self.R.ChangeAvailability(status="Rejected")
        targets = [st.evses[evse["id"]]] if evse else list(st.evses.values())      # no evse: the whole station (G04.FR.01)
        return self.R.ChangeAvailability(status=self._availability(targets, operational_status == "Operative", not evse))

    @on("Reset")
    def on_reset(self, type, evse_id=None, **_):
        st = self.station
        if evse_id is not None:                         # reset one EVSE, no reboot (B11.FR.08 / B12.FR.07-08)
            e = st.evses.get(evse_id)
            if e is None:
                return self.R.Reset(status="Rejected")
            if type == "OnIdle" and e.tx:
                e.pending_reset = True
                st.bus.note(st.id, f"Reset OnIdle of EVSE {evse_id} during a transaction → Scheduled", ref="B12.FR.01 / FR.07")
                return self.R.Reset(status="Scheduled")
            return self.R.Reset(status="Accepted")
        if type == "OnIdle" and any(e.tx for e in st.evses.values()):
            st.pending_reset = "OnIdle"                 # B12.FR.01: reset when the transactions have ended
            st.bus.note(st.id, "Reset OnIdle during a transaction → Scheduled", ref="B12.FR.01")
            return self.R.Reset(status="Scheduled")
        return self.R.Reset(status="Accepted")          # Immediate: stop transactions first (B12.FR.02/04)

    @after("Reset")
    async def after_reset(self, type, evse_id=None, **_):
        st = self.station
        if evse_id is not None:
            e = st.evses.get(evse_id)
            if e is not None and not e.pending_reset:
                await st.reset_evse(e)
            return
        if st.pending_reset:
            return
        await asyncio.sleep(0.3)
        await st.reboot("RemoteReset", "ImmediateReset")

    @on("ClearCache")
    def on_clear_cache(self, **_):
        st = self.station
        if not st.opt("AuthCacheCtrlr.Enabled"):
            return self.R.ClearCache(status="Rejected")
        st.auth_cache.clear(); st.auth_cache_meta.clear(); st.auth_groups.clear(); st.auth_evses.clear()   # C11: the list stays
        st.bus.changed()
        return self.R.ClearCache(status="Accepted")

    @on("SendLocalList")
    def on_send_local_list(self, version_number, update_type, local_authorization_list=None, **_):
        st = self.station
        if not st.opt("LocalAuthListCtrlr.Enabled"):
            st.bus.note(st.id, "SendLocalList while LocalAuthListCtrlr.Enabled = false → Failed", "warn", "D01.FR.13")
            return self.R.SendLocalList(status="Failed")
        entries = []
        for item in local_authorization_list or []:
            info = item.get("id_token_info")
            entries.append((item["id_token"]["id_token"], {"status": info["status"], "group":
                            (info.get("group_id_token") or {}).get("id_token")} if info else None))
        status = st.set_local_list(version_number, update_type, entries)
        for token, info in entries:
            if info and info["group"]:
                st.auth_groups[token] = info["group"]
        return self.R.SendLocalList(status=status)

    @on("GetLocalListVersion")
    def on_get_local_list_version(self, **_):
        st = self.station                          # D02.FR.01-03: 0 = no list (or list disabled)
        return self.R.GetLocalListVersion(version_number=st.local_list_version if st.opt("LocalAuthListCtrlr.Enabled") else 0)

    @on("RequestStartTransaction")
    def on_request_start(self, id_token, remote_start_id, evse_id=None, **_):
        st = self.station
        e = st.evses.get(evse_id or 1)
        if st.registration != "Accepted":
            st.bus.note(st.id, "RequestStartTransaction while Pending → Rejected", ref="B02.FR.05")
            return self.R.RequestStartTransaction(status="Rejected")
        if e is None or not e.operative or e.fault or e.auth_token:      # F01.FR.23 / FR.24
            st.bus.note(st.id, f"RequestStartTransaction for EVSE {evse_id or 1}: "
                               f"{'already authorized' if e and e.auth_token else 'not available'} → Rejected",
                        "warn", "F01.FR.23 / FR.24")
            return self.R.RequestStartTransaction(status="Rejected")
        if e.tx:
            st.bus.note(st.id, f"RequestStartTransaction: EVSE {e.id} has transaction {e.tx.id} without a driver → "
                               "its transactionId goes in the answer", ref="F01.FR.13")
        return self.R.RequestStartTransaction(status="Accepted", **({"transaction_id": e.tx.id} if e.tx else {}))

    @after("RequestStartTransaction")
    async def after_request_start(self, id_token, remote_start_id, evse_id=None, **_):
        st = self.station
        e = st.evses.get(evse_id or 1)
        if st.registration == "Accepted" and e and e.operative and not e.fault and not e.auth_token:
            await st.behaviour.remote_start(e, id_token["id_token"], remote_start_id)

    @on("RequestStopTransaction")
    def on_request_stop(self, transaction_id, **_):
        return self.R.RequestStopTransaction(status="Accepted" if self.station.behaviour.find_tx(transaction_id) else "Rejected")

    @after("RequestStopTransaction")
    async def after_request_stop(self, transaction_id, **_):
        e = self.station.behaviour.find_tx(transaction_id)
        if e:
            await self.station.behaviour.remote_stop(e)

    SUPPORTED_TRIGGERS = {"BootNotification", "Heartbeat", "StatusNotification", "MeterValues", "TransactionEvent",
                          "LogStatusNotification", "FirmwareStatusNotification"}

    def _trigger_status(self, requested_message, evse) -> str:
        st = self.station
        if requested_message not in self.SUPPORTED_TRIGGERS:
            return "NotImplemented"                              # F06.FR.08
        if requested_message == "BootNotification" and st.registration == "Accepted":
            st.bus.note(st.id, "TriggerMessage BootNotification while already Accepted → Rejected", "warn", "F06.FR.17")
            return "Rejected"
        if requested_message == "TransactionEvent":
            targets = [st.evses.get(evse["id"])] if evse and evse.get("id") else list(st.evses.values())
            if not any(e and e.tx for e in targets):             # nothing to report: Accepted would break F06.FR.10
                st.bus.note(st.id, "TriggerMessage TransactionEvent but no transaction is running → Rejected", "warn",
                            "F06.FR.05 / FR.10")
                return "Rejected"
        if requested_message == "StatusNotification" and not (evse and evse.get("connector_id")):
            st.bus.note(st.id, "TriggerMessage StatusNotification without connectorId: the CSMS SHALL set it (F06.FR.13);"
                               " the station MAY reject (F06.FR.12), the playground accepts and reports every connector",
                        "warn", "F06.FR.12 / FR.13")
        return "Accepted"

    @on("TriggerMessage")
    def on_trigger(self, requested_message, evse=None, **_):
        self.trigger_answer = self._trigger_status(requested_message, evse)
        return self.R.TriggerMessage(status=self.trigger_answer)        # F06.FR.04: the answer goes first

    @after("TriggerMessage")
    async def after_trigger(self, requested_message, evse=None, **_):
        if self.trigger_answer == "Accepted":                           # F06.FR.10: what is Accepted is sent
            await self.station.triggered(requested_message, evse.get("id") if evse else None)

    @on("UnlockConnector")
    def on_unlock(self, evse_id, connector_id, **_):
        e = self.station.evses.get(evse_id)
        if e is None or connector_id != 1:
            return self.R.UnlockConnector(status="UnknownConnector")
        if e.tx and e.tx.token:                         # F05.FR.02: don't unlock during an authorized transaction
            return self.R.UnlockConnector(status="OngoingAuthorizedTransaction")
        return self.R.UnlockConnector(status="Unlocked")


class StationHandlers16(StationCommon):
    @on("GetConfiguration")
    def on_get_configuration(self, key=None, **_):
        known, unknown = [], []
        for k in key or list(CONFIG_16) + ["NumberOfConnectors"]:
            value = self.station.config_16(k)
            if value is None:
                unknown.append(k)
            else:
                known.append({"key": k, "readonly": value[1], "value": value[0]})
        return self.R.GetConfiguration(configuration_key=known, **({"unknown_key": unknown} if unknown else {}))

    @on("ChangeConfiguration")
    def on_change_configuration(self, key, value, **_):
        target = CONFIG_16.get(key)
        if target is None:
            return self.R.ChangeConfiguration(status="NotSupported")
        if isinstance(target, tuple):
            return self.R.ChangeConfiguration(status="Rejected")
        status = self.station.set_variable(target, value)
        return self.R.ChangeConfiguration(status="Accepted" if status == "Accepted" else "Rejected")

    @on("ChangeAvailability")
    def on_change_availability(self, connector_id, type, **_):
        st = self.station
        targets = list(st.evses.values()) if connector_id == 0 else [st.evses[connector_id]] if connector_id in st.evses else []
        if not targets:
            return self.R.ChangeAvailability(status="Rejected")
        return self.R.ChangeAvailability(status=self._availability(targets, type == "Operative", connector_id == 0))

    @on("Reset")
    def on_reset(self, type, **_):
        return self.R.Reset(status="Accepted")

    @after("Reset")
    async def after_reset(self, type, **_):
        await asyncio.sleep(0.3)                        # 1.6 §5.14: Soft stops transactions gracefully, Hard may not
        await self.station.reboot("RemoteReset", stop_reason="HardReset" if type == "Hard" else "SoftReset")

    @on("SendLocalList")
    def on_send_local_list(self, list_version, update_type, local_authorization_list=None, **_):
        st = self.station
        if not st.opt("LocalAuthListCtrlr.Enabled"):
            return self.R.SendLocalList(status="NotSupported")             # 1.6 UpdateStatus
        entries = [(i["id_tag"], {"status": i["id_tag_info"]["status"], "group": i["id_tag_info"].get("parent_id_tag")}
                    if i.get("id_tag_info") else None) for i in local_authorization_list or []]
        status = st.set_local_list(list_version, update_type, entries)
        for token, info in entries:
            if info and info["group"]:
                st.auth_groups[token] = info["group"]
        return self.R.SendLocalList(status=status)

    @on("GetLocalListVersion")
    def on_get_local_list_version(self, **_):
        st = self.station                          # 1.6 §5.10: -1 = not supported, 0 = empty
        return self.R.GetLocalListVersion(list_version=st.local_list_version if st.opt("LocalAuthListCtrlr.Enabled") else -1)

    @on("RemoteStartTransaction")
    def on_remote_start(self, id_tag, connector_id=None, **_):
        e = self.station.evses.get(connector_id or 1)
        ok = e is not None and e.operative and not e.fault and e.tx is None
        return self.R.RemoteStartTransaction(status="Accepted" if ok else "Rejected")

    @after("RemoteStartTransaction")
    async def after_remote_start(self, id_tag, connector_id=None, **_):
        e = self.station.evses.get(connector_id or 1)
        if e is not None and e.operative and not e.fault and e.tx is None:
            await self.station.behaviour.remote_start(e, id_tag, None)

    @on("RemoteStopTransaction")
    def on_remote_stop(self, transaction_id, **_):
        return self.R.RemoteStopTransaction(status="Accepted" if self.station.behaviour.find_tx(transaction_id) else "Rejected")

    @after("RemoteStopTransaction")
    async def after_remote_stop(self, transaction_id, **_):
        e = self.station.behaviour.find_tx(transaction_id)
        if e:
            await self.station.behaviour.remote_stop(e)

    SUPPORTED_TRIGGERS = {"BootNotification", "Heartbeat", "StatusNotification", "MeterValues",
                          "DiagnosticsStatusNotification", "FirmwareStatusNotification"}

    @on("TriggerMessage")
    def on_trigger(self, requested_message, connector_id=None, **_):
        return self.R.TriggerMessage(status="Accepted" if requested_message in self.SUPPORTED_TRIGGERS else "NotImplemented")

    @after("TriggerMessage")
    async def after_trigger(self, requested_message, connector_id=None, **_):
        if requested_message in self.SUPPORTED_TRIGGERS:
            await self.station.triggered(requested_message, connector_id)

    @on("UnlockConnector")
    def on_unlock(self, connector_id, **_):
        e = self.station.evses.get(connector_id)
        if e is None:
            return self.R.UnlockConnector(status="NotSupported")
        if e.tx:                                        # 1.6 §5.18: stop the transaction first
            asyncio.ensure_future(self.station.behaviour.end(e, "UnlockCommand"))
        return self.R.UnlockConnector(status="Unlocked")

    @on("ClearCache")
    def on_clear_cache(self, **_):
        st = self.station                               # 1.6 §5.4: Rejected if the cache can't be cleared
        if not st.opt("AuthCacheCtrlr.Enabled"):
            return self.R.ClearCache(status="Rejected")
        st.auth_cache.clear(); st.auth_cache_meta.clear(); st.auth_groups.clear(); st.auth_evses.clear()   # C11: the list stays
        st.bus.changed()
        return self.R.ClearCache(status="Accepted")


def station_class(version: OcppVersion):
    mixin = StationHandlers2x if version.is_2x else StationHandlers16
    return type(f"StationConnection_{version.name.replace('.', '_')}", (mixin, version.ChargePoint),
                {"R": version.call_result, "C": version.call})
