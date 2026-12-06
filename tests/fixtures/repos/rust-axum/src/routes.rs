use std::sync::Arc;

use axum::extract::{Path, State};
use axum::http::StatusCode;
use axum::routing::{get, post};
use axum::{Json, Router};

use crate::db::Db;
use crate::models::{NewOrder, Order};

pub fn router(state: Arc<Db>) -> Router {
    Router::new()
        .route("/orders", post(create_order))
        .route("/orders/:id", get(read_order))
        .with_state(state)
}

async fn create_order(State(db): State<Arc<Db>>, Json(new): Json<NewOrder>) -> Json<Order> {
    Json(db.insert(new))
}

async fn read_order(State(db): State<Arc<Db>>, Path(id): Path<u64>) -> Result<Json<Order>, StatusCode> {
    db.get(id).map(Json).ok_or(StatusCode::NOT_FOUND)
}
