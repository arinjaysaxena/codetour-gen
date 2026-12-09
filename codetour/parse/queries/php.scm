; Definitions
(class_declaration name: (name) @name) @definition.class
(interface_declaration name: (name) @name) @definition.interface
(trait_declaration name: (name) @name) @definition.trait
(enum_declaration name: (name) @name) @definition.enum
(function_definition name: (name) @name) @definition.function
(method_declaration name: (name) @name) @definition.method

; Imports: ``use A\B\C;`` and ``use A\B\C as D;`` name a class (or, with ``function``, a function);
; ``use A\B\{C, D};`` is a group. The module is the namespace the name lives in.
(namespace_use_clause
  !alias
  (qualified_name prefix: (_) @module (name) @name .)) @reference.import
(namespace_use_clause
  (qualified_name prefix: (_) @module (name) @name .)
  alias: (name) @alias) @reference.import
(namespace_use_declaration
  (namespace_name) @module
  body: (namespace_use_group (namespace_use_clause (name) @name))) @reference.import

; Calls and instantiation
(function_call_expression function: (name) @name) @reference.call
(member_call_expression
  object: (variable_name (name) @receiver)
  name: (name) @name) @reference.call
(member_call_expression
  object: (member_access_expression name: (name) @receiver)
  name: (name) @name) @reference.call
(scoped_call_expression scope: (name) @receiver name: (name) @name) @reference.call
(scoped_call_expression scope: (relative_scope) @receiver name: (name) @name) @reference.call
(object_creation_expression (name) @name) @reference.instantiate
(object_creation_expression (qualified_name (name) @name .)) @reference.instantiate

; Inheritance. A used trait counts as an implemented interface.
(class_declaration (base_clause (name) @name)) @reference.extends
(class_declaration (base_clause (qualified_name (name) @name .))) @reference.extends
(interface_declaration (base_clause (name) @name)) @reference.extends
(interface_declaration (base_clause (qualified_name (name) @name .))) @reference.extends
(class_declaration (class_interface_clause (name) @name)) @reference.implements
(class_declaration (class_interface_clause (qualified_name (name) @name .))) @reference.implements
(use_declaration (name) @name) @reference.implements
(use_declaration (qualified_name (name) @name .)) @reference.implements
