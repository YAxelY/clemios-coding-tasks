//! Configuration: read from the environment, never written in the code.

use std::env;

/// The database address, from the DATABASE_URL environment variable.
pub fn database_url() -> Result<String, env::VarError> {
    env::var("DATABASE_URL")
}
