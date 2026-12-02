"""Optional / configurable behaviour (playground/station/options.py and the CSMS policy), end to end."""
import asyncio
from playground.csms import commands
from playground.station.options import BY_KEY, parse

from tests.test_end_to_end import Base, until


def payloads(test, sid, action, kind="CALL"):
    return [f["payload"] for f in test.frames(sid, kind, action)]


class StatusReporting(Base):
    async def test_2_1_reports_connector_status_with_notify_event_by_default(self):
        await self.accepted("CS-N", offer=("ocpp2.1",))
        events = payloads(self, "CS-N", "NotifyEvent")
        self.assertTrue(events)
        data = events[0]["eventData"][0]
        self.assertEqual((data["component"]["name"], data["variable"]["name"], data["actualValue"]),
                         ("Connector", "AvailabilityState", "Available"))
        self.assertFalse(payloads(self, "CS-N", "StatusNotification"))
        self.assertEqual(self.csms.stations["CS-N"].connectors, {"1/1": "Available"})

    async def test_2_1_deprecated_status_notification_still_works(self):
        st = self.station("CS-S", offer=("ocpp2.1",))
        st.set_option("StatusReport21", "StatusNotification")
        await st.power_on()
        await until(lambda: self.csms.stations.get("CS-S") and self.csms.stations["CS-S"].connectors)
        self.assertTrue(payloads(self, "CS-S", "StatusNotification"))
        self.assertFalse(payloads(self, "CS-S", "NotifyEvent"))
        self.assertTrue(any("deprecated" in (e.get("text") or "") for e in self.bus.history if e["type"] == "note"))

    async def test_2_0_1_has_no_notify_event_status_and_sends_the_boot_security_event(self):
        await self.accepted("CS-201", offer=("ocpp2.0.1",))
        self.assertTrue(payloads(self, "CS-201", "StatusNotification"))
        await until(lambda: payloads(self, "CS-201", "SecurityEventNotification"))
        self.assertEqual(payloads(self, "CS-201", "SecurityEventNotification")[0]["type"], "StartupOfTheDevice")

    async def test_1_6_minimum_status_duration_skips_short_statuses(self):
        st = self.station("CS-M", offer=("ocpp1.6",))
        st.set_option("MinimumStatusDuration", 1)
        await st.power_on()
        await until(lambda: st.accepted and self.csms.stations["CS-M"].connectors.get("1") == "Available")
        await st.plug(1)
        await st.unplug(1)                                    # Preparing for a moment only
        await until(lambda: any("MinimumStatusDuration" in (e.get("text") or "") for e in self.bus.history
                                if e["type"] == "note"), timeout=4)
        self.assertNotIn("Preparing", [p["status"] for p in payloads(self, "CS-M", "StatusNotification")])


class Transactions(Base):
    async def test_power_path_closed_start_point(self):
        st = self.station("CS-P")
        st.set_option("TxCtrlr.TxStartPoint", "PowerPathClosed")
        await st.power_on()
        await until(lambda: st.accepted)
        await st.plug(1)
        self.assertIsNone(st.evses[1].tx)                     # cable alone does not start it
        await st.present_token(1, "AXEL-0001")
        await until(lambda: payloads(self, "CS-P", "TransactionEvent"))
        started = payloads(self, "CS-P", "TransactionEvent")[0]
        self.assertEqual((started["eventType"], started["triggerReason"]), ("Started", "Authorized"))
        self.assertEqual(started["meterValue"][0]["sampledValue"][0]["context"], "Transaction.Begin")

    async def test_stop_point_ev_connected_keeps_the_transaction_after_the_card(self):
        st = self.station("CS-E")
        st.set_option("TxCtrlr.TxStopPoint", "EVConnected")
        await st.power_on()
        await until(lambda: st.accepted)
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        await st.present_token(1, "AXEL-0001")                # card again: authorization ends, not the transaction
        self.assertIsNotNone(st.evses[1].tx)
        await st.unplug(1)
        await until(lambda: [p for p in payloads(self, "CS-E", "TransactionEvent") if p["eventType"] == "Ended"])
        events = payloads(self, "CS-E", "TransactionEvent")
        self.assertIn("StopAuthorized", [p["triggerReason"] for p in events if p["eventType"] == "Updated"])
        ended = [p for p in events if p["eventType"] == "Ended"][0]
        self.assertEqual(ended["transactionInfo"]["stoppedReason"], "Local")    # E07 Figure 54: the driver stopped

    async def test_ev_pause_reports_suspended_ev(self):
        st = await self.accepted("CS-Z")
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        await st.ev_pause(1, True)
        states = lambda: [p["transactionInfo"]["chargingState"] for p in payloads(self, "CS-Z", "TransactionEvent")
                          if p["triggerReason"] == "ChargingStateChanged"]
        await until(lambda: "SuspendedEV" in states())
        self.assertEqual(states(), ["Charging", "SuspendedEV"])     # card → Charging (split event), then the pause
        self.assertFalse(st.evses[1].tx.charging)

    async def test_reset_on_idle_is_scheduled_during_a_transaction(self):
        st = await self.accepted("CS-R", offer=("ocpp2.0.1",))
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        r = await commands.run(self.csms, "CS-R", "reset", {"type": "OnIdle"})
        self.assertEqual(r["result"]["status"], "Scheduled")
        self.assertEqual(st.pending_reset, "OnIdle")


class Authorization(Base):
    async def test_offline_unknown_card_refused_when_not_allowed(self):
        st = await self.accepted("CS-U")
        st.set_option("AuthCtrlr.OfflineTxForUnknownIdEnabled", False)
        await st.drop_network()
        await until(lambda: not st.link)
        self.assertEqual(await st.authorize("UNKNOWN-99"), "Invalid")

    async def test_cache_and_local_pre_authorize(self):
        st = await self.accepted("CS-C")
        self.assertEqual(await st.authorize("AXEL-0001"), "Accepted")      # Authorize, then cached
        st.set_option("AuthCtrlr.LocalPreAuthorize", True)
        before = len(payloads(self, "CS-C", "Authorize"))
        self.assertEqual(await st.authorize("AXEL-0001"), "Accepted")
        self.assertEqual(len(payloads(self, "CS-C", "Authorize")), before)  # no Authorize this time
        r = await commands.run(self.csms, "CS-C", "clear_cache", {})
        self.assertEqual(r["result"]["status"], "Accepted")
        self.assertEqual(st.auth_cache, {})

    async def test_authorize_remote_start(self):
        st = await self.accepted("CS-AR")
        st.set_option("AuthCtrlr.AuthorizeRemoteStart", True)
        await commands.run(self.csms, "CS-AR", "request_start", {"connector": 1, "token": "FLEET-0042"})
        await until(lambda: payloads(self, "CS-AR", "Authorize"))
        await until(lambda: st.evses[1].auth_token == "FLEET-0042")

    async def test_cache_expiry_from_the_csms(self):
        st = await self.accepted("CS-X")
        self.csms.policy.update({"cache_expiry_minutes": 30})
        await st.authorize("AXEL-0001")
        answer = payloads(self, "CS-X", "Authorize", "CALLRESULT")[0]
        self.assertIn("cacheExpiryDateTime", answer["idTokenInfo"])

    async def test_1_6_invalid_id_without_stop_suspends_the_energy(self):
        st = await self.accepted("CS-I16", offer=("ocpp1.6",), connectors=2)
        st.set_option("TxCtrlr.StopTxOnInvalidId", False)
        await st.drop_network()
        await until(lambda: not st.link)
        await st.plug(1)
        await st.present_token(1, "BLOCKED-01")               # unknown offline → accepted locally
        await st.restore_network()
        await until(lambda: self.csms.stations["CS-I16"].connectors.get("1") == "SuspendedEVSE", timeout=12)
        self.assertIsNotNone(st.evses[1].tx)


