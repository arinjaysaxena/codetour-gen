; Definitions. Namespaces do not qualify names: C# namespaces are not tied to files.
(class_declaration name: (identifier) @name) @definition.class
(record_declaration name: (identifier) @name) @definition.class
(struct_declaration name: (identifier) @name) @definition.struct
(interface_declaration name: (identifier) @name) @definition.interface
(enum_declaration name: (identifier) @name) @definition.enum
(method_declaration name: (identifier) @name) @definition.method
(constructor_declaration name: (identifier) @name) @definition.method
(local_function_statement name: (identifier) @name) @definition.function

; Imports: ``using A.B;`` brings a namespace into scope (``using static A.B.C;`` a class),
; ``using X = A.B.C;`` binds one type under an alias.
(using_directive . (qualified_name) @module @wildcard) @reference.import
(using_directive . (identifier) @module @wildcard .) @reference.import
(using_directive
  name: (identifier) @alias
  (qualified_name qualifier: (_) @module name: (identifier) @name)) @reference.import

; Calls and instantiation
(invocation_expression function: (identifier) @name) @reference.call
(invocation_expression
  function: (member_access_expression expression: (_) @receiver name: (identifier) @name)) @reference.call
(invocation_expression
  function: (member_access_expression
    expression: (_) @receiver
    name: (generic_name (identifier) @name))) @reference.call
(object_creation_expression type: (identifier) @name) @reference.instantiate
(object_creation_expression type: (generic_name (identifier) @name)) @reference.instantiate
(object_creation_expression
  type: (qualified_name name: (identifier) @name)) @reference.instantiate

; Inheritance: by convention interfaces are named ``IThing``, everything else is a base class.
(base_list (identifier) @name (#match? @name "^I[A-Z]")) @reference.implements
(base_list (generic_name (identifier) @name (#match? @name "^I[A-Z]"))) @reference.implements
(base_list (identifier) @name (#not-match? @name "^I[A-Z]")) @reference.extends
(base_list (generic_name (identifier) @name (#not-match? @name "^I[A-Z]"))) @reference.extends
