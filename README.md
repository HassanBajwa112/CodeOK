# CodeOK — A Simple Code Syntax Checker

**Group**

| Name | Roll number |
|---|---|
| Muhammad Maroof-Sohail | F2022-734 |
| Usman Hassan | F2022-003 |
| Sarmad Ejaz | F2022-010 |

CodeOK checks programs written in a small C-like language ("MiniC").
It follows the front-end phase sequence of a compiler, as taught in
the Compiler Construction course (Dragon Book / *Engineering a
Compiler* / Stanford CS143):

```
source ──► Lexer ──► Parser ──► Semantic analysis ──► TAC generation
           tokens    AST        symbol table          three-address code
           lexical   syntax     semantic errors       (intermediate code)
           errors    errors
```

1. **Lexer** — characters to tokens (keywords, identifiers, numbers,
   strings, operators, punctuation); skips comments and `#include`
   lines; reports lexical errors: unterminated strings/comments,
   illegal characters, invalid numbers like `12abc`.
2. **Parser** — recursive descent over an explicit EBNF grammar;
   builds an **abstract syntax tree (AST)**; reports syntax errors
   with line/column, the source line, a caret, and what was expected.
   Panic-mode recovery reports several errors in one run.
3. **Semantic analysis** — scoped **symbol table**; checks undeclared
   variables/functions, redeclaration, invalid assignment targets,
   simple type compatibility, argument counts, array indexing, and
   return types. Runs only when the program is syntactically clean.
4. **Three-address code (TAC)** — intermediate code with temporaries
   (`t1, t2, ...`) and labels (`L1, L2, ...`) for expressions, calls,
   arrays, `if/else`, `while`, `for`, `break/continue`, and `return`.
   Generated only when there are no errors.

## Web UI

```bash
python3 server.py            # then open http://127.0.0.1:8000
```

A browser editor backed by the same pipeline: syntax highlighting,
line numbers with error gutter markers, auto-check as you type
(debounced), click a problem to jump to its line, phase indicator
(lexer → parser → semantic → TAC), and tabs for Problems, Tokens,
AST, Symbols, and TAC. Sample picker, light/dark theme, download
`.c`, copy TAC, `Ctrl+Enter` to check. Standard library only —
`server.py` is a single file with the UI embedded.

### Deploying to Vercel

The repo is Vercel-ready: `vercel.json` rewrites `/`, `/style.css`,
and `/app.js` to the `api/ui.py` serverless function, and
`/api/check` + `/api/samples` are Python serverless functions
wrapping the same pipeline. Import the GitHub repo in Vercel with
framework preset **Other**, root directory `./`, and no build
command. (Without `api/` + `vercel.json`, Vercel finds no
`index.html` and serves a 404 — `server.py` alone is a local
server, not a Vercel entry point.)

Design references: [Compiler Explorer](https://gcc.godbolt.org)
(auto-compile on edit, source↔output highlighting), VS Code / Error
Lens (inline diagnostics, gutter markers, problems panel, status
bar), and Programiz (editor + output tabs, prominent run button).

## How to run (CLI)

Requires Python 3.8+; no third-party libraries.

```bash
python3 codeok.py samples/valid.c              # valid program -> OK, exit 0
python3 codeok.py samples/invalid.c            # 4 syntax errors, exit 1
python3 codeok.py samples/lexical_errors.c     # lexical errors
python3 codeok.py samples/semantic_errors.c    # 5 semantic errors
python3 codeok.py samples/valid.c --tokens     # token table
python3 codeok.py samples/valid.c --ast        # abstract syntax tree
python3 codeok.py samples/valid.c --symbols    # symbol table
python3 codeok.py samples/valid.c --tac        # three-address code
python3 codeok.py samples/valid.c --all        # all of the above
python3 codeok.py samples/invalid.c --json     # machine-readable report
python3 codeok.py --demo --all                 # built-in demo, all phases
```

## Example: three-address code

```
$ python3 codeok.py --demo --tac
...
Three-address code:
  add:
      t1 = a + b
      return t1
  main:
      param 2
      param 3
      t2 = call add, 2
      total = t2
      t3 = total > 0
      ifFalse t3 goto L1
      ...
```

## Project structure

```
CodeOK/
├── codeok.py                  # lexer + parser/AST + semantics + TAC + CLI
├── server.py                  # web UI server (single file, stdlib only)
├── api/                       # Vercel serverless functions (ui/check/samples)
├── vercel.json                # Vercel rewrites for the UI assets
├── samples/
│   ├── valid.c                # correct program (factorial, loops, arrays)
│   ├── invalid.c              # 4 deliberate syntax errors
│   ├── lexical_errors.c       # deliberate lexical errors
│   └── semantic_errors.c      # 5 deliberate semantic errors
├── tests/
│   ├── test_codeok.py         # pipeline unit tests
│   ├── test_webui.py          # web UI / API tests
│   └── test_vercel.py         # Vercel entry-point tests (41 tests total)
├── CodeOK_Report.docx         # project report (Word)
├── CodeOK_Presentation.pptx   # presentation with speaker notes
├── COURSE_ALIGNMENT.md        # mapping to course topics/resources
├── REPORT.md                  # project report (markdown version)
└── README.md
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

41 tests cover tokenization, lexical errors, syntax errors and
recovery, semantic checks (undeclared/redeclared names, type mismatch,
argument counts, shadowing, assignment targets, return types), the
symbol table, AST structure, TAC generation, and the web UI/API. All 41 pass.

## Grammar (EBNF)

```
program     := (function | declaration ';')*
function    := type IDENT '(' params? ')' (block | ';')
declaration := type declarator (',' declarator)*
declarator  := IDENT ('[' expr? ']')? ('=' expr)?
statement   := block | ifStmt | whileStmt | forStmt | returnStmt
             | 'break' ';' | 'continue' ';' | declaration ';'
             | expr ';' | ';'
ifStmt      := 'if' '(' expr ')' statement ('else' statement)?
whileStmt   := 'while' '(' expr ')' statement
forStmt     := 'for' '(' (declaration | expr)? ';' expr? ';' expr? ')' statement
expr        := assignment
assignment  := logicOr (('='|'+='|'-='|'*='|'/='|'%=') assignment)?
logicOr     := logicAnd ('||' logicAnd)*
logicAnd    := equality ('&&' equality)*
equality    := relational (('=='|'!=') relational)*
relational  := additive (('<'|'>'|'<='|'>=') additive)*
additive    := term (('+'|'-') term)*
term        := unary (('*'|'/'|'%') unary)*
unary       := ('!'|'-'|'+'|'++'|'--') unary | postfix
postfix     := primary ( '(' args? ')' | '[' expr ']' | '++' | '--' )*
primary     := NUMBER | STRING | CHAR | 'true' | 'false' | IDENT | '(' expr ')'
```

## Scope and limitations

CodeOK implements the compiler **front end plus intermediate code**:
lexical, syntax, and semantic analysis, then three-address code. It
does not optimize or generate machine code. Type checking is simple
(numeric types interconvert; strings do not), `&&`/`||` are emitted as
plain TAC operations without short-circuit jumps, and structs,
pointers, `switch`, and `do-while` are not in the MiniC grammar.
Functions must be declared before use (prototypes are supported);
`printf`/`scanf`/`puts`/`putchar`/`getchar` are built in.