class ConfigurationAccess(Base):
    async def test_options_are_device_model_variables(self):
        st = await self.accepted("CS-V", offer=("ocpp2.0.1",))
        r = await commands.run(self.csms, "CS-V", "set_heartbeat", {"value": "7"})
        self.assertTrue(r["ok"])
        self.assertEqual(st.set_variable("TxCtrlr.TxStartPoint", "Nonsense"), "Rejected")
        self.assertEqual(st.set_variable("TxCtrlr.TxStartPoint", "EVConnected"), "Accepted")
        self.assertEqual(st.set_variable("AuthCtrlr.LocalPreAuthorize", "true"), "Accepted")
        self.assertIs(st.opt("AuthCtrlr.LocalPreAuthorize"), True)

    async def test_1_6_configuration_keys_map_to_the_same_options(self):
        st = await self.accepted("CS-K16", offer=("ocpp1.6",), connectors=2)
        self.assertEqual(st.config_16("LocalPreAuthorize"), ("false", False))
        cp = self.csms.connections["CS-K16"]
        resp = await cp.call(cp.version.call.ChangeConfiguration(key="LocalPreAuthorize", value="true"))
        self.assertEqual(resp.status, "Accepted")
        self.assertIs(st.opt("AuthCtrlr.LocalPreAuthorize"), True)

    async def test_clock_is_set_from_the_csms(self):
        st = self.station("CS-CL")
        st.set_option("ClockErrorAtStart", -3600)
        await st.power_on()
        await until(lambda: st.accepted)
        self.assertLess(abs(st.clock_offset), 5)
        st2 = self.station("CS-CL2")
        st2.set_option("ClockErrorAtStart", -3600)
        st2.set_option("ClockCtrlr.TimeSource", "RealTimeClock")
        await st2.power_on()
        await until(lambda: st2.accepted)
        self.assertEqual(st2.clock_offset, -3600)

    async def test_clock_aligned_meter_values_when_idle(self):
        st = self.station("CS-AL", offer=("ocpp2.0.1",))
        st.set_option("AlignedDataCtrlr.Interval", 1)
        await st.power_on()
        await until(lambda: payloads(self, "CS-AL", "MeterValues"), timeout=6)
        value = payloads(self, "CS-AL", "MeterValues")[0]["meterValue"][0]["sampledValue"][0]
        self.assertEqual(value["context"], "Sample.Clock")

    def test_parse_rejects_bad_values(self):
        self.assertRaises(ValueError, parse, BY_KEY["TxCtrlr.TxStopPoint"], "")
        self.assertRaises(ValueError, parse, BY_KEY["AuthCacheCtrlr.Enabled"], "yes")
        self.assertEqual(parse(BY_KEY["SampledDataCtrlr.TxUpdatedMeasurands"], "SoC, Voltage"), "SoC,Voltage")


class Registration(Base):
    async def test_pending_then_trigger_boot(self):
        self.csms.policy.update({"pending_for": 2, "retry_interval": 30, "pending_actions": ["trigger_boot"],
                                 "pending_action_delay": 0})
        st = self.station("CS-PT")
        await st.power_on()
        await until(lambda: self.frames("CS-PT", "CALL", "TriggerMessage"), timeout=6)
        await until(lambda: st.registration == "Accepted")            # long before the 30 s retry

    async def test_pending_actions_read_and_configure_the_station(self):
        self.csms.policy.update({"pending_for": 30, "pending_action_delay": 0,
                                 "pending_actions": ["get_variables", "get_base_report", "set_variables"]})
        st = self.station("CS-PA", offer=("ocpp2.0.1",))
        await st.power_on()
        rec = lambda: self.csms.stations["CS-PA"]
        await until(lambda: self.frames("CS-PA", "CALL", "SetVariables"), timeout=8)
        self.assertEqual(st.registration, "Pending")
        for action in ("GetVariables", "GetBaseReport", "NotifyReport"):
            self.assertTrue(self.frames("CS-PA", "CALL", action), action)
        self.assertEqual(rec().variables.get("ChargingStation.Model"), "Playground-1")

    async def test_pending_then_rejected(self):
        self.csms.policy.update({"registration_mode": "pending_then_reject", "pending_for": 1})
        st = self.station("CS-PR")
        await st.power_on()
        await until(lambda: st.registration == "Pending")
        await until(lambda: st.registration == "Rejected", timeout=8)
        statuses = [p["status"] for p in payloads(self, "CS-PR", "BootNotification", "CALLRESULT")]
        self.assertEqual((statuses[0], statuses[-1]), ("Pending", "Rejected"))

    async def test_pending_forever(self):
        self.csms.policy.update({"registration_mode": "pending"})
        st = self.station("CS-PP")
        await st.power_on()
        await until(lambda: len(self.frames("CS-PP", "CALL", "BootNotification")) >= 3)
        self.assertEqual(st.registration, "Pending")


class StartSequence(Base):
    """E02 / E03 sequence diagrams: the trigger first (EVConnected), then ChargingStateChanged → Charging."""

    async def test_cable_first_then_card(self):
        st = await self.accepted("CS-E2", offer=("ocpp2.0.1",))
        st.set_option("TxCtrlr.TxStartPoint", "EVConnected")
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        await until(lambda: len(payloads(self, "CS-E2", "TransactionEvent")) >= 3)
        ev = [(p["eventType"], p["triggerReason"], p["transactionInfo"]["chargingState"])
              for p in payloads(self, "CS-E2", "TransactionEvent")][:3]
        self.assertEqual(ev, [("Started", "CablePluggedIn", "EVConnected"), ("Updated", "Authorized", "EVConnected"),
                              ("Updated", "ChargingStateChanged", "Charging")])

    async def test_card_first_then_cable(self):
        st = await self.accepted("CS-E3", offer=("ocpp2.0.1",))
        st.set_option("TxCtrlr.TxStartPoint", "Authorized")
        await st.present_token(1, "AXEL-0001")
        await st.plug(1)
        await until(lambda: len(payloads(self, "CS-E3", "TransactionEvent")) >= 3)
        ev = [(p["eventType"], p["triggerReason"], p["transactionInfo"]["chargingState"])
              for p in payloads(self, "CS-E3", "TransactionEvent")][:3]
        self.assertEqual(ev, [("Started", "Authorized", "Idle"), ("Updated", "CablePluggedIn", "EVConnected"),
                              ("Updated", "ChargingStateChanged", "Charging")])
        self.assertIn("idToken", payloads(self, "CS-E3", "TransactionEvent")[0])          # E03.FR.01


