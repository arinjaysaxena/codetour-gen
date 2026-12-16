; Definitions. Objects are classes (a singleton), traits are traits, and ``def`` inside a
; template body becomes a method through containment.
(class_definition name: (identifier) @name) @definition.class
(object_definition name: (identifier) @name) @definition.class
(trait_definition name: (identifier) @name) @definition.trait
(enum_definition name: (identifier) @name) @definition.enum
(function_definition name: (identifier) @name) @definition.function
(function_declaration name: (identifier) @name) @definition.function

; Imports. The module is the package path (see ``_scala_import_module``): ``import a.b.C``
; binds C, ``import a.b._`` and ``import a.b.*`` bring a package or object into scope, and
; selectors ``import a.b.{C, D => E}`` bind each name, optionally under an alias.
(import_declaration (identifier) @name .) @module @reference.import
(import_declaration (namespace_wildcard)) @module @wildcard @reference.import
(import_declaration
  (namespace_selectors (namespace_wildcard))) @module @wildcard @reference.import
(import_declaration
  (namespace_selectors (identifier) @name)) @module @reference.import
(import_declaration
  (namespace_selectors
    [(arrow_renamed_identifier name: (identifier) @name alias: (identifier) @alias)
     (as_renamed_identifier name: (identifier) @name alias: (identifier) @alias)])) @module @reference.import

; Calls. A call whose name starts with a capital letter is an ``apply`` on a companion or a
; case class, which the graph reads as instantiation, as is ``new Foo(...)``.
(call_expression function: (identifier) @name (#match? @name "^[A-Z]")) @reference.instantiate
(call_expression function: (identifier) @name (#not-match? @name "^[A-Z]")) @reference.call
(call_expression
  function: (field_expression value: (_) @receiver field: (identifier) @name)) @reference.call
(call_expression
  function: (generic_function
    function: (field_expression value: (_) @receiver field: (identifier) @name))) @reference.call
(call_expression
  function: (generic_function function: (identifier) @name)) @reference.call
(instance_expression (type_identifier) @name) @reference.instantiate
(instance_expression (generic_type type: (type_identifier) @name)) @reference.instantiate

; Inheritance: the first parent of ``extends`` is the superclass (or the one trait), the
; ``with`` parents that follow are mixins.
(extends_clause . (type_identifier) @name) @reference.extends
(extends_clause
  (type_identifier)
  (type_identifier) @name) @reference.implements
