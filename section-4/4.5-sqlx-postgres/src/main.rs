use anyhow::Context;
use sqlx_training::config;
use sqlx_training::repo::{self, Reading};

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    let url = config::database_url().context("DATABASE_URL is not set (load .env first)")?;
    let pool = repo::connect(&url)
        .await
        .context("cannot connect to the training database")?;

    let reading = Reading {
        station_ref: "st_9f2c4e1a".to_string(),
        message_id: "demo-001".to_string(),
        energy_wh: 12400,
    };
    let id = repo::insert_reading(&pool, &reading)
        .await
        .context("cannot save the demo reading")?;
    println!("saved demo-001 with id {id}");

    Ok(())
}
