use sqlx::PgPool;
use sqlx_training::error::DbError;
use sqlx_training::repo::{self, Reading};

fn sample() -> Reading {
    Reading {
        station_ref: "st_9f2c4e1a".to_string(),
        message_id: "msg-001".to_string(),
        energy_wh: 12400,
    }
}

#[sqlx::test]
async fn same_message_id_twice_is_a_duplicate(pool: PgPool) {
    repo::insert_reading(&pool, &sample()).await.unwrap();

    let err = repo::insert_reading(&pool, &sample()).await.unwrap_err();
    match err {
        DbError::Duplicate { constraint } => {
            assert_eq!(constraint, "training_readings_message_id_key")
        }
        other => panic!("expected Duplicate, got {other:?}"),
    }
}

#[tokio::test]
async fn unreachable_database_is_a_connection_error() {
    let err = repo::connect("postgres://127.0.0.1:1/nowhere")
        .await
        .unwrap_err();
    assert!(matches!(err, DbError::Connection(_)));
}
