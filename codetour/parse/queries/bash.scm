; Shell has functions and nothing else to declare: ``build() { ... }`` and ``function build { ... }``.
(function_definition name: (word) @name) @definition.function

; Imports: ``source lib/util.sh`` and ``. ./lib/util.sh`` run another file in the current shell,
; so every function it defines is then available by its plain name. Only the first argument is
; the file; the path may be built from variables, which the spec reduces to its literal tail.
((command
   name: (command_name (word) @_cmd)
   .
   argument: [(word) (string) (raw_string) (concatenation)] @module) @reference.import
 (#match? @_cmd "^(source|\\.)$"))

; Calls: any command word can name a function. Builtins and the commands of every system are
; left out, so what remains is a function of the repository or a program that is not one.
((command name: (command_name (word) @name)) @reference.call
 (#not-match? @name "^(source|\\.|echo|printf|read|cd|pwd|exit|return|export|local|declare|readonly|typeset|unset|set|shift|trap|test|true|false|eval|exec|wait|kill|command|builtin|type|alias|unalias|getopts|let|break|continue|umask|ulimit|hash|history|jobs|fg|bg|pushd|popd|dirs|mapfile|readarray|cat|ls|cp|mv|rm|mkdir|rmdir|touch|chmod|chown|ln|grep|egrep|fgrep|sed|awk|cut|sort|uniq|tr|head|tail|wc|tee|find|xargs|dirname|basename|realpath|readlink|date|sleep|env|which|uname|id|whoami|curl|wget|tar|gzip|gunzip|unzip|zip|git|make|docker|sudo|ssh|scp|rsync|diff|patch|mktemp|stat|df|du|ps|tput|expr|seq|yes|nohup|timeout|\\[|\\[\\[|:|!)$"))