class GroupsAndEvses(Base):
    """C01 (2.x) and 1.6 §3.4 / §7.27: group cards, per-EVSE cards, NotAtThisLocation."""

    async def test_group_card_in_cache_ends_the_authorization_without_authorize(self):
        st = await self.accepted("CS-G1", offer=("ocpp2.0.1",))
        self.assertEqual(await st.authorize("FLEET-0043"), "Accepted")              # now cached with its group
        answer = payloads(self, "CS-G1", "Authorize", "CALLRESULT")[0]
        self.assertEqual(answer["idTokenInfo"]["groupIdToken"]["idToken"], "FLEET-GROUP")   # C01.FR.06
        await st.plug(1)
        await st.present_token(1, "FLEET-0042")
        await until(lambda: st.evses[1].auth_token == "FLEET-0042")
        before = len(payloads(self, "CS-G1", "Authorize"))
        await st.present_token(1, "FLEET-0043")                                    # C01.FR.03 (b)
        await until(lambda: st.evses[1].auth_token is None)
        self.assertEqual(len(payloads(self, "CS-G1", "Authorize")), before)

    async def test_group_card_not_cached_is_checked_with_authorize(self):
        st = await self.accepted("CS-G2", offer=("ocpp2.1",))
        await st.plug(1)
        await st.present_token(1, "FLEET-0042")
        await until(lambda: st.evses[1].auth_token == "FLEET-0042")
        st.auth_cache.pop("FLEET-0043", None)
        await st.present_token(1, "FLEET-0043")
        await until(lambda: st.evses[1].auth_token is None)
        self.assertEqual(payloads(self, "CS-G2", "Authorize")[-1]["idToken"]["idToken"], "FLEET-0043")

    async def test_other_card_without_group_is_refused(self):
        st = await self.accepted("CS-G3", offer=("ocpp2.0.1",))
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        await until(lambda: st.evses[1].auth_token == "AXEL-0001")
        await st.present_token(1, "FLEET-0042")
        self.assertEqual(st.evses[1].auth_token, "AXEL-0001")                      # C01.FR.23

    async def test_evse_list_limits_where_the_card_charges(self):
        st = await self.accepted("CS-E", offer=("ocpp2.0.1",), evses=2)
        self.assertEqual(await st.authorize("EVSE1-ONLY", 1), "Accepted")
        self.assertEqual(payloads(self, "CS-E", "Authorize", "CALLRESULT")[0]["idTokenInfo"]["evseId"], [1])  # FR.20
        self.assertEqual(await st.authorize("EVSE1-ONLY", 2), "NotAllowedOnThisEvse")                         # FR.21
        await st.present_token(2, "EVSE1-ONLY")
        self.assertIsNone(st.evses[2].auth_token)

    async def test_not_at_this_location(self):
        st = await self.accepted("CS-L", offer=("ocpp2.0.1",))
        self.assertEqual(await st.authorize("OTHER-SITE"), "NotAtThisLocation")                               # FR.22
        self.assertNotIn("evseId", payloads(self, "CS-L", "Authorize", "CALLRESULT")[0]["idTokenInfo"])

    async def test_1_6_parent_id_tag_lets_the_group_stop(self):
        st = await self.accepted("CS-P16", offer=("ocpp1.6",), connectors=2)
        await st.plug(1)
        await st.present_token(1, "FLEET-0042")
        await until(lambda: st.evses[1].tx is not None)
        self.assertEqual(payloads(self, "CS-P16", "Authorize", "CALLRESULT")[0]["idTagInfo"]["parentIdTag"], "FLEET-GROUP")
        st.auth_cache.pop("FLEET-0043", None)
        await st.present_token(1, "FLEET-0043")
        await until(lambda: payloads(self, "CS-P16", "StopTransaction"))
        self.assertEqual(payloads(self, "CS-P16", "StopTransaction")[0]["idTag"], "FLEET-0043")

    async def test_1_6_cannot_name_evses_so_the_start_is_refused(self):
        st = await self.accepted("CS-E16", offer=("ocpp1.6",), evses=2, connectors=3)
        self.assertEqual(await st.authorize("OTHER-SITE"), "Invalid")             # no NotAtThisLocation in 1.6
        await st.plug(2)
        await st.present_token(2, "EVSE1-ONLY")                                    # Authorize.conf says Accepted
        await until(lambda: payloads(self, "CS-E16", "StartTransaction", "CALLRESULT"))
        self.assertEqual(payloads(self, "CS-E16", "StartTransaction", "CALLRESULT")[0]["idTagInfo"]["status"], "Invalid")


class MeterRegister(Base):
    """J02.FR.16/17: lifetime register, never re-based to zero; the CSMS checks continuity."""

    async def test_register_is_not_rebased_and_continues(self):
        st = await self.accepted("CS-J2", offer=("ocpp2.0.1",))
        st.set_option("TxCtrlr.TxStartPoint", "EVConnected")
        for _ in range(2):
            await st.plug(1)
            await st.present_token(1, "AXEL-0001")
            await until(lambda: st.evses[1].tx and st.evses[1].tx.energy_wh > 2, timeout=6)
            await st.unplug(1)
            await until(lambda: st.evses[1].tx is None)
        starts = [p["meterValue"][0]["sampledValue"][0]["value"] for p in payloads(self, "CS-J2", "TransactionEvent")
                  if p["eventType"] == "Started"]
        self.assertGreater(starts[0], 1_000_000)                          # not re-based to zero
        txs = list(self.csms.stations["CS-J2"].transactions.values())
        self.assertAlmostEqual(txs[1].start_wh, txs[0].register_wh, delta=1)
        self.assertTrue(all(0 < t.energy_wh < 100 for t in txs))         # energy = last - first
        self.assertTrue(any("where the previous one ended" in (e.get("text") or "") for e in self.bus.history))

    async def test_1_6_meter_start_is_the_register(self):
        st = await self.accepted("CS-J16", offer=("ocpp1.6",), connectors=2)
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        await until(lambda: payloads(self, "CS-J16", "StartTransaction"))
        self.assertGreater(payloads(self, "CS-J16", "StartTransaction")[0]["meterStart"], 1_000_000)

    async def test_1_6_values_are_plain_decimals(self):
        st = await self.accepted("CS-JD", offer=("ocpp1.6",), connectors=2)
        st.set_option("SampledDataCtrlr.TxUpdatedInterval", 1)
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        await until(lambda: payloads(self, "CS-JD", "MeterValues"), timeout=6)
        value = payloads(self, "CS-JD", "MeterValues")[0]["meterValue"][0]["sampledValue"][0]["value"]
        self.assertNotIn("e", value.lower())                               # 1.6 §7.43: Raw decimal
        self.assertGreater(float(value), 1_000_000)

    async def test_interval_zero_sends_no_periodic_values(self):
        st = await self.accepted("CS-J0", offer=("ocpp2.0.1",))
        st.set_option("SampledDataCtrlr.TxUpdatedInterval", 0)
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        await asyncio.sleep(3)
        self.assertFalse([p for p in payloads(self, "CS-J0", "TransactionEvent") if p["triggerReason"] == "MeterValuePeriodic"])


