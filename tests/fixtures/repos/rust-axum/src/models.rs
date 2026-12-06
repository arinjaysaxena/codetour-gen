use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Order {
    pub id: u64,
    pub customer: String,
    pub quantity: u32,
}

#[derive(Debug, Deserialize)]
pub struct NewOrder {
    pub customer: String,
    pub quantity: u32,
}
