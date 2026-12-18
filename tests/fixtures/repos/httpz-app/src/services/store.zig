const std = @import("std");
const Order = @import("../models/order.zig").Order;

/// In-memory order storage.
pub const Store = struct {
    allocator: std.mem.Allocator,
    orders: std.ArrayList(Order),
    next_id: u64 = 1,

    pub fn init(allocator: std.mem.Allocator) Store {
        return .{ .allocator = allocator, .orders = std.ArrayList(Order).init(allocator) };
    }

    pub fn deinit(self: *Store) void {
        self.orders.deinit();
    }

    pub fn insert(self: *Store, customer: []const u8, cents: i64) !Order {
        const order = Order{ .id = self.nextId(), .customer = customer, .total_cents = cents };
        try self.orders.append(order);
        return order;
    }

    pub fn get(self: *const Store, id: u64) ?Order {
        for (self.orders.items) |order| {
            if (order.id == id) return order;
        }
        return null;
    }

    pub fn len(self: *const Store) usize {
        return self.orders.items.len;
    }

    fn nextId(self: *Store) u64 {
        defer self.next_id += 1;
        return self.next_id;
    }
};
