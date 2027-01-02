# Saw grammar

This document is the grammar of Saw: every construct a parser must accept, the
name each construct is cited by, and the positions each may appear in.

`LANGUAGE_SPEC.md` is authoritative for what a construct means. This document is
authoritative for how it is spelled. Every production cites the spec section it
belongs to, so the two can be checked against each other. A few forms are
settled by the locked-down design documents SL:borrowing, SL:testing and
SL:architecture before the spec carries them; those productions also cite the
document and section in a `ref=` field. Rulings that live in tracker issues are
cited the same way. Where the spec's text still shows an older spelling, or does
not yet show a ruled one, §15 lists the passage, and this document's spelling
holds.

Tests cite a construct by its stable name, for example
`// rule: syntax.expr.trailing-call` or
`@test(refuses: syntax.stmt.refused-var-discard)`. A name is never reused or
renumbered.

## 1. Notation

Every production is in a fenced block tagged `ebnf`. A block holds one or more
productions, separated by blank lines. Nothing outside those blocks is a
production. The notation is:

```ebnf-notation
production          ::= header-line rule-line continuation-line*
header-line         ::= "#" production-name "status=" status "spec=" quoted-heading "node=" node-kind ( "ref=" quoted-source )?
status              ::= "current" | "lockdown" | "deprecated" | "retired" | "removed" | "pending"
node-kind           ::= UpperCamelName | "-"
rule-line           ::= nonterminal "::=" alternative
continuation-line   ::= "|" alternative
alternative         ::= sequence annotation?
annotation          ::= "@" alternative-name
sequence            ::= "ε" | item+
item                ::= atom ( "?" | "*" | "+" )?
atom                ::= nonterminal | token-kind | quoted-terminal | contextual-terminal | "(" sequence ( "|" sequence )* ")"
nonterminal         ::= lowercase words joined by "-", e.g. call-hop
token-kind          ::= uppercase words joined by "_", e.g. IDENT, NEWLINE
quoted-terminal     ::= a spelling between double quotes, e.g. "func", "(", "#file"
contextual-terminal ::= a word between single quotes, e.g. 'sync'
production-name     ::= "syntax." area "." construct ( "." part )*
alternative-name    ::= production-name
```

- **Fields of the header line** are separated by two spaces and appear in the
  order shown. `spec=` names a heading of `LANGUAGE_SPEC.md` exactly as written
  there, without its `#` marks. `ref=` is optional and names a lockdown
  document section, a design ruling or a tracker issue.
- **Nodes.** `node=` is the preliminary AST node kind the production builds.
  The tree records syntax only: what was written, never what it means. `-`
  means the production builds no node of its own. In such a production, an
  alternative that is exactly one nonterminal passes that nonterminal's node
  on. This pass-through applies only where `node=` is `-`: a production that
  names a node builds it even over a single nonterminal. The one exception is a
  chain production (an operand followed by repeated operator-operand pairs),
  which builds its node only when it has more than one operand. Grouping
  parentheses build no node. No alternative that is exactly one nonterminal
  passes on a node of the Kind its own production builds. One node kind comes
  from no production: each run of an optional chain, from its chain's base to where
  §13's syntax.rule.optional-chain-run closes the run, is an `OptionalChain`
  node, so the tree records where a short-circuit ends. A parenthesized
  operand is a postfix chain of its own, so parentheses end a run, and
  `a?.b.c` and `(a?.b).c` are different trees. The productions that write a
  declaration's attributes and visibility, `declaration-item`,
  `extension-member` and `attributed-local`, each build a node, so a
  declaration and its modifiers are one subtree.
- **Alternatives.** The rule line holds the first alternative. Each further
  alternative is on its own line, starting with `|`. When a production has more
  than one alternative, each one ends with its name annotation. A production
  with a single alternative may omit it, and the alternative then carries the
  production's name.
- **Terminals.** A token kind (`IDENT`) matches any token of that kind; the
  kinds are listed in §2.1. A quoted terminal matches a token whose source
  spelling is exactly the quoted text: a keyword, an operator, a delimiter, or a
  `#` directive. A contextual terminal (`'sync'`) matches an `IDENT` token whose
  text is the quoted word; the word stays an ordinary identifier everywhere the
  grammar does not ask for it.
- **Operators.** `?` is optional, `*` is zero or more, `+` is one or more, and
  parentheses group; inside a group, `|` separates choices. `ε` is the empty
  sequence.
- **Order.** Alternatives are unordered. Where two alternatives can match the
  same tokens, the disambiguation table (§13) decides, and names the rule that
  does.
- **Status.** `current` is the language as specified today. `lockdown` is new
  or changed by SL:borrowing, SL:testing or SL:architecture, or by a ruling on
  this grammar recorded on SL-400; its `ref=` names the document section or
  the ruling. `retired` still
  parses, and a later stage refuses it with a hint naming the new spelling.
  `deprecated` still parses and keeps its meaning for one transition
  release. Where the new spelling means the same, a later stage warns, behind
  `-W`, with a fix-it naming it, and a later release refuses the spelling;
  its `ref=` names the ruling.
  `removed` is a spelling the parser recognizes only to refuse it with a
  dedicated diagnostic, whether it was valid once or never; §10 says why each
  is refused. `pending` awaits a ruling, and the production shows the proposed
  spelling. An alternative that refers to a production whose status is not
  `current` carries that production's status too.
- **Tokens, not characters.** The grammar is over the token stream of §2, after
  the newline rules of §2.4 have removed the insignificant `NEWLINE` tokens.
  Every other `NEWLINE` token is visible to the grammar and is written where it
  may appear.
- **Contexts.** The nonterminal `head-expr` derives exactly what `expr` derives.
  It marks a head position, where the parser applies the head restriction of
  §12: a `{` at the outer level begins the construct's body, never a trailing
  closure.

**Start symbols.** `source-file` is a source file. `interp-segment` is the text
of one interpolation inside a string literal, parsed on its own (§2.5).
`refusal-unit` is the text of an `@test(refuses: …)` case's body, its
REFUSAL_TEXT token, parsed on its own in a test build (§4).

## 2. Lexical layer

The lexer turns bytes into tokens by longest match. Every token carries a kind,
its source spelling and its position. Whitespace other than line breaks
separates tokens and is otherwise discarded; a carriage return counts as
whitespace, so CRLF files lex like LF files.

### 2.1 Token kinds

| kind | spelling | notes |
|---|---|---|
| IDENT | an ASCII letter or `_`, then ASCII letters, digits and `_` | Keywords (§2.2) are not identifiers. Contextual words are. `_` alone is an identifier. Identifiers are ASCII only (syntax.lex.ascii-identifier). |
| INT | decimal digits, or the lowercase prefix `0x`, `0b` or `0o` and digits of that base, with `_` separators, and an optional width suffix | A prefix is lowercase only, so `0XFF`, `0B1` and `0O7` are refused; the digits after it are either case, as in `0xff` and `0xFF`. Suffixes are `i8 i16 i32 i64 u8 u16 u32 u64`, optionally after one `_`. A `_` separates two digits (below). |
| FLOAT | digits, `.`, digits, with `_` separators | A digit is required on both sides of the point. There is no exponent and no suffix. A `_` separates two digits (below). |
| STRING | `"…"` with no interpolation, or a raw literal, `#"…"#` (§2.3) | The token's value is the decoded content of the first, and the text of the second as written (syntax.lex.raw-string). |
| INTERP_STRING | `"…{…}…"` | The token carries typed segments (§2.5). |
| DOLLAR_PARAM | `$` then digits | A closure's shorthand parameter, `$0`. |
| NEWLINE | a line break outside a string literal | Significant unless §2.4 removes it. |
| EOF | end of input | |
| SHL | two `<` tokens with nothing between them, in expression position | Formed by the parser, not the lexer (§2.7). |
| SHR | two `>` tokens with nothing between them, in expression position | Formed by the parser, not the lexer (§2.7). |
| REFUSAL_TEXT | the lines of a refusal case's body, as written | One token, whatever the lines hold (syntax.lex.refusal-text, §4). |

In a number, a `_` is a single separator between two digits, in an integer and
in each of a float's two digit runs alike. So `1_000`, `0xFF_FF` and `1_0.5`
are numbers, and a `_` is refused doubled (`1__000`, `0b1__0`, `1.0__5`), right
after a base prefix (`0x_FF`), at the end (`1_`, `0xFF_`, `1_000_`, `1.0_`) and
beside the point (`1_.5`). The one `_` a width suffix may follow is not a
separator: `2_u8` is a number, and `2__u8` is refused. The block below spells
the two number tokens by character. `DIGIT` is a decimal digit, and
`BASE_DIGIT` a digit of the base its prefix names, a hexadecimal letter in
either case. It is not a production of the token grammar.

```ebnf-lexical
INT          ::= decimal-run width-suffix?
               | base-prefix base-run width-suffix?
FLOAT        ::= decimal-run "." decimal-run
decimal-run  ::= DIGIT ( "_"? DIGIT )*
base-run     ::= BASE_DIGIT ( "_"? BASE_DIGIT )*
width-suffix ::= "_"? ( "i8" | "i16" | "i32" | "i64" | "u8" | "u16" | "u32" | "u64" )
base-prefix  ::= "0x" | "0b" | "0o"
```

Every keyword, operator and delimiter is a token of its own and is written in
the grammar as a quoted terminal:

| class | spellings |
|---|---|
| arithmetic | `+` `-` `*` `/` `%` `&+` `&-` `&*` |
| comparison | `==` `!=` `<` `>` `<=` `>=` |
| logical and bitwise | `&&` `\|\|` `&` `\|` `^` `~` |
| assignment | `=` `+=` `-=` `*=` `/=` `%=` `&=` `\|=` `^=` `<<=` `>>=` |
| optional | `?` `??` `?.` `!` |
| range | `..` `..=` |
| delimiters | `(` `)` `{` `}` `[` `]` `,` `:` `;` `->` `.` `...` `@` |
| directives | `#file` `#line` `#function` `#lend_var` |

The lexer has no `<<` or `>>` token, so that `Vector<Vector<Int>>` closes two
lists. `<<=` and `>>=` are single tokens. `...` ends a variadic extern parameter
list; between two operands it is refused, since a range is `..` or `..=`
(syntax.expr.refused-ellipsis-range).

### 2.2 Keywords and contextual words

These words are keywords. The lexer never produces an `IDENT` for them, so they
cannot name anything:

`as` `borrow` `borrows` `break` `case` `catch` `continue` `else` `enum`
`extension` `extern` `false` `for` `func` `guard` `if` `in` `init` `lend` `let`
`match` `move` `None` `not` `public` `return` `self` `static` `struct` `trait`
`true` `try` `unsafe` `var` `while`

These words have a meaning in one position and are ordinary identifiers
everywhere else:

| word | position | production |
|---|---|---|
| `import` `export` `module` | the head of a top-level item; `export` and `module` only to be refused | syntax.decl.import, syntax.decl.refused-export, syntax.decl.refused-module |
| `package` `parent` | inside `public(…)` | syntax.decl.visibility |
| `private` | before a struct field's name | syntax.decl.field-visibility |
| `type` | followed by a name, at a declaration head | syntax.decl.type-alias, syntax.decl.assoc-type, syntax.decl.type-assign |
| `const` | followed by a name, in a generic parameter list; in a declaration head before `func` or `init`, or before a name at a top-level item's head or a statement's, only to be refused | syntax.generic.param, syntax.decl.refused-effect-prefix, syntax.decl.refused-const, syntax.stmt.refused-local-const |
| `any` | followed by a name, in a type | syntax.type.any |
| `sync` `consumes` `escaping` | after a parameter list; `sync` and `consumes` also in a declaration head before `func` or `init`, only to be refused | syntax.decl.effects, syntax.type.func-effects, syntax.decl.refused-effect-prefix |
| `sendable` | after a function type's parameter list; after a declaration's, only to be refused (syntax.rule.effect-slot) | syntax.type.func-effects |
| `safe` | after an extern function's parameter list; before `func` in an extern block, only to be refused | syntax.decl.extern-effect, syntax.decl.refused-extern-prefix |
| `constexpr` | after a parameter list; in a declaration head before `func` or `init`, only to be refused | syntax.decl.constexpr, syntax.decl.refused-effect-prefix |
| `blocking` | before `func` in an extern block; after a parameter list; in a declaration head before `func` or `init`, and in a function type, only to be refused | syntax.decl.extern-func, syntax.decl.blocking-effect, syntax.decl.refused-effect-prefix, syntax.type.refused-func-blocking |
| `copy` | a capture-list mode | syntax.expr.capture |
| `lends` | followed by `self` or a name | syntax.expr.lends |
| `static_assert` | followed by `(` | syntax.decl.static-assert |
| `sizeof` `alignof` | in a const-generic argument | syntax.const.layout-query |
| `_` | a pattern or a discarded binding | syntax.pat.wildcard, syntax.stmt.refused-var-discard |
| `export` `section` `synthesize` `align` `weak` `inline` `lint` `test` | after `@` | syntax.attr.attribute, syntax.test.case |
| `always` `never` | inside `@inline(…)` | syntax.attr.attribute |
| `allow` | inside `@lint(…)` | syntax.attr.attribute |
| `shared` | inside `@synthesize(…)` | syntax.attr.synthesize-shared |
| `panics` `refuses` `warns` `text` `at` `none` `end` | inside `@test(…)` | syntax.test.panics, syntax.test.refuses, syntax.test.warns, syntax.test.text, syntax.test.at, syntax.test.case |

`deinit`, `Self`, `Void`, `Never` and the primitive type names are ordinary
identifiers. The planned reservations `and`, `defer`, `do`, `generic`, `none`,
`or` and `some` are not enforced. `macro` and `where` are no reservation: both
are ordinary identifiers.

### 2.3 Literals

- **Integers.** An integer literal is a non-negative number; a leading `-` is a
  separate token. It must fit in 64 unsigned bits, or in the unsigned range of
  its suffix's width; a signed suffix is held to its signed range later
  (syntax.lex.int-range).
  Digits right after a member `.` are a tuple index: a decimal integer that
  takes no second `.`, no base prefix and no suffix, so `t.0.1` is two index
  hops and not the float `0.1`.
- **Floats.** A `.` continues a number only when a digit follows it, so
  `7.to_string()` is a call on `7`, `1..=9` is a range, and `7e5` is the
  integer `7` followed by the identifier `e5`.
- **Strings.** A string literal may span lines. Its escapes are `\\`, `\"`,
  `\n`, `\t`, `\r`, `\0`, `\u{…}` with one to six hex digits naming a Unicode
  scalar, and `\{` and `\}` for literal braces. Any other escape is an error.
- **Raw strings.** One or more `#` right before a `"` open a raw string literal. Its text begins after that quote and ends before the first `"` that as many `#` follow. Nothing in the text is an escape or an interpolation, and it ends on its line (syntax.lex.raw-string). `#"\d{3}"#` is the text `\d{3}`, and `##"a"#b"##` is `a"#b`. A raw literal stands wherever a string literal does and takes no interpolation, so a format string written raw has no `{}` slots.
- **Directives.** `#file`, `#line` and `#function` are literals. `#lend_var` is
  lexed so that the parser can refuse it (§11). Any other `#name` is an error.

### 2.4 Newlines

Newlines are tokens. Whether one ends a statement is the parser's decision:

1. A `NEWLINE` whose innermost enclosing bracket is `(` or `[` is
   insignificant. A `{` inside the brackets restores significance, so a closure
   passed as an argument still separates its statements with newlines. The
   bracket structure is computed over the whole token stream, where a refusal
   case's body is one token, so no bracket in a body counts.
2. Inside a generic list the parser has committed to (§13,
   syntax.rule.generic-or-less), every `NEWLINE` is insignificant.
3. A `NEWLINE` directly after an infix operator of the expression tiers is
   insignificant, so a line ending in `+`, `&&` or `??` continues. The range
   operators `..` and `..=` are the exception: a line break after one ends the
   range, so a line ending in `a..` holds an open range (§13,
   syntax.rule.range-open-end). A line that starts with an operator or a `.`
   does not continue the line before it; a leading `.name` is an implicit
   member (§7.4).
4. Every other `NEWLINE` is a token the grammar sees. The grammar writes
   `NEWLINE*` where line breaks are allowed: before a body's `{`, around `else`
   and `catch`, and inside the brace-delimited lists of fields, cases, arms,
   imported names and literal entries.

A line break directly after `=`, after `->` in a match arm, or after `return`
ends that construct.

### 2.5 Interpolation

An unescaped `{` in a string literal opens an interpolation. The lexer finds its
end by counting braces, and records the literal as segments: text segments,
with escapes decoded, and expression segments, holding the raw text between the
braces and the position of the opening `{`. The lexer does not treat quotes or
comments inside the braces specially.

Each expression segment is lexed and parsed on its own with the start symbol
`interp-segment`. A blank segment is a format placeholder, `{}`. Positions in a
segment are source positions, and its nesting depth continues from the
string's. Head restrictions do not carry into a segment.

### 2.6 Comments and documentation

`//` starts a comment that runs to the end of the line. There are no block
comments.

A comment that starts its line with exactly `///` is a doc comment, and one
that starts its line with `//!` is a module doc comment. Both are trivia: they
never enter the token stream, and are attached by position. A run of `///`
lines documents the next declaration: a `func`, `struct`, `enum`, `trait`,
`extension`, `type` alias or `static`, a struct field, an enum case, a method or
`init`, or a trait requirement. Attributes and `public` between the comment and
the declaration do not matter, but a comment after one of the declaration's
attributes documents nothing, as in `@synthesize`, `/// two` and
`extension P: Equatable {}` on three lines. `@test` is not such an attribute
(syntax.rule.test-form). A test case is not documentable, so a `///` run before
one is an error. `//!` lines are legal only before the file's first token. A
doc comment that documents nothing is an error, and so is a second run before
a declaration an earlier run already documents, as in `/// one`, `@test`,
`/// two` and `func f() {}` on four lines. `////` and a `///` after code on
the same line are ordinary comments.

### 2.7 Lexical rules

| rule | statement | source |
|---|---|---|
| syntax.lex.longest-match | The lexer takes the longest token at each position. `o!= 5` is a comparison and `a&-b` is a wrapping subtraction, and a warning flags both. `Vector<Int>= v` lexes `>=`, which the parser splits where it closes a generic list (syntax.rule.generic-close-split). | Appendix B: Operators |
| syntax.lex.ascii-identifier | Saw source is ASCII outside the text of string literals and comments; an interpolation's expression is source. Any other character there is an error, a letter as much as a symbol, so an identifier is letters `A` to `Z` and `a` to `z`, digits and `_`. | SL-400 c6; SL-410 |
| syntax.lex.shift-adjacent | A shift is two `<` or two `>` tokens in expression position with no space between them. With a space they are an error, never a comparison. | Bitwise and Shift Operators |
| syntax.lex.double-question | In a type, a `??` token is two optional layers. In an expression it is the coalescing operator. | Optionals |
| syntax.lex.tuple-index | Digits after a member `.` are a tuple index (§2.3). | Composite Types |
| syntax.lex.float-point | `7.` and `.5` are refused with a hint naming `7.0` and `0.5`. | Primitive Types |
| syntax.lex.int-range | An integer literal must fit in 64 unsigned bits, or in the unsigned range of its suffix's width, so `256_u8` and `256_i8` are both errors. A later stage holds a literal with a signed suffix to its width's signed range, so `128_i8` is refused there. The one exception is the magnitude of the width's minimum, such as `128` for `i8`, as the direct operand of a unary minus: `-128_i8` is allowed, because a leading `-` is a separate token (§2.3) and the lexer cannot tell a negation from a subtraction. | Primitive Types; SL-435 |
| syntax.lex.escape | An unknown escape, or a `\u{…}` that is a surrogate, exceeds 0x10FFFF or has no digits, is an error at the escape. | String |
| syntax.lex.unterminated-string | An unterminated string is reported at its opening quote. When an interpolation inside it holds an odd number of unescaped quotes outside comments, so that the brace swallowed the literal's closing quote, the stray `{` is reported instead. | String |
| syntax.lex.raw-string | A run of `#` followed by `"` opens a raw string literal, and the lexer takes the run as its marks. The text is every byte up to the first `"` that as many `#` follow, a backslash, a brace and a `"` included, and a text may hold `"#` when the marks are more than one. The token is STRING, with the text as its value. A line break or the end of the file before the close is an error at the first `#`, naming the close sought, and a quote with fewer marks after it closes nothing. A carriage return, a NUL and U+2028 are text, as in an ordinary string: only a line feed ends the line, so a CRLF file's literal never closed is refused at its first `#` and no carriage return reaches its message. | SL:raw-strings |
| syntax.lex.directive | `#` must be followed by `file`, `line`, `function` or `lend_var`, except where marks and a quote follow it (syntax.lex.raw-string). | Source-location literals |
| syntax.lex.unclosed-bracket | An unclosed `(`, `[` or `{` is reported at its opener. A refusal case's body is one token, so its brackets are not counted. | Layout |
| syntax.lex.refusal-text | A line whose last tokens are a refusal case's header, `@test(refuses: …)` and the case's name, is a header line. Its line break belongs to no token, and the text after it, up to the first line whose first tokens are the end marker `@test(end: refuses)`, is one REFUSAL_TEXT token, so a body may hold unbalanced brackets, an unterminated string or any other lexical error. The marker's line is lexed as tokens again, so the marker may be indented. With no such line the token runs to the end of input, and the case is refused at its header (syntax.test.refused-unterminated). | Attributes (design 58); SL-614 |
| syntax.lex.doc-attach | A doc comment attaches to the next documentable declaration, and one that documents nothing is an error (§2.6). | Doc comments |
| syntax.lex.module-doc | `//!` is legal only before the first token. | Doc comments |

Three mistyped numbers are refused, not left to the longest match, which would
read each as two tokens. Each is directly followed, with no space, by:

- a decimal digit outside the base of a prefixed integer (`0b102`, `0o78`);
- a word spelled like a width suffix that is not one, `i` or `u` and digits
  (`2u9`, `2_u9`);
- after a float, a word spelled like a width suffix (`1.5u8`), since a float
  takes none.

Each is one lexical error at the offending character, under syntax.expr.int or
syntax.expr.float. The rule reads only the digits of a number literal, so
`$0u8` and `t.0u9` each end before a name.

## 3. Files and declarations

A file is a list of top-level items, one per line. Items are never joined by
`;`, and two on one line are refused (§13, syntax.rule.declaration-separator).

```ebnf
# syntax.file.source  status=current  spec="Statement Boundaries"  node=File
source-file ::= NEWLINE* top-level-list? EOF

# syntax.file.list  status=current  spec="Statement Boundaries"  node=-
top-level-list ::= top-level-item ( NEWLINE+ top-level-item )* NEWLINE*

# syntax.file.item  status=current  spec="8. Module System"  node=-
top-level-item ::= import-decl  @syntax.file.item.import
    | static-assert  @syntax.file.item.static-assert
    | declaration-item  @syntax.file.item.declaration
    | test-item  @syntax.file.item.test
    | refused-export  @syntax.file.item.refused-export
    | refused-module  @syntax.file.item.refused-module
    | refused-const  @syntax.file.item.refused-const
    | refused-unsafe-prefix  @syntax.file.item.refused-unsafe
    | refused-visibility-prefix  @syntax.file.item.refused-visibility
```

