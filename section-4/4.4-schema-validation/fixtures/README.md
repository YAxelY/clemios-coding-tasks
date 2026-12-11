# Fixtures (synthetic data, OCPP 2.1)

| File                                 | Expected result                              |
|--------------------------------------|----------------------------------------------|
| heartbeat_valid.json                 | accepted                                     |
| heartbeat_additional_property.json   | rejected: additionalProperties, batteryLevel |
| status_notification_valid.json            | accepted                        |
| status_notification_missing_required.json | rejected: required, connectorId |
| status_notification_wrong_type.json | rejected: type, /evseId |
| status_notification_unknown_status.json | rejected: enum, /connectorStatus |
| status_notification_additional_property.json | rejected: additionalProperties, color |

## Why HeartbeatRequest has only one invalid fixture

HeartbeatRequest has no required fields and no enum, and it defines no
field of its own (only the optional customData, which every message has).
So a missing field, a wrong field type and an unknown value cannot occur:
the only mistake left is adding a field that is not in the schema.