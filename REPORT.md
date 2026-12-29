# CodeOK — A Simple Code Syntax Checker

**Project report** (markdown version; the full report is `CodeOK_Report.docx`)

| Name | Roll number |
|---|---|
| Muhammad Maroof-Sohail | F2022-734 |
| Usman Hassan | F2022-003 |
| Sarmad Ejaz | F2022-010 |

## Abstract

CodeOK checks programs written in a small C-like language ("MiniC"),
following the compiler phase sequence taught in this course: a lexer
converts source text into tokens; a recursive-descent parser checks
the token stream against an explicit grammar and builds an abstract
syntax tree (AST); a semantic analyzer maintains a scoped symbol
table and checks declarations, types, argument counts, and return
types; and a generator emits three-address code (TAC) as intermediate
representation. Errors are reported with line, column, source line,
and what was expected; panic-mode recovery reports several errors per
run. Implemented in dependency-free Python; verified with four sample
programs and 41 unit tests, all passing. A web UI (`python3 server.py`,
http://127.0.0.1:8000) provides an editor with syntax highlighting,
auto-check, inline error markers, and tabs for problems, tokens, AST,
symbols, and TAC.

## Pipeline

```
source ──► Lexer ──► Parser ──► Semantic analysis ──► TAC generation
           tokens    AST        symbol table          three-address code
           lexical   syntax     semantic errors       (intermediate code)
           errors    errors
```

Semantic analysis runs only on lexically/syntactically clean programs;
TAC is generated only when there are no errors at all — like a real
compiler.

## Phases

1. **Lexer** — keywords, identifiers, numbers, strings/chars with
   escapes, operators (longest match: `==` before `=`), punctuation;
   skips comments and `#include` lines. Lexical errors: unterminated
   string/comment, illegal character, invalid number (`12abc`).
   `--tokens` prints the token table.
2. **Parser** — recursive descent, one method per EBNF grammar rule,
   precedence-climbing expressions, builds the AST (`--ast`).
   Supports functions/prototypes, declarations, arrays with
   initializer lists, `if/else`, `while`, `for`, `return`,
   `break/continue`, calls, indexing. Panic-mode recovery.
3. **Semantic analysis** — scoped symbol table (global → function →
   block/for scopes, shadowing allowed). Checks undeclared
   variables/functions, redeclaration, invalid assignment targets,
   type compatibility (numeric interconvert; strings don't), argument
   counts/types, array indexing, return types. Built-ins: `printf`,
   `scanf`, `puts`, `putchar`, `getchar`. `--symbols` prints the table.
4. **Three-address code** — temporaries `t1, t2, ...`, labels
   `L1, L2, ...`, `ifFalse/goto` control flow, `param`/`call`,
   indexed loads/stores. `--tac` prints it; `--all` shows every phase.

## Testing

Four samples (`valid.c`, `invalid.c` — 4 syntax errors,
`lexical_errors.c`, `semantic_errors.c` — 5 semantic errors) plus 31
unit tests (`python3 -m unittest discover -s tests -v`), all passing:
lexer, parser/recovery, semantics/symbol table, AST, and TAC.

## Limitations

No optimization or machine-code generation (TAC is the final output);
simple type system; no structs/pointers/`switch`/`do-while`;
functions must be declared before use (prototypes supported);
`&&`/`||` emitted as plain TAC operations without short-circuit jumps.

## References

- Aho, Lam, Sethi, Ullman — *Compilers: Principles, Techniques, and
  Tools* (Dragon Book).
- Cooper & Torczon — *Engineering a Compiler*.
- Alex Aiken, Stanford CS143 lecture videos/slides; Ghassan Shobaki
  (California State University) Compiler Construction lectures.
  See `COURSE_ALIGNMENT.md` for links and the topic mapping.