class StopSequence(Base):
    """E06 / E07 / E09 / E10 and 1.6 §4.10: how a transaction ends."""

    def ev(self, sid):
        return [(p["eventType"], p["triggerReason"], p["transactionInfo"]["chargingState"],
                 p["transactionInfo"].get("stoppedReason")) for p in payloads(self, sid, "TransactionEvent")]

    async def charging(self, sid, **options):
        st = self.station(sid, offer=("ocpp2.0.1",))
        for key, value in options.items():
            st.set_option(key.replace("__", "."), value)
        await st.power_on()
        await until(lambda: st.accepted)
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        await until(lambda: ("Updated", "ChargingStateChanged", "Charging", None) in self.ev(sid))
        return st

    async def test_card_again_ends_the_transaction_when_authorized_is_a_stop_point(self):
        st = await self.charging("CS-S1")
        await st.present_token(1, "AXEL-0001")
        await until(lambda: self.ev("CS-S1")[-1][0] == "Ended")
        self.assertEqual(self.ev("CS-S1")[-1], ("Ended", "StopAuthorized", "EVConnected", "Local"))
        self.assertEqual(payloads(self, "CS-S1", "TransactionEvent")[-1]["idToken"]["idToken"], "AXEL-0001")  # E07.FR.02
        self.assertTrue(any("E06.FR.10" in (e.get("ref") or "") for e in self.bus.history if e["type"] == "note"))

    async def test_card_again_with_ev_connected_stop_point_sends_two_updates_then_ended_local(self):
        st = await self.charging("CS-S2", TxCtrlr__TxStopPoint="EVConnected")
        await st.present_token(1, "AXEL-0001")
        await st.unplug(1)
        await until(lambda: self.ev("CS-S2")[-1][0] == "Ended")
        self.assertEqual(self.ev("CS-S2")[-3:], [("Updated", "StopAuthorized", "Charging", None),
                                                 ("Updated", "ChargingStateChanged", "EVConnected", None),
                                                 ("Ended", "EVCommunicationLost", "Idle", "Local")])

    async def test_unplug_while_charging_ends_with_ev_disconnected(self):
        st = await self.charging("CS-S3")
        await st.unplug(1)
        await until(lambda: self.ev("CS-S3")[-1][0] == "Ended")
        self.assertEqual(self.ev("CS-S3")[-1], ("Ended", "EVCommunicationLost", "Idle", "EVDisconnected"))

    async def test_e09_unplug_at_the_car_deauthorizes(self):
        st = await self.charging("CS-S4", TxCtrlr__TxStopPoint="Authorized")
        await st.unplug(1)
        await until(lambda: self.ev("CS-S4")[-1][0] == "Ended")
        self.assertEqual(self.ev("CS-S4")[-1], ("Ended", "EVCommunicationLost", "Idle", "EVDisconnected"))

    async def test_e10_unplug_at_the_car_only_suspends(self):
        st = await self.charging("CS-S5", TxCtrlr__TxStopPoint="Authorized", TxCtrlr__StopTxOnEVSideDisconnect=False)
        await st.unplug(1)
        await until(lambda: self.ev("CS-S5")[-1][1] == "EVCommunicationLost")
        self.assertEqual(self.ev("CS-S5")[-1], ("Updated", "EVCommunicationLost", "SuspendedEV", None))
        self.assertIsNotNone(st.evses[1].tx)
        self.assertEqual(st.evses[1].status, "Occupied")               # the cable stays locked in the station
        await st.plug(1)
        await until(lambda: self.ev("CS-S5")[-1][1] == "CablePluggedIn")
        self.assertEqual(self.ev("CS-S5")[-1], ("Updated", "CablePluggedIn", "Charging", None))
        await st.unplug(1)
        await st.present_token(1, "AXEL-0001")
        await until(lambda: self.ev("CS-S5")[-1][0] == "Ended")
        self.assertEqual(self.ev("CS-S5")[-1][:2], ("Ended", "StopAuthorized"))

    async def test_omitted_local_reason_is_read_as_local(self):
        st = await self.charging("CS-S6", OmitLocalStoppedReason=True)
        await st.present_token(1, "AXEL-0001")
        await until(lambda: self.ev("CS-S6")[-1][0] == "Ended")
        self.assertIsNone(self.ev("CS-S6")[-1][3])
        tx = next(iter(self.csms.stations["CS-S6"].transactions.values()))
        self.assertEqual(tx.stopped_reason, "Local")

    async def test_1_6_stop_by_card_then_finishing(self):
        st = await self.accepted("CS-S7", offer=("ocpp1.6",), connectors=2)
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        await until(lambda: payloads(self, "CS-S7", "StartTransaction", "CALLRESULT"))
        await st.present_token(1, "AXEL-0001")
        await until(lambda: payloads(self, "CS-S7", "StopTransaction"))
        stop = payloads(self, "CS-S7", "StopTransaction")[0]
        self.assertEqual((stop["reason"], stop["idTag"]), ("Local", "AXEL-0001"))
        await until(lambda: "Finishing" in [p["status"] for p in payloads(self, "CS-S7", "StatusNotification")])


