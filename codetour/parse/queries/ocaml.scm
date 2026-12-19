; Types: a record is a struct, a variant an enum, and any other definition (a synonym, an
; abbreviation of a polymorphic variant) a type alias. ``type t = ... and u = ...`` is two types.
(type_binding name: (type_constructor) @name body: (record_declaration)) @definition.struct
(type_binding name: (type_constructor) @name body: (variant_declaration)) @definition.enum
(type_binding name: (type_constructor) @name !body) @definition.type_alias
(type_binding name: (type_constructor) @name
  body: [(constructed_type) (type_constructor_path) (function_type) (tuple_type)
         (polymorphic_variant_type) (object_type) (parenthesized_type) (package_type)]) @definition.type_alias

; A module with a body (``module Store = struct ... end``, also with a signature or as a functor)
; qualifies the names inside it, so its members are ``Store.save``. A module type is a trait.
(module_binding (module_name) @name body: (structure)) @definition.class
(module_type_definition (module_type_name) @name) @definition.trait

; Classes and their methods.
(class_binding (class_name) @name) @definition.class
(method_definition (method_name) @name) @definition.function

; Functions: a ``let`` with parameters, or one bound to ``fun``/``function``, at the top of a
; file or of a module. Plain values (``let limit = 10``) and ``let () = ...`` are not symbols,
; and ``let`` expressions inside a function body are part of it.
[(compilation_unit (value_definition (let_binding pattern: (value_name) @name (parameter)) @definition.function))
 (structure (value_definition (let_binding pattern: (value_name) @name (parameter)) @definition.function))
 (compilation_unit (value_definition (let_binding pattern: (value_name) @name body: [(fun_expression) (function_expression)]) @definition.function))
 (structure (value_definition (let_binding pattern: (value_name) @name body: [(fun_expression) (function_expression)]) @definition.function))]

; Imports. ``open M`` and ``include M`` bring a module's names into scope (the module is the last
; component of the path: ``open Shop.Models`` is ``Models``). ``module M = Shop.Util`` binds the
; module under another name.
(open_module module: (module_path) @module) @reference.import
(include_module (module_path) @module) @reference.import
(module_binding (module_name) @alias body: (module_path) @module) @reference.import

; Every module a name is qualified with is a dependency even without an ``open`` (``Models.total o``,
; ``Order.t``). It has its own qualifier as alias, so the names it offers
; are not in scope unqualified.
(value_path (module_path (module_name) @alias .) @module) @reference.import
(constructor_path (module_path (module_name) @alias .) @module) @reference.import
(type_constructor_path (extended_module_path (module_name) @alias .) @module) @reference.import
(local_open_expression (module_path (module_name) @alias .) @module) @reference.import

; Inheritance: ``inherit shape`` inside a class.
(inheritance_definition class: (class_path . (class_name) @name .)) @reference.extends
(inheritance_definition class: (class_path (module_path) @receiver (class_name) @name .)) @reference.extends

; Instantiation: ``new circle 3`` and a constructor applied (``Circle 3``, ``Models.Circle 3``).
(new_expression (class_path . (class_name) @name .)) @reference.instantiate
(new_expression (class_path (module_path) @receiver (class_name) @name .)) @reference.instantiate
((application_expression function: (constructor_path . (constructor_name) @name .)) @reference.instantiate
 (#not-match? @name "^(?:Some|None|Ok|Error)$"))
(application_expression function: (constructor_path (module_path) @receiver (constructor_name) @name .)) @reference.instantiate

; Calls: ``helper x``, ``Models.total o`` and the method call ``obj#area``. Pipelines
; (``x |> helper``) call their right-hand side. The standard library is left out.
((application_expression function: (value_path . (value_name) @name .)) @reference.call
 (#not-match? @name "^(?:ignore|fst|snd|not|ref|raise|failwith|invalid_arg|compare|min|max|abs|succ|pred|exit|print_string|print_endline|print_newline|print_int|prerr_endline|prerr_string|string_of_int|int_of_string|string_of_float|float_of_string|float_of_int|int_of_float|string_of_bool|bool_of_string|incr|decr|fun)$"))
(application_expression function: (value_path (module_path) @receiver (value_name) @name .)
 (#not-match? @receiver "^(?:Stdlib\\.)?(?:List|Array|Seq|String|Bytes|Char|Int|Int32|Int64|Float|Bool|Option|Result|Hashtbl|Map|Set|Printf|Format|Fun|Lazy|Buffer|Filename|Sys|Unix|Str|Printexc|Random|Stack|Queue|Lwt|Lwt_main|Yojson\\S*|Fmt|Logs|Alcotest|Dream|Cmdliner\\S*)$")) @reference.call
(infix_expression operator: (rel_operator) @_op right: (value_path . (value_name) @name .)
 (#eq? @_op "|>") (#not-match? @name "^(?:ignore|fst|snd|not|ref|raise|print_string|print_endline|string_of_int|int_of_string|string_of_float|float_of_int|int_of_float|string_of_bool)$")) @reference.call
(infix_expression operator: (rel_operator) @_op right: (value_path (module_path) @receiver (value_name) @name .)
 (#eq? @_op "|>")) @reference.call