A declaration may carry attributes and a visibility. Which attribute is legal
on which declaration is the attribute position rule (§13,
syntax.rule.attribute-position).

```ebnf
# syntax.decl.item  status=current  spec="Visibility"  node=Declaration
declaration-item ::= attribute-list? visibility? func-decl  @syntax.decl.item.func
    | attribute-list? visibility? static-decl  @syntax.decl.item.static
    | attribute-list? extension-decl  @syntax.decl.item.extension
    | attribute-list? visibility? struct-decl  @syntax.decl.item.struct
    | attribute-list? visibility? enum-decl  @syntax.decl.item.enum
    | attribute-list? visibility? trait-decl  @syntax.decl.item.trait
    | attribute-list? visibility? type-alias-decl  @syntax.decl.item.type-alias
    | extern-block  @syntax.decl.item.extern
    | refused-static  @syntax.decl.item.refused-static
    | refused-array-extension  @syntax.decl.item.refused-array-extension
    | refused-effect-prefix  @syntax.decl.item.refused-effect-prefix

# syntax.decl.visibility  status=current  spec="Visibility"  node=Visibility
visibility ::= "public"  @syntax.decl.visibility.public
    | "public" "(" 'package' ")"  @syntax.decl.visibility.package
    | "public" "(" 'parent' ")"  @syntax.decl.visibility.parent
```

### 3.1 Imports and modules

`public import` is the one re-export form; an `export` declaration is refused
(§10).

```ebnf
# syntax.decl.import  status=current  spec="Imports"  node=Import
import-decl ::= 'import' import-target  @syntax.decl.import.private
    | "public" 'import' import-target  @syntax.decl.import.reexport
    | refused-scoped-import  @syntax.decl.import.refused-scoped

# syntax.decl.import-target  status=current  spec="Imports"  node=-
import-target ::= path  @syntax.decl.import-target.module
    | path "as" IDENT  @syntax.decl.import-target.module-alias
    | path "as" '_'  @syntax.decl.import-target.effect-only
    | path "." "*"  @syntax.decl.import-target.glob
    | path "." "{" NEWLINE* import-symbol-list? "}"  @syntax.decl.import-target.selective

# syntax.decl.import-symbols  status=current  spec="Imports"  node=-
import-symbol-list ::= import-symbol ( "," NEWLINE* import-symbol )* ( "," NEWLINE* )?

# syntax.decl.import-symbol  status=current  spec="Imports"  node=ImportSymbol
import-symbol ::= IDENT NEWLINE*  @syntax.decl.import-symbol.name
    | IDENT "as" IDENT NEWLINE*  @syntax.decl.import-symbol.alias

# syntax.decl.static-assert  status=current  spec="Compile-Time Evaluation"  node=StaticAssert
static-assert ::= 'static_assert' "(" expr "," STRING ")"
```

A module path's first segment may be spelled `package` or `parent`, since both
are identifiers here; resolution refuses an import that starts with one, naming
the full path to write.

```ebnf
# syntax.type.path  status=current  spec="Imports"  node=Path
path ::= IDENT ( "." IDENT )*
```

### 3.2 Functions and effects

```ebnf
# syntax.decl.func  status=current  spec="Functions"  node=Func
func-decl ::= "func" IDENT generic-params? "(" param-list? ")" effect-slot return-clause? NEWLINE* block

# syntax.decl.params  status=current  spec="Functions"  node=-
param-list ::= param ( "," param )* ","?

# syntax.decl.param  status=current  spec="Functions"  node=Param
param ::= IDENT ":" type  @syntax.decl.param.plain
    | IDENT ":" type "=" expr  @syntax.decl.param.default
    | receiver  @syntax.decl.param.receiver
    | refused-receiver  @syntax.decl.param.refused-receiver

# syntax.decl.receiver  status=current  spec="Type Extensions"  node=Receiver
receiver ::= "&" "self"  @syntax.decl.receiver.shared
    | "&" "var" "self"  @syntax.decl.receiver.exclusive

# syntax.decl.return  status=current  spec="Functions"  node=-
return-clause ::= "->" type
```

The effect slot follows the parameter list. Its words appear in one order, each
at most once (§13, syntax.rule.effect-slot). `constexpr` declares a function
that compile-time evaluation may call, and takes `sync`'s place in the order.
It implies `sync`. `constexpr sync`, `unsafe constexpr` and `constexpr borrows`
parse, and a later stage refuses each with a hint. `constexpr` stands in every
effect slot, a trait requirement's included, where a later stage refuses it; a
function type does not take it. An effect word written in a declaration head,
before `func` or `init`, is refused wherever it stands there
(syntax.decl.refused-effect-prefix).

`blocking` declares a body that blocks its thread, and also takes `sync`'s
place in the order. `blocking sync` and `constexpr blocking` parse, with
`blocking` written after `constexpr` and before `sync`, and a later stage
refuses each. The slot takes `blocking` wherever it stands, a trait
requirement's included, where a later stage refuses it; a function type
refuses it (syntax.type.refused-func-blocking). A `blocking` declaration that
twins a default declaration (LANGUAGE_SPEC, "Pairs") takes no `///` comment,
since the pair's comment is the default's; the grammar attaches one as to any
declaration, and a later stage refuses it.

```ebnf
# syntax.decl.effects  status=current  spec="Consuming method receivers (`consumes`)"  node=-
effect-slot ::= 'consumes'? "unsafe"? constexpr-effect? blocking-effect? 'sync'? borrows-effect? refused-escaping?

# syntax.decl.constexpr  status=lockdown  spec="Compile-Time Evaluation"  node=-  ref="SL:architecture §3.10"
constexpr-effect ::= 'constexpr'

# syntax.decl.blocking-effect  status=current  spec="Blocking functions"  node=-  ref="SL-782"
blocking-effect ::= 'blocking'

# syntax.decl.borrows-effect  status=current  spec="Places (`borrows` and `lend`)"  node=-
borrows-effect ::= "borrows"  @syntax.decl.borrows-effect.plain
    | borrows-sync-effect  @syntax.decl.borrows-effect.sync
    | borrows-root-effect  @syntax.decl.borrows-effect.root

# syntax.decl.borrows-sync  status=lockdown  spec="Places (`borrows` and `lend`)"  node=-  ref="SL:borrowing §2.5"
borrows-sync-effect ::= "borrows" "(" 'sync' ")"

# syntax.decl.borrows-root  status=pending  spec="Lending a static"  node=BorrowsRoot  ref="SL-1156"
borrows-root-effect ::= "borrows" "(" ( 'sync' "," )? root-path ")"

# syntax.decl.root-path  status=pending  spec="Lending a static"  node=RootPath  ref="SL-1156"
root-path ::= IDENT ( "." IDENT )*
```

### 3.3 Structs and enums

A struct's fields, and an enum's cases, are separated by a comma, a line break,
or both, so two on one line need a comma between them (§14).

A struct's header may carry a conformance list, `struct S: NoCopy { … }`, which
means the empty extension `extension S: NoCopy {}`. An enum's header holds its
raw backing first and its conformances after it, `enum E: UInt8, Hashable`, and
a list whose first entry names a trait has no backing
(syntax.rule.enum-heritage).

A case may be named `None`, a keyword, so that the std prelude can declare
`Optional` as an ordinary enum. The grammar takes it in every enum; name
resolution refuses it in any enum but the one the compiler knows as `Optional`
(SL:open-questions D22), so `None` keeps its one meaning.

```ebnf
# syntax.decl.struct  status=current  spec="Structs"  node=Struct  ref="SL-1326"
struct-decl ::= struct-modifier? "struct" IDENT generic-params? conformance-list? NEWLINE* "{" NEWLINE* field-list? "}"

# syntax.decl.struct-modifier  status=current  spec="Borrowing structs"  node=-
struct-modifier ::= "unsafe"  @syntax.decl.struct-modifier.unsafe
    | "borrows"  @syntax.decl.struct-modifier.borrows

# syntax.decl.fields  status=current  spec="Structs"  node=-
field-list ::= field ( list-sep field )* list-sep?

# syntax.decl.list-sep  status=current  spec="Statement Boundaries"  node=-
list-sep ::= "," NEWLINE*  @syntax.decl.list-sep.comma
    | NEWLINE+  @syntax.decl.list-sep.newline
    | NEWLINE+ "," NEWLINE*  @syntax.decl.list-sep.newline-comma

# syntax.decl.field  status=current  spec="Member visibility"  node=Field
field ::= attribute-list? field-visibility? IDENT ":" type

# syntax.decl.field-visibility  status=current  spec="Member visibility"  node=-
field-visibility ::= visibility  @syntax.decl.field-visibility.public
    | 'private'  @syntax.decl.field-visibility.private

# syntax.decl.enum  status=current  spec="Enums (Algebraic Data Types)"  node=Enum
enum-decl ::= "enum" IDENT generic-params? raw-backing? NEWLINE* "{" NEWLINE* case-list? "}"

# syntax.decl.raw-backing  status=current  spec="Raw-backed enums"  node=-  ref="SL-1326"
raw-backing ::= ":" type ( "," path )*

# syntax.decl.cases  status=current  spec="Enums (Algebraic Data Types)"  node=-
case-list ::= enum-case ( list-sep enum-case )* list-sep?

# syntax.decl.case  status=current  spec="Enums (Algebraic Data Types)"  node=Case
enum-case ::= "case" ( IDENT | "None" ) payload-decl? raw-value?

# syntax.decl.payload  status=current  spec="Enums (Algebraic Data Types)"  node=-
payload-decl ::= "(" ( payload-field ( "," payload-field )* ","? )? ")"

# syntax.decl.payload-field  status=current  spec="Enums (Algebraic Data Types)"  node=PayloadField
payload-field ::= IDENT ":" type

# syntax.decl.raw-value  status=current  spec="Raw-backed enums"  node=-
raw-value ::= "=" expr
```

### 3.4 Traits and extensions

An extension head and a trait's parent list take qualified paths, as every
other position that names a type does. A trait requirement takes generic
parameters as a method does, and a later stage refuses them. An `init`
requirement is spelled as an `init` is, but has no body: a trait has no
conformer to build, so nothing could stand as its default.

```ebnf
# syntax.decl.trait  status=current  spec="Traits"  node=Trait
trait-decl ::= "trait" IDENT generic-params? trait-parents? NEWLINE* "{" NEWLINE* trait-member-list? "}"

# syntax.decl.trait-parents  status=current  spec="Traits"  node=-
trait-parents ::= ":" path ( "," path )*

# syntax.decl.trait-members  status=current  spec="Traits"  node=-
trait-member-list ::= trait-member ( NEWLINE+ trait-member )* NEWLINE*

# syntax.decl.trait-member  status=current  spec="Traits"  node=-
trait-member ::= assoc-type-decl  @syntax.decl.trait-member.assoc-type
    | requirement  @syntax.decl.trait-member.requirement
    | init-requirement  @syntax.decl.trait-member.init-requirement
    | refused-effect-prefix  @syntax.decl.trait-member.refused-effect-prefix
    | refused-member-private  @syntax.decl.trait-member.refused-private

# syntax.decl.assoc-type  status=current  spec="Traits"  node=AssocType  ref="SL-1214"
assoc-type-decl ::= 'type' IDENT bound-list?  @syntax.decl.assoc-type.plain
    | "borrows" 'type' IDENT bound-list?  @syntax.decl.assoc-type.borrowing

# syntax.decl.requirement  status=current  spec="Traits"  node=Requirement
requirement ::= attribute-list? "static"? "func" IDENT generic-params? "(" param-list? ")" effect-slot return-clause? default-body?

# syntax.decl.init-requirement  status=current  spec="Init requirements"  node=InitRequirement  ref="SL-966"
init-requirement ::= "init" "(" param-list? ")" effect-slot return-clause?

# syntax.decl.default-body  status=current  spec="Traits"  node=-
default-body ::= NEWLINE* block

# syntax.decl.extension  status=current  spec="Type Extensions"  node=Extension
extension-decl ::= "extension" path generic-params? conformance-list? NEWLINE* "{" NEWLINE* extension-member-list? "}"

# syntax.decl.conformances  status=current  spec="Traits"  node=-
conformance-list ::= ":" path ( "," path )*

# syntax.decl.extension-members  status=current  spec="Type Extensions"  node=-
extension-member-list ::= extension-member ( NEWLINE+ extension-member )* NEWLINE*

# syntax.decl.extension-member  status=current  spec="Type Extensions"  node=ExtensionMember
extension-member ::= type-assign-decl  @syntax.decl.extension-member.type-assign
    | attribute-list? visibility? method-decl  @syntax.decl.extension-member.method
    | synthesize-shared-attr attribute-list? visibility? method-decl  @syntax.decl.extension-member.synthesized-method
    | attribute-list? visibility? init-decl  @syntax.decl.extension-member.init
    | refused-effect-prefix  @syntax.decl.extension-member.refused-effect-prefix
    | refused-member-static  @syntax.decl.extension-member.refused-static
    | refused-member-private  @syntax.decl.extension-member.refused-private

# syntax.decl.type-assign  status=current  spec="Traits"  node=TypeAssign
type-assign-decl ::= 'type' IDENT "=" type

# syntax.decl.method  status=current  spec="Static methods"  node=Method
method-decl ::= "static"? "func" method-name generic-params? "(" param-list? ")" effect-slot return-clause? NEWLINE* block

# syntax.decl.method-name  status=current  spec="Places (`borrows` and `lend`)"  node=-
method-name ::= IDENT  @syntax.decl.method-name.ident
    | "[" "]"  @syntax.decl.method-name.subscript
    | setitem-name  @syntax.decl.method-name.setitem

# syntax.decl.setitem-name  status=lockdown  spec="Places (`borrows` and `lend`)"  node=-  ref="SL:borrowing §5.1"
setitem-name ::= "[" "]" "="

# syntax.decl.init  status=current  spec="What an `init` may return"  node=Init
init-decl ::= "init" "(" param-list? ")" effect-slot return-clause? NEWLINE* block
```

The three subscript roles are ordinary methods named by `method-name`: a getitem
`func [](&self, …) -> V` and a setitem `func []=(&var self, …, value: V)`,
beside the place accessor `func [](…) borrows -> &var V`. Which role a
declaration plays follows from its effect slot and receiver (§13,
syntax.rule.subscript-declaration).

### 3.5 Aliases, statics and externs

```ebnf
# syntax.decl.type-alias  status=current  spec="Type Definitions"  node=TypeAlias
type-alias-decl ::= 'type' IDENT "=" type

# syntax.decl.static  status=current  spec="Module-level statics"  node=Static
static-decl ::= "static" IDENT ":" type static-init?  @syntax.decl.static.immutable
    | "unsafe" "static" "var" IDENT ":" type static-init?  @syntax.decl.static.unsafe-var

# syntax.decl.static-init  status=current  spec="Module-level statics"  node=-
static-init ::= "=" expr

# syntax.decl.extern-block  status=current  spec="C FFI"  node=ExternBlock
extern-block ::= "extern" STRING NEWLINE* "{" NEWLINE* extern-func-list? "}"

# syntax.decl.extern-funcs  status=current  spec="C FFI"  node=-
extern-func-list ::= extern-func ( NEWLINE+ extern-func )* NEWLINE*

# syntax.decl.extern-func  status=current  spec="Blocking externs and the offload"  node=ExternFunc
extern-func ::= "func" IDENT "(" extern-param-list? ")" extern-effect? return-clause?  @syntax.decl.extern-func.prompt
    | 'blocking' "func" IDENT "(" extern-param-list? ")" extern-effect? return-clause?  @syntax.decl.extern-func.blocking
    | refused-extern-prefix  @syntax.decl.extern-func.refused-prefix

# syntax.decl.extern-effect  status=current  spec="Safe externs"  node=-  ref="SL-1312"
extern-effect ::= 'safe'  @syntax.decl.extern-effect.safe
    | "unsafe"  @syntax.decl.extern-effect.unsafe

# syntax.decl.extern-params  status=current  spec="C FFI"  node=-
extern-param-list ::= extern-param ( "," extern-param )* ","?  @syntax.decl.extern-params.fixed
    | extern-param ( "," extern-param )* "," "..."  @syntax.decl.extern-params.variadic

# syntax.decl.extern-param  status=current  spec="C FFI"  node=Param
extern-param ::= IDENT ":" type
```

## 4. Attributes and tests

An attribute stands on the line before its declaration, or on the same line.

```ebnf
# syntax.attr.list  status=current  spec="Attributes (design 58)"  node=-
attribute-list ::= attribute+

# syntax.attr.attribute  status=current  spec="Attributes (design 58)"  node=Attribute
attribute ::= "@" 'export' NEWLINE*  @syntax.attr.attribute.export
    | "@" 'export' "(" STRING ")" NEWLINE*  @syntax.attr.attribute.export-symbol
    | "@" 'section' "(" STRING ")" NEWLINE*  @syntax.attr.attribute.section
    | "@" 'synthesize' NEWLINE*  @syntax.attr.attribute.synthesize
    | "@" 'align' "(" expr ")" NEWLINE*  @syntax.attr.attribute.align
    | "@" 'weak' NEWLINE*  @syntax.attr.attribute.weak
    | "@" 'inline' "(" 'always' ")" NEWLINE*  @syntax.attr.attribute.inline-always
    | "@" 'inline' "(" 'never' ")" NEWLINE*  @syntax.attr.attribute.inline-never
    | "@" 'lint' "(" 'allow' "=" lint-name ( "," lint-name )* ","? ")" NEWLINE*  @syntax.attr.attribute.lint
    | synthesize-shared-attr  @syntax.attr.attribute.synthesize-shared

# syntax.attr.synthesize-shared  status=lockdown  spec="Synthesized conformances"  node=-  ref="SL:borrowing §4"
synthesize-shared-attr ::= "@" 'synthesize' "(" 'shared' ")" NEWLINE*

# syntax.attr.lint-name  status=lockdown  spec="Lint categories"  node=-  ref="SL-1292"
lint-name ::= name-word ( "-" name-word )*

# syntax.attr.name-word  status=lockdown  spec="Lint categories"  node=-  ref="SL-1292"
name-word ::= ( IDENT | "as" | "borrow" | "borrows" | "break" | "case" | "catch" | "continue" | "else" | "enum" | "extension" | "extern" | "false" | "for" | "func" | "guard" | "if" | "in" | "init" | "lend" | "let" | "match" | "move" | "None" | "not" | "public" | "return" | "self" | "static" | "struct" | "trait" | "true" | "try" | "unsafe" | "var" | "while" )
```

A lint name is a category, a group or `all`, written bare and hyphenated, so a
word may be a keyword (`borrow-prefix`, `while-true`). Its words and hyphens
touch (syntax.rule.lint-name), and the tree holds the name as one leaf, its
source spelling.

`@test` decides whether a declaration exists in a given build. What follows it
decides the form: a string makes a case, `{` makes a group, and a declaration
makes that declaration test-only. The name after `panics:` or `refuses:` is a
rule's stable name, written bare and dotted (`type.mismatch`), and a user
`panic("…")` has a rule of its own. The name after `warns:` is a lint category,
written bare and hyphenated (`shadowed-qualifier`). Only `text:` takes a
string, since it holds message text. An optional `text:` adds a check on the
message, for a panic as for `refuses:`.

```ebnf
# syntax.test.item  status=lockdown  spec="Attributes (design 58)"  node=-  ref="SL:testing §2"
test-item ::= test-case  @syntax.test.item.case
    | test-group  @syntax.test.item.group
    | test-only-decl  @syntax.test.item.declaration
    | refused-unterminated-case  @syntax.test.item.refused-unterminated
    | refused-stray-end  @syntax.test.item.refused-stray-end

# syntax.test.case  status=lockdown  spec="Attributes (design 58)"  node=TestCase  ref="SL:testing §2"
test-case ::= "@" 'test' STRING NEWLINE* block  @syntax.test.case.run
    | "@" 'test' "(" test-panics ")" STRING NEWLINE* block  @syntax.test.case.panics
    | "@" 'test' "(" test-warns ")" STRING NEWLINE* block  @syntax.test.case.warns
    | "@" 'test' "(" test-refuses ")" STRING REFUSAL_TEXT "@" 'test' "(" 'end' ":" 'refuses' ")"  @syntax.test.case.refuses

# syntax.test.panics  status=lockdown  spec="Attributes (design 58)"  node=-  ref="SL:testing §4"
test-panics ::= 'panics' ":" rule-name test-at?  @syntax.test.panics.rule
    | panics-text  @syntax.test.panics.text

# syntax.test.panics-text  status=lockdown  spec="Attributes (design 58)"  node=-  ref="SL-400 c6"
panics-text ::= 'panics' ":" rule-name test-text test-at?

# syntax.test.warns  status=lockdown  spec="Lint categories"  node=-  ref="SL:testing §5"
test-warns ::= 'warns' ":" lint-name  @syntax.test.warns.key
    | 'warns' ":" 'none'  @syntax.test.warns.none

# syntax.test.refuses  status=lockdown  spec="Attributes (design 58)"  node=-  ref="SL:testing §5"
test-refuses ::= 'refuses' ":" rule-name test-text? test-at?

# syntax.test.rule-name  status=lockdown  spec="Attributes (design 58)"  node=-  ref="SL-1292"
rule-name ::= name-word ( ( "." | "-" ) name-word )*

# syntax.test.text  status=lockdown  spec="Attributes (design 58)"  node=-  ref="SL:testing §5"
test-text ::= "," 'text' ":" STRING

# syntax.test.at  status=lockdown  spec="Attributes (design 58)"  node=-  ref="SL:testing §5"
test-at ::= "," 'at' ":" INT

# syntax.test.group  status=lockdown  spec="Attributes (design 58)"  node=TestGroup  ref="SL:testing §2"
test-group ::= "@" 'test' NEWLINE* "{" NEWLINE* top-level-list? "}"

# syntax.test.declaration  status=lockdown  spec="Attributes (design 58)"  node=TestOnly  ref="SL:testing §2"
test-only-decl ::= "@" 'test' NEWLINE* declaration-item  @syntax.test.declaration.item
    | "@" 'test' NEWLINE* import-decl  @syntax.test.declaration.import
```

A refusal case is checked on its own, and its body is text rather than tokens.
The case's header, `@test(refuses: …)` and the case's name, ends its line. The
body is the lines after it, up to the end marker `@test(end: refuses)`, which
starts a line of its own. The lexer makes those lines one REFUSAL_TEXT token
(syntax.lex.refusal-text), so the body's extent never depends on what it holds,
and a normal build reads nothing in it. In a test build the body's text is
lexed and parsed on its own with the start symbol `refusal-unit`, which takes
declarations and statements alike. Any error is then testable in a case: a
lexical error and an unbalanced bracket are the case's own refusal, as a parse
error is. A header with no end marker after it is refused at the header
(syntax.test.refused-unterminated), and so is an end marker where no body is
open (syntax.test.refused-stray-end). Only a refusal case's body is text: every
other test case's body is a block.