class RemoteControl(Base):
    """F01 / F02 / F03 and 1.6 §5.11 / §5.12: the CSMS starts and stops sessions."""

    def ev(self, sid):
        return [(p["eventType"], p["triggerReason"], p["transactionInfo"]["chargingState"],
                 p["transactionInfo"].get("remoteStartId"), p["transactionInfo"].get("stoppedReason"))
                for p in payloads(self, sid, "TransactionEvent")]

    async def station2(self, sid, **options):
        st = self.station(sid, offer=("ocpp2.0.1",))
        for key, value in options.items():
            st.set_option(key.replace("__", "."), value)
        await st.power_on()
        await until(lambda: st.accepted)
        return st

    async def start(self, sid, token="AXEL-0001"):
        return await commands.run(self.csms, sid, "request_start", {"connector": 1, "token": token})

    async def test_f01_cable_first_answer_has_the_transaction_id(self):
        st = await self.station2("CS-F1")
        await st.plug(1)
        await until(lambda: self.ev("CS-F1"))
        tx_id = st.evses[1].tx.id
        r = await self.start("CS-F1")
        self.assertEqual((r["result"]["status"], r["result"]["transaction_id"]), ("Accepted", tx_id))   # F01.FR.13
        await until(lambda: self.ev("CS-F1")[-1][1] == "RemoteStart")
        last = self.ev("CS-F1")[-1]
        self.assertEqual(last[:3], ("Updated", "RemoteStart", "Charging"))                            # F01 Figure 64
        self.assertIsNotNone(last[3])                                                                 # F01.FR.25

    async def test_f02_remote_first_with_ev_connected_start_point(self):
        st = await self.station2("CS-F2", TxCtrlr__TxStartPoint="EVConnected")
        r = await self.start("CS-F2")
        self.assertEqual(r["result"]["status"], "Accepted")
        await asyncio.sleep(0.5)
        self.assertEqual(self.ev("CS-F2"), [])                       # no transaction before the cable
        await st.plug(1)
        await until(lambda: len(self.ev("CS-F2")) >= 2)
        started, charging = self.ev("CS-F2")[:2]
        self.assertEqual(started[:3], ("Started", "RemoteStart", "EVConnected"))                     # F02.FR.21
        self.assertIsNotNone(started[3])                                                              # F02.FR.01
        self.assertEqual(charging[:3], ("Updated", "ChargingStateChanged", "Charging"))
        self.assertIn("idToken", payloads(self, "CS-F2", "TransactionEvent")[0])

    async def test_f02_remote_first_with_authorized_start_point(self):
        st = await self.station2("CS-F3")
        await self.start("CS-F3")
        await until(lambda: self.ev("CS-F3"))
        self.assertEqual(self.ev("CS-F3")[0][:3], ("Started", "RemoteStart", "Idle"))                # F02 Figure 65
        await st.plug(1)
        await until(lambda: len(self.ev("CS-F3")) >= 3)
        self.assertEqual([e[1] for e in self.ev("CS-F3")[1:3]], ["CablePluggedIn", "ChargingStateChanged"])

    async def test_f01_authorized_evse_is_rejected(self):
        st = await self.station2("CS-F4")
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        r = await self.start("CS-F4")
        self.assertEqual(r["result"]["status"], "Rejected")                                          # F01.FR.24

    async def test_f03_remote_stop_ends_when_authorized_is_a_stop_point(self):
        st = await self.station2("CS-F5")
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        tx_id = st.evses[1].tx.id
        r = await commands.run(self.csms, "CS-F5", "request_stop", {"transaction_id": tx_id})
        self.assertEqual(r["result"]["status"], "Accepted")                                          # F03.FR.07
        await until(lambda: self.ev("CS-F5")[-1][0] == "Ended")
        self.assertEqual(self.ev("CS-F5")[-1][1:], ("RemoteStop", "EVConnected", None, "Remote"))   # F03.FR.03

    async def test_f03_remote_stop_with_ev_connected_waits_for_the_unplug(self):
        st = await self.station2("CS-F6", TxCtrlr__TxStopPoint="EVConnected")
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        await until(lambda: ("Updated", "ChargingStateChanged", "Charging", None, None) in self.ev("CS-F6"))
        await commands.run(self.csms, "CS-F6", "request_stop", {"transaction_id": st.evses[1].tx.id})
        await until(lambda: self.ev("CS-F6")[-1][1] == "RemoteStop")
        self.assertEqual(self.ev("CS-F6")[-1][:3], ("Updated", "RemoteStop", "EVConnected"))         # F03.FR.02
        await st.unplug(1)
        await until(lambda: self.ev("CS-F6")[-1][0] == "Ended")
        self.assertEqual(self.ev("CS-F6")[-1][4], "Remote")                                          # Figure 67

    async def test_f03_unknown_transaction_is_rejected(self):
        await self.station2("CS-F7")
        r = await commands.run(self.csms, "CS-F7", "request_stop", {"transaction_id": "nope"})
        self.assertEqual(r["result"]["status"], "Rejected")                                          # F03.FR.08

    async def test_1_6_remote_start_then_remote_stop(self):
        st = await self.accepted("CS-F8", offer=("ocpp1.6",), connectors=2)
        await st.plug(1)
        r = await commands.run(self.csms, "CS-F8", "request_start", {"connector": 1, "token": "AXEL-0001"})
        self.assertEqual(r["result"]["status"], "Accepted")
        await until(lambda: st.evses[1].tx is not None and st.evses[1].tx.server_id is not None)
        r = await commands.run(self.csms, "CS-F8", "request_stop", {"transaction_id": st.evses[1].tx.server_id})
        self.assertEqual(r["result"]["status"], "Accepted")
        await until(lambda: payloads(self, "CS-F8", "StopTransaction"))
        self.assertEqual(payloads(self, "CS-F8", "StopTransaction")[0]["reason"], "Remote")


