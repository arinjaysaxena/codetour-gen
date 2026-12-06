use std::collections::HashMap;
use std::sync::Mutex;

use crate::models::{NewOrder, Order};

#[derive(Default)]
pub struct Db {
    orders: Mutex<HashMap<u64, Order>>,
}

impl Db {
    pub fn insert(&self, new: NewOrder) -> Order {
        let mut orders = self.orders.lock().unwrap();
        let id = orders.len() as u64 + 1;
        let order = Order { id, customer: new.customer, quantity: new.quantity };
        orders.insert(id, order.clone());
        order
    }

    pub fn get(&self, id: u64) -> Option<Order> {
        self.orders.lock().unwrap().get(&id).cloned()
    }
}
