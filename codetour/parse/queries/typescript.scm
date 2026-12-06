; Definitions
(class_declaration name: (type_identifier) @name) @definition.class
(function_declaration name: (identifier) @name) @definition.function
(generator_function_declaration name: (identifier) @name) @definition.function
(method_definition name: (_) @name) @definition.method
(variable_declarator
  name: (identifier) @name
  value: [(arrow_function) (function_expression)]) @definition.function

; Imports and re-exports
(import_statement
  (import_clause (identifier) @default)
  source: (string (string_fragment) @module)) @reference.import
(import_statement
  (import_clause (named_imports (import_specifier name: (_) @name alias: (_)? @alias)))
  source: (string (string_fragment) @module)) @reference.import
(import_statement
  (import_clause (namespace_import (identifier) @namespace))
  source: (string (string_fragment) @module)) @reference.import
(import_statement
  "import" .
  source: (string (string_fragment) @module)) @reference.import
(export_statement
  (export_clause (export_specifier name: (_) @name alias: (_)? @alias))
  source: (string (string_fragment) @module)) @reference.import
(export_statement
  "*"
  source: (string (string_fragment) @module)) @reference.import
(variable_declarator
  name: (identifier) @namespace
  value: (call_expression
    function: (identifier) @_fn
    arguments: (arguments . (string (string_fragment) @module)))
  (#eq? @_fn "require")) @reference.import

; Calls and instantiation
(call_expression function: (identifier) @name (#not-eq? @name "require")) @reference.call
(call_expression
  function: (member_expression object: (_) @receiver property: (property_identifier) @name)) @reference.call
(new_expression constructor: (identifier) @name) @reference.instantiate
(new_expression
  constructor: (member_expression object: (_) @receiver property: (property_identifier) @name)) @reference.instantiate

; Inheritance

; TypeScript-only definitions
(abstract_class_declaration name: (type_identifier) @name) @definition.class
(interface_declaration name: (type_identifier) @name) @definition.interface
(enum_declaration name: (identifier) @name) @definition.enum
(type_alias_declaration name: (type_identifier) @name) @definition.type_alias
(public_field_definition
  name: (_) @name
  value: [(arrow_function) (function_expression)]) @definition.method

; TypeScript-only references
(extends_clause value: (identifier) @name) @reference.extends
(extends_clause
  value: (member_expression property: (property_identifier) @name)) @reference.extends
(extends_type_clause (type_identifier) @name) @reference.extends
(implements_clause (type_identifier) @name) @reference.implements