class AvailabilityAndReset(Base):
    """G03 / G04 and B11 / B12 (1.6 §5.2 / §5.14)."""

    def statuses(self, sid, evse=1):
        return [p["connectorStatus"] for p in payloads(self, sid, "StatusNotification") if p["evseId"] == evse]

    async def ca(self, sid, status, connector=0):
        return (await commands.run(self.csms, sid, "change_availability",
                                   {"operational_status": status, "connector": connector}))["result"]["status"]

    async def test_g03_evse_inoperative_then_same_again(self):
        st = await self.accepted("CS-A1", offer=("ocpp2.0.1",), evses=2)
        self.assertEqual(await self.ca("CS-A1", "Inoperative", 1), "Accepted")
        await until(lambda: self.statuses("CS-A1")[-1:] == ["Unavailable"])
        n = len(self.statuses("CS-A1"))
        self.assertEqual(await self.ca("CS-A1", "Inoperative", 1), "Accepted")              # G03.FR.03
        await asyncio.sleep(0.5)
        self.assertEqual(len(self.statuses("CS-A1")), n)                                    # nothing changed, nothing sent
        self.assertEqual(st.evses[2].status, "Available")

    async def test_g03_scheduled_during_a_transaction(self):
        st = await self.accepted("CS-A2", offer=("ocpp2.0.1",))
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        self.assertEqual(await self.ca("CS-A2", "Inoperative", 1), "Scheduled")             # G03.FR.05
        await st.present_token(1, "AXEL-0001")
        await st.unplug(1)
        await until(lambda: self.statuses("CS-A2")[-1:] == ["Unavailable"])

    async def test_g04_levels_are_separate_states(self):
        st = await self.accepted("CS-A3", offer=("ocpp2.0.1",), evses=2)
        await self.ca("CS-A3", "Inoperative", 1)
        await self.ca("CS-A3", "Inoperative", 0)
        await until(lambda: self.statuses("CS-A3", 2)[-1:] == ["Unavailable"])
        await self.ca("CS-A3", "Operative", 0)
        await until(lambda: self.statuses("CS-A3", 2)[-1:] == ["Available"])
        self.assertEqual(st.evses[1].status, "Unavailable")                                 # Note 1: EVSE 1 stays off

    async def test_g03_availability_survives_a_reset(self):
        st = await self.accepted("CS-A4", offer=("ocpp2.0.1",))
        await self.ca("CS-A4", "Inoperative", 1)
        boots = self.csms.stations["CS-A4"].boots
        await commands.run(self.csms, "CS-A4", "reset", {"type": "Immediate"})
        await until(lambda: self.csms.stations["CS-A4"].boots > boots and st.registration == "Accepted")
        await until(lambda: len(self.statuses("CS-A4")) >= 3)
        self.assertEqual(self.statuses("CS-A4")[-1], "Unavailable")                         # G03.FR.08 / B11.FR.02

    async def test_b12_immediate_reset_ends_the_transaction_first(self):
        st = await self.accepted("CS-A5", offer=("ocpp2.0.1",))
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        boots = self.csms.stations["CS-A5"].boots
        r = await commands.run(self.csms, "CS-A5", "reset", {"type": "Immediate"})
        self.assertEqual(r["result"]["status"], "Accepted")                                 # B12.FR.02
        await until(lambda: [p for p in payloads(self, "CS-A5", "TransactionEvent") if p["eventType"] == "Ended"])
        ended = [p for p in payloads(self, "CS-A5", "TransactionEvent") if p["eventType"] == "Ended"][0]
        self.assertEqual((ended["triggerReason"], ended["transactionInfo"]["stoppedReason"]),
                         ("ResetCommand", "ImmediateReset"))                                # B12.FR.04
        await until(lambda: self.csms.stations["CS-A5"].boots > boots)

    async def test_b12_on_idle_waits_for_the_transaction(self):
        st = await self.accepted("CS-A6", offer=("ocpp2.0.1",))
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        boots = self.csms.stations["CS-A6"].boots
        r = await commands.run(self.csms, "CS-A6", "reset", {"type": "OnIdle"})
        self.assertEqual(r["result"]["status"], "Scheduled")                                # B12.FR.01
        await asyncio.sleep(0.8)
        self.assertEqual(self.csms.stations["CS-A6"].boots, boots)
        await st.present_token(1, "AXEL-0001")
        await until(lambda: self.csms.stations["CS-A6"].boots > boots)

    async def test_b11_reset_one_evse_without_reboot(self):
        st = await self.accepted("CS-A7", offer=("ocpp2.0.1",))
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        boots = self.csms.stations["CS-A7"].boots
        r = await commands.run(self.csms, "CS-A7", "reset", {"type": "Immediate", "evse": 1})
        self.assertEqual(r["result"]["status"], "Accepted")
        await until(lambda: self.statuses("CS-A7")[-2:] == ["Unavailable", "Occupied"])     # B12.FR.08, Figure 21b
        ended = [p for p in payloads(self, "CS-A7", "TransactionEvent") if p["eventType"] == "Ended"][0]
        self.assertEqual(ended["transactionInfo"]["stoppedReason"], "ImmediateReset")
        self.assertEqual(self.csms.stations["CS-A7"].boots, boots)          # no reboot

    async def test_1_6_hard_reset_stops_the_transaction(self):
        st = await self.accepted("CS-A8", offer=("ocpp1.6",), connectors=2)
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        await until(lambda: st.evses[1].tx is not None and st.evses[1].tx.server_id is not None)
        await commands.run(self.csms, "CS-A8", "reset", {"type": "Hard"})
        await until(lambda: payloads(self, "CS-A8", "StopTransaction"))
        self.assertEqual(payloads(self, "CS-A8", "StopTransaction")[0]["reason"], "HardReset")


class VariablesAndReports(Base):
    """B05 / B06 / B07 and 1.6 GetConfiguration / ChangeConfiguration."""

    async def test_b06_statuses_and_attribute_type(self):
        await self.accepted("CS-V1", offer=("ocpp2.0.1",))
        r = (await commands.run(self.csms, "CS-V1", "read_edge", {}))["result"]["get_variable_result"]
        self.assertEqual([x["attribute_status"] for x in r],
                         ["Accepted", "UnknownComponent", "UnknownVariable", "NotSupportedAttributeType"])
        self.assertEqual([x["attribute_type"] for x in r], ["Actual", "Actual", "Actual", "Target"])   # B06.FR.03/11
        self.assertEqual([("attribute_value" in x) for x in r], [True, False, False, False])          # B06.FR.06-08

    async def test_b05_statuses(self):
        st = await self.accepted("CS-V2", offer=("ocpp2.0.1",))
        r = (await commands.run(self.csms, "CS-V2", "set_edge", {}))["result"]["set_variable_result"]
        self.assertEqual([x["attribute_status"] for x in r], ["Rejected", "Rejected", "UnknownComponent", "Accepted"])
        self.assertEqual(st.var("OCPPCommCtrlr.HeartbeatInterval"), 30)
        self.assertEqual(len(r), 4)                                                                     # B05.FR.01

    async def test_b06_too_many_items_is_a_callerror(self):
        await self.accepted("CS-V3", offer=("ocpp2.0.1",))
        r = await commands.run(self.csms, "CS-V3", "read_many", {})
        self.assertEqual(r.get("error"), "OccurrenceConstraintViolation")                              # B06.FR.16

    async def test_b07_full_inventory_in_parts(self):
        st = await self.accepted("CS-V4", offer=("ocpp2.0.1",))
        r = await commands.run(self.csms, "CS-V4", "full_report", {"base": "FullInventory"})
        self.assertEqual(r["result"]["status"], "Accepted")
        await until(lambda: any(not p.get("tbc", False) for p in payloads(self, "CS-V4", "NotifyReport")))
        parts = payloads(self, "CS-V4", "NotifyReport")
        self.assertGreater(len(parts), 1)
        self.assertEqual([p["seqNo"] for p in parts], list(range(len(parts))))                           # B07.FR.10
        self.assertEqual({p["requestId"] for p in parts}, {parts[0]["requestId"]})                     # B07.FR.04
        self.assertEqual([p.get("tbc", False) for p in parts], [True] * (len(parts) - 1) + [False])
        items = [i for p in parts for i in p["reportData"]]
        self.assertEqual(len(items), len(st.variables))
        self.assertTrue(all("variableCharacteristics" in i for i in items))                            # B07.FR.08

    async def test_b07_configuration_and_summary(self):
        st = await self.accepted("CS-V5", offer=("ocpp2.0.1",))
        await commands.run(self.csms, "CS-V5", "full_report", {"base": "ConfigurationInventory"})
        await until(lambda: any(not p.get("tbc", False) for p in payloads(self, "CS-V5", "NotifyReport")))
        items = [i for p in payloads(self, "CS-V5", "NotifyReport") for i in p["reportData"]]
        self.assertTrue(items and all(i["variableAttribute"][0]["mutability"] == "ReadWrite" for i in items))  # FR.07
        n = len(payloads(self, "CS-V5", "NotifyReport"))
        await commands.run(self.csms, "CS-V5", "full_report", {"base": "SummaryInventory"})
        await until(lambda: len(payloads(self, "CS-V5", "NotifyReport")) > n)
        summary = payloads(self, "CS-V5", "NotifyReport")[-1]["reportData"]
        self.assertEqual({i["variable"]["name"] for i in summary}, {"AvailabilityState"})               # FR.09

    async def test_1_6_unknown_keys(self):
        await self.accepted("CS-V6", offer=("ocpp1.6",), connectors=2)
        r = (await commands.run(self.csms, "CS-V6", "read_edge", {}))["result"]
        self.assertEqual(r["unknown_key"], ["NoSuchKey"])
        r = (await commands.run(self.csms, "CS-V6", "set_edge", {}))["result"]
        self.assertEqual(r["status"], "NotSupported")


