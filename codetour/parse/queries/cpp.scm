; Definitions. Only types with a body count: ``struct Foo x;`` and forward declarations are uses.
(class_specifier name: (type_identifier) @name body: (_)) @definition.class
(struct_specifier name: (type_identifier) @name body: (_)) @definition.struct
(union_specifier name: (type_identifier) @name body: (_)) @definition.struct
(enum_specifier name: (type_identifier) @name body: (_)) @definition.enum
(alias_declaration name: (type_identifier) @name) @definition.type_alias

; ``typedef struct { ... } Name;`` names an anonymous aggregate through the declarator.
(type_definition
  type: (struct_specifier !name body: (_))
  declarator: (type_identifier) @name) @definition.struct
(type_definition
  type: (enum_specifier !name body: (_))
  declarator: (type_identifier) @name) @definition.enum
(type_definition
  type: [(primitive_type) (type_identifier) (sized_type_specifier)]
  declarator: (type_identifier) @name) @definition.type_alias

; Functions with a body. Prototypes are left out so a header does not shadow its definition.
(function_definition
  declarator: (function_declarator declarator: (identifier) @name)) @definition.function
(function_definition
  declarator: (function_declarator declarator: (field_identifier) @name)) @definition.function
(function_definition
  declarator: (function_declarator declarator: (destructor_name) @name)) @definition.function
(function_definition
  declarator: (pointer_declarator
    declarator: (function_declarator declarator: (identifier) @name))) @definition.function
(function_definition
  declarator: (pointer_declarator
    declarator: (pointer_declarator
      declarator: (function_declarator declarator: (identifier) @name)))) @definition.function
(function_definition
  declarator: (pointer_declarator
    declarator: (function_declarator declarator: (field_identifier) @name))) @definition.function
(function_definition
  declarator: (reference_declarator
    (function_declarator declarator: (identifier) @name))) @definition.function
(function_definition
  declarator: (reference_declarator
    (function_declarator declarator: (field_identifier) @name))) @definition.function

; ``Type Class::method() {}`` defined outside its class: the scope is the owning type.
(function_definition
  declarator: (function_declarator
    declarator: (qualified_identifier
      scope: (namespace_identifier) @receiver
      name: [(identifier) (destructor_name)] @name))) @definition.method
(function_definition
  declarator: (function_declarator
    declarator: (qualified_identifier
      name: (qualified_identifier
        scope: (namespace_identifier) @receiver
        name: [(identifier) (destructor_name)] @name)))) @definition.method
(function_definition
  declarator: [(pointer_declarator) (reference_declarator)]
  (function_declarator
    declarator: (qualified_identifier
      scope: (namespace_identifier) @receiver
      name: (identifier) @name))) @definition.method
(function_definition
  declarator: (pointer_declarator
    declarator: (function_declarator
      declarator: (qualified_identifier
        scope: (namespace_identifier) @receiver
        name: (identifier) @name)))) @definition.method
(function_definition
  declarator: (reference_declarator
    (function_declarator
      declarator: (qualified_identifier
        scope: (namespace_identifier) @receiver
        name: (identifier) @name)))) @definition.method

; Includes. ``"order.h"`` is project-local, ``<vector>`` usually is not; the resolver decides.
; An include brings every declaration of the header into scope, so it is a wildcard.
(preproc_include path: (string_literal (string_content) @module @wildcard)) @reference.import
(preproc_include path: (system_lib_string) @module @wildcard) @reference.import

; Calls and instantiation
(call_expression function: (identifier) @name) @reference.call
(call_expression function: (template_function name: (identifier) @name)) @reference.call
(call_expression
  function: (field_expression argument: (_) @receiver field: (field_identifier) @name)) @reference.call
(call_expression
  function: (field_expression
    argument: (_) @receiver
    field: (template_method name: (field_identifier) @name))) @reference.call
(call_expression
  function: (qualified_identifier scope: (_) @receiver name: (identifier) @name)) @reference.call
(call_expression
  function: (qualified_identifier
    scope: (_) @receiver
    name: (template_function name: (identifier) @name))) @reference.call
(new_expression type: (type_identifier) @name) @reference.instantiate
(declaration
  type: (type_identifier) @name
  declarator: (init_declarator value: [(argument_list) (initializer_list)])) @reference.instantiate

; Base classes. C++ has no separate interface syntax, so every base is ``extends``.
(class_specifier (base_class_clause (type_identifier) @name)) @reference.extends
(struct_specifier (base_class_clause (type_identifier) @name)) @reference.extends
(class_specifier (base_class_clause (qualified_identifier name: (type_identifier) @name))) @reference.extends
(struct_specifier (base_class_clause (qualified_identifier name: (type_identifier) @name))) @reference.extends