```ebnf
# syntax.test.refusal-unit  status=lockdown  spec="Attributes (design 58)"  node=RefusalUnit  ref="SL:testing §5"
refusal-unit ::= NEWLINE* ( refusal-unit-item ( stmt-sep refusal-unit-item )* NEWLINE* )? EOF

# syntax.test.refusal-unit-item  status=lockdown  spec="Attributes (design 58)"  node=-  ref="SL:testing §5"
refusal-unit-item ::= top-level-item  @syntax.test.refusal-unit-item.declaration
    | statement  @syntax.test.refusal-unit-item.statement
```

## 5. Types and generics

A type is a reference, a function type, or an atom followed by optional-layer
suffixes. `?` wraps once, and a `??` token wraps twice, so `Int??` and
`Optional<Int?>` are one type. A reference and a function type are not atoms,
so a suffix after `&` or `->` belongs to the type that follows: `&Int?` is a
reference to an optional, and `(Int) -> Int?` returns an optional (§13,
syntax.rule.prefix-type-suffix).

```ebnf
# syntax.type.type  status=current  spec="3. Type System"  node=-
type ::= ref-type  @syntax.type.type.ref
    | func-type  @syntax.type.type.func
    | type-atom type-suffix*  @syntax.type.type.suffixed
    | refused-func-consumes  @syntax.type.type.refused-func-consumes
    | refused-func-blocking  @syntax.type.type.refused-func-blocking

# syntax.type.suffix  status=current  spec="Optionals"  node=OptionalType
type-suffix ::= "?"  @syntax.type.suffix.optional
    | "??"  @syntax.type.suffix.double-optional

# syntax.type.atom  status=current  spec="3. Type System"  node=-
type-atom ::= named-type  @syntax.type.atom.named
    | slice-type  @syntax.type.atom.slice
    | array-type  @syntax.type.atom.array
    | tuple-type  @syntax.type.atom.tuple
    | single-tuple-type  @syntax.type.atom.single-tuple
    | paren-type  @syntax.type.atom.paren
    | any-type  @syntax.type.atom.any
    | refused-partial-named-tuple-type  @syntax.type.atom.refused-partial-named

# syntax.type.named  status=current  spec="Generics"  node=NamedType
named-type ::= path generic-args?

# syntax.type.ref  status=current  spec="Reference passing"  node=RefType
ref-type ::= "&" type  @syntax.type.ref.shared
    | "&" "var" type  @syntax.type.ref.exclusive

# syntax.type.slice  status=lockdown  spec="Composite Types"  node=SliceType  ref="SL:borrowing §6"
slice-type ::= "&" "[" type "]"  @syntax.type.slice.shared
    | "&" "var" "[" type "]"  @syntax.type.slice.exclusive

# syntax.type.array  status=current  spec="Composite Types"  node=ArrayType
array-type ::= "[" type ";" expr "]"

# syntax.type.tuple  status=current  spec="Composite Types"  node=TupleType
tuple-type ::= "(" ")"  @syntax.type.tuple.unit
    | "(" type ( "," type )+ ","? ")"  @syntax.type.tuple.positional
    | "(" tuple-type-field ( "," tuple-type-field )* ","? ")"  @syntax.type.tuple.named

# syntax.type.tuple-field  status=current  spec="Composite Types"  node=TupleField
tuple-type-field ::= IDENT ":" type
```

A one-element tuple type is written with its comma, `(T,)`. Without the comma,
the parentheses group, so `((Int) -> Int)?` is an optional function (§13,
syntax.rule.paren-type).

```ebnf
# syntax.type.single-tuple  status=lockdown  spec="Composite Types"  node=TupleType  ref="SL-400 c6"
single-tuple-type ::= "(" type "," ")"

# syntax.type.paren  status=lockdown  spec="Composite Types"  node=-  ref="SL-400 c6"
paren-type ::= "(" type ")"

# syntax.type.func  status=current  spec="The effect on a function type"  node=FuncType
func-type ::= "(" func-type-params? ")" func-type-effects "->" type

# syntax.type.func-params  status=current  spec="The effect on a function type"  node=-
func-type-params ::= type ( "," type )* ","?

# syntax.type.func-effects  status=current  spec="Spelling"  node=-  ref="SL-795"
func-type-effects ::= "unsafe"? 'sync'? 'escaping'? 'sendable'? func-type-borrows?

# syntax.type.func-borrows  status=lockdown  spec="Exclusivity, invalidation, and the fences"  node=-  ref="SL:borrowing §2.5"
func-type-borrows ::= "borrows"  @syntax.type.func-borrows.plain
    | "borrows" "(" 'sync' ")"  @syntax.type.func-borrows.sync

# syntax.type.any  status=current  spec="`any Trait` existentials (dynamic dispatch)"  node=AnyType
any-type ::= 'any' path
```

A cast target is a type that takes at most one `?`. A `??` token or a second
`?` after it is refused at that token, whatever the spacing (§13,
syntax.rule.cast-target-question). A reference or function type is a cast
target too, and a later stage decides which casts exist. A `<` in a cast target
is speculative, as after a name in an expression: it opens a generic list only
when the list parses and the token after it can follow the cast. So
`n as Int < lim` is a comparison and `g(x as T<a, b> - c)` is a cast (§13,
syntax.rule.generic-or-less).

```ebnf
# syntax.type.cast-target  status=current  spec="Optionals"  node=-  ref="SL-309"
cast-target ::= type-atom  @syntax.type.cast-target.plain
    | type-atom "?"  @syntax.type.cast-target.optional
    | ref-type  @syntax.type.cast-target.ref
    | func-type  @syntax.type.cast-target.func
```

### 5.1 Generic parameters and arguments

A generic list ignores line breaks and takes no trailing comma. A `>=` or `>>=`
token whose `>` closes the list is split there (§13,
syntax.rule.generic-close-split).

```ebnf
# syntax.generic.params  status=current  spec="Generics"  node=-
generic-params ::= "<" generic-param ( "," generic-param )* ">"  @syntax.generic.params.list
    | refused-generic-param-comma  @syntax.generic.params.refused-comma

# syntax.generic.param  status=current  spec="Generics"  node=GenericParam
generic-param ::= IDENT bound-list? ( "=" type )?  @syntax.generic.param.type
    | 'const' IDENT ":" type ( "=" const-expr )?  @syntax.generic.param.const

# syntax.generic.bounds  status=current  spec="Traits"  node=-
bound-list ::= ":" path ( "+" path )*

# syntax.generic.args  status=current  spec="Generics"  node=-
generic-args ::= "<" generic-arg ( "," generic-arg )* ">"  @syntax.generic.args.list
    | refused-generic-arg-comma  @syntax.generic.args.refused-comma

# syntax.generic.arg  status=current  spec="Generics"  node=-
generic-arg ::= type  @syntax.generic.arg.type
    | const-expr  @syntax.generic.arg.value
```

### 5.2 Constant expressions in a generic list

A generic list is closed by `>`, so a value argument uses a smaller grammar
than an expression: integer literals, names, `+ - * / %`, unary `-`,
parentheses, and the layout queries. The bitwise operators are excluded because
`<` and `>` delimit the list. An array length and a repeat count are closed by
`]`, and take the full expression grammar.

```ebnf
# syntax.const.expr  status=current  spec="Generics"  node=Binary
const-expr ::= const-term ( const-add-op const-term )*

# syntax.const.add-op  status=current  spec="Generics"  node=-
const-add-op ::= "+"  @syntax.const.add-op.plus
    | "-"  @syntax.const.add-op.minus

# syntax.const.term  status=current  spec="Generics"  node=Binary
const-term ::= const-unary ( const-mul-op const-unary )*

# syntax.const.mul-op  status=current  spec="Generics"  node=-
const-mul-op ::= "*"  @syntax.const.mul-op.times
    | "/"  @syntax.const.mul-op.divide
    | "%"  @syntax.const.mul-op.remainder

# syntax.const.unary  status=current  spec="Generics"  node=-
const-unary ::= const-negate  @syntax.const.unary.negate
    | const-atom  @syntax.const.unary.atom

# syntax.const.negate  status=current  spec="Generics"  node=Unary
const-negate ::= "-" const-unary

# syntax.const.atom  status=current  spec="Generics"  node=-
const-atom ::= int-literal  @syntax.const.atom.int
    | path  @syntax.const.atom.name
    | "(" const-expr ")"  @syntax.const.atom.group
    | layout-query  @syntax.const.atom.layout

# syntax.const.layout-query  status=current  spec="Layout in a constant"  node=Call
layout-query ::= 'sizeof' generic-args "(" ")"  @syntax.const.layout-query.size
    | 'alignof' generic-args "(" ")"  @syntax.const.layout-query.align
```

## 6. Statements

A block is a list of statements. Two statements are separated by a line break,
or by `;` when they share a line. A `;` never ends a statement, and two
statements on one line with nothing between them are refused (§13,
syntax.rule.statement-separator). A block's last statement, when it is an
expression statement, is the block's tail: its value (§13,
syntax.rule.block-tail). There is no bare block statement; a `{` at the start of
a statement opens a closure literal.

```ebnf
# syntax.stmt.block  status=current  spec="Statement Boundaries"  node=Block
block ::= "{" block-body "}"

# syntax.stmt.body  status=current  spec="Statement Boundaries"  node=-
block-body ::= NEWLINE* ( statement ( stmt-sep statement )* NEWLINE* )?

# syntax.stmt.sep  status=current  spec="Statement Boundaries"  node=-
stmt-sep ::= ";"  @syntax.stmt.sep.semicolon
    | NEWLINE+  @syntax.stmt.sep.newline

# syntax.stmt.statement  status=current  spec="Statement Boundaries"  node=-
statement ::= expr-stmt  @syntax.stmt.statement.expr
    | non-expr-statement  @syntax.stmt.statement.other

# syntax.stmt.expr  status=current  spec="Statement Boundaries"  node=ExprStmt
expr-stmt ::= expr

# syntax.stmt.non-expr  status=current  spec="Statement Boundaries"  node=-
non-expr-statement ::= let-stmt  @syntax.stmt.non-expr.let
    | destructure-stmt  @syntax.stmt.non-expr.destructure
    | assign-stmt  @syntax.stmt.non-expr.assign
    | compound-assign-stmt  @syntax.stmt.non-expr.compound-assign
    | optional-assign-stmt  @syntax.stmt.non-expr.optional-assign
    | return-stmt  @syntax.stmt.non-expr.return
    | break-stmt  @syntax.stmt.non-expr.break
    | continue-stmt  @syntax.stmt.non-expr.continue
    | lend-stmt  @syntax.stmt.non-expr.lend
    | guard-stmt  @syntax.stmt.non-expr.guard
    | static-assert  @syntax.stmt.non-expr.static-assert
    | attributed-local  @syntax.stmt.non-expr.attributed-local
    | refused-var-discard  @syntax.stmt.non-expr.refused-var-discard
    | refused-uninitialized  @syntax.stmt.non-expr.refused-uninitialized
    | refused-local-type-alias  @syntax.stmt.non-expr.refused-local-type-alias
    | refused-local-const  @syntax.stmt.non-expr.refused-local-const
    | refused-compound-self  @syntax.stmt.non-expr.refused-compound-self
    | refused-bare-lend  @syntax.stmt.non-expr.refused-bare-lend
```

### 6.1 Bindings

Every binding is initialized where it is declared. `_` as the name discards the
value. No `var` binding, here or in any other position, is named `_`
(§13, syntax.rule.discard-binding).

```ebnf
# syntax.stmt.let  status=current  spec="Variables and Mutability"  node=Let
let-stmt ::= "let" binding-name type-annotation? "=" expr  @syntax.stmt.let.immutable
    | "var" binding-name type-annotation? "=" expr  @syntax.stmt.let.mutable
    | ( "let" | "var" ) refused-reference-let type-annotation? "=" expr  @syntax.stmt.let.refused-reference

# syntax.stmt.type-annotation  status=current  spec="Variables and Mutability"  node=-
type-annotation ::= ":" type

# syntax.stmt.destructure  status=current  spec="Composite Types"  node=DestructureLet
destructure-stmt ::= "let" tuple-pattern "=" expr  @syntax.stmt.destructure.immutable
    | "var" tuple-pattern "=" expr  @syntax.stmt.destructure.mutable

# syntax.stmt.binding-name  status=current  spec="Variables and Mutability"  node=BindingName
binding-name ::= IDENT

# syntax.stmt.binding-target  status=current  spec="Optionals"  node=-
binding-target ::= binding-name  @syntax.stmt.binding-target.name
    | tuple-pattern  @syntax.stmt.binding-target.tuple

# syntax.stmt.attributed-local  status=current  spec="Alignment"  node=AttributedLocal
attributed-local ::= attribute-list let-stmt
```

### 6.2 Assignment

Assignment is a statement, never an expression. Its right side starts on the
line of its `=`. The target is parsed as an expression and must have one of the
place shapes below (§13, syntax.rule.assignment-target).

```ebnf
# syntax.stmt.assign  status=current  spec="Reference passing"  node=Assign
assign-stmt ::= assign-target "=" expr

# syntax.stmt.compound-assign  status=current  spec="Bitwise and Shift Operators"  node=CompoundAssign
compound-assign-stmt ::= compound-target compound-op expr

# syntax.stmt.compound-op  status=current  spec="Bitwise and Shift Operators"  node=-
compound-op ::= "+="  @syntax.stmt.compound-op.add
    | "-="  @syntax.stmt.compound-op.subtract
    | "*="  @syntax.stmt.compound-op.multiply
    | "/="  @syntax.stmt.compound-op.divide
    | "%="  @syntax.stmt.compound-op.remainder
    | "&="  @syntax.stmt.compound-op.and
    | "|="  @syntax.stmt.compound-op.or
    | "^="  @syntax.stmt.compound-op.xor
    | "<<="  @syntax.stmt.compound-op.shift-left
    | ">>="  @syntax.stmt.compound-op.shift-right

# syntax.stmt.assign-target  status=current  spec="Writing through a place"  node=-
assign-target ::= name-ref  @syntax.stmt.assign-target.name
    | self-expr  @syntax.stmt.assign-target.self
    | projection-target  @syntax.stmt.assign-target.projection
    | deref-expr  @syntax.stmt.assign-target.deref
    | borrow-place  @syntax.stmt.assign-target.borrow
    | call-target  @syntax.stmt.assign-target.call
    | shorthand-param  @syntax.stmt.assign-target.shorthand-param

# syntax.stmt.compound-target  status=current  spec="Writing through a place"  node=-
compound-target ::= name-ref  @syntax.stmt.compound-target.name
    | projection-target  @syntax.stmt.compound-target.projection
    | deref-expr  @syntax.stmt.compound-target.deref
    | borrow-place  @syntax.stmt.compound-target.borrow
    | call-target  @syntax.stmt.compound-target.call
    | shorthand-param  @syntax.stmt.compound-target.shorthand-param

# syntax.stmt.projection-target  status=current  spec="Writing through a place"  node=-
projection-target ::= primary-expr postfix-hop* place-hop

# syntax.stmt.place-hop  status=current  spec="Writing through a place"  node=-
place-hop ::= member-hop  @syntax.stmt.place-hop.member
    | tuple-index-hop  @syntax.stmt.place-hop.tuple-index
    | subscript-hop  @syntax.stmt.place-hop.subscript
    | force-hop  @syntax.stmt.place-hop.force

# syntax.stmt.call-target  status=lockdown  spec="Writing through a place"  node=-  ref="SL:borrowing §12.1"
call-target ::= primary-expr postfix-hop* call-hop
```

An assignment whose target ends in an open optional chain writes through the
chain and has type `Void?` (§13, syntax.rule.optional-chain-run). As a statement
its value is discarded; as the subject of `if let` or `guard let` it is tested.

```ebnf
# syntax.stmt.optional-assign  status=current  spec="Optionals"  node=OptionalAssign
optional-assign-stmt ::= optional-chain-target "=" expr  @syntax.stmt.optional-assign.plain
    | optional-chain-target compound-op expr  @syntax.stmt.optional-assign.compound
    | borrow-optional-target "=" expr  @syntax.stmt.optional-assign.borrow-plain
    | borrow-optional-target compound-op expr  @syntax.stmt.optional-assign.borrow-compound

# syntax.stmt.optional-chain-target  status=current  spec="Optionals"  node=-
optional-chain-target ::= primary-expr postfix-hop* optional-hop chain-hop*

# syntax.stmt.chain-hop  status=current  spec="Optionals"  node=-
chain-hop ::= member-hop  @syntax.stmt.chain-hop.member
    | optional-hop  @syntax.stmt.chain-hop.optional
    | call-hop  @syntax.stmt.chain-hop.call
    | trailing-hop  @syntax.stmt.chain-hop.trailing
    | force-hop  @syntax.stmt.chain-hop.force
    | subscript-hop  @syntax.stmt.chain-hop.subscript
    | tuple-index-hop  @syntax.stmt.chain-hop.tuple-index
```

### 6.3 Control transfer

`return` and `break` take an operand when the next token can begin one. The
tokens that end a statement are a line break, `;`, `}` and end of input, and, in
an unbraced match-arm body, `,` and `case` (§13,
syntax.rule.arm-statement-end).

```ebnf
# syntax.stmt.return  status=current  spec="Control Flow"  node=Return
return-stmt ::= "return" expr?

# syntax.stmt.break  status=current  spec="Diverging loops"  node=Break
break-stmt ::= "break" expr?

# syntax.stmt.continue  status=current  spec="Control Flow"  node=Continue
continue-stmt ::= "continue"

# syntax.stmt.lend  status=current  spec="`lend` suspends the accessor; it does not return"  node=Lend
lend-stmt ::= "lend" expr
```

### 6.4 Guard

A `guard` takes an optional binding or a boolean condition. Its `else` block
must leave the enclosing scope, which a later stage checks. A `guard` names no
lend: its braces run on the absent path, so no window could hold the binding on
the present one. A later stage refuses `guard let e = m.find(&k) else { … }`
over a lend; the parser refuses v0.18.0's `guard borrow let e = … else { … }`
(syntax.stmt.refused-guard-borrow), and so a bare `borrow` block there, which
reads as that binding (§13, syntax.rule.borrow-form); a parenthesized `borrow`
block is a boolean condition. A reference binding, `guard &var p = e else { … }`,
is refused for the same reason (syntax.stmt.refused-guard-reference), as any
condition of a chain too (§7.6).

```ebnf
# syntax.stmt.guard  status=current  spec="Control Flow"  node=Guard
guard-stmt ::= "guard" "let" binding-target "=" binding-subject NEWLINE* "else" NEWLINE* block  @syntax.stmt.guard.let
    | "guard" "var" binding-target "=" binding-subject NEWLINE* "else" NEWLINE* block  @syntax.stmt.guard.var
    | "guard" ( "let" | "var" ) refused-reference-let "=" binding-subject NEWLINE* "else" NEWLINE* block  @syntax.stmt.guard.refused-reference-let
    | guard-condition  @syntax.stmt.guard.condition
    | "guard" guard-chain NEWLINE* "else" NEWLINE* block  @syntax.stmt.guard.chain
    | refused-guard-borrow  @syntax.stmt.guard.refused-borrow
    | refused-guard-reference  @syntax.stmt.guard.refused-reference
    | "guard" refused-chain-operator NEWLINE* "else" NEWLINE* block  @syntax.stmt.guard.refused-chain-operator

# syntax.stmt.guard-condition  status=lockdown  spec="Control Flow"  node=-  ref="SL-400 c6"
guard-condition ::= "guard" head-expr NEWLINE* "else" NEWLINE* block

# syntax.stmt.guard-chain  status=lockdown  spec="Condition chains"  node=Chain  ref="SL-1358"
guard-chain ::= ( ( chain-condition "&&" NEWLINE* )+ optional-binding | optional-binding "&&" NEWLINE* guard-term ) ( "&&" NEWLINE* guard-term )*

# syntax.stmt.guard-term  status=lockdown  spec="Condition chains"  node=-  ref="SL-1358"
guard-term ::= chain-condition  @syntax.stmt.guard-term.condition
    | optional-binding  @syntax.stmt.guard-term.binding

# syntax.stmt.binding-subject  status=current  spec="Optionals"  node=-
binding-subject ::= binding-value  @syntax.stmt.binding-subject.value
    | optional-chain-target "=" binding-value  @syntax.stmt.binding-subject.chain-assign
    | borrow-optional-target "=" binding-value  @syntax.stmt.binding-subject.borrow-chain-assign

# syntax.stmt.binding-value  status=lockdown  spec="Condition chains"  node=Coalesce  ref="SL-1358"
binding-value ::= bitor-expr ( "??" NEWLINE* bitor-expr )*
```

A binding's value at an `if`, `else if`, `while` or `guard` head is an expression
with no `&&` or `||` at its outer level: a `&&` there ends the value and starts
the head's next condition (§7.6), and a `||` is refused
(syntax.expr.refused-chain-operator). In parentheses either is part of the
value, as in `if let ok = saved ?? (a && b) { … }`.

## 7. Expressions

### 7.1 Precedence

Tighter tiers are higher in the table. Each binary tier is a flat chain: one
node holding every operand of the chain and the operator between each pair, so
the tree's depth follows source nesting, not chain length (§13,
syntax.rule.flat-chains). Postfix chains stay nested, one node per hop.

| tier | operators | associativity | production |
|---|---|---|---|
| 1 | call `(…)`, trailing closure, subscript `[…]`, member `.name`, tuple index `.0`, optional member `?.name`, force `!` | left, nested | syntax.expr.postfix |
| 2 | prefix `-` `not` `~` `*` `&` `&var` `move` `try` `try?` `try!` `lends` `borrow` `borrow var` | prefix | syntax.expr.prefix |
| 3 | `as` | left, nested | syntax.expr.cast |
| 4 | `*` `/` `%` `&*` | left, flat | syntax.expr.multiplicative |
| 5 | `+` `-` `&+` `&-` | left, flat | syntax.expr.additive |
| 6 | `<<` `>>` | left, flat | syntax.expr.shift |
| 7 | `..` `..=` | none | syntax.expr.range |
| 8 | `==` `!=` `<` `>` `<=` `>=` | none | syntax.expr.compare |
| 9 | `&` | left, flat | syntax.expr.bitand |
| 10 | `^` | left, flat | syntax.expr.bitxor |
| 11 | `\|` | left, flat | syntax.expr.bitor |
| 12 | `&&` | left, flat | syntax.expr.and |
| 13 | `\|\|` | left, flat | syntax.expr.or |
| 14 | `??` | right, flat | syntax.expr.coalesce |

`if`, `match`, `while`, `for`, a `try` block, a `borrow` block and a closure
are primaries, so each can be an operand, an argument or a receiver.

A range may omit either bound: `a..`, `..b`, `..=b` and `..` are range
expressions, and a later stage decides which positions accept an open range.