class OutageAndReconnect(Base):
    """Part 4 §4.1.1 / §5.4, Part 2 §3.2, B04: a request times out, the station reconnects without a new boot."""

    async def test_timeout_drop_and_reconnect_without_boot(self):
        st = self.station("CS-O1", offer=("ocpp2.0.1",))
        st.variables["OCPPCommCtrlr.MessageTimeout[Default]"][0] = 1
        await st.power_on()
        await until(lambda: st.accepted)
        boots = self.csms.stations["CS-O1"].boots
        self.csms.policy.fault_blackhole = True
        await until(lambda: any("MessageTimeout" in (e.get("text") or "") for e in self.bus.history if e["type"] == "note"),
                    timeout=8)
        self.csms.policy.fault_blackhole = False
        await until(lambda: any("Reconnected without a new BootNotification" in (e.get("text") or "")
                                for e in self.bus.history if e["type"] == "note"), timeout=10)
        self.assertEqual(self.csms.stations["CS-O1"].boots, boots)                  # §5.4: no new BootNotification
        await until(lambda: len(self.frames("CS-O1", "CALL", "Heartbeat")) >= 1, timeout=8)

    async def test_csms_marks_a_silent_station_unreachable(self):
        self.csms.policy.heartbeat_interval = 1
        st = await self.accepted("CS-O2", offer=("ocpp2.0.1",))
        st.variables["OCPPCommCtrlr.MessageTimeout[Default]"][0] = 30
        self.csms.policy.fault_blackhole = True
        await until(lambda: self.csms.stations["CS-O2"].unreachable, timeout=12)
        self.csms.policy.fault_blackhole = False

    async def test_status_change_during_outage_is_reported_after_reconnect(self):
        st = self.station("CS-O3", offer=("ocpp2.0.1",))
        st.variables["OCPPCommCtrlr.MessageTimeout[Default]"][0] = 2
        await st.power_on()
        await until(lambda: st.accepted)
        await st.plug(1)
        await until(lambda: [p for p in payloads(self, "CS-O3", "StatusNotification") if p["connectorStatus"] == "Occupied"])
        self.csms.policy.fault_blackhole = True
        await asyncio.sleep(0.3)
        asyncio.ensure_future(st.unplug(1))              # its StatusNotification is lost or waits behind a timed-out CALL
        await until(lambda: any("MessageTimeout" in (e.get("text") or "") for e in self.bus.history if e["type"] == "note"),
                    timeout=8)
        self.csms.policy.fault_blackhole = False
        await until(lambda: [p for p in payloads(self, "CS-O3", "StatusNotification") if p["connectorStatus"] == "Available"
                             and p["evseId"] == 1 and p["timestamp"] > "0"][1:], timeout=12)       # B04.FR.02


class TriggerAndOffline(Base):
    """F06 Trigger message (1.6 §5.17) and E04 / E11 / E12 offline transactions (1.6 §3.7)."""

    async def trig(self, sid, message, connector=0):
        return (await commands.run(self.csms, sid, "trigger", {"message": message, "connector": connector}))["result"]["status"]

    async def test_boot_trigger_after_accepted_is_rejected(self):
        await self.accepted("CS-T1", offer=("ocpp2.0.1",))
        self.assertEqual(await self.trig("CS-T1", "BootNotification"), "Rejected")                 # F06.FR.17

    async def test_transaction_event_trigger(self):
        st = await self.accepted("CS-T2", offer=("ocpp2.0.1",))
        self.assertEqual(await self.trig("CS-T2", "TransactionEvent", 1), "Rejected")              # nothing running
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        self.assertEqual(await self.trig("CS-T2", "TransactionEvent", 1), "Accepted")
        await until(lambda: any(p["triggerReason"] == "Trigger" for p in payloads(self, "CS-T2", "TransactionEvent")))
        p = [p for p in payloads(self, "CS-T2", "TransactionEvent") if p["triggerReason"] == "Trigger"][0]
        self.assertIn("chargingState", p["transactionInfo"])                                      # F06.FR.07

    async def test_status_trigger_names_a_connector(self):
        await self.accepted("CS-T3", offer=("ocpp2.0.1",), evses=2)
        n = len(payloads(self, "CS-T3", "StatusNotification"))
        self.assertEqual(await self.trig("CS-T3", "StatusNotification", 2), "Accepted")
        req = [f["payload"] for f in self.frames("CS-T3", "CALL", "TriggerMessage")][-1]
        self.assertEqual(req["evse"], {"id": 2, "connectorId": 1})                                # F06.FR.13
        await until(lambda: len(payloads(self, "CS-T3", "StatusNotification")) > n)
        self.assertEqual(payloads(self, "CS-T3", "StatusNotification")[-1]["evseId"], 2)

    async def test_meter_values_trigger_uses_aligned_measurands_and_log_status(self):
        st = await self.accepted("CS-T4", offer=("ocpp2.0.1",))
        st.set_option("AlignedDataCtrlr.Measurands", "Voltage")
        self.assertEqual(await self.trig("CS-T4", "MeterValues", 1), "Accepted")
        await until(lambda: payloads(self, "CS-T4", "MeterValues"))
        sv = payloads(self, "CS-T4", "MeterValues")[-1]["meterValue"][0]["sampledValue"]
        self.assertEqual([x["measurand"] for x in sv], ["Voltage"])                                # F06.FR.06
        self.assertEqual(await self.trig("CS-T4", "LogStatusNotification"), "Accepted")
        await until(lambda: payloads(self, "CS-T4", "LogStatusNotification"))
        self.assertEqual(payloads(self, "CS-T4", "LogStatusNotification")[0]["status"], "Idle")    # F06.FR.15

    async def test_1_6_boot_trigger_still_allowed_and_status_for_all(self):
        await self.accepted("CS-T5", offer=("ocpp1.6",), connectors=2)
        r = await commands.run(self.csms, "CS-T5", "trigger", {"message": "StatusNotification", "connector": "all"})
        self.assertEqual(r["result"]["status"], "Accepted")
        n = len(payloads(self, "CS-T5", "StatusNotification"))
        await until(lambda: len(payloads(self, "CS-T5", "StatusNotification")) >= n + 1)

    async def test_offline_transaction_is_sent_after_reconnect(self):
        st = await self.accepted("CS-T6", offer=("ocpp2.0.1",))
        await st.drop_network()
        await until(lambda: not st.link)
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")                       # authorized offline (LocalAuthorizeOffline)
        await asyncio.sleep(0.3)
        await st.present_token(1, "AXEL-0001")
        await st.unplug(1)
        self.assertFalse(payloads(self, "CS-T6", "TransactionEvent"))   # nothing reached the CSMS yet (E04.FR.01)
        await st.restore_network()
        await until(lambda: [p for p in payloads(self, "CS-T6", "TransactionEvent") if p["eventType"] == "Ended"], timeout=15)
        evs = payloads(self, "CS-T6", "TransactionEvent")
        self.assertTrue(all(p.get("offline") for p in evs))                                       # E04.FR.03
        self.assertEqual([p["seqNo"] for p in evs], list(range(len(evs))))                         # E04.FR.04
        tx = next(iter(self.csms.stations["CS-T6"].transactions.values()))
        self.assertEqual(tx.offline_events, len(evs))

    async def test_1_6_offline_session_keeps_its_own_times_and_meter(self):
        st = await self.accepted("CS-T7", offer=("ocpp1.6",), connectors=2)
        await st.drop_network()
        await until(lambda: not st.link)
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        await asyncio.sleep(2.2)                                      # energy flows while offline
        await st.present_token(1, "AXEL-0001")
        await asyncio.sleep(1.5)
        await st.restore_network()
        await until(lambda: payloads(self, "CS-T7", "StopTransaction"), timeout=15)
        start = payloads(self, "CS-T7", "StartTransaction")[0]
        stop = payloads(self, "CS-T7", "StopTransaction")[0]
        self.assertLess(start["timestamp"], stop["timestamp"])
        self.assertGreater(stop["meterStop"], start["meterStart"])                                  # 1.6 §3.7


