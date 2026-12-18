const std = @import("std");
const order_mod = @import("../models/order.zig");
const Order = order_mod.Order;
const Store = @import("store.zig").Store;

pub const OrderService = struct {
    store: *Store,

    pub fn init(store: *Store) OrderService {
        return .{ .store = store };
    }

    pub fn place(self: *OrderService, customer: []const u8, cents: i64) !Order {
        const draft = Order{ .id = 0, .customer = customer, .total_cents = cents };
        try draft.validate();
        return self.store.insert(customer, cents);
    }

    pub fn find(self: *OrderService, raw_id: []const u8) ?Order {
        const id = std.fmt.parseInt(u64, raw_id, 10) catch return null;
        return self.store.get(id);
    }

    pub fn count(self: *OrderService) usize {
        return self.store.len();
    }
};
