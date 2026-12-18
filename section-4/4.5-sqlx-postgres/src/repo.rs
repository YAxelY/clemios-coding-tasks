//! Repository: the only place that writes SQL for training_readings.

use crate::error::DbError;
use sqlx::PgPool;
use sqlx::postgres::PgPoolOptions;
use std::time::Duration;

/// One synthetic meter reading, as stored in the table.
#[derive(Debug, PartialEq, sqlx::FromRow)]
pub struct Reading {
    pub station_ref: String,
    pub message_id: String,
    pub energy_wh: i64,
}

/// Insert one reading; returns the id PostgreSQL gave it.
pub async fn insert_reading(pool: &PgPool, reading: &Reading) -> Result<i64, DbError> {
    let id = sqlx::query_scalar(
        "INSERT INTO training_readings (station_ref, message_id, energy_wh)
         VALUES ($1, $2, $3)
         RETURNING id",
    )
    .bind(&reading.station_ref)
    .bind(&reading.message_id)
    .bind(reading.energy_wh)
    .fetch_one(pool)
    .await?;
    Ok(id)
}

/// Find a reading by its message id; `None` if there is no such row.
pub async fn find_reading(pool: &PgPool, message_id: &str) -> Result<Option<Reading>, DbError> {
    let reading = sqlx::query_as(
        "SELECT station_ref, message_id, energy_wh
         FROM training_readings
         WHERE message_id = $1",
    )
    .bind(message_id)
    .fetch_optional(pool)
    .await?;
    Ok(reading)
}

/// Open a pool to the database; gives up after 2 seconds.
pub async fn connect(url: &str) -> Result<PgPool, DbError> {
    let pool = PgPoolOptions::new()
        .acquire_timeout(Duration::from_secs(2))
        .connect(url)
        .await?;
    Ok(pool)
}

/// Insert two readings in one transaction: both are saved, or none.
pub async fn insert_pair(pool: &PgPool, first: &Reading, second: &Reading) -> Result<(), DbError> {
    let mut tx = pool.begin().await?;

    for reading in [first, second] {
        sqlx::query(
            "INSERT INTO training_readings (station_ref, message_id, energy_wh)
             VALUES ($1, $2, $3)",
        )
        .bind(&reading.station_ref)
        .bind(&reading.message_id)
        .bind(reading.energy_wh)
        .execute(&mut *tx)
        .await?;
    }

    tx.commit().await?;
    Ok(())
}
