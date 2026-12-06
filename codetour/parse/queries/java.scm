; Definitions
(class_declaration name: (identifier) @name) @definition.class
(record_declaration name: (identifier) @name) @definition.class
(interface_declaration name: (identifier) @name) @definition.interface
(enum_declaration name: (identifier) @name) @definition.enum
(method_declaration name: (identifier) @name) @definition.method
(constructor_declaration name: (identifier) @name) @definition.method

; Imports: ``import a.b.C;`` and ``import static a.B.c;`` name the last segment,
; ``import a.b.*;`` imports everything from the package.
(import_declaration
  (scoped_identifier scope: (_) @module name: (identifier) @name) .) @reference.import
(import_declaration
  (scoped_identifier) @module
  (asterisk) @name) @reference.import

; Calls and instantiation
(method_invocation !object name: (identifier) @name) @reference.call
(method_invocation object: (_) @receiver name: (identifier) @name) @reference.call
(object_creation_expression type: (type_identifier) @name) @reference.instantiate
(object_creation_expression
  type: (generic_type (type_identifier) @name)) @reference.instantiate
(object_creation_expression
  type: (scoped_type_identifier (type_identifier) @name .)) @reference.instantiate

; Inheritance
(superclass (type_identifier) @name) @reference.extends
(superclass (generic_type (type_identifier) @name)) @reference.extends
(extends_interfaces (type_list (type_identifier) @name)) @reference.extends
(extends_interfaces (type_list (generic_type (type_identifier) @name))) @reference.extends
(super_interfaces (type_list (type_identifier) @name)) @reference.implements
(super_interfaces (type_list (generic_type (type_identifier) @name))) @reference.implements