A line that ends in an operator of tiers 4 to 6 or 8 to 14 continues onto the
next line. A line break after a range operator, tier 7, ends the range
(syntax.rule.range-open-end). The prefix operators, `try` included, bind tighter than `as`
(syntax.rule.prefix-or-cast, syntax.rule.try-extent). A `??` chain is one flat
node whose operands group right to left (syntax.rule.coalesce-grouping). A
comparison takes exactly two operands, and a chain of comparisons is refused
(syntax.rule.compare-chain).

```ebnf
# syntax.expr.expr  status=current  spec="Appendix B: Operators"  node=-
expr ::= coalesce-expr

# syntax.expr.head  status=current  spec="Control Flow"  node=-
head-expr ::= expr

# syntax.expr.coalesce  status=current  spec="Optionals"  node=Coalesce
coalesce-expr ::= or-expr ( "??" NEWLINE* or-expr )*

# syntax.expr.or  status=current  spec="Appendix B: Operators"  node=Binary
or-expr ::= and-expr ( "||" NEWLINE* and-expr )*

# syntax.expr.and  status=current  spec="Appendix B: Operators"  node=Binary
and-expr ::= bitor-expr ( "&&" NEWLINE* bitor-expr )*

# syntax.expr.bitor  status=current  spec="Bitwise and Shift Operators"  node=Binary
bitor-expr ::= bitxor-expr ( "|" NEWLINE* bitxor-expr )*

# syntax.expr.bitxor  status=current  spec="Bitwise and Shift Operators"  node=Binary
bitxor-expr ::= bitand-expr ( "^" NEWLINE* bitand-expr )*

# syntax.expr.bitand  status=current  spec="Bitwise and Shift Operators"  node=Binary
bitand-expr ::= compare-expr ( "&" NEWLINE* compare-expr )*

# syntax.expr.compare  status=current  spec="Ordering (`Comparable`)"  node=Binary
compare-expr ::= range-expr ( compare-op NEWLINE* range-expr )?  @syntax.expr.compare.pair
    | refused-compare-chain  @syntax.expr.compare.refused-chain

# syntax.expr.compare-op  status=current  spec="Appendix B: Operators"  node=-
compare-op ::= "=="  @syntax.expr.compare-op.equal
    | "!="  @syntax.expr.compare-op.not-equal
    | "<"  @syntax.expr.compare-op.less
    | ">"  @syntax.expr.compare-op.greater
    | "<="  @syntax.expr.compare-op.less-equal
    | ">="  @syntax.expr.compare-op.greater-equal

# syntax.expr.range  status=current  spec="Control Flow"  node=Range
range-expr ::= shift-expr ( range-op shift-expr )?  @syntax.expr.range.closed
    | range-from  @syntax.expr.range.from
    | range-upto  @syntax.expr.range.upto
    | refused-ellipsis-range  @syntax.expr.range.refused-ellipsis

# syntax.expr.range-op  status=current  spec="Control Flow"  node=-
range-op ::= ".."  @syntax.expr.range-op.exclusive
    | "..="  @syntax.expr.range-op.inclusive

# syntax.expr.range-from  status=lockdown  spec="Composite Types"  node=-  ref="SL:borrowing §6"
range-from ::= shift-expr ".."

# syntax.expr.range-upto  status=lockdown  spec="Composite Types"  node=-  ref="SL-400 c6"
range-upto ::= ".." shift-expr  @syntax.expr.range-upto.exclusive
    | "..=" shift-expr  @syntax.expr.range-upto.inclusive
    | ".."  @syntax.expr.range-upto.full

# syntax.expr.shift  status=current  spec="Bitwise and Shift Operators"  node=Binary
shift-expr ::= additive-expr ( shift-op NEWLINE* additive-expr )*

# syntax.expr.shift-op  status=current  spec="Bitwise and Shift Operators"  node=-
shift-op ::= SHL  @syntax.expr.shift-op.left
    | SHR  @syntax.expr.shift-op.right

# syntax.expr.additive  status=current  spec="Integer Arithmetic Semantics"  node=Binary
additive-expr ::= multiplicative-expr ( add-op NEWLINE* multiplicative-expr )*

# syntax.expr.add-op  status=current  spec="Integer Arithmetic Semantics"  node=-
add-op ::= "+"  @syntax.expr.add-op.plus
    | "-"  @syntax.expr.add-op.minus
    | "&+"  @syntax.expr.add-op.wrapping-plus
    | "&-"  @syntax.expr.add-op.wrapping-minus

# syntax.expr.multiplicative  status=current  spec="Integer Arithmetic Semantics"  node=Binary
multiplicative-expr ::= cast-expr ( mul-op NEWLINE* cast-expr )*

# syntax.expr.mul-op  status=current  spec="Integer Arithmetic Semantics"  node=-
mul-op ::= "*"  @syntax.expr.mul-op.times
    | "/"  @syntax.expr.mul-op.divide
    | "%"  @syntax.expr.mul-op.remainder
    | "&*"  @syntax.expr.mul-op.wrapping-times

# syntax.expr.cast  status=current  spec="Integer Conversions"  node=Cast
cast-expr ::= prefix-expr cast-suffix*

# syntax.expr.cast-suffix  status=current  spec="Address casts (`&T` → pointer, pointer ↔ `Int`)"  node=-
cast-suffix ::= "as" cast-target  @syntax.expr.cast-suffix.cast
    | "as" refused-cast-question  @syntax.expr.cast-suffix.refused-question
```

### 7.2 Prefix operators

A prefix operator applies to the prefix expression after it, so, following
Appendix B, it binds tighter than `as` and every binary operator: `-x as Int8`
negates `x` and then casts, and `&x as UnsafePointer<Int>` casts the reference
(syntax.rule.prefix-or-cast).

```ebnf
# syntax.expr.prefix  status=current  spec="Appendix B: Operators"  node=-
prefix-expr ::= postfix-expr  @syntax.expr.prefix.postfix
    | unary-expr  @syntax.expr.prefix.unary
    | deref-expr  @syntax.expr.prefix.deref
    | ref-expr  @syntax.expr.prefix.ref
    | move-expr  @syntax.expr.prefix.move
    | try-expr  @syntax.expr.prefix.try
    | lends-expr  @syntax.expr.prefix.lends
    | borrow-place  @syntax.expr.prefix.borrow
    | refused-unsafe-expr  @syntax.expr.prefix.refused-unsafe

# syntax.expr.unary  status=current  spec="Appendix B: Operators"  node=Unary
unary-expr ::= "-" prefix-expr  @syntax.expr.unary.negate
    | "not" prefix-expr  @syntax.expr.unary.not
    | "~" prefix-expr  @syntax.expr.unary.complement

# syntax.expr.deref  status=current  spec="Prefix `*` — the pointer place, spelled"  node=Deref
deref-expr ::= "*" prefix-expr

# syntax.expr.ref  status=current  spec="Reference passing"  node=Ref
ref-expr ::= "&" prefix-expr  @syntax.expr.ref.shared
    | "&" "var" prefix-expr  @syntax.expr.ref.exclusive

# syntax.expr.lends  status=current  spec="Borrowing structs"  node=Lends
lends-expr ::= 'lends' prefix-expr
```

`move` takes a place path: a name or `self`, optionally dereferenced, then
field, tuple-index and subscript hops, and an optional final `!`. It does not
call, so `(move b).finish()` needs its parentheses. `move self` hands the whole
receiver onward and `move self.field` one field of it. Only the body of a
`consumes` method may move out of its receiver, and that restriction is
semantic: the grammar accepts both forms in every body, and a later stage
refuses them outside a consuming one.

```ebnf
# syntax.expr.move  status=current  spec="Move-Only Types"  node=Move
move-expr ::= "move" move-base move-hop* "!"?  @syntax.expr.move.place

# syntax.expr.move-base  status=current  spec="Pointer-place reads (`move ptr[i]`)"  node=-
move-base ::= name-ref  @syntax.expr.move-base.name
    | self-expr  @syntax.expr.move-base.self
    | shorthand-param  @syntax.expr.move-base.shorthand-param
    | move-deref  @syntax.expr.move-base.deref

# syntax.expr.move-deref  status=current  spec="Prefix `*` — the pointer place, spelled"  node=Deref
move-deref ::= "*" name-ref  @syntax.expr.move-deref.name
    | "*" self-expr  @syntax.expr.move-deref.self

# syntax.expr.move-hop  status=current  spec="Moving a field out"  node=-
move-hop ::= member-hop  @syntax.expr.move-hop.member
    | tuple-index-hop  @syntax.expr.move-hop.tuple-index
    | subscript-hop  @syntax.expr.move-hop.subscript
```

`try`, `try?` and `try!` are prefix operators. `try` alone may route its error
into an enum case, and may be followed by an inline `catch`. `try` directly
followed by `{` is a try block.

```ebnf
# syntax.expr.try  status=current  spec="Try Variants"  node=Try
try-expr ::= "try" NEWLINE* prefix-expr  @syntax.expr.try.propagate
    | "try" NEWLINE* prefix-expr catch-clause  @syntax.expr.try.catch
    | "try" try-route NEWLINE* prefix-expr  @syntax.expr.try.route
    | "try" "?" NEWLINE* prefix-expr  @syntax.expr.try.optional
    | "try" "!" NEWLINE* prefix-expr  @syntax.expr.try.force
    | refused-try-route  @syntax.expr.try.refused-route

# syntax.expr.try-route  status=current  spec="Error routing at `try`"  node=-
try-route ::= "(" "as" path ")"

# syntax.expr.catch  status=current  spec="Inline Catch"  node=Catch
catch-clause ::= NEWLINE* "catch" NEWLINE* block

# syntax.expr.try-block  status=current  spec="Block Try-Catch"  node=TryBlock
try-block ::= "try" NEWLINE* block NEWLINE* "catch" NEWLINE* block
```

### 7.3 Postfix hops

Hops apply left to right to the primary before them. A call's callee may be any
expression (`foo()(1)`, `v[i](x)`, `{ … }()`); a trailing closure attaches only
when the callee is a name or a member (§13, syntax.rule.trailing-closure).
Generic arguments after a name or member are kept only when a call follows
(§13, syntax.rule.generic-or-less).

```ebnf
# syntax.expr.postfix  status=current  spec="Functions"  node=-
postfix-expr ::= primary-expr postfix-hop*

# syntax.expr.hop  status=current  spec="Functions"  node=-
postfix-hop ::= member-hop  @syntax.expr.hop.member
    | tuple-index-hop  @syntax.expr.hop.tuple-index
    | optional-hop  @syntax.expr.hop.optional
    | call-hop  @syntax.expr.hop.call
    | trailing-hop  @syntax.expr.hop.trailing
    | subscript-hop  @syntax.expr.hop.subscript
    | force-hop  @syntax.expr.hop.force

# syntax.expr.member  status=current  spec="Composite Types"  node=Member
member-hop ::= "." IDENT generic-args?

# syntax.expr.tuple-index  status=current  spec="Composite Types"  node=TupleIndex
tuple-index-hop ::= "." INT

# syntax.expr.optional-member  status=current  spec="Optionals"  node=OptionalMember
optional-hop ::= "?." IDENT generic-args?

# syntax.expr.call  status=current  spec="Functions"  node=Call  ref="SL-73"
call-hop ::= "(" arg-list? ")"  @syntax.expr.call.paren
    | "(" arg-list? ")" closure-literal  @syntax.expr.call.paren-trailing

# syntax.expr.trailing-call  status=current  spec="Functions"  node=Call  ref="SL-310"
trailing-hop ::= closure-literal

# syntax.expr.args  status=current  spec="Functions"  node=-
arg-list ::= argument ( "," argument )* ","?

# syntax.expr.argument  status=current  spec="Functions"  node=Arg
argument ::= expr  @syntax.expr.argument.positional
    | IDENT ":" expr  @syntax.expr.argument.labelled

# syntax.expr.subscript  status=current  spec="Composite Types"  node=Subscript
subscript-hop ::= "[" expr "]"  @syntax.expr.subscript.single
    | multi-subscript  @syntax.expr.subscript.multi

# syntax.expr.multi-subscript  status=lockdown  spec="Composite Types"  node=-  ref="SL:borrowing §5.3"
multi-subscript ::= "[" expr "," arg-list? "]"  @syntax.expr.multi-subscript.positional-first
    | "[" IDENT ":" expr ( "," arg-list )? "]"  @syntax.expr.multi-subscript.labelled-first

# syntax.expr.force  status=current  spec="Payload reads: the place rule"  node=ForceUnwrap
force-hop ::= "!"
```

### 7.4 Primaries

An implicit member, `.North`, names a case of the enum its position expects. A
payload is an ordinary call hop on it, as in `.Move(x: 1, y: 2)`. It names enum
cases only, and a later stage resolves it only where the expected type is
determined (§13, syntax.rule.implicit-member). A line that starts with `.` does
not continue the line before it (§2.4), so a leading `.name` begins a new
statement as an implicit member. A pattern names a case bare, never with a `.`.

```ebnf
# syntax.expr.primary  status=current  spec="Appendix B: Operators"  node=-
primary-expr ::= literal  @syntax.expr.primary.literal
    | interp-string  @syntax.expr.primary.interpolation
    | source-location  @syntax.expr.primary.source-location
    | name-expr  @syntax.expr.primary.name
    | implicit-member  @syntax.expr.primary.implicit-member
    | self-expr  @syntax.expr.primary.self
    | shorthand-param  @syntax.expr.primary.shorthand-param
    | paren-expr  @syntax.expr.primary.paren
    | tuple-expr  @syntax.expr.primary.tuple
    | array-literal  @syntax.expr.primary.array
    | repeat-literal  @syntax.expr.primary.repeat
    | map-literal  @syntax.expr.primary.map
    | set-literal  @syntax.expr.primary.set
    | closure-literal  @syntax.expr.primary.closure
    | if-expr  @syntax.expr.primary.if
    | match-expr  @syntax.expr.primary.match
    | while-expr  @syntax.expr.primary.while
    | while-let-expr  @syntax.expr.primary.while-let
    | for-expr  @syntax.expr.primary.for
    | try-block  @syntax.expr.primary.try-block
    | borrow-block  @syntax.expr.primary.borrow-block
    | refused-lend-var  @syntax.expr.primary.refused-lend-var

# syntax.expr.literal  status=current  spec="Primitive Types"  node=-
literal ::= int-literal  @syntax.expr.literal.int
    | float-literal  @syntax.expr.literal.float
    | string-literal  @syntax.expr.literal.string
    | bool-literal  @syntax.expr.literal.bool
    | none-literal  @syntax.expr.literal.none

# syntax.expr.int  status=current  spec="Primitive Types"  node=IntLit
int-literal ::= INT

# syntax.expr.float  status=current  spec="Primitive Types"  node=FloatLit
float-literal ::= FLOAT

# syntax.expr.string  status=current  spec="String"  node=StringLit
string-literal ::= STRING

# syntax.expr.bool  status=current  spec="Primitive Types"  node=BoolLit
bool-literal ::= "true"  @syntax.expr.bool.true
    | "false"  @syntax.expr.bool.false

# syntax.expr.none  status=current  spec="Optionals"  node=NoneLit
none-literal ::= "None"

# syntax.expr.interpolation  status=current  spec="String"  node=Interp
interp-string ::= INTERP_STRING

# syntax.expr.interp-segment  status=current  spec="Format arguments and the allocation-free path"  node=-
interp-segment ::= expr EOF  @syntax.expr.interp-segment.expr
    | EOF  @syntax.expr.interp-segment.placeholder

# syntax.expr.source-location  status=current  spec="Source-location literals"  node=SourceLoc
source-location ::= "#file"  @syntax.expr.source-location.file
    | "#line"  @syntax.expr.source-location.line
    | "#function"  @syntax.expr.source-location.function

# syntax.expr.name  status=current  spec="Generics"  node=Name
name-expr ::= IDENT generic-args?

# syntax.expr.name-ref  status=current  spec="Move-Only Types"  node=Name
name-ref ::= IDENT

# syntax.expr.implicit-member  status=lockdown  spec="Enums (Algebraic Data Types)"  node=ImplicitMember  ref="SL-400 c7"
implicit-member ::= "." IDENT

# syntax.expr.self  status=current  spec="Type Extensions"  node=SelfExpr
self-expr ::= "self"

# syntax.expr.shorthand-param  status=current  spec="Functions"  node=ShorthandParam
shorthand-param ::= DOLLAR_PARAM

# syntax.expr.paren  status=current  spec="Composite Types"  node=-
paren-expr ::= "(" expr ")"

# syntax.expr.tuple  status=current  spec="Composite Types"  node=Tuple
tuple-expr ::= "(" ")"  @syntax.expr.tuple.unit
    | "(" expr "," ( expr ( "," expr )* ","? )? ")"  @syntax.expr.tuple.positional
    | "(" tuple-field ( "," tuple-field )* ","? ")"  @syntax.expr.tuple.named
    | refused-partial-named-tuple  @syntax.expr.tuple.refused-partial-named

# syntax.expr.tuple-field  status=current  spec="Composite Types"  node=TupleField
tuple-field ::= IDENT ":" expr

# syntax.expr.array  status=current  spec="Composite Types"  node=Array
array-literal ::= "[" ( expr ( "," expr )* ","? )? "]"

# syntax.expr.repeat  status=current  spec="Composite Types"  node=Repeat
repeat-literal ::= "[" expr ";" expr "]"
```

A `{` in expression position is a map literal, a set literal or a closure,
decided by a bounded look at what follows it (§13, syntax.rule.brace). Inside
map and set literals line breaks are allowed around entries.

```ebnf
# syntax.expr.map  status=current  spec="Composite Types"  node=Map
map-literal ::= "{" NEWLINE* ":" NEWLINE* "}"  @syntax.expr.map.empty
    | "{" NEWLINE* map-entry ( NEWLINE* "," NEWLINE* map-entry )* ( NEWLINE* "," )? NEWLINE* "}"  @syntax.expr.map.entries

# syntax.expr.map-entry  status=current  spec="Composite Types"  node=MapEntry
map-entry ::= expr ":" expr

# syntax.expr.set  status=current  spec="Composite Types"  node=Set
set-literal ::= "{" NEWLINE* expr NEWLINE* "," NEWLINE* ( expr ( NEWLINE* "," NEWLINE* expr )* ( NEWLINE* "," )? NEWLINE* )? "}"
```

### 7.5 Closures

A closure is a brace holding an optional capture list, optional parameters
closed by `in`, and a statement list whose last expression statement is its
value. Without named parameters, `$0`, `$1`, … name the parameters. The head
ends at `in`: line breaks before it belong to the head, and those after it to
the statement list, so each line break has one derivation.

```ebnf
# syntax.expr.closure  status=current  spec="Capturing `self` and reference parameters"  node=Closure
closure-literal ::= "{" ( NEWLINE* closure-head )? block-body "}"

# syntax.expr.closure-head  status=current  spec="Capturing `self` and reference parameters"  node=-
closure-head ::= capture-list NEWLINE* "in"  @syntax.expr.closure-head.captures
    | capture-list NEWLINE* closure-params "in"  @syntax.expr.closure-head.captures-params
    | closure-params "in"  @syntax.expr.closure-head.params

# syntax.expr.capture-list  status=current  spec="The spawn brace's capture list"  node=-
capture-list ::= "[" capture ( "," capture )* ","? "]"

# syntax.expr.capture  status=current  spec="Capturing `self` and reference parameters"  node=Capture
capture ::= IDENT  @syntax.expr.capture.value
    | "move" IDENT  @syntax.expr.capture.move
    | 'copy' IDENT  @syntax.expr.capture.copy
    | "&" IDENT  @syntax.expr.capture.borrow
    | "&" "var" IDENT  @syntax.expr.capture.borrow-exclusive
    | "&" "self"  @syntax.expr.capture.self
    | "&" "var" "self"  @syntax.expr.capture.self-exclusive
    | refused-capture-self  @syntax.expr.capture.refused-self

# syntax.expr.closure-params  status=current  spec="Functions"  node=-
closure-params ::= closure-param ( "," NEWLINE* closure-param )*

# syntax.expr.closure-param  status=current  spec="Functions"  node=ClosureParam
closure-param ::= IDENT type-annotation?  @syntax.expr.closure-param.value
    | "&" IDENT type-annotation?  @syntax.expr.closure-param.ref
    | "&" "var" IDENT type-annotation?  @syntax.expr.closure-param.ref-exclusive
```

### 7.6 Conditionals and loops

An `if` is one node with an ordered list of arms, so an `else if` chain is flat
(§13, syntax.rule.flat-else-if). Each arm's head is a condition, an optional
binding or a reference binding. An optional binding over a conditional lend
binds the lent place, and an `if let` or `while let` over a stored Optional
whose payload does not copy binds the payload's place, meanings later stages
give it (SL:borrowing §12.2). v0.18.0's `if borrow let` head
(syntax.borrow.unwrap) is deprecated.

A reference binding, `if &var p = best { … }`, marks the name: `p` refers to
the payload where it stands, so a write through `p` lands there. The mark stands
before the name in an `if`, `else if`, `while` and `for` head and in a payload
pattern (§8), and takes one name: a tuple after it is refused
(syntax.stmt.refused-reference-tuple), and so is `_`
(§13, syntax.rule.discard-binding). `let` and `var` do not stand before it
(syntax.stmt.refused-reference-let). `&var p` begins an expression too, and
no condition continues it with a bare `=`, so the `=` after the name makes the
binding. SL-1383 supersedes the part of SL:borrowing §12.2 that let an unmarked
`var` write the original.

```ebnf
# syntax.expr.if  status=current  spec="Control Flow"  node=If
if-expr ::= "if" if-head NEWLINE* block else-if-arm* else-arm?

# syntax.expr.else-if  status=current  spec="Control Flow"  node=IfArm
else-if-arm ::= NEWLINE* "else" NEWLINE* "if" if-head NEWLINE* block

# syntax.expr.else  status=current  spec="Control Flow"  node=-
else-arm ::= NEWLINE* "else" NEWLINE* block

# syntax.expr.if-head  status=current  spec="Control Flow"  node=-
if-head ::= head-expr  @syntax.expr.if-head.condition
    | optional-binding  @syntax.expr.if-head.binding
    | reference-binding  @syntax.expr.if-head.reference
    | condition-chain  @syntax.expr.if-head.chain
    | borrow-unwrap  @syntax.expr.if-head.borrow
    | refused-chain-operator  @syntax.expr.if-head.refused-chain-operator
    | refused-chain-borrow  @syntax.expr.if-head.refused-chain-borrow

# syntax.expr.optional-binding  status=current  spec="Optionals"  node=LetArm
optional-binding ::= "let" binding-target "=" binding-subject  @syntax.expr.optional-binding.let
    | "var" binding-target "=" binding-subject  @syntax.expr.optional-binding.var
    | ( "let" | "var" ) refused-reference-let "=" binding-subject  @syntax.expr.optional-binding.refused-reference

# syntax.expr.reference-binding  status=lockdown  spec="Reference bindings (`&var`)"  node=RefArm  ref="SL-1383"
reference-binding ::= "&" "var" binding-name "=" binding-value  @syntax.expr.reference-binding.name
    | refused-reference-tuple "=" binding-value  @syntax.expr.reference-binding.refused-tuple
```

