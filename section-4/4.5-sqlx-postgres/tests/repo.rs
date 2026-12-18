use sqlx::PgPool;
use sqlx_training::repo::{self, Reading};

fn sample() -> Reading {
    Reading {
        station_ref: "st_9f2c4e1a".to_string(),
        message_id: "msg-001".to_string(),
        energy_wh: 12400,
    }
}

#[sqlx::test]
async fn insert_then_find(pool: PgPool) {
    let id = repo::insert_reading(&pool, &sample()).await.unwrap();
    assert!(id > 0);

    let found = repo::find_reading(&pool, "msg-001").await.unwrap();
    assert_eq!(found, Some(sample()));
}

#[sqlx::test]
async fn find_unknown_gives_none(pool: PgPool) {
    let found = repo::find_reading(&pool, "msg-404").await.unwrap();
    assert_eq!(found, None);
}
