const std = @import("std");
const httpz = @import("httpz");
const Order = @import("models/order.zig").Order;
const OrderService = @import("services/order_service.zig").OrderService;
const money = @import("util/money.zig");

/// HTTP surface of the shop.
pub const Api = struct {
    service: *OrderService,

    pub fn index(self: *Api, _: *httpz.Request, res: *httpz.Response) !void {
        try res.json(.{ .orders = self.service.count() }, .{});
    }

    pub fn create(self: *Api, req: *httpz.Request, res: *httpz.Response) !void {
        const body = (try req.json(struct { customer: []const u8, cents: i64 })) orelse {
            res.status = 400;
            return;
        };
        const order = self.service.place(body.customer, body.cents) catch |err| {
            res.status = 422;
            res.body = @errorName(err);
            return;
        };
        res.status = 201;
        try res.json(.{ .id = order.id, .total = money.format(order.total_cents) }, .{});
    }

    pub fn show(self: *Api, req: *httpz.Request, res: *httpz.Response) !void {
        const id = req.param("id") orelse return;
        const order: ?Order = self.service.find(id);
        if (order) |o| {
            try res.json(.{ .id = o.id, .customer = o.customer }, .{});
        } else {
            res.status = 404;
        }
    }
};

pub fn mount(server: anytype) !void {
    var router = try server.router(.{});
    router.get("/", Api.index, .{});
    router.post("/orders", Api.create, .{});
    router.get("/orders/:id", Api.show, .{});
}