A head may join its conditions with `&&`, some of them bindings, as in
`if let user = find(id) && user.active { … }`. With a binding among them they
are a condition chain, one flat node holding the conditions in order; with none
the head is an ordinary `&&` expression. Each condition sees the names the ones
before it bind. A `while` takes the same chain, and a `guard` the same but for a
reference binding, which it refuses anywhere. A chain joins with `&&` alone: a
`||` in one, or a `??` in a condition that is not a binding's value, is refused
unless parentheses hold it (syntax.expr.refused-chain-operator). A chained
assignment, `let _ = a?.b = v`, is the last condition of an `if` or `guard` chain,
and a `while` chain takes none (§13, syntax.rule.chain-assignment). v0.18.0's
`borrow` head joins no chain (syntax.expr.refused-chain-borrow).

```ebnf
# syntax.expr.condition-chain  status=lockdown  spec="Condition chains"  node=Chain  ref="SL-1358"
condition-chain ::= ( ( chain-condition "&&" NEWLINE* )+ chain-binding | chain-binding "&&" NEWLINE* chain-term ) ( "&&" NEWLINE* chain-term )*

# syntax.expr.chain-term  status=lockdown  spec="Condition chains"  node=-  ref="SL-1358"
chain-term ::= chain-condition  @syntax.expr.chain-term.condition
    | chain-binding  @syntax.expr.chain-term.binding

# syntax.expr.chain-condition  status=lockdown  spec="Condition chains"  node=-  ref="SL-1358"
chain-condition ::= bitor-expr

# syntax.expr.chain-binding  status=lockdown  spec="Condition chains"  node=-  ref="SL-1358"
chain-binding ::= optional-binding  @syntax.expr.chain-binding.optional
    | reference-binding  @syntax.expr.chain-binding.reference
```

A `match` takes arms that start with `case`. Arms are separated by a comma, a
line break, or nothing. An arm's body is a block, an expression, or a single
statement (§13, syntax.rule.arm-body).

```ebnf
# syntax.expr.match  status=current  spec="Control Flow"  node=Match
match-expr ::= "match" head-expr NEWLINE* "{" NEWLINE* match-arm-list? "}"

# syntax.expr.match-arms  status=current  spec="Control Flow"  node=-
match-arm-list ::= match-arm ( arm-sep match-arm )* arm-sep?

# syntax.expr.arm-sep  status=current  spec="Statement Boundaries"  node=-
arm-sep ::= NEWLINE* "," NEWLINE*  @syntax.expr.arm-sep.comma
    | NEWLINE+  @syntax.expr.arm-sep.newline
    | ε  @syntax.expr.arm-sep.none

# syntax.expr.match-arm  status=current  spec="Control Flow"  node=MatchArm
match-arm ::= "case" pattern arm-guard? "->" arm-body

# syntax.expr.arm-guard  status=current  spec="Control Flow"  node=-
arm-guard ::= "if" head-expr

# syntax.expr.arm-body  status=current  spec="Control Flow"  node=-  ref="SL-59"
arm-body ::= block  @syntax.expr.arm-body.block
    | expr  @syntax.expr.arm-body.expr
    | non-expr-statement  @syntax.expr.arm-body.statement
```

`while` with no condition loops until a `break`; there is no `loop` keyword.
A `{` right after `while` begins that loop's body, so a condition never starts
with a brace (§13, syntax.rule.infinite-loop). `while let` repeats while its
subject is present and has no `else`. Over a conditional lend,
`while var e = it.find(&k) { … }` loops while the place is present, lending it
afresh for each iteration (SL:borrowing §12.2), as `while &var e = it.find(&k)`
does. `for` binds a name or a tuple pattern per element, `for (key, value) in m`
among them, `for var` binds it writable, and `for &var c in e` binds a
reference to each element an iterator lends. A list of names without
parentheses, `for key, value in m`, is refused (syntax.expr.refused-for-names).

```ebnf
# syntax.expr.while  status=current  spec="Control Flow"  node=While
while-expr ::= "while" head-expr NEWLINE* block  @syntax.expr.while.conditional
    | "while" reference-binding NEWLINE* block  @syntax.expr.while.reference
    | "while" condition-chain NEWLINE* block  @syntax.expr.while.chain
    | "while" borrow-unwrap NEWLINE* block  @syntax.expr.while.borrow
    | "while" block  @syntax.expr.while.infinite
    | refused-brace-condition  @syntax.expr.while.refused-brace-condition
    | "while" refused-chain-operator NEWLINE* block  @syntax.expr.while.refused-chain-operator
    | "while" refused-chain-borrow NEWLINE* block  @syntax.expr.while.refused-chain-borrow

# syntax.expr.while-let  status=current  spec="Optional binding in a loop header (`while let`)"  node=WhileLet
while-let-expr ::= "while" "let" binding-target "=" binding-value NEWLINE* block  @syntax.expr.while-let.let
    | "while" "var" binding-target "=" binding-value NEWLINE* block  @syntax.expr.while-let.var
    | "while" ( "let" | "var" ) refused-reference-let "=" binding-value NEWLINE* block  @syntax.expr.while-let.refused-reference
    | refused-while-let-else  @syntax.expr.while-let.refused-else

# syntax.expr.for  status=current  spec="Control Flow"  node=For
for-expr ::= "for" binding-target "in" head-expr NEWLINE* block  @syntax.expr.for.plain
    | "for" "var" binding-target "in" head-expr NEWLINE* block  @syntax.expr.for.var
    | "for" "var" refused-reference-let "in" head-expr NEWLINE* block  @syntax.expr.for.refused-reference-var
    | "for" "&" "var" binding-name "in" head-expr NEWLINE* block  @syntax.expr.for.reference
    | "for" refused-reference-tuple "in" head-expr NEWLINE* block  @syntax.expr.for.refused-reference-tuple
    | for-borrow  @syntax.expr.for.borrow
    | refused-for-names  @syntax.expr.for.refused-names
```

## 8. Patterns

Patterns appear after `case`, and as the target of a destructuring `let`,
`if let`, `guard let`, `while let` and a `borrow` binding. A bare name is a
binding or a payload-free variant; which one is decided by name resolution, not
by the parser (§13, syntax.rule.name-pattern). `None` is the pattern for an
absent optional.

A tuple pattern is spelled as a tuple expression is: `()`, a one-element tuple
with its comma, `(p,)`, or two or more elements, `(a, b)`, each with an
optional trailing comma, `(a, b,)`. A pattern has no grouping parentheses, so a
bare `(p)` is refused (syntax.pat.refused-paren). A variant's payload list takes
an optional trailing comma too, so `Some(x)` and `Some(x,)` are one pattern, as
the calls that build them are.

`&var x` binds a reference to a payload where `var x` binds a variable: as one
payload of a variant pattern, at any depth of cases, and never at the top level
of a `case` or inside a tuple pattern.

```ebnf
# syntax.pat.pattern  status=current  spec="Control Flow"  node=-
pattern ::= wildcard-pattern  @syntax.pat.pattern.wildcard
    | literal-pattern  @syntax.pat.pattern.literal
    | range-pattern  @syntax.pat.pattern.range
    | tuple-pattern  @syntax.pat.pattern.tuple
    | variant-pattern  @syntax.pat.pattern.variant
    | name-pattern  @syntax.pat.pattern.name
    | none-pattern  @syntax.pat.pattern.none
    | refused-qualified-variant-pattern  @syntax.pat.pattern.refused-qualified-variant
    | refused-dot-variant-pattern  @syntax.pat.pattern.refused-dot-variant

# syntax.pat.wildcard  status=current  spec="Control Flow"  node=WildcardPat
wildcard-pattern ::= '_'

# syntax.pat.literal  status=current  spec="Control Flow"  node=LiteralPat
literal-pattern ::= INT  @syntax.pat.literal.int
    | "-" INT  @syntax.pat.literal.negative-int
    | STRING  @syntax.pat.literal.string
    | "true"  @syntax.pat.literal.true
    | "false"  @syntax.pat.literal.false

# syntax.pat.range  status=current  spec="Control Flow"  node=RangePat
range-pattern ::= pattern-int ".." pattern-int  @syntax.pat.range.exclusive
    | pattern-int "..=" pattern-int  @syntax.pat.range.inclusive

# syntax.pat.int  status=current  spec="Control Flow"  node=-
pattern-int ::= INT  @syntax.pat.int.positive
    | "-" INT  @syntax.pat.int.negative

# syntax.pat.tuple  status=current  spec="Composite Types"  node=TuplePat
tuple-pattern ::= "(" ( pattern "," ( pattern ( "," pattern )* ","? )? )? ")"  @syntax.pat.tuple.positional
    | refused-named-tuple-pattern  @syntax.pat.tuple.refused-named
    | refused-paren-pattern  @syntax.pat.tuple.refused-paren

# syntax.pat.variant  status=current  spec="Enums (Algebraic Data Types)"  node=VariantPat
variant-pattern ::= IDENT "(" ( payload-pattern ( "," payload-pattern )* ","? )? ")"

# syntax.pat.payload  status=current  spec="Enums (Algebraic Data Types)"  node=-
payload-pattern ::= pattern  @syntax.pat.payload.pattern
    | var-binding-pattern  @syntax.pat.payload.var
    | reference-binding-pattern  @syntax.pat.payload.reference
    | refused-reference-tuple  @syntax.pat.payload.refused-reference-tuple
    | borrow-binding-pattern  @syntax.pat.payload.borrow

# syntax.pat.var-binding  status=lockdown  spec="Lending an enum payload"  node=VarBindPat  ref="SL:borrowing §12.2"
var-binding-pattern ::= "var" IDENT

# syntax.pat.reference-binding  status=lockdown  spec="Lending an enum payload"  node=RefBindPat  ref="SL-1383"
reference-binding-pattern ::= "&" "var" IDENT

# syntax.pat.name  status=current  spec="Enums (Algebraic Data Types)"  node=NamePat
name-pattern ::= IDENT

# syntax.pat.none  status=lockdown  spec="Optionals"  node=NonePat  ref="SL-400 c6"
none-pattern ::= "None"
```

## 9. The borrow construct

A `borrows` call needs no marker: an unnamed lend is an ordinary expression,
and a binding that opens a block (`if let`, `while var`, `for`, a `match` arm)
names one with its ordinary spelling (SL:borrowing §12). `borrow` survives as
the unconditional named block: it names the place and scopes it to a block,
and `let` or `var` after `borrow` gives the binding's mode.

The other `borrow` forms are v0.18.0's, deprecated for one transition release
(§1): the place form, which borrows for one statement or, as an argument, for
a call (bare `borrow` shared and `borrow var` exclusive, as `&` and `&var`
are); the optional-chain write `borrow var a?.b = v`; the `if borrow`/`while
borrow` unwrap; `for borrow`; and the `borrow let`/`borrow var` payload
pattern. Each still parses with its v0.18.0 meaning, and a later stage warns,
behind `-W borrow-prefix`, where the plain spelling means the same. The forms
are told apart by the tokens after `borrow` (§13, syntax.rule.borrow-form). The
place form's operand is a postfix expression, so it binds tighter than every
binary operator, `as` and `=` (§13, syntax.rule.borrow-extent).

A deprecated borrow binding stands in four places: an `if`, `else if` or
`while` head, a `for` head, and a variant's payload pattern. A `guard`, the top
level of a `case` pattern and a tuple pattern take none; at a `guard` head one
is refused by name (syntax.stmt.refused-guard-borrow).

```ebnf
# syntax.borrow.block  status=lockdown  spec="Places (`borrows` and `lend`)"  node=BorrowBlock  ref="SL:borrowing §2.1"
borrow-block ::= "borrow" borrow-binding ( "," borrow-binding )* NEWLINE* block

# syntax.borrow.binding  status=lockdown  spec="Places (`borrows` and `lend`)"  node=BorrowBinding  ref="SL:borrowing §2.3"
borrow-binding ::= "let" binding-target "=" head-expr  @syntax.borrow.binding.let
    | "var" binding-target "=" head-expr  @syntax.borrow.binding.var
    | ( "let" | "var" ) refused-reference-let "=" head-expr  @syntax.borrow.binding.refused-reference

# syntax.borrow.place  status=deprecated  spec="Places (`borrows` and `lend`)"  node=BorrowPlace  ref="SL:borrowing §12"
borrow-place ::= "borrow" postfix-expr  @syntax.borrow.place.shared
    | "borrow" "var" postfix-expr  @syntax.borrow.place.var
    | refused-borrow-let-unbound  @syntax.borrow.place.refused-let

# syntax.borrow.optional-target  status=deprecated  spec="Optionals"  node=BorrowPlace  ref="SL:borrowing §12"
borrow-optional-target ::= "borrow" "var" optional-chain-target

# syntax.borrow.unwrap  status=deprecated  spec="Conditional lends (`borrows -> &T?`)"  node=BorrowArm  ref="SL:borrowing §12"
borrow-unwrap ::= "borrow" "let" binding-name "=" binding-value  @syntax.borrow.unwrap.let
    | "borrow" "var" binding-name "=" binding-value  @syntax.borrow.unwrap.var

# syntax.borrow.for  status=deprecated  spec="Borrowing structs"  node=ForBorrow  ref="SL:borrowing §12"
for-borrow ::= "for" "borrow" "let" binding-name "in" head-expr NEWLINE* block  @syntax.borrow.for.let
    | "for" "borrow" "var" binding-name "in" head-expr NEWLINE* block  @syntax.borrow.for.var

# syntax.pat.borrow-binding  status=deprecated  spec="Lending an enum payload"  node=BorrowBindPat  ref="SL:borrowing §12"
borrow-binding-pattern ::= "borrow" "let" IDENT  @syntax.pat.borrow-binding.let
    | "borrow" "var" IDENT  @syntax.pat.borrow-binding.var
```

## 10. Refused forms

The parser recognizes each spelling below only to refuse it, with a diagnostic
that names the valid form. Each is `removed`.

```ebnf
# syntax.decl.refused-effect-prefix  status=removed  spec="Spelling"  node=Error
refused-effect-prefix ::= attribute-list? ( visibility | "static" )* ( "unsafe" | 'sync' | 'constexpr' | 'blocking' | "borrows" | 'consumes' | 'const' ) ( visibility | "static" | "unsafe" | 'sync' | 'constexpr' | 'blocking' | "borrows" | 'consumes' | 'const' )* "func" method-name generic-params? "(" param-list? ")" effect-slot return-clause? default-body?  @syntax.decl.refused-effect-prefix.func
    | attribute-list? ( visibility | "static" )* ( "unsafe" | 'sync' | 'constexpr' | 'blocking' | "borrows" | 'consumes' | 'const' ) ( visibility | "static" | "unsafe" | 'sync' | 'constexpr' | 'blocking' | "borrows" | 'consumes' | 'const' )* "init" "(" param-list? ")" effect-slot return-clause? default-body?  @syntax.decl.refused-effect-prefix.init

# syntax.decl.refused-extern-prefix  status=removed  spec="Safe externs"  node=Error  ref="SL-1312"
refused-extern-prefix ::= ( "unsafe" | 'safe' ) 'blocking'? "func" IDENT "(" extern-param-list? ")" extern-effect? return-clause?

# syntax.decl.refused-unsafe-prefix  status=removed  spec="Spelling"  node=Error
refused-unsafe-prefix ::= "unsafe" enum-decl  @syntax.decl.refused-unsafe-prefix.enum
    | "unsafe" trait-decl  @syntax.decl.refused-unsafe-prefix.trait
    | "unsafe" extension-decl  @syntax.decl.refused-unsafe-prefix.extension

# syntax.decl.refused-export  status=removed  spec="Re-export"  node=Error  ref="SL-400 c6"
refused-export ::= 'export' path  @syntax.decl.refused-export.symbol
    | 'export' path "as" IDENT  @syntax.decl.refused-export.alias
    | 'export' path "." "*"  @syntax.decl.refused-export.glob

# syntax.decl.refused-module  status=removed  spec="Module Declaration"  node=Error  ref="SL-802"
refused-module ::= "public"? 'module' IDENT  @syntax.decl.refused-module.file
    | "public"? 'module' IDENT NEWLINE* "{" NEWLINE* top-level-list? "}"  @syntax.decl.refused-module.inline

# syntax.decl.refused-const  status=removed  spec="Module-level statics"  node=Error
refused-const ::= attribute-list? visibility? 'const' IDENT ( ":" type )? ( "=" expr )?

# syntax.decl.refused-visibility-prefix  status=removed  spec="Member visibility"  node=Error
refused-visibility-prefix ::= 'private' declaration-item  @syntax.decl.refused-visibility-prefix.private
    | visibility extension-decl  @syntax.decl.refused-visibility-prefix.extension
    | attribute-list visibility extension-decl  @syntax.decl.refused-visibility-prefix.attributed-extension

# syntax.decl.refused-static  status=removed  spec="`unsafe static var` — mutable statics for compound state"  node=Error
refused-static ::= "static" "var" IDENT ":" type static-init?  @syntax.decl.refused-static.var-without-unsafe
    | "unsafe" "static" IDENT ":" type static-init?  @syntax.decl.refused-static.unsafe-without-var

# syntax.decl.refused-array-extension  status=removed  spec="Composite Types"  node=Error
refused-array-extension ::= "extension" array-type NEWLINE* "{" NEWLINE* extension-member-list? "}"

# syntax.decl.refused-scoped-import  status=removed  spec="Re-export"  node=Error
refused-scoped-import ::= "public" "(" IDENT ")" 'import' import-target

# syntax.decl.refused-member-static  status=removed  spec="Static methods"  node=Error
refused-member-static ::= "static" init-decl  @syntax.decl.refused-member-static.init
    | "static" visibility method-decl  @syntax.decl.refused-member-static.before-visibility

# syntax.decl.refused-member-private  status=removed  spec="Member visibility"  node=Error
refused-member-private ::= 'private' method-decl  @syntax.decl.refused-member-private.method
    | 'private' requirement  @syntax.decl.refused-member-private.requirement

# syntax.decl.refused-receiver  status=removed  spec="Type Extensions"  node=Error
refused-receiver ::= "var" "self"  @syntax.decl.refused-receiver.var-self
    | "self"  @syntax.decl.refused-receiver.by-value
    | "&" IDENT ":" type  @syntax.decl.refused-receiver.ref-name
    | "&" "var" IDENT ":" type  @syntax.decl.refused-receiver.ref-var-name

# syntax.decl.refused-escaping  status=removed  spec="Spelling"  node=Error
refused-escaping ::= 'escaping'

# syntax.type.refused-func-consumes  status=removed  spec="v1 boundaries"  node=Error
refused-func-consumes ::= "(" func-type-params? ")" func-type-effects 'consumes' "->" type

# syntax.type.refused-func-blocking  status=removed  spec="The effect on a function type"  node=Error  ref="SL-782"
refused-func-blocking ::= "(" func-type-params? ")" func-type-effects 'blocking' "->" type

# syntax.type.refused-partial-named-tuple  status=removed  spec="Composite Types"  node=Error
refused-partial-named-tuple-type ::= "(" tuple-type-field "," type ( "," ( type | tuple-type-field ) )* ")"  @syntax.type.refused-partial-named-tuple.named-first
    | "(" type "," tuple-type-field ( "," ( type | tuple-type-field ) )* ")"  @syntax.type.refused-partial-named-tuple.positional-first

# syntax.type.refused-cast-question  status=removed  spec="Optionals"  node=Error  ref="SL-309"
refused-cast-question ::= type-atom "??"  @syntax.type.refused-cast-question.double
    | type-atom "?" "??"  @syntax.type.refused-cast-question.optional-then-double
    | type-atom "?" "?"  @syntax.type.refused-cast-question.second

# syntax.generic.refused-param-comma  status=removed  spec="Layout"  node=Error
refused-generic-param-comma ::= "<" generic-param ( "," generic-param )* "," ">"

# syntax.generic.refused-arg-comma  status=removed  spec="Layout"  node=Error
refused-generic-arg-comma ::= "<" generic-arg ( "," generic-arg )* "," ">"

# syntax.expr.refused-unsafe  status=removed  spec="The accessor rule"  node=Error
refused-unsafe-expr ::= "unsafe" prefix-expr

# syntax.expr.refused-borrow-let-unbound  status=removed  spec="Places (`borrows` and `lend`)"  node=Error  ref="SL:borrowing §2.2"
refused-borrow-let-unbound ::= "borrow" "let" postfix-expr

# syntax.expr.refused-lend-var  status=removed  spec="Shared and exclusive accessors"  node=Error  ref="SL:borrowing §4"
refused-lend-var ::= "#lend_var"

# syntax.expr.refused-try-route  status=removed  spec="Error routing at `try`"  node=Error
refused-try-route ::= "try" "!" try-route prefix-expr  @syntax.expr.refused-try-route.force
    | "try" "?" try-route prefix-expr  @syntax.expr.refused-try-route.optional
    | "try" try-route prefix-expr catch-clause  @syntax.expr.refused-try-route.with-catch

# syntax.expr.refused-compare-chain  status=removed  spec="Ordering (`Comparable`)"  node=Error  ref="SL-400 c6"
refused-compare-chain ::= range-expr compare-op NEWLINE* range-expr ( compare-op NEWLINE* range-expr )+

# syntax.expr.refused-ellipsis-range  status=removed  spec="Control Flow"  node=Error
refused-ellipsis-range ::= shift-expr "..." shift-expr

# syntax.expr.refused-capture-self  status=removed  spec="Capturing `self` and reference parameters"  node=Error
refused-capture-self ::= "self"  @syntax.expr.refused-capture-self.value
    | "move" "self"  @syntax.expr.refused-capture-self.move

# syntax.expr.refused-partial-named-tuple  status=removed  spec="Composite Types"  node=Error
refused-partial-named-tuple ::= "(" tuple-field "," expr ( "," ( expr | tuple-field ) )* ")"  @syntax.expr.refused-partial-named-tuple.named-first
    | "(" expr "," tuple-field ( "," ( expr | tuple-field ) )* ")"  @syntax.expr.refused-partial-named-tuple.positional-first

# syntax.expr.refused-while-let-else  status=removed  spec="Optional binding in a loop header (`while let`)"  node=Error
refused-while-let-else ::= "while" "let" binding-target "=" binding-value NEWLINE* block NEWLINE* "else" NEWLINE* block  @syntax.expr.refused-while-let-else.let
    | "while" condition-chain NEWLINE* block NEWLINE* "else" NEWLINE* block  @syntax.expr.refused-while-let-else.chain

# syntax.expr.refused-chain-operator  status=removed  spec="Condition chains"  node=Error  ref="SL-1358"
refused-chain-operator ::= ( chain-condition "&&" NEWLINE* )* chain-condition ( "||" | "??" ) NEWLINE* ( chain-condition ( "&&" | "||" | "??" ) NEWLINE* )* chain-binding ( ( "&&" | "||" ) NEWLINE* ( chain-binding | chain-condition ( "??" NEWLINE* chain-condition )* ) )*  @syntax.expr.refused-chain-operator.before
    | ( chain-condition "&&" NEWLINE* )* chain-binding ( "&&" NEWLINE* chain-term )* ( "||" NEWLINE* ( chain-binding | chain-condition ( "??" NEWLINE* chain-condition )* ) | "&&" NEWLINE* chain-condition ( "??" NEWLINE* chain-condition )+ ) ( ( "&&" | "||" ) NEWLINE* ( chain-binding | chain-condition ( "??" NEWLINE* chain-condition )* ) )*  @syntax.expr.refused-chain-operator.after

# syntax.expr.refused-chain-borrow  status=removed  spec="Condition chains"  node=Error  ref="SL-1358"
refused-chain-borrow ::= borrow-unwrap ( ( "&&" | "||" ) NEWLINE* chain-term )+

# syntax.expr.refused-brace-condition  status=removed  spec="Control Flow"  node=Error  ref="SL-440"
refused-brace-condition ::= "while" head-expr NEWLINE* block

# syntax.expr.refused-for-names  status=removed  spec="Control Flow"  node=Error
refused-for-names ::= "for" "var"? binding-name ( "," binding-name )+ ","? "in" head-expr NEWLINE* block

# syntax.stmt.refused-var-discard  status=removed  spec="Variables and Mutability"  node=Error
refused-var-discard ::= "var" '_' type-annotation? "=" expr

# syntax.stmt.refused-uninitialized  status=removed  spec="Variables and Mutability"  node=Error
refused-uninitialized ::= "let" binding-name type-annotation  @syntax.stmt.refused-uninitialized.let
    | "var" binding-name type-annotation  @syntax.stmt.refused-uninitialized.var

# syntax.stmt.refused-local-type-alias  status=removed  spec="Appendix A: Keywords"  node=Error
refused-local-type-alias ::= 'type' IDENT "=" type

# syntax.stmt.refused-local-const  status=removed  spec="Variables and Mutability"  node=Error
refused-local-const ::= 'const' IDENT ( ":" type )? "=" expr

# syntax.stmt.refused-compound-self  status=removed  spec="Reference passing"  node=Error
refused-compound-self ::= self-expr compound-op expr

# syntax.stmt.refused-bare-lend  status=removed  spec="`lend` suspends the accessor; it does not return"  node=Error
refused-bare-lend ::= "lend"

# syntax.stmt.refused-guard-borrow  status=removed  spec="Conditional lends (`borrows -> &T?`)"  node=Error  ref="SL:borrowing §2.4"
refused-guard-borrow ::= "guard" "borrow" "let" binding-name "=" head-expr NEWLINE* "else" NEWLINE* block  @syntax.stmt.refused-guard-borrow.let
    | "guard" "borrow" "var" binding-name "=" head-expr NEWLINE* "else" NEWLINE* block  @syntax.stmt.refused-guard-borrow.var

# syntax.stmt.refused-guard-reference  status=removed  spec="Reference bindings (`&var`)"  node=Error  ref="SL-1383"
refused-guard-reference ::= "guard" ( guard-term "&&" NEWLINE* )* "&" "var" binding-target "=" binding-value ( "&&" NEWLINE* chain-term )* NEWLINE* "else" NEWLINE* block

# syntax.stmt.refused-reference-let  status=removed  spec="Reference bindings (`&var`)"  node=Error  ref="SL-1383"
refused-reference-let ::= "&" "var" binding-name

# syntax.stmt.refused-reference-tuple  status=removed  spec="Reference bindings (`&var`)"  node=Error  ref="SL-1383"
refused-reference-tuple ::= "&" "var" tuple-pattern

# syntax.pat.refused-named-tuple  status=removed  spec="Composite Types"  node=Error
refused-named-tuple-pattern ::= "(" IDENT ":" pattern ( "," IDENT ":" pattern )* ","? ")"

# syntax.pat.refused-paren  status=removed  spec="Composite Types"  node=Error  ref="SL-437"
refused-paren-pattern ::= "(" pattern ")"

# syntax.pat.refused-qualified-variant  status=removed  spec="Enums (Algebraic Data Types)"  node=Error
refused-qualified-variant-pattern ::= IDENT ( "." IDENT )+ ( "(" ( payload-pattern ( "," payload-pattern )* ","? )? ")" )?

# syntax.pat.refused-dot-variant  status=removed  spec="Enums (Algebraic Data Types)"  node=Error  ref="SL-400 c8"
refused-dot-variant-pattern ::= "." IDENT ( "(" ( payload-pattern ( "," payload-pattern )* ","? )? ")" )?

# syntax.test.refused-unterminated  status=removed  spec="Attributes (design 58)"  node=Error  ref="SL-614"
refused-unterminated-case ::= "@" 'test' "(" test-refuses ")" STRING REFUSAL_TEXT

# syntax.test.refused-stray-end  status=removed  spec="Attributes (design 58)"  node=Error  ref="SL-614"
refused-stray-end ::= "@" 'test' "(" 'end' ":" 'refuses' ")"
```

