-- Training table (task 4.5): one synthetic meter reading per row.
-- station_ref is an opaque reference (keyed HMAC), never a raw station id.
CREATE TABLE training_readings (
    id          BIGSERIAL PRIMARY KEY,
    station_ref TEXT   NOT NULL,
    message_id  TEXT   NOT NULL UNIQUE,
    energy_wh   BIGINT NOT NULL
);