class LocalListAndCache(Base):
    """C10 / C11 cache, C13 / C14 use of the Local Authorization List, D01 / D02 (1.6 §3.5, §5.10, §5.15)."""

    async def run_cmd(self, sid, name, **args):
        return (await commands.run(self.csms, sid, name, args))["result"]

    async def test_full_differential_and_version(self):
        st = await self.accepted("CS-L1", offer=("ocpp2.0.1",))
        self.assertEqual((await self.run_cmd("CS-L1", "local_version"))["version_number"], 0)               # D02.FR.02
        self.assertEqual((await self.run_cmd("CS-L1", "local_full"))["status"], "Accepted")
        self.assertEqual(st.local_list_version, 1)
        self.assertNotIn("LOCAL-0007", st.local_list)
        self.assertEqual((await self.run_cmd("CS-L1", "local_add"))["status"], "Accepted")
        self.assertIn("LOCAL-0007", st.local_list)                                                         # D01.FR.16
        self.assertNotIn("EXPIRED-01", st.local_list)                                                      # D01.FR.17
        self.assertEqual((await self.run_cmd("CS-L1", "local_stale"))["status"], "VersionMismatch")        # D01.FR.19
        self.assertEqual((await self.run_cmd("CS-L1", "local_version"))["version_number"], 2)              # D02.FR.01
        self.assertEqual(st.var("LocalAuthListCtrlr.Entries"), len(st.local_list))                         # D01.FR.12
        await self.run_cmd("CS-L1", "clear_cache")
        self.assertIn("LOCAL-0007", st.local_list)                                                         # C11: list stays

    async def test_online_list_priority(self):
        st = await self.accepted("CS-L2", offer=("ocpp2.0.1",))
        await self.run_cmd("CS-L2", "local_full")
        n = len(self.frames("CS-L2", "CALL", "Authorize"))
        await st.plug(1)
        await st.present_token(1, "AXEL-0001")
        await until(lambda: any(p.get("idToken") for p in payloads(self, "CS-L2", "TransactionEvent")))
        self.assertEqual(len(self.frames("CS-L2", "CALL", "Authorize")), n)                                # C14.FR.02
        self.assertEqual(await st.authorize("BLOCKED-01", 2), "Blocked")
        self.assertEqual(len(self.frames("CS-L2", "CALL", "Authorize")), n + 1)                            # C14.FR.03

    async def test_offline_only_listed_cards_when_unknown_not_allowed(self):
        st = await self.accepted("CS-L3", offer=("ocpp2.0.1",))
        st.set_option("AuthCtrlr.OfflineTxForUnknownIdEnabled", False)
        await self.run_cmd("CS-L3", "local_full")
        await st.drop_network()
        await until(lambda: not st.link)
        self.assertEqual(await st.authorize("FLEET-0042", 1), "Accepted")                                   # C13.FR.02
        self.assertEqual(await st.authorize("UNKNOWN-99", 1), "Invalid")
        self.assertEqual(await st.authorize("BLOCKED-01", 1), "Blocked")

    async def test_cache_lifetime_expires_an_entry(self):
        st = await self.accepted("CS-L4", offer=("ocpp2.0.1",))
        st.set_option("LocalAuthListCtrlr.Enabled", False)
        st.set_option("AuthCtrlr.OfflineTxForUnknownIdEnabled", False)
        st.set_option("AuthCacheCtrlr.LifeTime", 1)
        self.assertEqual(await st.authorize("AXEL-0001", 1), "Accepted")
        self.assertEqual(st.cached("AXEL-0001"), "Accepted")
        await asyncio.sleep(1.3)
        self.assertEqual(st.cached("AXEL-0001"), "Expired")                                                # C10.FR.10
        await st.drop_network()
        await until(lambda: not st.link)
        self.assertNotEqual(await st.authorize("AXEL-0001", 1), "Accepted")

    async def test_cache_expiry_date_from_the_csms(self):
        self.csms.policy.cache_expiry_minutes = 1
        st = await self.accepted("CS-L5", offer=("ocpp2.0.1",))
        await st.authorize("AXEL-0001", 1)
        until_, _ = st.auth_cache_meta["AXEL-0001"]
        self.assertIsNotNone(until_)                                                                       # C10.FR.13 data kept
        st.auth_cache_meta["AXEL-0001"] = (st.clock() - 1, st.clock())
        self.assertEqual(st.cached("AXEL-0001"), "Expired")

    async def test_1_6_local_list(self):
        st = await self.accepted("CS-L6", offer=("ocpp1.6",), connectors=2)
        r = await self.run_cmd("CS-L6", "local_full")
        self.assertEqual(r["status"], "Accepted")
        self.assertEqual((await self.run_cmd("CS-L6", "local_version"))["list_version"], 1)
        st.set_option("LocalAuthListCtrlr.Enabled", False)
        self.assertEqual((await self.run_cmd("CS-L6", "local_version"))["list_version"], -1)               # 1.6 §5.10
        self.assertEqual((await self.run_cmd("CS-L6", "local_add"))["status"], "NotSupported")