Each refused form, why it is refused, and what its diagnostic suggests:

| construct | why | write instead |
|---|---|---|
| syntax.decl.refused-effect-prefix | A function's and an initializer's effects are written in the slot after the parameters, whatever the declaration's position, and the compile-time effect is spelled `constexpr`. Only `struct` and `static var` take `unsafe` in front, and only `struct` takes `borrows`. | the word in the effect slot: `func f(…) unsafe -> T`, `init(…) unsafe`, `func f(…) constexpr -> T` for `const` |
| syntax.decl.refused-extern-prefix | An extern's `safe` or `unsafe` is written after its parameters, in the slot a function's effects use. | `func f(…) safe -> T`, `func f(…) unsafe -> T` |
| syntax.decl.refused-unsafe-prefix | An enum, a trait or an extension is not unsafe as a whole. Only `struct` and `static var` take `unsafe` in front. | `unsafe` in the effect slot of each function that needs it |
| syntax.decl.refused-export | `public import` is the one re-export form. | `public import m.{name}`, `public import m.{name as alias}`, or `public import m.*` |
| syntax.decl.refused-module | A file is a module, and an import finds it by its path, so a declaration adds nothing. | for `module parser`, delete the line; for `module helpers { … }`, move the items into a file of their own and import it |
| syntax.decl.refused-const | A module constant is a `static`, whose initializer is evaluated as a constant. | `static MAX_DEPTH: Int = 256` |
| syntax.decl.refused-visibility-prefix | A declaration with no modifier is already module-private, and an extension has no name to be visible. | delete `private`; put the visibility on each member |
| syntax.decl.refused-static | A mutable static is `unsafe static var`, and `unsafe` on a static marks a mutable one. | `unsafe static var X: T = …`, or `static X: T = …` |
| syntax.decl.refused-array-extension | A fixed array has only the builtin `len()` and `swap(i, j)`, and takes no extension. | a free function |
| syntax.decl.refused-scoped-import | `public import` is the only re-export form. | `public import m` |
| syntax.decl.refused-member-static | An initializer takes no receiver by construction, and `static` follows the visibility. | `init(…)`, or `public static func` |
| syntax.decl.refused-member-private | A member with no modifier is already module-private. `private` narrows only a field. | delete `private` |
| syntax.decl.refused-receiver | A receiver is a reference, `&self` or `&var self`, and a reference parameter carries `&` on its type. | `&self`, `&var self`, or `x: &T` |
| syntax.decl.refused-escaping | `escaping` describes a closure's environment, and a named function has none. | `escaping` on the function type |
| syntax.type.refused-func-consumes | `consumes` describes a method's receiver, and a function type has none. | call the method |
| syntax.type.refused-func-blocking | A call through a function value has no context to choose a body by, so a `blocking` function is never a value. | call the function by name |
| syntax.type.refused-partial-named-tuple | A named tuple labels every element or none. | label every element, or none |
| syntax.type.refused-cast-question | A `??` after a cast target reads both as an optional layer and as coalescing (SL-309). | `(n ?? 9) as Int` |
| syntax.generic.refused-param-comma | A trailing comma is allowed only in `(…)` and `[…]` lists. | drop the comma |
| syntax.generic.refused-arg-comma | A trailing comma is allowed only in `(…)` and `[…]` lists. | drop the comma |
| syntax.expr.refused-unsafe | Unsafety belongs to a declaration, not to a line. | mark the enclosing function `unsafe` |
| syntax.expr.refused-borrow-let-unbound | `let` after `borrow` introduces a name. A place borrowed with no name bound is shared when written bare, as `&` is. | `borrow <place>`, or `borrow let x = <place> { … }` to bind it |
| syntax.expr.refused-lend-var | A body never tests its lend mode. When the shared and exclusive bodies differ, both are written (SL:borrowing §4). | two accessors, or `@synthesize(shared)` |
| syntax.expr.refused-try-route | `try!` panics and `try?` discards, so neither has an error to route, and a routed `try` leaves no error for a `catch`. | `try(as E.Case) f()` alone |
| syntax.expr.refused-compare-chain | A comparison takes two operands. A chain would compare the first result, a `Bool`, with the next operand. | `a < b && b < c` |
| syntax.expr.refused-ellipsis-range | Saw's ranges are `..` and `..=`; `...` only ends a variadic extern parameter list. | `a..=b` |
| syntax.expr.refused-capture-self | `self` may be captured only as a borrow. | `[&self]` or `[&var self]` |
| syntax.expr.refused-partial-named-tuple | A named tuple labels every element or none. | label every element, or none |
| syntax.expr.refused-while-let-else | The loop ends when the binding fails, so an `else` has nothing to mean. | `if let … else` |
| syntax.expr.refused-chain-operator | A binding's name is there only where its condition held, so no `\|\|` joins one to another condition: the block would run with the name unbound. `??` binds looser than `&&`, so unbracketed it would take the whole chain before it as its left side. | `if let x = o && (a \|\| b) { … }`, `if let x = o && (flag ?? false) { … }`, or an `if` for each side: `if let x = o { … } else if b { … }` |
| syntax.expr.refused-chain-borrow | v0.18.0's `borrow` head is deprecated, and a plain `let` or `&var` binds the same place in a chain. | `if let e = m.find(&k) && e.ready { … }` |
| syntax.expr.refused-brace-condition | A `{` right after `while` begins the infinite loop's body (syntax.rule.infinite-loop), so the condition never starts with a closure, map or set literal. | `while ({ check() }()) { step() }` |
| syntax.expr.refused-for-names | A `for` head destructures its item with a tuple pattern. | `for (key, value) in m` |
| syntax.stmt.refused-var-discard | `_` binds nothing, so there is nothing to mutate. The statement is the one position whose refusal is this production's; syntax.rule.discard-binding refuses `var _` at every other. | `let _ = e` |
| syntax.stmt.refused-uninitialized | Every binding is initialized where it is declared. | `var x: T = …` |
| syntax.stmt.refused-local-type-alias | An alias is declared at module level, or as an associated type. | a module-level `type` |
| syntax.stmt.refused-local-const | A local that never changes is a `let`. | `let x = 5` |
| syntax.stmt.refused-compound-self | `self` is not a compound-assignment target; a receiver is replaced whole. | `self = …` |
| syntax.stmt.refused-bare-lend | `lend` hands out a place, so it needs one. | `lend place` |
| syntax.stmt.refused-reference-let | `&var` is the binding's mode, as `let` and `var` are, so neither stands before it. | `if &var p = e { … }`, `for &var c in e { … }`, or, for a name bound by a statement, `borrow var p = e { … }` |
| syntax.stmt.refused-reference-tuple | A reference binding refers to one place, so it binds one name. | `if &var p = e { … }`, then `p.0` and `p.1` |
| syntax.stmt.refused-guard-reference | A guard's braces run on the absent path, so on the present path the original would be held to the end of the enclosing block with no brace to show it. | `if &var p = e { … } else { … }` |
| syntax.stmt.refused-guard-borrow | A guard's braces run on the absent path, so on the present path the binding would stay live to the end of the enclosing block, a window no rule defines (SL:borrowing §2.4). | `if borrow let e = … { … } else { … }` |
| syntax.pat.refused-named-tuple | Patterns destructure tuples by position only. | `(a, b)` |
| syntax.pat.refused-paren | A pattern has no grouping parentheses, and a one-element tuple pattern is written with its comma, as in expressions and types. | write `(p,)` |
| syntax.pat.refused-qualified-variant | A variant pattern names the case alone, and the scrutinee's type supplies the enum. | `case Red` |
| syntax.pat.refused-dot-variant | A variant pattern names the case bare; the `.` of an implicit member belongs to expressions. | `case North` |
| syntax.test.refused-unterminated | A refusal case's body runs to its end marker, so without one it takes the rest of the file. | `@test(end: refuses)` on the line after the body |
| syntax.test.refused-stray-end | The end marker ends a refusal case's body, and no body is open where it stands. | delete it, or write the case's header on the line before the body |

### 10.1 Retired shapes

These v0.18.0 spellings still parse, as the production shown, with their
v0.18.0 meaning (§9, `deprecated`). Under `-W borrow-prefix` a later stage
warns at each one SL:borrowing §12 makes redundant, with a fix-it naming the
replacement, and `sawc fix` applies it; a later release refuses them. The
parser cannot tell a redundant prefix from one that still means a copy, since
that turns on type facts.

| shape | parses as | replacement |
|---|---|---|
| `borrow var g[4].weight += 1`, a prefixed write through an accessor | syntax.borrow.place | `g[4].weight += 1` |
| `print(borrow doc.section("net").name)`, a prefixed read | syntax.borrow.place | `print(doc.section("net").name)` |
| `bump(borrow var g[4])`, a prefixed reference argument | syntax.borrow.place | `bump(&var g[4])` |
| `borrow var m.find(&k)?.field = v`, a prefixed chain write | syntax.borrow.optional-target | `m.find(&k)?.field = v` |
| `if borrow var x = m.find(&k) { … }`, a prefixed unwrap | syntax.borrow.unwrap | `if &var x = m.find(&k) { … }` |
| `for borrow var c in grid.cells() { … }` | syntax.borrow.for | `for &var c in grid.cells() { … }` |
| `case Some(borrow var x)`, a prefixed payload binding | syntax.pat.borrow-binding | `case Some(&var x)` |

## 11. Nesting depth

A parser may hold at most 256 levels of nesting. Each construct below charges
one level at its opener and keeps it while its contents are parsed. A
construct's opener is its first token, except where a bracket decides what the
construct is: the `{` of a test group, and the `(` of a
variant pattern's payload. The 257th
level is refused at the opener that would take it, with the diagnostic
`nesting exceeds the parser depth limit (256)`. The limit is one named
constant.

