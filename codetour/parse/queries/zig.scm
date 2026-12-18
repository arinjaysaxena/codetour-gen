; Zig declares a type by binding a container to a constant: ``const Order = struct { ... };``.
; The declaration is captured, so a type is exactly as long as its ``const`` statement.
(variable_declaration . (identifier) @name . (struct_declaration)) @definition.struct
(variable_declaration . (identifier) @name . (union_declaration)) @definition.struct
(variable_declaration . (identifier) @name . (enum_declaration)) @definition.enum
(variable_declaration . (identifier) @name . (error_set_declaration)) @definition.enum

; Functions and methods (a function nested in a container is a method).
(function_declaration name: (identifier) @name) @definition.function

; Imports. ``const std = @import("std");`` binds a file to a local name;
; ``const Order = @import("order.zig").Order;`` binds one of its declarations.
((variable_declaration
   . (identifier) @alias
   . (builtin_function (builtin_identifier) @_fn (arguments . (string (string_content) @module) .)))
 @reference.import
 (#eq? @_fn "@import"))
((variable_declaration
   . (identifier) @alias
   . (field_expression
       object: (builtin_function (builtin_identifier) @_fn (arguments . (string (string_content) @module) .))
       member: (identifier) @name))
 @reference.import
 (#eq? @_fn "@import"))

; Instantiation: ``Order{ .id = 1 }``.
(struct_initializer . (identifier) @name) @reference.instantiate

; Calls: ``helper(x)``, ``Order.init(a)`` and ``self.items.append(x)``.
(call_expression function: (identifier) @name) @reference.call
(call_expression
  function: (field_expression object: (_) @receiver member: (identifier) @name)) @reference.call
(struct_initializer . (field_expression object: (_) @receiver member: (identifier) @name)) @reference.instantiate
