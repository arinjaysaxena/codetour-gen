const std = @import("std");

pub const Status = enum {
    placed,
    paid,
    shipped,

    pub fn isOpen(self: Status) bool {
        return self == .placed;
    }
};

pub const InvalidOrder = error{ EmptyCustomer, NonPositiveTotal };

pub const Order = struct {
    id: u64,
    customer: []const u8,
    total_cents: i64,
    status: Status = .placed,

    pub fn validate(self: Order) InvalidOrder!void {
        if (self.customer.len == 0) return error.EmptyCustomer;
        if (self.total_cents <= 0) return error.NonPositiveTotal;
    }

    pub fn pay(self: *Order) void {
        if (self.status.isOpen()) self.status = .paid;
    }
};
