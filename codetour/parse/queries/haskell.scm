; Types: ``data`` and ``newtype`` declare a type, ``type`` an alias, ``class`` a trait.
(data_type name: (name) @name) @definition.struct
(newtype name: (name) @name) @definition.struct
(type_synonym name: (name) @name) @definition.type_alias
(class name: (name) @name) @definition.trait

; An instance adds methods to the type it is for, so it scopes them like a Rust ``impl``:
; ``instance Show Order where show = ...`` defines ``Order.show``.
(instance
  patterns: (type_patterns . [(name) (parens) (list) (apply) (tuple)] @name)) @scope.instance

; Functions. A function is one or more clauses (``f 0 = ...``, ``f n = ...``) that share a name;
; ``f = ...`` with no arguments is a ``bind``. Only declarations at the top of a module, in a
; class or in an instance count: helpers in ``where`` and ``let`` are part of their function.
(declarations (function name: (variable) @name) @definition.function)
(declarations (bind name: (variable) @name) @definition.function)
(class_declarations (signature name: (variable) @name) @definition.function)
(class_declarations (function name: (variable) @name) @definition.function)
(class_declarations (bind name: (variable) @name) @definition.function)
(instance_declarations (function name: (variable) @name) @definition.function)
(instance_declarations (bind name: (variable) @name) @definition.function)

; Imports. ``import Shop.Models.Order`` and ``import qualified Data.Map as M`` bring a module in
; (under its own name or the alias); an import list also binds each name it lists (a ``hiding``
; list binds nothing).
; An import that offers only qualified names (``qualified``, or an explicit import list) is its
; own qualifier, so it gets the module as alias. That is how a whole-module unqualified import
; (no alias) is told apart from one that only offers ``M.name`` or the names it lists.
((import module: (module) @module !alias) @reference.import
 (#not-match? @reference.import "\\bqualified\\b|^import\\s+[\\w.]+\\s*\\("))
((import module: (module) @module @alias !alias) @reference.import
 (#match? @reference.import "\\bqualified\\b|^import\\s+[\\w.]+\\s*\\("))
(import module: (module) @module alias: (module) @alias) @reference.import
((import
   module: (module) @module
   names: (import_list name: (import_name variable: (variable) @name))) @reference.import
 (#not-match? @reference.import "\\bhiding\\s*\\("))
((import
   module: (module) @module
   names: (import_list name: (import_name type: (name) @name))) @reference.import
 (#not-match? @reference.import "\\bhiding\\s*\\("))

; Inheritance: ``class (Eq a, Show a) => Entity a`` and ``instance Entity Order``.
(class context: (context context: (apply constructor: (name) @name))) @reference.extends
(class context: (context context: (tuple (apply constructor: (name) @name)))) @reference.extends
(instance name: (name) @name) @reference.implements

; Instantiation: ``Order 1 "a"`` and ``Order { orderId = 1 }``.
(apply function: (constructor) @name) @reference.instantiate
(apply function: (qualified module: (module) @receiver id: (constructor) @name)) @reference.instantiate
(record expression: (constructor) @name) @reference.instantiate
(record expression: (qualified module: (module) @receiver id: (constructor) @name)) @reference.instantiate

; Calls: ``helper x`` and ``M.lookup k m`` (the innermost application holds the function).
(apply function: (variable) @name) @reference.call
(apply function: (qualified module: (module) @receiver id: (variable) @name)) @reference.call
