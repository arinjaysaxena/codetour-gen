const std = @import("std");
const httpz = @import("httpz");
const routes = @import("routes.zig");
const Store = @import("services/store.zig").Store;
const OrderService = @import("services/order_service.zig").OrderService;

pub fn main() !void {
    var gpa = std.heap.GeneralPurposeAllocator(.{}){};
    defer _ = gpa.deinit();
    const allocator = gpa.allocator();

    var store = Store.init(allocator);
    defer store.deinit();
    var service = OrderService.init(&store);

    var api = routes.Api{ .service = &service };
    var server = try httpz.Server(*routes.Api).init(allocator, .{ .port = 5882 }, &api);
    try routes.mount(&server);
    std.log.info("listening on :5882", .{});
    try server.listen();
}
