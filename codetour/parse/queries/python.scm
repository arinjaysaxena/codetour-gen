; Definitions
(class_definition name: (identifier) @name) @definition.class
(function_definition name: (identifier) @name) @definition.function

; Imports
(import_statement name: (dotted_name) @module) @reference.import
(import_statement
  name: (aliased_import name: (dotted_name) @module alias: (identifier) @alias)) @reference.import
(import_from_statement
  module_name: (_) @module
  name: (dotted_name) @name) @reference.import
(import_from_statement
  module_name: (_) @module
  name: (aliased_import name: (dotted_name) @name alias: (identifier) @alias)) @reference.import
(import_from_statement
  module_name: (_) @module
  (wildcard_import) @name) @reference.import

; Calls
(call function: (identifier) @name) @reference.call
(call function: (attribute object: (_) @receiver attribute: (identifier) @name)) @reference.call

; Inheritance
(class_definition superclasses: (argument_list (identifier) @name)) @reference.extends
(class_definition
  superclasses: (argument_list (attribute attribute: (identifier) @name))) @reference.extends
