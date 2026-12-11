; Definitions. Structs, classes, enums and actors share ``class_declaration``; the keyword
; field tells them apart. Extensions add members to an existing type, so they only scope names.
(class_declaration declaration_kind: "struct" name: (type_identifier) @name) @definition.struct
(class_declaration declaration_kind: "class" name: (type_identifier) @name) @definition.class
(class_declaration declaration_kind: "actor" name: (type_identifier) @name) @definition.class
(class_declaration declaration_kind: "enum" name: (type_identifier) @name) @definition.enum
(class_declaration
  declaration_kind: "extension"
  name: (user_type (type_identifier) @name .)) @scope.class
(protocol_declaration name: (type_identifier) @name) @definition.interface
(function_declaration name: (simple_identifier) @name) @definition.function
(protocol_function_declaration name: (simple_identifier) @name) @definition.method
(init_declaration name: "init" @name) @definition.method

; Imports: ``import Foundation``, ``import struct Foo.Bar`` and ``@testable import Shop``.
; The module is the dotted path; the first segment is the module (a SwiftPM target).
(import_declaration (identifier) @module @wildcard) @reference.import

; Calls. A call whose name starts with a capital letter is an initializer call.
(call_expression . (simple_identifier) @name (#match? @name "^[A-Z]")) @reference.instantiate
(call_expression . (simple_identifier) @name (#not-match? @name "^[A-Z]")) @reference.call
(call_expression
  (navigation_expression
    target: (_) @receiver
    suffix: (navigation_suffix suffix: (simple_identifier) @name .))) @reference.call

; Inheritance: Swift does not distinguish a superclass from a conforming protocol in the
; syntax, so every inherited type is reported as ``implements``.
(class_declaration
  (inheritance_specifier inherits_from: (user_type (type_identifier) @name .))) @reference.implements
(protocol_declaration
  (inheritance_specifier inherits_from: (user_type (type_identifier) @name .))) @reference.extends
