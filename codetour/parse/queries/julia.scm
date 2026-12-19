; Types: ``struct`` (also ``mutable struct``), ``abstract type`` and ``primitive type``. The head
; is ``Name``, ``Name{T}``, ``Name <: Super`` or ``Name{T} <: Super``.
(struct_definition
  (type_head [(identifier) @name
              (parametrized_type_expression . (identifier) @name)
              (binary_expression . [(identifier) @name
                                    (parametrized_type_expression . (identifier) @name)])])) @definition.struct
(abstract_definition
  (type_head [(identifier) @name
              (parametrized_type_expression . (identifier) @name)
              (binary_expression . [(identifier) @name
                                    (parametrized_type_expression . (identifier) @name)])])) @definition.trait
(primitive_definition
  (type_head [(identifier) @name (parametrized_type_expression . (identifier) @name)])) @definition.struct

; Functions: ``function f(x) ... end`` and the short form ``f(x) = ...``, with a return type, a
; ``where`` clause or a qualified name (``Base.show``). A capitalised name is a constructor of a
; type and not a function of its own.
(function_definition
  (signature [(call_expression . [(identifier) @name (field_expression . (_) (identifier) @name .)])
              (typed_expression . (call_expression . [(identifier) @name (field_expression . (_) (identifier) @name .)]))
              (where_expression . (call_expression . [(identifier) @name (field_expression . (_) (identifier) @name .)]))
              (where_expression . (typed_expression . (call_expression . [(identifier) @name (field_expression . (_) (identifier) @name .)])))])
  (#not-match? @name "^[A-Z]")) @definition.function
([(source_file (assignment . [(call_expression . [(identifier) @name (field_expression . (_) (identifier) @name .)])
                              (typed_expression . (call_expression . [(identifier) @name (field_expression . (_) (identifier) @name .)]))
                              (where_expression . (call_expression . [(identifier) @name (field_expression . (_) (identifier) @name .)]))
                              (where_expression . (typed_expression . (call_expression . [(identifier) @name (field_expression . (_) (identifier) @name .)])))]) @definition.function)
  (module_definition (assignment . [(call_expression . [(identifier) @name (field_expression . (_) (identifier) @name .)])
                                    (typed_expression . (call_expression . [(identifier) @name (field_expression . (_) (identifier) @name .)]))
                                    (where_expression . (call_expression . [(identifier) @name (field_expression . (_) (identifier) @name .)]))
                                    (where_expression . (typed_expression . (call_expression . [(identifier) @name (field_expression . (_) (identifier) @name .)])))]) @definition.function)]
 (#not-match? @name "^[A-Z]"))

; Imports. A module name binds its last component (see ``_jl_module``); ``include("f.jl")`` loads
; a file into the current module.
(using_statement [(identifier) (scoped_identifier) (import_path)] @module) @reference.import
(import_statement [(identifier) (scoped_identifier) (import_path)] @module) @reference.import
(using_statement
  (selected_import . [(identifier) (scoped_identifier) (import_path)] @module (identifier) @name)) @reference.import
(import_statement
  (selected_import . [(identifier) (scoped_identifier) (import_path)] @module (identifier) @name)) @reference.import
(using_statement
  (selected_import . [(identifier) (scoped_identifier) (import_path)] @module
    (import_alias . (identifier) @name . (identifier) @alias .))) @reference.import
(import_statement
  (selected_import . [(identifier) (scoped_identifier) (import_path)] @module
    (import_alias . (identifier) @name . (identifier) @alias .))) @reference.import
(import_statement (import_alias . [(identifier) (scoped_identifier) (import_path)] @module . (identifier) @alias .)) @reference.import
((call_expression
   . (identifier) @_fn
   . (argument_list . (string_literal (content) @module) .)) @reference.import
 (#eq? @_fn "include"))

; Inheritance: ``struct Order <: Item`` and ``abstract type Item <: Base end``.
(struct_definition
  (type_head (binary_expression (operator) @_op . [(identifier) @name
                                                    (parametrized_type_expression . [(identifier) @name
                                                                                     (field_expression . (_) (identifier) @name .)])
                                                    (field_expression . (_) (identifier) @name .)]))
  (#eq? @_op "<:")) @reference.extends
(abstract_definition
  (type_head (binary_expression (operator) @_op . [(identifier) @name
                                                    (parametrized_type_expression . [(identifier) @name
                                                                                     (field_expression . (_) (identifier) @name .)])
                                                    (field_expression . (_) (identifier) @name .)]))
  (#eq? @_op "<:")) @reference.extends

; Instantiation: ``Order(1)`` (a capitalised callee is a type's constructor).
((call_expression . (identifier) @name) @reference.instantiate
 (#match? @name "^[A-Z]"))
((call_expression . (field_expression . (_) @receiver (identifier) @name .)) @reference.instantiate
 (#match? @name "^[A-Z]"))

; Calls: ``helper(x)`` and ``Models.total(o)``. Base functions and the common standard library
; are left out; a method definition's own header is skipped (see ``_jl_skip_reference``).
((call_expression . (identifier) @name) @reference.call
 (#not-match? @name "^([A-Z]|include$|println$|print$|show$|push!$|pop!$|append!$|length$|size$|get$|haskey$|first$|last$|map$|filter$|reduce$|sum$|string$|join$|split$|error$|throw$|isempty$|something$|convert$|parse$|collect$|sort$|sort!$|keys$|values$|delete!$|getindex$|setindex!$|iterate$|abspath$|isnothing$|println$)"))
((call_expression . (field_expression . (_) @receiver (identifier) @name .)) @reference.call
 (#not-match? @name "^[A-Z]")
 (#not-match? @receiver "^(Base|Core|Meta|Dates|Random|LinearAlgebra|Statistics|Printf|JSON3?|HTTP|Oxygen|Genie|Test|Logging)$"))
