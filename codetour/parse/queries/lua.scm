; Lua has no class syntax: a table that is created empty (``local Order = {}``), given a
; metatable (``setmetatable({}, Base)``) or made by a class library (``Base:extend()``) at the top
; level of a file is a module or class, and the functions stored in it nest under it.
(chunk
  (variable_declaration
    (assignment_statement
      (variable_list name: (identifier) @name)
      (expression_list value: (table_constructor) @_table)) @definition.class)
  (#match? @_table "^\\{\\s*\\}$"))
(chunk
  (assignment_statement
    (variable_list name: (identifier) @name)
    (expression_list value: (table_constructor) @_table)) @definition.class
  (#match? @_table "^\\{\\s*\\}$"))
(chunk
  (variable_declaration
    (assignment_statement
      (variable_list name: (identifier) @name)
      (expression_list
        value: (function_call
          name: [(identifier) (method_index_expression)] @_maker))) @definition.class)
  (#match? @_maker "^(setmetatable|class|[A-Za-z_][A-Za-z_0-9.]*:(extend|subclass|class))"))
(chunk
  (assignment_statement
    (variable_list name: (identifier) @name)
    (expression_list
      value: (function_call
        name: [(identifier) (method_index_expression)] @_maker))) @definition.class
  (#match? @_maker "^(setmetatable|class|[A-Za-z_][A-Za-z_0-9.]*:(extend|subclass|class))"))

; Functions: ``function f()``, ``local function f()``, ``function M.f()``, ``function M:f()``,
; ``f = function() end`` and ``M.f = function() end``.
(function_declaration name: (identifier) @name) @definition.function
(function_declaration
  name: (dot_index_expression table: (_) @receiver field: (identifier) @name)) @definition.function
(function_declaration
  name: (method_index_expression table: (_) @receiver method: (identifier) @name)) @definition.function
(assignment_statement
  (variable_list name: (identifier) @name)
  (expression_list value: (function_definition))) @definition.function
(assignment_statement
  (variable_list name: (dot_index_expression table: (_) @receiver field: (identifier) @name))
  (expression_list value: (function_definition))) @definition.function

; Imports: ``local json = require("lib.json")`` binds the module to a local name, a bare
; ``require "lib.setup"`` only loads it.
((assignment_statement
   (variable_list name: (identifier) @alias)
   (expression_list
     value: (function_call
       name: (identifier) @_fn
       arguments: (arguments . (string content: (string_content) @module) .)))) @reference.import
 (#eq? @_fn "require"))
((chunk
   (function_call
     name: (identifier) @_fn
     arguments: (arguments . (string content: (string_content) @module) .)) @reference.import)
 (#eq? @_fn "require"))

; Instantiation: ``setmetatable({}, Order)`` and ``Order.new(...)`` (the constructor idiom).
((function_call
   name: (identifier) @_fn
   arguments: (arguments (_) . (identifier) @name .)) @reference.instantiate
 (#eq? @_fn "setmetatable"))
((function_call
   name: (dot_index_expression table: (identifier) @name field: (identifier) @_new)) @reference.instantiate
 (#eq? @_new "new")
 (#match? @name "^[A-Z]"))

; Inheritance: ``setmetatable(Child, {__index = Base})`` and ``Base:extend()``.
((function_call
   name: (identifier) @_fn
   arguments: (arguments
     (_)
     (table_constructor (field name: (identifier) @_key value: (identifier) @name)))) @reference.extends
 (#eq? @_fn "setmetatable")
 (#eq? @_key "__index"))
((function_call
   name: (method_index_expression table: (identifier) @name method: (identifier) @_m)) @reference.extends
 (#match? @_m "^(extend|subclass)$"))

; Calls: ``helper(x)``, ``json.encode(x)`` and ``self:save()``.
((function_call name: (identifier) @name) @reference.call
 (#not-match? @name "^(require|setmetatable|getmetatable|rawget|rawset|rawequal|rawlen|print|pairs|ipairs|next|type|tostring|tonumber|error|assert|pcall|xpcall|select|unpack|load|loadstring|dofile|loadfile|collectgarbage)$"))
((function_call
   name: (dot_index_expression table: (_) @receiver field: (identifier) @name)) @reference.call
 (#not-match? @receiver "^(table|string|math|os|io|coroutine|debug|utf8|package|bit|bit32|ffi|jit)$"))
((function_call
   name: (method_index_expression table: (_) @receiver method: (identifier) @name)) @reference.call
 (#not-match? @name "^(extend|subclass)$"))
