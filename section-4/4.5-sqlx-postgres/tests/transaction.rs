use sqlx::PgPool;
use sqlx_training::error::DbError;
use sqlx_training::repo::{self, Reading};

fn reading(message_id: &str) -> Reading {
    Reading {
        station_ref: "st_9f2c4e1a".to_string(),
        message_id: message_id.to_string(),
        energy_wh: 12400,
    }
}

#[sqlx::test]
async fn both_writes_are_committed(pool: PgPool) {
    repo::insert_pair(&pool, &reading("msg-001"), &reading("msg-002"))
        .await
        .unwrap();

    let first = repo::find_reading(&pool, "msg-001").await.unwrap();
    let second = repo::find_reading(&pool, "msg-002").await.unwrap();
    assert!(first.is_some());
    assert!(second.is_some());
}

#[sqlx::test]
async fn second_write_fails_so_first_is_rolled_back(pool: PgPool) {
    let err = repo::insert_pair(&pool, &reading("msg-001"), &reading("msg-001"))
        .await
        .unwrap_err();
    assert!(matches!(err, DbError::Duplicate { .. }));

    let count: i64 = sqlx::query_scalar("SELECT count(*) FROM training_readings")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(count, 0);
}
