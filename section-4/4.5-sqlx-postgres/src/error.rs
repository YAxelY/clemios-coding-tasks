//! The errors of this crate: every sqlx error becomes one of these 3.

use thiserror::Error;

#[derive(Debug, Error)]
pub enum DbError {
    #[error("cannot reach the database: {0}")]
    Connection(sqlx::Error),

    #[error("duplicate key, constraint {constraint}")]
    Duplicate { constraint: String },

    #[error("query failed: {0}")]
    Query(sqlx::Error),
}

impl From<sqlx::Error> for DbError {
    fn from(err: sqlx::Error) -> Self {
        match err {
            sqlx::Error::Io(_) | sqlx::Error::PoolTimedOut | sqlx::Error::PoolClosed => {
                DbError::Connection(err)
            }
            sqlx::Error::Database(ref db_err) if db_err.is_unique_violation() => {
                DbError::Duplicate {
                    constraint: db_err.constraint().unwrap_or("unknown").to_string(),
                }
            }
            _ => DbError::Query(err),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pool_timeout_is_a_connection_error() {
        let err = DbError::from(sqlx::Error::PoolTimedOut);
        assert!(matches!(err, DbError::Connection(_)));
    }

    #[test]
    fn row_not_found_is_a_query_error() {
        let err = DbError::from(sqlx::Error::RowNotFound);
        assert!(matches!(err, DbError::Query(_)));
    }
}
