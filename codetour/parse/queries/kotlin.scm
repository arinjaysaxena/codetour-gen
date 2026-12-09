; Definitions. Interfaces and enums share the ``class_declaration`` node: the specific
; patterns come first so that they win over the generic class pattern.
(class_declaration "interface" name: (identifier) @name) @definition.interface
(class_declaration
  (modifiers (class_modifier) @kind (#eq? @kind "enum"))
  name: (identifier) @name) @definition.enum
(class_declaration "class" name: (identifier) @name) @definition.class
(object_declaration name: (identifier) @name) @definition.class
(function_declaration name: (identifier) @name) @definition.function

; Imports. ``import a.b.C`` binds C, ``import a.b.*`` brings a package into scope and
; ``import a.b.C as D`` binds C under an alias. The module is the full dotted path.
((import (qualified_identifier (identifier) @name .) @module) @reference.import
  (#not-match? @reference.import "(\\*|\\bas\\s+\\w+)\\s*$"))
(import (qualified_identifier) @module @wildcard "*") @reference.import
(import
  (qualified_identifier (identifier) @name .) @module
  (identifier) @alias) @reference.import

; Calls. A call whose name starts with a capital letter is a constructor call.
(call_expression (identifier) @name (#match? @name "^[A-Z]")) @reference.instantiate
(call_expression (identifier) @name (#not-match? @name "^[A-Z]")) @reference.call
(call_expression
  (navigation_expression . (_) @receiver (identifier) @name .)) @reference.call

; Inheritance: ``Base()`` is a superclass call, a bare type is an interface.
(delegation_specifier (constructor_invocation (user_type (identifier) @name))) @reference.extends
(class_declaration
  "class"
  (delegation_specifiers (delegation_specifier (user_type (identifier) @name)))) @reference.implements
(class_declaration
  "interface"
  (delegation_specifiers (delegation_specifier (user_type (identifier) @name)))) @reference.extends