A charge is released when its construct ends, so siblings do not add up. A
postfix chain is the exception: each hop's charge is held until the whole chain
ends, so a chain of 300 hops is refused at its 257th hop. The braces a
construct requires (the body of an `if`, a `match` arm's block) add no charge
of their own. Flat chains charge nothing per element: a binary chain of any
length, a `??` chain, a head's condition chain, the arms of one `if` chain, a
list of statements, a list of top-level items, and the `?` suffixes of a type.

| construct | charge | held until |
|---|---|---|
| syntax.expr.paren | 1 for the `(` | its `)` |
| syntax.expr.tuple | 1 for the `(`, including `()` | its `)` |
| syntax.expr.array | 1 for the `[` | its `]` |
| syntax.expr.repeat | 1 for the `[` | its `]` |
| syntax.expr.map | 1 for the `{` | its `}` |
| syntax.expr.set | 1 for the `{` | its `}` |
| syntax.expr.closure | 1 for the `{` | its `}` |
| syntax.expr.interpolation | 1 per string literal; each segment continues from it | the literal's end |
| syntax.expr.call | 1 per call hop, covering its argument list | the end of the postfix chain |
| syntax.expr.trailing-call | 1 per hop | the end of the postfix chain |
| syntax.expr.member | 1 per hop | the end of the postfix chain |
| syntax.expr.tuple-index | 1 per hop | the end of the postfix chain |
| syntax.expr.optional-member | 1 per hop | the end of the postfix chain |
| syntax.expr.subscript | 1 per hop, covering its arguments | the end of the postfix chain |
| syntax.expr.force | 1 per hop | the end of the postfix chain |
| syntax.expr.cast | 1 per `as` | the end of the cast chain |
| syntax.expr.unary | 1 per operator | its operand's end |
| syntax.expr.deref | 1 per `*` | its operand's end |
| syntax.expr.ref | 1 per `&` or `&var` | its operand's end |
| syntax.expr.move | 1 for `move`, and 1 more for a `*` after it | the end of its place path |
| syntax.expr.try | 1 for `try`, `try?` or `try!` | its operand's end |
| syntax.expr.lends | 1 | its operand's end |
| syntax.borrow.place | 1 for `borrow` or `borrow var` | its operand's end |
| syntax.expr.if | 1 per `if` chain, whatever its number of arms | the chain's end |
| syntax.expr.match | 1 | its `}` |
| syntax.expr.while | 1 | its body's end |
| syntax.expr.while-let | 1 | its body's end |
| syntax.expr.for | 1 | its body's end |
| syntax.borrow.for | 1 | its body's end |
| syntax.expr.try-block | 1 | its `catch` block's end |
| syntax.borrow.block | 1 | its body's end |
| syntax.stmt.guard | 1 | its `else` block's end |
| syntax.decl.payload | 1 for the payload's `(` | its `)` |
| syntax.test.group | 1 | its `}` |
| syntax.type.ref | 1 per `&` or `&var` | its inner type's end |
| syntax.type.slice | 1 | its `]` |
| syntax.type.array | 1 for the `[` | its `]` |
| syntax.type.tuple | 1 for the list, including `()` | its `)` |
| syntax.type.single-tuple | 1 | its `)` |
| syntax.type.paren | 1 | its `)` |
| syntax.type.func | 1 for the parameter list | its return type's end |
| syntax.generic.args | 1 per list | its `>` |
| syntax.generic.params | 1 per list | its `>` |
| syntax.pat.tuple | 1 for the `(` | its `)` |
| syntax.pat.variant | 1 for the payload's `(` | its `)` |
| syntax.const.negate | 1 | its operand's end |
| syntax.const.atom | 1 for a parenthesized constant | its `)` |

A struct field's attribute list takes one level while it is parsed, since its
`@lint` names are a list inside a list element. No table row claims it: no
construct nests inside it.

A speculative generic list (syntax.rule.generic-or-less) charges its level
while its contents are parsed, as a committed one does. A list the limit cuts
short is refused as syntax.rule.depth-limit, never re-read as comparisons, so
the limit decides no reading (SL-424).

## 12. Contexts

A context is a position a construct can stand in. The positions below are
where parsers most often go wrong: each is its own column, and the grammar
generator covers every construct in every context the table allows.

| context | position | restriction |
|---|---|---|
| stmt | a statement in a block body, other than the last | none |
| tail | the last statement of a block or closure body, taken as its value | none |
| clos | a statement in a closure body | none |
| catch | a statement in a `catch` block | none |
| arm | an unbraced match-arm body | a leading `{` opens a block; `,` and `case` end a statement |
| opnd | the operand of a binary or prefix operator, or of `as` | precedence decides the grouping |
| rhs | the right operand of `&&`, `\|\|` or `??` | none; evaluated only when needed |
| arg | a positional call argument | none |
| larg | a labelled call argument, which includes a struct field value and an enum payload | none |
| elem | a collection-literal element: array, tuple, set, map key or value, repeat value | none |
| recv | the expression a postfix hop applies to | only primaries and postfix chains; wider ones need parentheses |
| idx | a subscript argument | none |
| interp | an interpolation segment | parsed on its own; head restrictions do not carry in |
| cond | the condition of `if`, `else if`, `while`, or a boolean `guard`, or one condition of a chain there | head |
| subj | the subject of `if let`, `guard let`, `while let`, `if &var`, `while &var`, `if borrow` or `while borrow` | head |
| scrut | the scrutinee of `match` | head |
| aguard | a match-arm guard, `case p if g` | head |
| iter | the iterable of `for` | head |
| rend | an endpoint of a range written as the iterable of `for` | head |
| bhead | the head of a `borrow` binding | head |
| init | a `let` or `var` initializer | none |
| asgn | the right side of `=` | none |
| crhs | the right side of a compound assignment | none |
| atgt | an assignment target | a place shape only |
| ret | the operand of `return` | none |
| brk | the value of `break` | none |
| lend | the operand of `lend` | none |
| try | the subject of `try`, `try?` or `try!` | a prefix expression |
| dflt | a default parameter value | none |
| sinit | a `static` initializer | a constant |
| alen | an array length, `[T; N]` | a constant |
| rcnt | a repeat count, `[v; N]` | a constant |
| cgen | a value argument in a generic list | the constant grammar of §5.2 |
| raw | an enum case's raw value | a constant |
| aarg | an attribute argument, as in `@align(N)` | a constant |
| sassert | a `static_assert` condition | a constant |
| cap | an entry of a closure's capture list | a capture only |

In a **head** context, the parser does not attach a trailing closure at the
outer level of the expression, because a `{` there begins the construct's body
(§13, syntax.rule.head-restriction). Restrictions nest: a construct inside an
operand of a head expression is still in the head, until a bracket, an
interpolation segment or a nested brace-delimited block, such as a closure body
or the block of a nested `if` or `match`, intervenes (syntax.rule.head-reset).

Each cell says whether the construct in the row may stand in the context of the
column:

| code | meaning |
|---|---|
| Y | allowed |
| N | not allowed: a syntax error, or the tokens parse as something else |
| P | allowed only inside parentheses |
| H | allowed; the head restriction applies |
| C | allowed only through the constant grammar of §5.2 |
| K | parses with the full grammar; the constant evaluator decides whether it is a constant |
| S | parses; a later stage refuses the construct in this position |
| T | allowed as a place: the construct is an assignment target |

| construct | stmt | tail | clos | catch | arm | opnd | rhs | arg | larg | elem | recv | idx | interp | cond | subj | scrut | aguard | iter | rend | bhead | init | asgn | crhs | atgt | ret | brk | lend | try | dflt | sinit | alen | rcnt | cgen | raw | aarg | sassert | cap |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| syntax.expr.literal | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | S | Y | Y | K | K | K | C | K | K | K | N |
| syntax.expr.interpolation | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | S | Y | Y | S | S | S | N | S | S | S | N |
| syntax.expr.source-location | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | S | Y | Y | K | K | K | N | K | K | K | N |
| syntax.expr.name | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | H | H | H | H | H | H | H | Y | Y | Y | T | Y | Y | Y | Y | Y | K | K | K | C | K | K | K | N |
| syntax.expr.implicit-member | S | Y | S | S | Y | Y | Y | Y | Y | Y | S | Y | S | S | S | S | S | S | S | S | Y | Y | S | N | Y | S | S | S | Y | K | S | S | N | S | S | S | N |
| syntax.expr.self | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | T | Y | Y | S | Y | S | S | S | S | N | S | S | S | N |
| syntax.expr.shorthand-param | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | T | Y | Y | S | Y | S | S | S | S | N | S | S | S | N |
| syntax.expr.paren | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | Y | Y | Y | K | K | K | C | K | K | K | N |
| syntax.expr.tuple | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | Y | Y | Y | K | S | S | N | S | S | S | N |
| syntax.expr.array | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | S | Y | Y | K | S | S | N | S | S | S | N |
| syntax.expr.repeat | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | S | Y | Y | K | S | S | N | S | S | S | N |
| syntax.expr.map | Y | Y | Y | Y | P | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | S | Y | Y | S | S | S | N | S | S | S | N |
| syntax.expr.set | Y | Y | Y | Y | P | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | S | Y | Y | S | S | S | N | S | S | S | N |
| syntax.expr.closure | S | Y | S | S | P | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | S | Y | Y | K | S | S | N | S | S | S | N |
| syntax.expr.call | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | H | H | H | H | H | H | H | Y | Y | Y | S | Y | Y | Y | Y | Y | K | K | K | C | K | K | K | N |
| syntax.expr.trailing-call | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | N | N | N | N | N | N | Y | Y | Y | N | Y | Y | S | Y | Y | S | S | S | N | S | S | S | N |
| syntax.expr.member | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | H | H | H | H | H | H | H | Y | Y | Y | T | Y | Y | Y | Y | Y | K | K | K | N | K | K | K | N |
| syntax.expr.tuple-index | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | T | Y | Y | Y | Y | Y | S | S | S | N | S | S | S | N |
| syntax.expr.optional-member | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | H | H | H | H | H | H | H | Y | Y | Y | T | Y | Y | S | Y | Y | S | S | S | N | S | S | S | N |
| syntax.expr.subscript | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | T | Y | Y | Y | Y | Y | S | S | S | N | S | S | S | N |
| syntax.expr.force | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | T | Y | Y | Y | Y | Y | S | S | S | N | S | S | S | N |
| syntax.expr.unary | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | H | H | H | H | H | H | Y | Y | Y | N | Y | Y | S | Y | Y | K | K | K | C | K | K | K | N |
| syntax.expr.deref | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | H | H | H | H | H | H | Y | Y | Y | T | Y | Y | Y | Y | Y | S | S | S | N | S | S | S | N |
| syntax.expr.ref | S | S | S | S | S | Y | S | Y | Y | S | P | S | S | S | S | S | S | S | S | S | S | S | S | N | S | S | S | S | S | S | S | S | N | S | S | S | N |
| syntax.expr.move | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | S | Y | S | S | S | S | N | S | S | S | N |
| syntax.expr.try | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | H | H | H | H | H | H | Y | Y | Y | N | Y | Y | S | Y | Y | S | S | S | N | S | S | S | N |
| syntax.expr.lends | S | S | S | S | S | S | S | S | Y | S | P | S | S | S | S | S | S | S | S | S | S | S | S | N | S | S | S | S | S | S | S | S | N | S | S | S | N |
| syntax.expr.cast | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | H | H | H | H | H | H | Y | Y | Y | N | Y | Y | S | P | Y | K | K | K | N | K | K | K | N |
| syntax.expr.multiplicative | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | H | H | H | H | H | H | Y | Y | Y | N | Y | Y | S | P | Y | K | K | K | C | K | K | K | N |
| syntax.expr.additive | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | H | H | H | H | H | H | Y | Y | Y | N | Y | Y | S | P | Y | K | K | K | C | K | K | K | N |
| syntax.expr.shift | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | H | H | H | H | H | H | Y | Y | Y | N | Y | Y | S | P | Y | K | K | K | N | K | K | K | N |
| syntax.expr.range | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | H | H | H | H | N | H | Y | Y | Y | N | Y | Y | S | P | Y | S | S | S | N | S | S | S | N |
| syntax.expr.range-from | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | N | N | N | N | N | N | N | Y | Y | Y | N | Y | Y | S | P | Y | S | S | S | N | S | S | S | N |
| syntax.expr.range-upto | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | H | H | H | H | N | H | Y | Y | Y | N | Y | Y | S | P | Y | S | S | S | N | S | S | S | N |
| syntax.expr.compare | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | H | H | H | H | P | H | Y | Y | Y | N | Y | Y | S | P | Y | K | K | K | N | K | K | K | N |
| syntax.expr.bitand | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | H | H | H | H | P | H | Y | Y | Y | N | Y | Y | S | P | Y | K | K | K | N | K | K | K | N |
| syntax.expr.bitxor | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | H | H | H | H | P | H | Y | Y | Y | N | Y | Y | S | P | Y | K | K | K | N | K | K | K | N |
| syntax.expr.bitor | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | H | H | H | H | P | H | Y | Y | Y | N | Y | Y | S | P | Y | K | K | K | N | K | K | K | N |
| syntax.expr.and | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | P | H | H | H | P | H | Y | Y | Y | N | Y | Y | S | P | Y | K | K | K | N | K | K | K | N |
| syntax.expr.or | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | P | H | H | H | P | H | Y | Y | Y | N | Y | Y | S | P | Y | K | K | K | N | K | K | K | N |
| syntax.expr.coalesce | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | H | H | H | H | P | H | Y | Y | Y | N | Y | Y | S | P | Y | S | S | S | N | S | S | S | N |
| syntax.expr.if | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | S | Y | Y | S | S | S | N | S | S | S | N |
| syntax.expr.match | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | S | Y | Y | S | S | S | N | S | S | S | N |
| syntax.expr.while | Y | N | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | S | Y | Y | S | S | S | N | S | S | S | N |
| syntax.expr.while-let | Y | N | Y | Y | Y | S | S | S | S | S | S | S | S | S | S | S | S | S | S | S | S | S | S | N | S | S | S | S | S | S | S | S | N | S | S | S | N |
| syntax.expr.for | Y | N | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | S | Y | Y | S | S | S | N | S | S | S | N |
| syntax.borrow.for | Y | N | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | S | Y | Y | S | S | S | N | S | S | S | N |
| syntax.expr.try-block | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | N | Y | Y | S | Y | Y | S | S | S | N | S | S | S | N |
| syntax.borrow.place | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | H | H | H | H | S | H | S | Y | Y | Y | T | Y | Y | S | Y | S | S | S | S | N | S | S | S | N |
| syntax.borrow.block | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | Y | P | Y | Y | Y | Y | Y | S | Y | Y | Y | N | Y | Y | S | Y | S | S | S | S | N | S | S | S | N |
| syntax.expr.optional-binding | N | N | N | N | N | N | N | N | N | N | N | N | N | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.expr.reference-binding | N | N | N | N | N | N | N | N | N | N | N | N | N | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.expr.condition-chain | N | N | N | N | N | N | N | N | N | N | N | N | N | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.borrow.unwrap | N | N | N | N | N | N | N | N | N | N | N | N | N | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.stmt.let | Y | N | Y | Y | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.stmt.destructure | Y | N | Y | Y | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.stmt.assign | Y | N | Y | Y | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.stmt.compound-assign | Y | N | Y | Y | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.stmt.return | Y | N | Y | Y | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.stmt.break | Y | N | Y | Y | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.stmt.continue | Y | N | Y | Y | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.stmt.lend | Y | N | Y | Y | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.stmt.guard | Y | N | Y | Y | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.stmt.guard-condition | Y | N | Y | Y | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.stmt.guard-chain | N | N | N | N | N | N | N | N | N | N | N | N | N | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.decl.static-assert | Y | N | Y | Y | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.stmt.attributed-local | Y | N | Y | Y | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.stmt.optional-assign | Y | N | Y | Y | Y | N | N | N | N | N | N | N | N | N | Y | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| syntax.expr.capture | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | Y |

The `cond` column covers four hosts, and two of its rows hold at some of them
only. A `borrow` block (P) is a condition at every host when parenthesized; bare
at an `if` or `while` head it reads as the unwrap, and at a `guard` head as the
refused binding (syntax.rule.borrow-form). The unwrap, syntax.borrow.unwrap (Y),
and the reference binding, syntax.expr.reference-binding (Y), stand at an `if`,
`else if` or `while` head, and at a `guard` head are refused
(syntax.stmt.refused-guard-borrow, syntax.stmt.refused-guard-reference).
syntax.expr.optional-binding (Y) is the `if` host's, and a chain's at every host;
`guard let` and `while let` are productions of their own. A chain,
syntax.expr.condition-chain (Y), stands at an `if`, `else if` or `while` head, and
at a `guard` head it is syntax.stmt.guard-chain (Y).

## 13. Disambiguation

Where the productions allow more than one reading of the same tokens, or where
a spelling is refused although the productions would allow it, the rule below
decides. The constructs column names the productions a rule governs.

| rule | constructs | resolution | source | status |
|---|---|---|---|---|
| syntax.rule.generic-or-less | syntax.expr.name, syntax.expr.member, syntax.expr.optional-member, syntax.generic.args, syntax.expr.compare, syntax.type.cast-target | After a name or a member in an expression, `<` starts a speculative generic list. It is kept only if it parses and its `>` is followed by `(`, `.`, or, where a trailing closure may attach, `{`. Otherwise the tokens are re-read as comparisons. Once kept, the list ignores line breaks, and an error inside it, such as a trailing comma, is reported rather than re-read. So `f < g > (x)` is the generic call `f<g>(x)`, `show(a < b, c > (d))` calls `a<b, c>(d)`, and `FixedBuf<1 << 4>()` compares, because a shift is not in the constant grammar. Parenthesize a comparison to force it. A `<` after a complete cast target is speculative too, and the parser decides it at the list, never after a later failure. It opens a generic list when two things hold. First, the tokens up to its `>` parse as generic arguments, with a closing `>=` or `>>=` split as in a type. Second, the token after that `>` is one the productions allow after the cast target's type: `?`, another `as`, or any token that can follow a cast expression, such as a binary operator, a closing bracket, `,`, a line break, the end of input, a head's `{`, or `else` or `case`. Otherwise the `<` compares. A list opened this way ignores line breaks, as a committed one does. So `g(x as T<a, b> - c)` casts to `T<a, b>` and subtracts `c`, `for e in xs as Vector<Int> { }` casts, and `let t = x as Map<String,` followed by `Int>` on the next line is one cast. `n as Int < lim` compares the result of the cast, because no `>` closes a list. `let t = (n as Int < lim, m >= 0)` is a tuple of two comparisons, because `=` cannot follow a cast, and `(n as Int < lim, m > 0)` is too, because `0` cannot. In every other type, `<` always opens a generic list. | Layout; SL:architecture §3.2; SL-406 c17; SL-406 c22; SL-406 c23; SL-406 c25 | current |
| syntax.rule.generic-close-split | syntax.generic.args, syntax.generic.params, syntax.type.named | The lexer keeps longest match (syntax.lex.longest-match). Where the first `>` of a `>=` or `>>=` token closes a generic list the parser has committed to, the parser splits the token after that `>`, and splits what remains the same way when it closes an enclosing list: `let v: Vector<Int>= w` closes the list and assigns, and `let m: Map<K, Vector<V>>= w` closes both lists and assigns. `>>` needs no split, because the lexer has no `>>` token. Elsewhere longest match stands, and a warning, never an error, flags the two spellings whose longest-match reading may not be the one meant: `o!= 5`, a comparison written directly after what reads as a postfix `!`, compares where `o! = 5` writes the payload; and `a&-b`, a wrapping operator written where a unary minus could follow `&`, subtracts where `a & -b` is a bitwise and of a negation. The warnings' category name is not part of the grammar. | Appendix B: Operators; SL-400 c6 | lockdown |
| syntax.rule.trailing-closure | syntax.expr.call, syntax.expr.trailing-call, syntax.expr.closure, syntax.expr.implicit-member | A closure literal right after a call's `)`, or right after a name, a member or an implicit member, is a trailing-closure argument when its `{` is on the same line and the position allows one (syntax.rule.head-restriction). A name takes one bare (`run { 10 }`), with or without generic arguments. Only a name, member or implicit-member callee takes a trailing closure, and `.Case` takes one exactly as `Enum.Case` does; `foo() { }` attaches to `foo`, and a general callee such as `foo()(1)` takes none. There is at most one trailing closure. A line break before the `{` ends the call. | Functions; SL-310; SL-73 | current |
| syntax.rule.head-restriction | syntax.expr.head, syntax.expr.if-head, syntax.expr.while, syntax.expr.while-let, syntax.expr.for, syntax.expr.match, syntax.expr.arm-guard, syntax.expr.chain-condition, syntax.stmt.guard, syntax.stmt.binding-subject, syntax.stmt.binding-value, syntax.borrow.binding, syntax.borrow.unwrap, syntax.borrow.for | In a head context (an `if`, `else if` or `while` condition, a binding subject, a `match` scrutinee, a match-arm guard, a `for` iterable, a `borrow` head) no trailing closure attaches at the outer level, because a `{` there begins the construct's body. `if v.any { $0 } { }` is refused; write `if v.any({ $0 }) { }`. Where this rule refuses one reading of a text and another rule refuses another reading, a parser reports this rule: `if v.any { $0 } { }` is also refused as a trailing closure on the `if`, and `borrow let x = f { a } {` as a place borrow, yet each is reported as a head restriction. | Control Flow; SL-2 c24; SL-411 c1 | current |
| syntax.rule.head-reset | syntax.expr.head, syntax.expr.paren, syntax.expr.tuple, syntax.expr.array, syntax.expr.closure, syntax.expr.args, syntax.expr.subscript, syntax.expr.interpolation, syntax.stmt.block, syntax.expr.match-arms | Inside a head, any bracket, an interpolation segment and any brace-delimited block nested in the head start a fresh level where trailing closures attach again. The nested blocks are a closure body, a `match` expression's arms, and the body of an `if`, `else`, `while`, `for`, `try`, `catch` or `borrow` construct. So `if f(v.map { $0 }) { }`, `if (v.any { $0 > 1 }) { }` and `while match mode { case Draining -> queue.any { $0.urgent }, case _ -> false } { step() }` parse. | Control Flow; SL-400 c6; SL-406 c11 | lockdown |
| syntax.rule.interpolation-segment | syntax.expr.interpolation, syntax.expr.interp-segment | Each expression segment of an interpolated string is parsed on its own as `interp-segment`. A blank segment is a format placeholder. Positions are source positions, and the nesting depth continues from the string's. | String; SL:architecture §3.1 | current |
| syntax.rule.static-head | syntax.decl.static, syntax.decl.method, syntax.decl.requirement, syntax.decl.refused-effect-prefix | At a top-level item, `static` followed by a name declares a static, so `static sync: Int = 0` names a static `sync`. In an extension or trait body, `static` must be followed by `func`, and marks a static method. In either place, an effect word after `static` that is followed by `func`, `init`, a visibility, `static` or another effect word begins a refused head (syntax.rule.contextual-words). | Static methods | current |
| syntax.rule.brace | syntax.expr.map, syntax.expr.set, syntax.expr.closure, syntax.stmt.block, syntax.expr.arm-body | Where a block is required, `{` opens a block: every construct body, and an arm body that starts with `{`. Elsewhere a `{` in expression position is decided by what follows it: `{:}` is an empty map; a closure head followed by `in` is a closure, the head being a capture list, closure parameters, or a capture list and then parameters, where each parameter is a name, `&` and a name, or `&var` and a name, with an optional type annotation, as in `{ n: Int in n + 1 }`; otherwise the first element decides. A first element that begins with a statement-only token, one that begins a statement and no expression (`let`, `var`, `return`, `break`, `continue`, `guard`, `lend` or an attribute's `@`), makes a closure, so `{ let x: Int = 1` and a line break and `x }` is one. A first element that is an expression makes a map when a `:` follows it on its line, and a set when a `,` follows it, on its line or after line breaks; anything else after it makes a closure. So `{}`, `{expr}` and a statement body are closures, `{ if a { 1 } else { 2 }: "x" }` is a map, and a map key whose `:` begins the next line is refused, since the brace is then a closure. There is no bare block statement, and an interpolation's braces belong to its string. | Composite Types | current |
| syntax.rule.statement-separator | syntax.stmt.body, syntax.stmt.sep | A statement ends at a line break, a `;`, the enclosing `}` or the end of input. `;` separates two statements on one line and never ends one, so a `;` before a line break, before `}`, at the end of input, doubled, or at the start of a line is refused. | Statement Boundaries; SL-347 | current |
| syntax.rule.juxtaposition | syntax.stmt.body, syntax.expr.closure, syntax.file.list | Two statements on one line with nothing between them are refused at the second statement's first token, so `x = 1 y` is an error. A space is not a separator: `let a = b (c)` is the call `b(c)`. A line break before the `(` ends the statement, so `(c)` on the next line is a statement of its own. | Statement Boundaries; SL-347; SL-406 c11 | current |
| syntax.rule.declaration-separator | syntax.file.list, syntax.decl.trait-members, syntax.decl.extension-members, syntax.decl.extern-funcs | Declarations take a line each. A `;` between two declarations, or two on one line, is refused. | Statement Boundaries; SL-347 | current |
| syntax.rule.operator-continuation | syntax.expr.coalesce, syntax.expr.or, syntax.expr.and, syntax.expr.bitor, syntax.expr.bitxor, syntax.expr.bitand, syntax.expr.compare, syntax.expr.range, syntax.expr.shift, syntax.expr.additive, syntax.expr.multiplicative | A line ending in a binary operator continues onto the next, except a line ending in a range operator, `..` or `..=`: a line break after a range operator ends the range (syntax.rule.range-open-end). Inside `(` and `[`, where line breaks are insignificant (§2.4), a range continues onto the next line like any other operator. A line starting with an operator or a `.` begins a new statement, so a leading `-` is a unary minus and a leading `.name` is an implicit member (syntax.rule.implicit-member). | Layout; design 259 R3; SL-406 c11 | current |
| syntax.rule.implicit-member | syntax.expr.implicit-member, syntax.expr.member, syntax.pat.refused-dot-variant | `.` followed by a name at the start of an operand is an implicit member, and after an operand it is a member hop. A line that starts with `.` does not continue the line before it (syntax.rule.operator-continuation), so `let n = s` followed by `.len()` on the next line is two statements, and the second is an implicit member. A later stage resolves an implicit member only where its position's expected type is determined. One call hop may follow it, its payload (`.Move(x: 1, y: 2)`), and the expected type reaches the implicit member through that call. Any other hop after an implicit member is refused by a later stage, since the member's own position then expects nothing (§12's `recv` cell is S). Its diagnostic spells the qualified form, as in `Direction.North.opposite()`. When one that starts a line fails to resolve, the diagnostic names the chain reading, that a method chain continues onto another line only inside parentheses, beside the `Enum.Case` fixit. In a pattern, `case .North` is refused; a pattern names the case bare, `case North`. | Enums (Algebraic Data Types); SL-400 c7; SL-400 c8 | lockdown |
| syntax.rule.leading-minus | syntax.stmt.body, syntax.expr.unary, syntax.expr.if | A line break after a construct that ends in `}` ends the statement, so `if c { return 1 }` followed by `-1` on the next line is two statements. On one line, `if c { 1 } else { 2 } - 1` is a subtraction whose left operand is the `if`. | Statement Boundaries; design 259 R2 | current |
| syntax.rule.continuation-keywords | syntax.expr.else-if, syntax.expr.else, syntax.expr.catch, syntax.expr.try-block, syntax.stmt.guard | `else` and `catch` may start the line after the `}` they follow, and the construct continues. A body's `{` may start the line after its head. | Control Flow | current |
| syntax.rule.cast-target-question | syntax.type.cast-target, syntax.type.refused-cast-question | A cast target takes at most one `?`. A `??` token or a second `?` directly after it is refused at that token, whatever the spacing: `n as Int? ?? 9`, `n as Int?? 9`, `n as Int ?? 9` and `n as Int? ?` are all errors. Write `(n ?? 9) as Int`. Types nested inside the target, `x as Vector<Int??>`, are unaffected. | Optionals; SL-309 | current |
| syntax.rule.block-tail | syntax.stmt.body, syntax.stmt.expr, syntax.expr.while, syntax.expr.while-let, syntax.expr.for, syntax.borrow.block | A block's last statement is its tail when it is an expression statement. A loop that starts a statement is a statement, never the tail. `if`, `match`, a `try` block and a `borrow` block at the start of a statement are expression statements, so they can be the tail and can continue on their line as an operand: `borrow var it = v[i] { it.hits }` at the end of a body is the body's value, and `borrow let e = m[k] { e.n } + 1` continues on its line. | Statement Boundaries | current |
| syntax.rule.arm-body | syntax.expr.arm-body, syntax.expr.match-arm | An arm body is a block, an expression, or one statement; the statement parser decides, with no keyword list. A body that starts with `{` is a block, so a closure, map or set literal there needs parentheses. A statement arm means what the same statement in braces means. The body starts on the line of its `->`. | Control Flow; SL-59 | current |
| syntax.rule.arm-statement-end | syntax.expr.arm-body, syntax.stmt.return, syntax.stmt.break | In an unbraced arm body, `,` and `case` also end a statement, so `case 0 -> return case _ -> 1` is two arms and `return` has no operand. | Control Flow; SL-59 | current |
| syntax.rule.one-call-node | syntax.expr.call, syntax.expr.argument | `Name(…)` is one call node whether `Name` is a function, a type, an enum case or a value; the tree records the arguments with their labels, and resolution decides. Labelled and positional arguments mix freely, so `f(a: 1, 2)` parses. | Functions; SL:architecture §3.2 | current |
| syntax.rule.flat-else-if | syntax.expr.if, syntax.expr.else-if, syntax.expr.else | An `if` with its `else if` arms and final `else` is one node with an ordered arm list. `else if let` and `else if borrow` arms join the same list. | Control Flow; SL:architecture §3.2; SL-380 | current |
| syntax.rule.flat-chains | syntax.expr.coalesce, syntax.expr.or, syntax.expr.and, syntax.expr.bitor, syntax.expr.bitxor, syntax.expr.bitand, syntax.expr.shift, syntax.expr.additive, syntax.expr.multiplicative, syntax.const.expr, syntax.const.term, syntax.expr.condition-chain, syntax.stmt.guard-chain | A chain of one precedence tier is one node holding its operands and the operator between each pair. The tree's depth follows source nesting, not chain length. | SL:architecture §3.2; SL-380 | current |
| syntax.rule.coalesce-grouping | syntax.expr.coalesce, syntax.stmt.binding-value | A `??` chain is one flat node, and its operands group right to left: `a ?? b ?? 0` means `a ?? (b ?? 0)`, so it works over two optionals. | Optionals; SL-400 c6 | lockdown |
| syntax.rule.compare-chain | syntax.expr.compare, syntax.expr.refused-compare-chain | A comparison takes exactly two operands. A chain such as `a < b < c` or `a == b == c` is refused, with the fixit `a < b && b < c`, so no comparison silently compares a `Bool`. | Ordering (`Comparable`); SL-400 c6 | lockdown |
| syntax.rule.prefix-or-cast | syntax.expr.cast, syntax.expr.unary, syntax.expr.ref, syntax.expr.deref | A prefix operator binds tighter than `as`, following Appendix B: `-x as Int8` is `(-x) as Int8`, and `~b as UInt64` is `(~b) as UInt64`, which complements `b` before widening it. | Appendix B: Operators; SL-400 c6 | lockdown |
| syntax.rule.try-extent | syntax.expr.try, syntax.expr.cast | `try`, `try?` and `try!` sit at the prefix tier and apply to the prefix expression after them, so `try parse_id() as UserId` casts the unwrapped value and `try f() + 1` adds to it. | Error routing at `try`; SL-400 c6 | lockdown |
| syntax.rule.postfix-per-hop | syntax.expr.postfix, syntax.expr.cast | A postfix chain stays nested, one node per hop, and every hop charges one nesting level until the chain ends (§11). | SL:architecture §3.2; SL-380 | current |
| syntax.rule.depth-limit | syntax.expr.postfix, syntax.expr.prefix, syntax.expr.primary, syntax.type.type, syntax.pat.pattern | Nesting deeper than 256 levels is refused at the opener of the 257th, as §11 counts. | Layout; design 259 R4 | current |
| syntax.rule.borrow-form | syntax.borrow.block, syntax.borrow.place, syntax.borrow.unwrap, syntax.borrow.for, syntax.expr.refused-borrow-let-unbound, syntax.stmt.refused-guard-borrow | `borrow` is a keyword, and the tokens after it decide the form. `let` or `var` followed by a binding target, a name or a parenthesized pattern, and then `=` is a binding: a `borrow` block, or at an `if` or `while` head an optional-place unwrap. At a `guard` head such a binding is refused, never read as a `borrow` block condition (syntax.stmt.refused-guard-borrow). `var` followed by anything else is the exclusive place form, and `let` followed by anything else is refused, since `let` introduces a name and there is none (syntax.expr.refused-borrow-let-unbound). Anything else after `borrow` is the shared place form, so `borrow (x)` borrows `(x)` and `borrow $0[0]` an element of a closure's parameter. After `for`, `borrow let` and `borrow var` bind the loop name. No significant line break (§2.4) stands between `borrow` and the token after it, or between `borrow var` and its operand: at a statement's level `borrow` at the end of a line is refused, and inside `(` or `[`, where line breaks are insignificant, the form continues on the next line. | Places (`borrows` and `lend`); SL:borrowing §2 | lockdown |
| syntax.rule.borrow-extent | syntax.borrow.place, syntax.borrow.optional-target | The place form's operand is a postfix expression, whatever its hops, so it binds tighter than `as`, every binary operator and `=`. Where the `borrows` call falls inside the operand is decided by typing, not by the parser. `borrow doc.section_at(x).get("k") ?? ""` coalesces the borrowed read, and `borrow var v[i].x = borrow v[j].x` assigns between two place forms. | Places (`borrows` and `lend`); SL:borrowing §2.2 | lockdown |
| syntax.rule.optional-chain-run | syntax.expr.optional-member, syntax.stmt.optional-assign, syntax.stmt.optional-chain-target | A `?.` hop opens a run that continues over member, optional, call, trailing-closure, `!`, subscript and tuple-index hops. Only the end of the postfix expression closes it, and parentheses end the postfix expression they hold, so `(a?.b)[0]` subscripts the chain's own value and `a?.b[0]` the member `b`; one short-circuit skips the whole run, a `!` or a subscript's key in it included, which the tree holds as one `OptionalChain` node (§1). An assignment whose target ends in an open run is an optional assignment of type `Void?`, `a?.b! = 1` and `a?.b[0] = 1` among them. | Optionals | current |
| syntax.rule.label-or-tuple | syntax.expr.argument, syntax.expr.tuple, syntax.expr.tuple-field, syntax.type.tuple | At the start of a call argument, a name followed by `:` is a label. Inside grouping parentheses, a name followed by `:` begins a named tuple, which labels every element or none. | Composite Types | current |
| syntax.rule.paren-type | syntax.type.func, syntax.type.tuple, syntax.type.single-tuple, syntax.type.paren | In a type, a parenthesized list followed by effect words and `->` is a function type. Otherwise `()` is the empty tuple, a list with a comma or labels is a tuple, `(T,)` is a one-element tuple, and `(T)` groups `T`, so `((Int) -> Int)?` is an optional function. | Composite Types; SL-400 c6 | lockdown |
| syntax.rule.prefix-type-suffix | syntax.type.type, syntax.type.ref, syntax.type.func, syntax.type.slice, syntax.type.suffix | A reference and a function type are not atoms, so a `?` or `??` after `&`, `&var` or a function type's `->` belongs to the type that follows: `&T?` is `Ref(Optional(T))`, and `(A) -> B?` is a function returning an optional. A slice is one atom, and `[T]` alone is not a type, so `&[T]?` is `Optional(Slice(T))`. Parentheses make a suffix apply to a whole function type, as in `((A) -> B)?`. A later stage, the reader of a `borrows` return type, reads `&T?` and `&[T]?` there as the conditional lend. | Optionals; Reference passing | current |
| syntax.rule.generic-arg-value | syntax.generic.arg, syntax.const.expr, syntax.const.layout-query | A generic argument that starts with an integer, `-`, `sizeof` or `alignof` is a value. One that parses as a type and is then followed by `+ - * / %` is re-read as a value, so `Ring<N + 1>` works. Otherwise it is a type, and a path such as `N`, `E.A` or `Int8.max` is decided against the parameter it fills. `sizeof` and `alignof` are written bare, `Ring<sizeof<UInt64>()>`. A shift cannot appear, because `<` and `>` delimit the list; name a `static` instead. | Generics | current |
| syntax.rule.deref-or-multiply | syntax.expr.deref, syntax.expr.multiplicative | `*` before an operand is a dereference, and `*` between operands is a multiplication, so `a * *p` multiplies by the pointee. | Prefix `*` — the pointer place, spelled | current |
| syntax.rule.tuple-index-dot | syntax.expr.tuple-index, syntax.expr.member | A tuple index never takes a following `.` as a decimal point, so `t.0.1` is two hops and `t.0.name` a member of element 0. | Composite Types | current |
| syntax.rule.name-pattern | syntax.pat.name, syntax.pat.wildcard, syntax.pat.variant | `_` is the wildcard. Any other lone name is a name pattern, and resolution decides whether it names a payload-free variant or binds. A name followed by `(` is a variant pattern. | Enums (Algebraic Data Types) | current |
| syntax.rule.contextual-words | syntax.decl.field-visibility, syntax.decl.type-alias, syntax.decl.assoc-type, syntax.generic.param, syntax.type.any, syntax.expr.lends, syntax.decl.static-assert, syntax.decl.effects, syntax.decl.constexpr, syntax.decl.blocking-effect, syntax.decl.refused-effect-prefix, syntax.decl.refused-const, syntax.stmt.refused-local-const | A contextual word is recognized only in its position and by one token of lookahead: `private` before a field name, `type` followed by a name at a declaration head, `const` followed by a name in a generic list, `any` followed by a name in a type, `lends` followed by `self` or a name, `static_assert` followed by `(`, the effect words (`consumes`, `constexpr`, `blocking`, `sync`, `escaping`, `sendable`) after a parameter list, and `safe` after an extern function's parameter list. In a declaration head outside an `extern` block, `const`, `consumes`, `constexpr`, `blocking` and `sync` are recognized when the token after the word is `func`, `init`, a visibility, `static` or another effect word, and only to be refused (syntax.decl.refused-effect-prefix); inside one, `blocking` before `func` is the extern's own (syntax.decl.extern-func), and `safe` or `unsafe` before `func` is recognized only to be refused (syntax.decl.refused-extern-prefix). At a top-level item's head or a statement's, `const` followed by a name is recognized only to be refused (syntax.decl.refused-const, syntax.stmt.refused-local-const). Elsewhere each is an identifier. | Appendix A: Keywords | current |
| syntax.rule.effect-slot | syntax.decl.effects, syntax.decl.constexpr, syntax.decl.blocking-effect, syntax.decl.borrows-effect, syntax.decl.borrows-root, syntax.type.func-effects, syntax.decl.refused-effect-prefix, syntax.decl.init-requirement | Effect words appear in one order, each at most once: `consumes unsafe sync borrows` after a declaration's parameters, with `constexpr` or `blocking` in `sync`'s place, and `unsafe sync escaping sendable borrows` in a function type. Another order is refused naming the canonical one. `sendable` after a declaration's parameters is refused, naming the function type, since a named function captures nothing and its value is `sendable` already. `consumes` is legal only on a method with a `&var self` receiver, and `borrows` is not legal on `init` or on an init requirement. The pairs `consumes borrows`, `constexpr sync`, `unsafe constexpr`, `constexpr borrows`, `blocking sync` and `constexpr blocking` parse, written in the order `constexpr blocking sync`; a later stage refuses each. An effect word in a declaration head, before `func` or `init`, is refused with a fixit that moves it into the slot (syntax.decl.refused-effect-prefix). | Spelling; Consuming method receivers (`consumes`); Blocking functions; SL:architecture §3.10; SL-782 | lockdown |
| syntax.rule.subscript-declaration | syntax.decl.method-name, syntax.decl.setitem-name | A method named `[]` with a `borrows` effect is a place accessor; without one it is a getitem. A method named `[]=` is a setitem, and its last parameter is the value. | Places (`borrows` and `lend`); SL:borrowing §5 | lockdown |
| syntax.rule.subscript-arguments | syntax.expr.subscript, syntax.expr.multi-subscript | A subscript with one unlabelled argument is a single subscript; one with a label or a second argument follows the call-argument rules, so `m[r, c]`, `m[(r, c)]` and `m[k, default: 0]` are three different forms. `default:` is an ordinary label here. | Composite Types; SL:borrowing §5.3 | lockdown |
| syntax.rule.range-open-end | syntax.expr.range-from, syntax.expr.range-upto, syntax.expr.range | A range's upper bound is omitted, as in `buf[4..]` and `buf[..]`, only when the token after `..` is `]`, `)`, `,`, `;`, a line break, `}` or the end of input. A line break after `..` or `..=` always ends the range, as an exception to syntax.rule.operator-continuation: `let v = a..` followed by another line is an open range and then a new statement, and a line ending in `..=` is an error, since `..=` takes an upper bound. Inside `(` and `[` the line break is insignificant (§2.4), so there `a..` at a line end takes the next line's operand as its upper bound. | Composite Types; SL:borrowing §6; SL-406 c11 | lockdown |
| syntax.rule.move-place | syntax.expr.move, syntax.expr.move-hop | `move` takes a place path and stops at the first token that is not a field, tuple-index or subscript hop, so `move x.f()` does not call `f`. | Move-Only Types | current |
| syntax.rule.assignment-target | syntax.stmt.assign, syntax.stmt.compound-assign, syntax.stmt.assign-target, syntax.stmt.compound-target | The target is parsed as an expression, then checked against the place shapes. `a = b = c` and `(a, b) = t` are refused, and `self` is not a compound-assignment target. | Reference passing | current |
| syntax.rule.attribute-position | syntax.attr.attribute, syntax.attr.synthesize-shared, syntax.decl.item, syntax.stmt.attributed-local, syntax.decl.extension-member, syntax.decl.requirement, syntax.decl.field | `@export` and `@section` go on a top-level `func` or `static`, `@weak` on a top-level `func` beside `@export` (the typechecker refuses it alone, `export.weak-alone`), `@align` on a `static` or a local `let` or `var` that binds one name, `@synthesize` on an extension, a struct or an enum, `@synthesize(shared)` on a method, and `@inline(always)` or `@inline(never)`, one of the two, on a top-level `func`, on a method or an `init` of an extension (after any `@synthesize(shared)`), and on a trait requirement that has a default body. `@lint` stands on every declaration item (a `func`, `static`, `extension`, `struct`, `enum`, `trait`, type alias), on an extension's method or `init`, on a trait requirement with or without a body, on a struct field, and on a local `let` or `var`, and any number of `@lint` attributes may stand together. A field takes no other attribute. Any other attribute elsewhere, an unknown name, a repeat, or the wrong argument shape is refused, and so is `@lint` on an enum case, an import or a whole file. | Attributes (design 58); Lint categories | current |
| syntax.rule.enum-heritage | syntax.decl.enum, syntax.decl.raw-backing | After an enum's `:` the list holds types and paths with no marker between a backing and a conformance. Its first entry is the raw backing unless it names a trait, and every later entry is a conformance, so `enum E: UInt8, Hashable` is a `UInt8` backing and one conformance, `enum E: Hashable` has no backing, and `enum E: Float` is a backing that a later stage refuses as one. The first entry is the only one that may be a type other than a path. | Raw-backed enums; SL-1326 | current |
| syntax.rule.lint-name | syntax.attr.lint-name, syntax.test.rule-name | The words and separators of a lint name touch, with no space or line break between them, so `redundant-visibility` is one name and `redundant - visibility` is refused. The same holds for a test clause's rule name (`type.mismatch`). A name is a category, a group or `all` (Lint categories), or in a test clause a rule's stable name. | Lint categories; SL-1292 | lockdown |
| syntax.rule.receiver-and-static | syntax.decl.param, syntax.decl.method, syntax.decl.requirement, syntax.decl.init-requirement | A receiver may only be a method's first parameter. A method or requirement without a receiver is declared `static`, and one declared `static` has no receiver. An `init`, an init requirement's included, takes no receiver and is never `static`. | Static methods | current |
| syntax.rule.extern-abi | syntax.decl.extern-block | The ABI string is `"C"`. | C FFI | current |
| syntax.rule.extern-effect | syntax.decl.extern-func, syntax.decl.extern-effect, syntax.decl.refused-extern-prefix | An extern function's effect slot follows its parameter list and holds at most one word, `safe` or `unsafe`. An extern with neither is unsafe. `blocking` stays before `func`: `blocking func f(…) safe -> T`. The slot takes no `sync`, which a non-`blocking` extern is by its declaration, and no second word. `safe` or `unsafe` before `func` is refused with a fix-it that moves it after the parameters. | Safe externs; SL-1312 | current |
| syntax.rule.module-inline | syntax.decl.refused-module | `module name` followed by `{`, on its line or the next, is the inline form, and its body is skipped unread. | Module Declaration | current |
| syntax.rule.try-block | syntax.expr.try-block, syntax.expr.try | `try` directly followed by `{` is a try block, never a `try` applied to a closure. | Block Try-Catch | current |
| syntax.rule.infinite-loop | syntax.expr.while, syntax.expr.refused-brace-condition | A `{` right after `while` begins the infinite loop's body, never a condition, so a condition that starts with a closure, map or set literal is the refused form syntax.expr.refused-brace-condition. A token on the line after the loop's `}` is refused at that token, wherever the loop stands, when the refused form, reading on through it, reaches a body: `while { check() }() { step() }` is refused at its `(`, `while { a } { }` at its second `{`, and `while { a }.x { }`, `while { a }[0] { }` and `while { a } + b { }` at the `.`, the `[` and the `+`. Write `while ({ check() }()) { step() }`. A loop after which the refused form reaches no body is an operand as before, as in `let n = while { break 1 } + 2`. A line break after the `}` ends the loop, so `while { a }` followed by a line break and `{ }` is the loop and then a closure statement. | Control Flow; SL-440 | current |
| syntax.rule.test-form | syntax.test.item, syntax.test.case, syntax.test.group, syntax.test.declaration | After `@test`, a string makes a case, `{` makes a group, and anything else makes the declaration that follows test-only. `refuses:`, `panics:` and `warns:` go only on a case. After `warns:`, `none` alone is the none form, never a category's name. A group holds declarations and cases, never statements. `@test` items stand at top level or in a group, never in an ordinary extension. On a declaration, `@test` comes before its other attributes, and a later stage refuses a combination that means nothing. | Attributes (design 58); SL:testing §2 | lockdown |
| syntax.rule.refusal-body | syntax.test.case, syntax.test.refusal-unit | A refusal case's body is one REFUSAL_TEXT token (syntax.lex.refusal-text), and a normal build reads nothing in it. In a test build its text is lexed and parsed as a unit of its own, and its errors belong to the case. | Attributes (design 58); SL:testing §5; SL-614 | lockdown |
| syntax.rule.borrows-root | syntax.decl.borrows-effect, syntax.decl.borrows-sync, syntax.decl.borrows-root, syntax.decl.root-path | Inside `borrows(`, a lone `sync` is the window effect and never a root, so `borrows(sync)` keeps its meaning. With a root, `sync` comes first and a comma follows: `borrows(sync, ROOT)`. A static named `sync` cannot be a root. The root form stands where `borrows` stands, so the effect order is unchanged. A function type takes no root, so `(Int) borrows(X) -> T` is refused. | Lending a static; SL-1156 | pending |
| syntax.rule.requirement-borrows | syntax.decl.requirement, syntax.decl.borrows-effect | A trait requirement may be `borrows` or `borrows(sync)`. It may not be `consumes`. | Traits; SL:borrowing §5.4 | lockdown |
| syntax.rule.reference-position | syntax.expr.ref | `&x` and `&var x` stand only as a call argument, or as the operand of a cast to a pointer type. | Reference passing | current |
| syntax.rule.chain-assignment | syntax.expr.condition-chain, syntax.stmt.guard-chain, syntax.stmt.binding-subject | A chained assignment tested at a head, `let _ = a?.b = v`, is the last condition of its chain. A `&&` after its value could go on the value or start the next condition, and the two write different things, so it is refused at the `&&`: `if let _ = s?.on = (a && b) { … }` assigns the whole value, and `if let _ = s?.on = a { if b { … } }` tests `b` after the write. A `\|\|` there is refused by syntax.expr.refused-chain-operator. A `while` head takes no chained assignment, so one in its chain is refused at its `=`. | Condition chains; SL-1358 | lockdown |
| syntax.rule.discard-binding | syntax.stmt.let, syntax.stmt.refused-var-discard, syntax.pat.var-binding, syntax.pat.borrow-binding, syntax.expr.optional-binding, syntax.expr.while-let, syntax.stmt.guard, syntax.borrow.binding, syntax.borrow.unwrap, syntax.expr.reference-binding, syntax.pat.reference-binding, syntax.expr.for, syntax.borrow.for | `let _ = e` discards the value, and `_` is the wildcard pattern. No `var` binding is named `_`: `_` binds nothing, so there is nothing to mutate, and in a `match` on a borrowed place a `var` binding may take an exclusive borrow for a name that does not exist. The rule refuses `var _` wherever a `var` binding stands: a payload's `var _`, `&var _` and `borrow var _` (write `_`), `if var _`, `else if var _`, `while var _` and `guard var _` (write `let _`), `if &var _`, `while &var _`, `if borrow var _` and `while borrow var _` (write `let _`), a `borrow` block's `var _` binding (write `let _`, so `borrow let _` for the first), and `for var _`, `for &var _` and `for borrow var _` (write `for _ in`). The statement `var _ = e` matches the refused form, never a binding, so its refusal is named by syntax.stmt.refused-var-discard; every other position is refused by this rule's name. | Variables and Mutability; SL-980 | current |
| syntax.rule.try-route-case | syntax.expr.try-route | The routing clause names an enum and a case, so its path has at least two segments: `try(as ConfigError.Alloc)`. | Error routing at `try` | current |
| syntax.rule.import-names | syntax.decl.import-symbols, syntax.decl.import-symbol | One selective import binds each local name once, so `import m.{a, b as a}` is refused. | Imports | current |
| syntax.rule.import-effect-only | syntax.decl.import, syntax.decl.import-target, syntax.decl.import-symbol | `as _` stands on a whole-module import that is not a `public import`: `import m as _` keeps the module in the program and binds no name. `_` is then no alias, so `import m as _` is the effect-only form and never a qualifier named `_`. `import m.{a as _}` and `public import m as _` are refused, since `_` binds nothing there to take or to re-export. `import m.* as _` is no import form. | Imports; SL-1329 | current |
| syntax.rule.interpolation-whole | syntax.expr.interp-segment | An interpolation segment must be exactly one expression: `"{a b}"` and `"{1F600}"` are refused, not read as their first token. | String | current |

## 14. Not in the grammar

These forms appear in the spec as planned or illustrative, were removed
earlier, or are refused by construction, and no production accepts them:

- `loop`: the infinite loop is `while { }` (design 55).
- `const` declarations (`const NAME: T = …`): planned. Macros, `@derive` and
  compile-time reflection: not part of the language, since `@synthesize` is
  the code generation. Compile-time evaluation is the effect word `constexpr`
  (syntax.decl.constexpr), and `const func` is refused
  (syntax.decl.refused-effect-prefix).
- `where` clauses: not part of the language, since every bound is written in
  the `<…>`. Generic type aliases (`type H<T> = …`) and computed properties:
  planned.
- A `subscript { get set borrow }` block: deferred; the three subscript roles
  are separate methods.
- The operators `**`, `=>` and `::`: planned or superseded.
- `async` and `await`: never.
- `unsafe { }` blocks and a line-level `unsafe` marker: removed (§10).
- Two struct fields or enum cases on one line with nothing between them, as in
  `struct P { x: Int y: Int }`. A field or case list is separated by a comma or
  a line break (syntax.decl.list-sep), so the second field is a syntax error.
- Or-patterns and struct destructuring patterns. Qualified variant patterns
  (`case Color.Red`), dotted variant patterns (`case .North`) and named tuple
  patterns are refused with a diagnostic (§10).
- Parameter labels distinct from parameter names, and labels in function types.
- Declarations inside a function body, and bare block statements.
- Character literals, exponent floats, and block comments.

## 15. Spec text to update

The spec's text differs from this grammar in the passages below, or does not
yet show a spelling the grammar has. Until the spec is updated, this document's
spelling holds. The spec still:

- says that a match arm's bare body is an expression, where it may also be one
  statement (syntax.rule.arm-body);
- teaches `x as Int? ?? y`, which is refused (syntax.rule.cast-target-question);
- describes a consuming `self` "declared without `&`", where the receiver is
  `&var self`;
- gives the slot order as `consumes unsafe sync` without `constexpr` in
  `sync`'s place (syntax.rule.effect-slot);
- shows enum values only as `Enum.Case`, and does not describe implicit members:
  `.Case` and `.Case(…)` where the expected type is determined, and never in a
  pattern (syntax.expr.implicit-member, syntax.rule.implicit-member). Its `.Less`
  in "Ordering (`Comparable`)" and its `clock_get(type: .Monotonic)` in
  Appendix A are valid as written;
- does not say, under "Re-export", that an `export` declaration is refused in
  favour of `public import` (syntax.decl.refused-export);
- does not give the one-element tuple type's spelling, `(T,)`, or say that `(T)`
  in a type groups (syntax.rule.paren-type);
- does not give the one-element tuple pattern's spelling, `(p,)`, or say that
  `(p)` in a pattern is refused (syntax.pat.tuple, syntax.pat.refused-paren);
- does not show the `case None` pattern or the boolean
  `guard cond else { … }`, and does not say that identifiers are ASCII only
  (syntax.pat.none, syntax.stmt.guard-condition, syntax.lex.ascii-identifier).
