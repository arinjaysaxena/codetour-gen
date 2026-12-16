; Definitions. Every Elixir construct is a macro call, so the keyword is matched by name.
; Modules and protocols are tracked as classes and traits so that their functions nest under
; them; a module is named by its last segment (``Shop.Orders`` is ``Orders``).
((call target: (identifier) @_kw (arguments . (alias) @name)) @definition.class
 (#eq? @_kw "defmodule"))
((call target: (identifier) @_kw (arguments . (alias) @name)) @definition.trait
 (#eq? @_kw "defprotocol"))

; Functions: ``def f(a)``, ``def f(a) when guard``, and ``def f, do: 1`` with no parentheses.
; Every clause of a function matches; the parser folds them into one symbol.
((call target: (identifier) @_kw
   (arguments . (call target: (identifier) @name))) @definition.function
 (#match? @_kw "^(def|defp|defmacro|defmacrop|defguard|defguardp|defdelegate)$"))
((call target: (identifier) @_kw
   (arguments . (binary_operator left: (call target: (identifier) @name)))) @definition.function
 (#match? @_kw "^(def|defp|defmacro|defmacrop|defguard|defguardp)$"))
((call target: (identifier) @_kw
   (arguments . (identifier) @name)) @definition.function
 (#match? @_kw "^(def|defp|defmacro|defmacrop)$"))

; ``defimpl Printable, for: Order`` is a class named ``Printable.Order`` (see ``_ex_text``).
((call target: (identifier) @_kw (arguments . (alias) @name)) @definition.class
 (#eq? @_kw "defimpl"))

; Imports. ``alias Shop.Orders`` (optionally ``as: O``), ``alias Shop.{Orders, Items}``,
; ``import``, ``require`` and ``use`` all name a module; the module is the path before the
; last segment (see ``_ex_module_text``) and the name is the last segment.
((call target: (identifier) @_kw
   (arguments . (alias) @module @name .)) @reference.import
 (#match? @_kw "^(alias|import|require|use)$"))
((call target: (identifier) @_kw
   (arguments . (alias) @module @name . (_))) @reference.import
 (#match? @_kw "^(import|require|use)$"))
((call target: (identifier) @_kw
   (arguments . (alias) @module @name
     (keywords (pair key: (keyword) @_as value: (alias) @alias)))) @reference.import
 (#eq? @_kw "alias")
 (#match? @_as "^as:"))
; ``alias Shop.{Orders, Items}``; a nested path inside the braces is not followed.
((call target: (identifier) @_kw
   (arguments . (dot left: (alias) @module right: (tuple (alias) @name)))) @reference.import
 (#match? @_kw "^(alias|import|require|use)$")
 (#not-match? @name "\\."))

; Instantiation: a struct literal ``%Order{...}``.
(map (struct (alias) @name)) @reference.instantiate

; Calls: ``Orders.create(attrs)``, ``:ets.insert(t, x)``, ``repo.insert(x)`` and local calls.
; ``Kernel`` macros that shape control flow or declare things are not calls.
(call target: (dot left: (_) @receiver right: (identifier) @name)) @reference.call
((call target: (identifier) @name) @reference.call
 (#not-match? @name "^(def|defp|defmacro|defmacrop|defguard|defguardp|defdelegate|defmodule|defprotocol|defimpl|defstruct|defexception|defoverridable|defcallback|alias|import|require|use|if|unless|case|cond|with|for|try|receive|quote|unquote|unquote_splicing|pipeline|plug|scope|pipe_through|resources|live|forward|raise|reraise|throw|fn|super|spawn|send|is_[a-z_]+|elem|hd|tl|length|inspect|to_string|apply|get_in|put_in|update_in|struct|binding|dbg)$"))

; Behaviours count as implemented interfaces: ``@behaviour Shop.Store``.
((unary_operator operand: (call target: (identifier) @_b (arguments . (alias) @name))) @reference.implements
 (#eq? @_b "behaviour"))
