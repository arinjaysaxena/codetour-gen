mod db;
mod models;
mod routes;

use std::sync::Arc;

#[tokio::main]
async fn main() {
    let state = Arc::new(db::Db::default());
    let app = routes::router(state);
    let listener = tokio::net::TcpListener::bind("0.0.0.0:3000").await.unwrap();
    axum::serve(listener, app).await.unwrap();
}
