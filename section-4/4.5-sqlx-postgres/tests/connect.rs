use sqlx::PgPool;
use sqlx_training::config;

#[tokio::test]
async fn connects_with_database_url() {
    let url = config::database_url().expect("DATABASE_URL is not set");
    let pool = PgPool::connect(&url).await.expect("cannot connect");

    let one: i32 = sqlx::query_scalar("SELECT 1")
        .fetch_one(&pool)
        .await
        .expect("query failed");
    assert_eq!(one, 1);
}
