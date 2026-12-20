; Types. A record is a struct, a union or an enum an enum, a class a class. A type with only
; abstract members first and no constructor is an interface. ``type A = ... and B = ...`` is two types.
(record_type_defn (type_name (identifier) @name)) @definition.struct
(union_type_defn (type_name (identifier) @name)) @definition.enum
(enum_type_defn (type_name (identifier) @name)) @definition.enum
(type_abbrev_defn (type_name (identifier) @name)) @definition.type_alias
(exception_definition . (long_identifier (identifier) @name .)) @definition.class

(anon_type_defn
  . (type_name (identifier) @name)
  . (type_extension_elements (member_defn (member_signature)))) @definition.interface
(anon_type_defn (type_name (identifier) @name) (primary_constr_args)) @definition.class
(anon_type_defn
  (type_name (identifier) @name)
  (type_extension_elements (member_defn [(method_or_prop_defn) (additional_constr_defn)]))) @definition.class

; Modules with a body qualify the names inside them (``Util.double``). A file-level
; ``module Shop.Model`` or ``namespace Shop.Model`` does not: its members are top-level.
(module_defn (identifier) @name (declaration_expression)) @definition.class

; Members: ``member this.Find id = ...``, ``static member Create() = ...``, ``member val P = 1``,
; the abstract slots of an interface and the members of an ``interface IStore with`` block.
(member_defn (method_or_prop_defn (property_or_ident (identifier) @name .))) @definition.function
(member_defn (property_or_ident (identifier) @name .)) @definition.function
(member_defn (member_signature (identifier) @name)) @definition.function

; Functions at the top of a file, namespace or module: ``let f x = ...`` with arguments, and a
; value bound to a lambda (``let handler : HttpHandler = fun next ctx -> ...``). Other values
; (``let limit = 10``) are not symbols, and ``let`` inside a function is part of it.
(file (declaration_expression (function_or_value_defn (function_declaration_left (identifier) @name)) @definition.function))
(file (declaration_expression (function_or_value_defn (value_declaration_left (identifier_pattern (long_identifier_or_op (identifier) @name))) (fun_expression)) @definition.function))
(namespace (declaration_expression (function_or_value_defn (function_declaration_left (identifier) @name)) @definition.function))
(namespace (declaration_expression (function_or_value_defn (value_declaration_left (identifier_pattern (long_identifier_or_op (identifier) @name))) (fun_expression)) @definition.function))
(named_module (declaration_expression (function_or_value_defn (function_declaration_left (identifier) @name)) @definition.function))
(named_module (declaration_expression (function_or_value_defn (value_declaration_left (identifier_pattern (long_identifier_or_op (identifier) @name))) (fun_expression)) @definition.function))
(module_defn (declaration_expression (function_or_value_defn (function_declaration_left (identifier) @name)) @definition.function))
(module_defn (declaration_expression (function_or_value_defn (value_declaration_left (identifier_pattern (long_identifier_or_op (identifier) @name))) (fun_expression)) @definition.function))

; Imports. ``open Shop.Model`` brings a module or namespace in, and is resolved against what
; each file declares (``namespace Shop.Model``, ``module Shop.Model``).
(import_decl (long_identifier) @module) @reference.import

; A module or type used with a qualifier is a dependency even without an ``open``
; (``Money.format o``, ``Order.Create 1``). It is its own qualifier, so the names it offers are
; not in scope unqualified. The standard library and the .NET base classes are left out.
((long_identifier_or_op (long_identifier (identifier) @module @alias . (identifier) .)) @reference.import
 (#match? @module "^[A-Z]")
 (#not-match? @module "^(?:List|Seq|Array|String|Option|Map|Set|Result|Async|Task|Char|Int32|Int64|Double|Math|Console|File|Path|Directory|Environment|DateTime|DateTimeOffset|TimeSpan|Guid|Printf|Lazy|Observable|Event|Dictionary|HashSet|StringBuilder|Regex|Convert|Object|Text|Encoding|Stream|Json|JsonSerializer|Uri|HttpClient|Thread|Interlocked|Enumerable|Linq|Expect|Assert|Some|None|Ok|Error)$"))

; Inheritance and interfaces: ``inherit BaseSvc()`` and ``interface IStore with``.
(class_inherits_decl (simple_type (long_identifier (identifier) @name .))) @reference.extends
(interface_implementation (simple_type (long_identifier (identifier) @name .))) @reference.implements

; Instantiation: a capitalised name applied (``MemStore()``, ``Order.Create`` is a call).
((application_expression . (long_identifier_or_op . (identifier) @name .)) @reference.instantiate
 (#match? @name "^[A-Z]")
 (#not-match? @name "^(?:Some|None|Ok|Error|Choice1Of2|Choice2Of2|Ok|Error|ResizeArray|Lazy)$"))

; Calls: ``helper x``, ``Money.format x`` and ``store.Get id``; a pipeline (``x |> helper``) calls
; its right-hand side. The core library is left out.
((application_expression . (long_identifier_or_op . (identifier) @name .)) @reference.call
 (#match? @name "^[a-z_]")
 (#not-match? @name "^(?:printf|printfn|sprintf|eprintf|eprintfn|failwith|failwithf|invalidArg|invalidOp|raise|ignore|id|fst|snd|not|ref|box|unbox|string|int|float|decimal|int64|byte|char|double|single|sbyte|uint32|uint64|exit|async|task|seq|lazy|max|min|abs|ceil|floor|round|sqrt|sign|hash|compare|defaultArg|nameof|typeof|sizeof|upcast|downcast|isNull|stdin|stdout|stderr|dict|set|list|array|enum|string|lock|using|use|then|if|fun)$"))
((application_expression . (long_identifier_or_op (long_identifier (identifier) @receiver . (identifier) @name .))) @reference.call
 (#not-match? @receiver "^(?:List|Seq|Array|String|Option|Map|Set|Result|Async|Task|Char|Int32|Int64|Double|Math|Console|File|Path|Directory|Environment|DateTime|DateTimeOffset|TimeSpan|Guid|Printf|Lazy|Observable|Event|Dictionary|HashSet|StringBuilder|Regex|Convert|Object|Text|Encoding|Stream|Json|JsonSerializer|Uri|HttpClient|Thread|Interlocked|Enumerable|Linq|Expect|Assert|Some|None|Ok|Error|ctx|next|state|builder|app|services|config|logger)$"))
((infix_expression (infix_op) @_op . (long_identifier_or_op . (identifier) @name .)) @reference.call
 (#match? @_op "^(?:\\|>|\\|\\|>|<\\||>>|<<|>=>|>>=|\\|>>)$")
 (#match? @name "^[a-z_]")
 (#not-match? @name "^(?:printf|printfn|sprintf|failwith|ignore|id|fst|snd|not|ref|box|unbox|string|int|float|decimal|int64|byte|char|double|exit|async|task|seq|lazy|max|min|abs|hash|compare|defaultArg|dict|set|list|array)$"))
((infix_expression (infix_op) @_op . (long_identifier_or_op (long_identifier (identifier) @receiver . (identifier) @name .))) @reference.call
 (#match? @_op "^(?:\\|>|\\|\\|>|<\\||>>|<<|>=>|>>=|\\|>>)$")
 (#not-match? @receiver "^(?:List|Seq|Array|String|Option|Map|Set|Result|Async|Task|Char|Int32|Int64|Double|Math|Console|File|Path|Directory|Environment|DateTime|Guid|Printf|Lazy|Observable|Event|Dictionary|HashSet|StringBuilder|Regex|Convert|Object|Text|Json|Uri|Enumerable|Linq|Some|None|Ok|Error)$"))
