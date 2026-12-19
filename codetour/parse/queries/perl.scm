; A package is a class, and the subs inside it are its methods: ``package Shop::Order;`` owns the
; statements up to the next ``package`` (or the end of the file), ``package Shop::Order { ... }``
; its block. A package is named by the last component of its name, as the file that declares it
; has a path to say the rest. Subs outside any package are functions.
(package_statement name: (package) @name) @definition.class
(subroutine_declaration_statement name: (bareword) @name) @definition.function

; Imports: ``use Shop::Util qw(fmt);`` and ``require Shop::Util;`` name a module, ``require
; "lib/x.pl"`` a file. Pragmas and the core modules that only switch behaviour on are no imports.
((use_statement module: (package) @module) @reference.import
 (#not-match? @module "^(strict|warnings|utf8|feature|vars|integer|bytes|constant|overload|version|if|less|sort|subs|locale|open|re|diagnostics|autodie|experimental|lib|parent|base|fields|mro)$"))
(require_expression (bareword) @module) @reference.import
(require_expression (string_literal content: (string_content) @module)) @reference.import
(require_expression (interpolated_string_literal content: (string_content) @module)) @reference.import

; ``use lib 'lib';`` adds a directory to the search path of the file's later imports. The import
; is named ``lib`` and carries the directory as its module.
((use_statement
   module: (package) @name
   [(string_literal content: (string_content) @module)
    (interpolated_string_literal content: (string_content) @module)
    (quoted_word_list content: (string_content) @module)
    (list_expression (string_literal content: (string_content) @module))]) @reference.import
 (#eq? @name "lib"))

; ``use parent 'Shop::Base';`` and ``use base qw(A B);`` load the packages and make them bases.
; ``-norequire`` is not a string and is skipped, the package is then declared in some file.
((use_statement
   module: (package) @_pragma
   [(string_literal content: (string_content) @module)
    (quoted_word_list content: (string_content) @module)
    (list_expression (string_literal content: (string_content) @module))]) @reference.import
 (#match? @_pragma "^(parent|base)$"))
((use_statement
   module: (package) @_pragma
   [(string_literal content: (string_content) @name)
    (quoted_word_list content: (string_content) @name)
    (list_expression (string_literal content: (string_content) @name))]) @reference.extends
 (#match? @_pragma "^(parent|base)$"))

; ``our @ISA = ('Shop::Base');``, ``@ISA = qw(A B);`` and ``push @ISA, 'Shop::Base';``.
((assignment_expression
   left: [(variable_declaration variable: (array (varname) @_isa)) (array (varname) @_isa)]
   right: [(quoted_word_list content: (string_content) @name)
           (parenthesized_expression (string_literal content: (string_content) @name))
           (parenthesized_expression (list_expression (string_literal content: (string_content) @name)))]) @reference.extends
 (#eq? @_isa "ISA"))
((ambiguous_function_call_expression
   function: (function) @_push
   arguments: (list_expression (array (varname) @_isa) (string_literal content: (string_content) @name))) @reference.extends
 (#eq? @_push "push")
 (#eq? @_isa "ISA"))

; Moo and Moose: ``extends 'Shop::Base';`` and ``with 'Shop::Role';``.
((ambiguous_function_call_expression
   function: (function) @_kw
   arguments: [(string_literal content: (string_content) @name)
               (quoted_word_list content: (string_content) @name)
               (list_expression (string_literal content: (string_content) @name))]) @reference.extends
 (#eq? @_kw "extends"))
((ambiguous_function_call_expression
   function: (function) @_kw
   arguments: [(string_literal content: (string_content) @name)
               (quoted_word_list content: (string_content) @name)
               (list_expression (string_literal content: (string_content) @name))]) @reference.implements
 (#eq? @_kw "with"))

; Instantiation: ``Shop::Order->new(...)``.
((method_call_expression
   invocant: (bareword) @name
   method: (method) @_new) @reference.instantiate
 (#eq? @_new "new")
 (#match? @name "^[A-Za-z_][A-Za-z_0-9:]*[A-Za-z_0-9]$"))

; Calls: ``helper($x)`` and ``Shop::Util::fmt($x)`` (the package is the receiver), ``helper $x;``,
; and methods, ``$self->save`` and ``Shop::Order->new``. Builtins and the keywords of Moo and
; Moose are left out; so are methods whose name is a variable.
((function_call_expression function: (function) @name) @reference.call
 (#not-match? @name "::")
 (#not-match? @name "^&?(shift|pop|push|unshift|splice|print|printf|say|die|warn|exit|return|bless|ref|defined|delete|exists|scalar|keys|values|each|join|split|map|grep|sort|reverse|sprintf|substr|index|rindex|length|lc|uc|lcfirst|ucfirst|chomp|chop|chr|ord|abs|int|sqrt|open|close|eof|binmode|local|wantarray|caller|eval|do|require|sleep|time|localtime|gmtime|rand|srand|exec|system|sprintf|undef|pos|quotemeta|pack|unpack|sin|cos|atan2|exp|log|hex|oct|lock|select|seek|tell|read|unlink|mkdir|rmdir|opendir|readdir|closedir|rename|chdir|chmod|stat|glob|local|our|my|croak|confess|carp|cluck)$"))
((function_call_expression function: (function) @name @receiver) @reference.call
 (#match? @name "::"))
((ambiguous_function_call_expression function: (function) @name) @reference.call
 (#not-match? @name "::")
 (#not-match? @name "^&?(shift|pop|push|unshift|splice|print|printf|say|die|warn|exit|return|bless|ref|defined|delete|exists|scalar|keys|values|each|join|split|map|grep|sort|reverse|sprintf|substr|index|rindex|length|lc|uc|lcfirst|ucfirst|chomp|chop|chr|ord|abs|int|sqrt|open|close|eof|binmode|local|wantarray|caller|eval|do|require|sleep|time|localtime|gmtime|rand|srand|exec|system|undef|pos|quotemeta|pack|unpack|sin|cos|atan2|exp|log|hex|oct|lock|select|seek|tell|read|unlink|mkdir|rmdir|opendir|readdir|closedir|rename|chdir|chmod|stat|glob|our|my|croak|confess|carp|cluck|extends|with|has|requires|around|before|after|override|augment|use|no|package|sub)$"))
((method_call_expression invocant: (_) @receiver method: (method) @name) @reference.call
 (#not-match? @name "^\\$|::"))
