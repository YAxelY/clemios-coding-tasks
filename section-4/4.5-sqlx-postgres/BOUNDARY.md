# Persistence boundary: Gateway-local inbound log vs Core SQL

The PostgreSQL in this task is a training database, only to practise sqlx.
In the project CSMS it is neither the Gateway's inbound log nor the Core's
database.

In the project CSMS, the Python Core owns the canonical PostgreSQL data: it
applies the business rules, and it is the only part allowed to write SQL.
The Rust Gateway faces the charging stations, so it is the most exposed
part; it holds no SQL credentials, so a compromised Gateway can't read or
change the canonical data. Instead, the Gateway first writes each protected
record (opaque station reference, never a raw identifier) to its own
durable inbound log, so nothing is lost if RabbitMQ or the Core is down,
and then hands the normalized message to RabbitMQ for the Core.
