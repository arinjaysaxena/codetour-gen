; Definitions
(struct_item name: (type_identifier) @name) @definition.struct
(enum_item name: (type_identifier) @name) @definition.enum
(trait_item name: (type_identifier) @name) @definition.trait
(type_item name: (type_identifier) @name) @definition.type_alias
(function_item name: (identifier) @name) @definition.function
(function_signature_item name: (identifier) @name) @definition.function

; ``impl`` blocks qualify the functions inside them with the implemented type
(impl_item type: (type_identifier) @name) @scope.impl
(impl_item type: (generic_type type: (type_identifier) @name)) @scope.impl

; Imports
(use_declaration
  argument: (scoped_identifier path: (_) @module name: (identifier) @name)) @reference.import
(use_declaration
  argument: (use_as_clause
    path: (scoped_identifier path: (_) @module name: (identifier) @name)
    alias: (identifier) @alias)) @reference.import
(use_declaration
  argument: (use_as_clause path: (identifier) @module alias: (identifier) @alias)) @reference.import
(use_declaration argument: (identifier) @module) @reference.import
(use_declaration
  argument: (scoped_use_list path: (_) @module list: (use_list (identifier) @name))) @reference.import
(use_declaration
  argument: (scoped_use_list
    path: (_) @module
    list: (use_list (use_as_clause path: (identifier) @name alias: (identifier) @alias)))) @reference.import
(use_declaration
  argument: (scoped_use_list
    path: (_) @module
    list: (use_list (scoped_identifier path: (_) @_p name: (identifier) @name)))) @reference.import
(use_declaration argument: (use_wildcard . (_) @module) @wildcard) @reference.import
(mod_item name: (identifier) @module !body) @reference.import

; Calls and instantiation
(call_expression function: (identifier) @name) @reference.call
(call_expression
  function: (field_expression value: (_) @receiver field: (field_identifier) @name)) @reference.call
(call_expression
  function: (scoped_identifier path: (_) @receiver name: (identifier) @name)) @reference.call
(struct_expression name: (type_identifier) @name) @reference.instantiate

; Trait relationships
(impl_item trait: (type_identifier) @name) @reference.implements
(impl_item trait: (generic_type type: (type_identifier) @name)) @reference.implements
(impl_item trait: (scoped_type_identifier name: (type_identifier) @name)) @reference.implements
(trait_item (trait_bounds (type_identifier) @name)) @reference.extends
