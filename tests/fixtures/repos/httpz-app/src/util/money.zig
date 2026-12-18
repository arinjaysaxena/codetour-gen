const std = @import("std");

pub fn format(cents: i64) [16]u8 {
    var buf: [16]u8 = undefined;
    _ = std.fmt.bufPrint(&buf, "{d}.{d:0>2}", .{ @divTrunc(cents, 100), @mod(cents, 100) }) catch {};
    return buf;
}
