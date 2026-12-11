# NOTES: JSON Schema validation of OCPP payloads (task 4.4)

## How to test

Code: https://github.com/YAxelY/clemios-coding-tasks/tree/main/section-4/4.4-schema-validation

```
git clone https://github.com/YAxelY/clemios-coding-tasks.git
cd clemios-coding-tasks/section-4/4.4-schema-validation
cargo test
cargo fmt --check
cargo clippy --all-targets -- -D warnings
```

Expected: `11 passed; 0 failed`; fmt prints nothing and Clippy gives no warning.

Schemas: the official OCPP **2.1** files, as in 4.3 (the task names 2.0.1). `HeartbeatRequest` is identical in both. For `StatusNotificationRequest`, the only rule that differs: 2.1 refuses a negative `evseId` or `connectorId`. All fixture data is synthetic.

How it was built, step by step: [recipe-schema-validation-4.4.md](recipe-schema-validation-4.4.md).

## Which error each fixture triggers

One test per fixture. Every rejection is a `SchemaError::BadPayload`, with these fields:

| Fixture | What's in it | Keyword | Instance path | Property | Test |
|---|---|---|---|---|---|
| `heartbeat_valid.json` | `{}` | accepted | | | `heartbeat_valid_is_accepted` |
| `heartbeat_additional_property.json` | extra `batteryLevel` | `additionalProperties` | `""` | `batteryLevel` | `heartbeat_additional_property_is_rejected` |
| `status_notification_valid.json` | the 4 required fields | accepted | | | `status_notification_valid_is_accepted` |
| `status_notification_missing_required.json` | no `connectorId` | `required` | `""` | `connectorId` | `status_notification_missing_required_is_rejected` |
| `status_notification_wrong_type.json` | `"evseId": "one"` | `type` | `/evseId` | none | `status_notification_wrong_type_is_rejected` |
| `status_notification_unknown_status.json` | `"connectorStatus": "Charging"` | `enum` | `/connectorStatus` | none | `status_notification_unknown_status_is_rejected` |
| `status_notification_additional_property.json` | extra `color` | `additionalProperties` | `""` | `color` | `status_notification_additional_property_is_rejected` |

The path `""` is the top of the payload. For `required` and `additionalProperties` the path points to the parent object, so the error also keeps the property name.

## Rejected before serde

`parse_heartbeat` and `parse_status_notification` check the schema first; serde builds the struct only if the schema accepts. Four more tests cover this:

| Test | What it shows |
|---|---|
| `every_invalid_payload_is_stopped_before_serde` | all 5 invalid fixtures end in `BadPayload` (schema), never `BadConversion` (serde) |
| `extra_field_is_stopped_by_the_schema_not_by_serde` | serde alone accepts the extra `color`; our function still rejects it, so the schema did it |
| `status_notification_valid_becomes_a_struct` | a valid payload becomes a `StatusNotificationRequest` |
| `heartbeat_valid_becomes_a_struct` | a valid payload becomes a `HeartbeatRequest` |

## The three errors (`SchemaError`)

| Variant | Meaning |
|---|---|
| `BadPayload` | the charger's payload breaks the schema |
| `BrokenSchema` | our own schema file is wrong: not the charger's fault |
| `BadConversion` | the schema accepts the payload, but it doesn't fit our struct (e.g. `"evseId": 5000000000`, too big for `u32`) |

## Why HeartbeatRequest has only one invalid fixture

HeartbeatRequest has no required fields and no enum, and it defines no
field of its own (only the optional customData, which every message has).
So a missing field, a wrong field type and an unknown value cannot occur:
the only mistake left is adding a field that is not in the schema.

## Protocol schema validation vs business policy

Protocol schema validation, in the Gateway, checks that a message has the
form OCPP requires: a StatusNotificationRequest with
`"connectorStatus": "Charging"` is rejected, because that value is not in
the OCPP 2.1 list. Business policy, in the Python Core, decides what to do
with a message that has the right form: `"connectorStatus": "Faulted"` is
accepted, and the Core decides, for example, to alert a technician.
