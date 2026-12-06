; Definitions
(function_declaration name: (identifier) @name) @definition.function
(method_declaration
  receiver: (parameter_list
    (parameter_declaration
      type: [
        (type_identifier) @receiver
        (generic_type (type_identifier) @receiver)
        (pointer_type (type_identifier) @receiver)
        (pointer_type (generic_type (type_identifier) @receiver))
      ]))
  name: (field_identifier) @name) @definition.method
(type_spec name: (type_identifier) @name type: (struct_type)) @definition.struct
(type_spec name: (type_identifier) @name type: (interface_type)) @definition.interface
(type_spec
  name: (type_identifier) @name
  type: [
    (type_identifier) (qualified_type) (pointer_type) (slice_type) (array_type)
    (map_type) (function_type) (channel_type) (generic_type)
  ]) @definition.type_alias
(type_alias name: (type_identifier) @name) @definition.type_alias

; Imports: the alias is the explicit package name (or ``_`` / ``.``)
(import_spec
  name: (_)? @alias
  path: (interpreted_string_literal (interpreted_string_literal_content) @module)) @reference.import

; Calls and instantiation
(call_expression function: (identifier) @name) @reference.call
(call_expression
  function: (selector_expression operand: (_) @receiver field: (field_identifier) @name)) @reference.call
(composite_literal type: (type_identifier) @name) @reference.instantiate
(composite_literal
  type: (qualified_type package: (package_identifier) @receiver name: (type_identifier) @name)) @reference.instantiate

; Struct embedding is Go's inheritance
(field_declaration !name type: (type_identifier) @name) @reference.extends
(field_declaration !name type: (pointer_type (type_identifier) @name)) @reference.extends
(field_declaration
  !name
  type: (qualified_type name: (type_identifier) @name)) @reference.extends
