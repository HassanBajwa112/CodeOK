# CodeOK — Alignment with the Compiler Construction Course

Group: Muhammad Maroof-Sohail (F2022-734), Usman Hassan (F2022-003),
Sarmad Ejaz (F2022-010).

## Course resources

- Ghassan Shobaki (California State University) — lecture videos:
  https://youtube.com/playlist?list=PL6KMWPQP_DM97Hh0PYNgJord-sANFTI3i
- Alex Aiken (Stanford University, CS143) — lecture videos:
  https://youtube.com/playlist?list=PLEAYkSg4uSQ3yc_zf_f1GOxl5CZo0LVBb
- Alex Aiken (Stanford CS143) — lecture slides:
  http://web.stanford.edu/class/cs143/
- Textbook 1: *Compilers: Principles, Techniques, and Tools* (Dragon Book)
  — Aho, Lam, Sethi, Ullman.
- Textbook 2: *Engineering a Compiler* — Cooper & Torczon.

## How CodeOK maps to the course

| Course topic (compiler phase) | Where it is taught | In CodeOK |
|---|---|---|
| Lexical analysis: tokens, patterns, scanners | Dragon Book ch. 3; *Engineering a Compiler* ch. 2; Aiken/Shobaki early lectures | `Lexer` class: keywords, identifiers, numbers, strings, operators; comments and `#include` skipped; lexical errors reported |
| Regular expressions / finite automata (theory behind scanners) | Dragon Book ch. 3; Aiken lectures on finite automata | Applied in hand-written form: longest-match operator scanning (`==` before `=`), identifier/number recognition |
| Syntax analysis: context-free grammars, derivations | Dragon Book ch. 4; *Engineering a Compiler* ch. 3 | Explicit EBNF grammar for MiniC (README / report ch. 6) |
| Top-down parsing: recursive descent, operator precedence & associativity | Dragon Book ch. 4; Aiken lectures on recursive descent | `Parser` class: one method per grammar rule, precedence-climbing expression levels |
| Error detection & recovery in parsing | Dragon Book ch. 4 (error recovery strategies) | Panic-mode recovery: synchronize to the next statement boundary, report multiple errors per run |
| Symbol tables & semantic analysis | Dragon Book ch. 2/6; *Engineering a Compiler* ch. 4–5 | `SemanticAnalyzer`: scoped symbol table, undeclared/redeclared checks, type compatibility, argument counts, return types (`--symbols`) |
| Intermediate representation (AST / three-address code) | Dragon Book ch. 6; *Engineering a Compiler* ch. 5 | Parser builds an AST (`--ast`); `TACGenerator` emits three-address code with temporaries and labels (`--tac`) |
| Code generation & optimization | Dragon Book ch. 8–9; *Engineering a Compiler* ch. 7+ | Out of scope for a syntax checker. |

## Verdict

CodeOK implements the front end of the compiler pipeline taught in this
course — lexical analysis, syntax analysis (with AST construction),
and semantic analysis with a scoped symbol table — and continues into
intermediate code generation (three-address code). That is the phase
sequence of the Dragon Book, *Engineering a Compiler*, and the
Shobaki/Aiken lectures, stopping before optimization and machine-code
generation, which are out of scope for a syntax checker.

Remaining gaps versus the full course: optimization and target code
generation; richer type checking; grammar features such as structs,
pointers, `switch`, and `do-while`.
