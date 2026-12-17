; Dart's grammar keeps a signature and its body as siblings, so a function or method is
; captured at its signature and the parser extends it over the following ``function_body``.

; Types. Mixins are traits; extensions and extension types name the type they extend or wrap.
(class_definition name: (identifier) @name) @definition.class
(mixin_application_class (identifier) @name) @definition.class
(mixin_declaration (identifier) @name) @definition.trait
(enum_declaration name: (identifier) @name) @definition.enum
(extension_declaration name: (identifier) @name) @definition.class
(extension_type_declaration name: (identifier) @name) @definition.class
(type_alias (type_identifier) @name) @definition.type_alias

; Functions, methods, accessors and operators.
(program (function_signature name: (identifier) @name) @definition.function)
(program (getter_signature name: (identifier) @name) @definition.function)
(program (setter_signature name: (identifier) @name) @definition.function)
(method_signature (function_signature name: (identifier) @name)) @definition.function
(method_signature (getter_signature name: (identifier) @name)) @definition.function
(method_signature (setter_signature name: (identifier) @name)) @definition.function
(method_signature (operator_signature (binary_operator) @name)) @definition.function
(declaration (function_signature name: (identifier) @name)) @definition.function
(declaration (getter_signature name: (identifier) @name)) @definition.function

; Constructors: ``A(...)`` is named ``A`` and ``A.named(...)`` or ``factory A.make()`` is named
; by its last identifier.
(method_signature (constructor_signature . (identifier) @name . (formal_parameter_list))) @definition.function
(method_signature (constructor_signature (identifier) . "." . (identifier) @name)) @definition.function
(method_signature (factory_constructor_signature . "factory" . (identifier) @name . (formal_parameter_list))) @definition.function
(method_signature (factory_constructor_signature (identifier) . "." . (identifier) @name)) @definition.function
(declaration (constructor_signature . (identifier) @name . (formal_parameter_list))) @definition.function
(declaration (constructor_signature (identifier) . "." . (identifier) @name)) @definition.function
(declaration (constant_constructor_signature . (const_builtin) . (identifier) @name . (formal_parameter_list))) @definition.function
(declaration (constant_constructor_signature (identifier) . "." . (identifier) @name)) @definition.function
(declaration (redirecting_factory_constructor_signature (identifier) . "." . (identifier) @name)) @definition.function

; Imports, exports and parts name a file; ``as`` gives it a prefix.
(import_specification (configurable_uri . (uri) @module) . (_)* . ("as" . (identifier) @alias)?) @reference.import
(library_export (configurable_uri . (uri) @module)) @reference.import
(part_directive (uri) @module) @reference.import

; Inheritance: ``extends``, ``with``, ``implements`` and the ``on`` clause of a mixin.
(superclass . "extends" . (type_identifier) @name) @reference.extends
(superclass (mixins (type_identifier) @name)) @reference.implements
(interfaces (type_identifier) @name) @reference.implements
(mixin_declaration "on" (type_identifier) @name) @reference.extends
(mixin_application . (type_identifier) @name) @reference.extends
(mixin_application (mixins (type_identifier) @name)) @reference.implements

; Instantiation: ``new Order()``, ``const Order()`` and a bare ``Order()``.
(new_expression (type_identifier) @name) @reference.instantiate
(const_object_expression (type_identifier) @name) @reference.instantiate
((identifier) @name . (selector (argument_part)) @reference.instantiate
 (#match? @name "^_?[A-Z]"))

; Calls. The grammar has no call node: a call is a name followed by an argument selector, so the
; reference is the argument selector and ``skip_reference`` drops chained calls.
((identifier) @name . (selector (argument_part)) @reference.call
 (#match? @name "^_?[a-z]")
 (#not-match? @name "^(print|assert|identical|debugPrint|runApp|main)$"))
((identifier) @receiver . (selector (unconditional_assignable_selector (identifier) @name)) . (selector (argument_part)) @reference.call)
((this) @receiver . (selector (unconditional_assignable_selector (identifier) @name)) . (selector (argument_part)) @reference.call)
((identifier) @receiver . (selector (conditional_assignable_selector (identifier) @name)) . (selector (argument_part)) @reference.call)
((super) @receiver . (unconditional_assignable_selector (identifier) @name) . (selector (argument_part)) @reference.call)
