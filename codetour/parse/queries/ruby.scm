; Definitions. Modules are namespaces and mixins; they are tracked as classes so that
; their methods nest under them.
(module name: (constant) @name) @definition.class
(module name: (scope_resolution name: (constant) @name)) @definition.class
(class name: (constant) @name) @definition.class
(class name: (scope_resolution name: (constant) @name)) @definition.class
(method name: (_) @name) @definition.function
(singleton_method name: (_) @name) @definition.function

; Imports: ``require "json"`` and ``require_relative "../models/order"`` name a file, not a symbol.
; The receiver capture holds the keyword that was used, because relative and load-path
; requires resolve differently.
((call
   !receiver
   method: (identifier) @receiver @_fn
   arguments: (argument_list . (string (string_content) @module) .)) @reference.import
 (#match? @_fn "^(require|require_relative|load)$"))

; Instantiation: ``Order.new``, ``Shop::Order.new``
((call
   receiver: (constant) @name
   method: (identifier) @_new) @reference.instantiate
 (#eq? @_new "new"))
((call
   receiver: (scope_resolution name: (constant) @name)
   method: (identifier) @_new) @reference.instantiate
 (#eq? @_new "new"))

; Calls: ``repo.save(order)``, ``Order.find(1)``, and receiver-less calls such as ``notify(order)``.
((call
   receiver: (_) @receiver
   method: (identifier) @name) @reference.call
 (#not-eq? @name "new"))
((call
   !receiver
   method: (identifier) @name
   arguments: (argument_list)) @reference.call
 (#not-match? @name "^(require|require_relative|load|include|extend|prepend|attr_reader|attr_writer|attr_accessor|private|protected|public|raise|puts|p|print)$"))

; Inheritance. ``include``, ``extend`` and ``prepend`` mix a module in, which counts as implementing it.
(class superclass: (superclass (constant) @name)) @reference.extends
(class superclass: (superclass (scope_resolution name: (constant) @name))) @reference.extends
((call
   !receiver
   method: (identifier) @_mixin
   arguments: (argument_list (constant) @name)) @reference.implements
 (#match? @_mixin "^(include|extend|prepend)$"))
((call
   !receiver
   method: (identifier) @_mixin
   arguments: (argument_list (scope_resolution name: (constant) @name))) @reference.implements
 (#match? @_mixin "^(include|extend|prepend)$"))
