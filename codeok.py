#!/usr/bin/env python3
"""
CodeOK - A Simple Code Syntax Checker (with semantic analysis + IR)
====================================================================

Group:
    Muhammad Maroof-Sohail  F2022-734
    Usman Hassan            F2022-003
    Sarmad Ejaz             F2022-010

CodeOK checks programs written in a small C-like language ("MiniC").
It is built the way the front end of a real compiler is, following the
phase sequence of the Compiler Construction course (Dragon Book /
Engineering a Compiler / Stanford CS143):

    source --> Lexer --> Parser --> Semantic analysis --> TAC generation
               tokens    AST        symbol table          three-address
               lexical   syntax     semantic errors       code (IR)
               errors    errors

1. Lexer: characters -> tokens; reports lexical errors (unterminated
   string/comment, illegal character, invalid number).
2. Parser: recursive descent over an explicit EBNF grammar; builds an
   abstract syntax tree (AST) and reports syntax errors with
   line/column, recovering after each error (panic mode) so one
   mistake does not hide the rest.
3. Semantic analysis: scoped symbol table; checks undeclared
   variables/functions, redeclaration, assignment targets, simple
   type compatibility, function argument counts, and return types.
   Runs only when the program is lexically and syntactically clean,
   like a real compiler.
4. Intermediate code: three-address code (TAC) with temporaries
   (t1, t2, ...) and labels (L1, L2, ...) for expressions, calls,
   arrays, if/else, while, for, break/continue, and return.
   Generated only when there are no errors of any kind.

Usage:
    python3 codeok.py samples/valid.c
    python3 codeok.py samples/invalid.c
    python3 codeok.py samples/semantic_errors.c
    python3 codeok.py samples/valid.c --tokens    # token table
    python3 codeok.py samples/valid.c --ast       # abstract syntax tree
    python3 codeok.py samples/valid.c --symbols   # symbol table
    python3 codeok.py samples/valid.c --tac       # three-address code
    python3 codeok.py samples/valid.c --all       # everything above
    python3 codeok.py --demo                      # built-in demo program

Exit code: 0 = no errors, 1 = errors found, 2 = file/usage problem.
No third-party libraries are required (Python 3.8+).
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field

# --------------------------------------------------------------------------
# Shared types
# --------------------------------------------------------------------------


@dataclass
class CodeError:
    """One lexical, syntax, or semantic error, located in the source."""

    line: int
    column: int
    message: str
    kind: str = "Syntax"  # "Lexical", "Syntax", or "Semantic"

    def format(self, source_lines: list[str]) -> str:
        header = (f"  [{self.kind} error] line {self.line}, "
                  f"column {self.column}: {self.message}")
        if 1 <= self.line <= len(source_lines):
            text = source_lines[self.line - 1].rstrip("\n")
            caret = " " * (self.column - 1) + "^"
            return f"{header}\n      {text}\n      {caret}"
        return header

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "line": self.line,
            "column": self.column,
            "message": self.message,
        }


@dataclass
class Token:
    type: str  # KEYWORD, IDENT, NUMBER, STRING, CHAR, OP, PUNCT, EOF
    value: str
    line: int
    column: int

    def describe(self) -> str:
        if self.type == "EOF":
            return "end of file"
        return f"'{self.value}'"


@dataclass
class Node:
    """One AST node. `kind` names the construct, `value` carries a name
    or operator, `children` are sub-nodes, `extra` holds attributes
    such as a declared type."""

    kind: str
    value: str = ""
    children: list = field(default_factory=list)
    line: int = 0
    column: int = 0
    extra: dict = field(default_factory=dict)

    def label(self) -> str:
        text = self.kind
        if self.value:
            text += f": {self.value}"
        if "type" in self.extra:
            text += f"  ({self.extra['type']})"
        return text


def format_ast(node: Node, prefix: str = "", is_last: bool = True,
               is_root: bool = True) -> list[str]:
    """Render the AST as an indented tree."""
    if is_root:
        lines = [node.label()]
        child_prefix = ""
    else:
        branch = "└── " if is_last else "├── "
        lines = [prefix + branch + node.label()]
        child_prefix = prefix + ("    " if is_last else "│   ")
    for i, child in enumerate(node.children):
        lines += format_ast(child, child_prefix,
                            is_last=(i == len(node.children) - 1),
                            is_root=False)
    return lines


# --------------------------------------------------------------------------
# Phase 1: Lexer (lexical analysis)
# --------------------------------------------------------------------------

KEYWORDS = {
    "int", "float", "double", "char", "void", "bool",
    "if", "else", "while", "for", "return", "break", "continue",
    "true", "false",
}

TYPE_KEYWORDS = {"int", "float", "double", "char", "void", "bool"}

# Longest operators first so e.g. '==' wins over '='.
OPERATORS = [
    "==", "!=", "<=", ">=", "&&", "||", "++", "--",
    "+=", "-=", "*=", "/=", "%=",
    "+", "-", "*", "/", "%", "=", "<", ">", "!",
]
PUNCTUATION = set("(){}[];,.")


class Lexer:
    """Scans source text character by character and produces tokens."""

    def __init__(self, source: str):
        self.source = source
        self.pos = 0
        self.line = 1
        self.column = 1
        self.tokens: list[Token] = []
        self.errors: list[CodeError] = []

    def _peek(self, offset: int = 0) -> str:
        i = self.pos + offset
        return self.source[i] if i < len(self.source) else ""

    def _advance(self) -> str:
        ch = self._peek()
        if ch:
            self.pos += 1
            if ch == "\n":
                self.line += 1
                self.column = 1
            else:
                self.column += 1
        return ch

    def _error(self, message: str, line: int, column: int) -> None:
        self.errors.append(CodeError(line, column, message, kind="Lexical"))

    def tokenize(self) -> tuple[list[Token], list[CodeError]]:
        while self.pos < len(self.source):
            ch = self._peek()

            if ch in " \t\r\n":
                self._advance()
                continue

            # Preprocessor line, e.g. #include <stdio.h> -- skipped.
            if ch == "#":
                while self._peek() and self._peek() != "\n":
                    self._advance()
                continue

            if ch == "/" and self._peek(1) == "/":
                while self._peek() and self._peek() != "\n":
                    self._advance()
                continue
            if ch == "/" and self._peek(1) == "*":
                self._block_comment()
                continue

            if ch.isalpha() or ch == "_":
                self._word()
                continue

            if ch.isdigit():
                self._number()
                continue

            if ch == '"':
                self._quoted('"', "STRING", "string")
                continue

            if ch == "'":
                self._quoted("'", "CHAR", "character literal")
                continue

            if self._operator():
                continue

            if ch in PUNCTUATION:
                line, column = self.line, self.column
                self._advance()
                self.tokens.append(Token("PUNCT", ch, line, column))
                continue

            self._error(f"illegal character '{ch}'", self.line, self.column)
            self._advance()

        self.tokens.append(Token("EOF", "", self.line, self.column))
        return self.tokens, self.errors

    def _block_comment(self) -> None:
        start_line, start_column = self.line, self.column
        self._advance()  # /
        self._advance()  # *
        while self.pos < len(self.source):
            if self._peek() == "*" and self._peek(1) == "/":
                self._advance()
                self._advance()
                return
            self._advance()
        self._error("unterminated block comment (missing '*/')",
                    start_line, start_column)

    def _word(self) -> None:
        line, column = self.line, self.column
        start = self.pos
        while self._peek().isalnum() or self._peek() == "_":
            self._advance()
        word = self.source[start:self.pos]
        kind = "KEYWORD" if word in KEYWORDS else "IDENT"
        self.tokens.append(Token(kind, word, line, column))

    def _number(self) -> None:
        line, column = self.line, self.column
        start = self.pos
        seen_dot = False
        while True:
            ch = self._peek()
            if ch.isdigit():
                self._advance()
            elif ch == "." and not seen_dot and self._peek(1).isdigit():
                seen_dot = True
                self._advance()
            else:
                break
        if self._peek().isalpha() or self._peek() == "_":
            while self._peek().isalnum() or self._peek() == "_":
                self._advance()
            bad = self.source[start:self.pos]
            self._error(f"invalid number '{bad}'", line, column)
            self.tokens.append(Token("NUMBER", bad, line, column))
            return
        self.tokens.append(
            Token("NUMBER", self.source[start:self.pos], line, column))

    def _quoted(self, quote: str, kind: str, label: str) -> None:
        line, column = self.line, self.column
        start = self.pos
        self._advance()  # opening quote
        while True:
            ch = self._peek()
            if ch == "" or ch == "\n":
                self._error(f"unterminated {label} (missing closing {quote})",
                            line, column)
                break
            if ch == "\\":  # escape sequence, e.g. \n or \"
                self._advance()
                if self._peek():
                    self._advance()
                continue
            self._advance()
            if ch == quote:
                break
        self.tokens.append(
            Token(kind, self.source[start:self.pos], line, column))

    def _operator(self) -> bool:
        for op in OPERATORS:
            if self.source.startswith(op, self.pos):
                line, column = self.line, self.column
                for _ in op:
                    self._advance()
                self.tokens.append(Token("OP", op, line, column))
                return True
        return False


# --------------------------------------------------------------------------
# Phase 2: Parser (syntax analysis, recursive descent, builds the AST)
#
# Grammar (EBNF):
#   program     := (function | declaration ';')*
#   function    := type IDENT '(' params? ')' (block | ';')
#   declaration := type declarator (',' declarator)*
#   declarator  := IDENT ('[' expr? ']')? ('=' expr)?
#   statement   := block | ifStmt | whileStmt | forStmt | returnStmt
#                | 'break' ';' | 'continue' ';' | declaration ';'
#                | expr ';' | ';'
#   ifStmt      := 'if' '(' expr ')' statement ('else' statement)?
#   whileStmt   := 'while' '(' expr ')' statement
#   forStmt     := 'for' '(' (declaration | expr)? ';' expr? ';' expr? ')'
#                  statement
#   returnStmt  := 'return' expr? ';'
#   expr        := assignment
#   assignment  := logicOr (('='|'+='|'-='|'*='|'/='|'%=') assignment)?
#   logicOr     := logicAnd ('||' logicAnd)*
#   logicAnd    := equality ('&&' equality)*
#   equality    := relational (('=='|'!=') relational)*
#   relational  := additive (('<'|'>'|'<='|'>=') additive)*
#   additive    := term (('+'|'-') term)*
#   term        := unary (('*'|'/'|'%') unary)*
#   unary       := ('!'|'-'|'+'|'++'|'--') unary | postfix
#   postfix     := primary ( '(' args? ')' | '[' expr ']' | '++' | '--' )*
#   primary     := NUMBER | STRING | CHAR | 'true' | 'false'
#                | IDENT | '(' expr ')'
# --------------------------------------------------------------------------


class ParseError(Exception):
    def __init__(self, error: CodeError):
        super().__init__(error.message)
        self.error = error


@dataclass
class Parser:
    tokens: list[Token]
    pos: int = 0
    errors: list[CodeError] = field(default_factory=list)
    loop_depth: int = 0

    @property
    def current(self) -> Token:
        return self.tokens[self.pos]

    def _at(self, value: str) -> bool:
        return self.current.value == value and self.current.type != "EOF"

    def _advance(self) -> Token:
        tok = self.current
        if tok.type != "EOF":
            self.pos += 1
        return tok

    def _match(self, value: str) -> bool:
        if self._at(value):
            self._advance()
            return True
        return False

    def _expect(self, value: str, context: str = "") -> Token:
        if self._at(value):
            return self._advance()
        where = f" {context}" if context else ""
        raise ParseError(CodeError(
            self.current.line, self.current.column,
            f"expected '{value}'{where} but found {self.current.describe()}"))

    def _expect_ident(self, context: str) -> Token:
        if self.current.type == "IDENT":
            return self._advance()
        raise ParseError(CodeError(
            self.current.line, self.current.column,
            f"expected an identifier {context} but found "
            f"{self.current.describe()}"))

    def _synchronize(self) -> None:
        """Panic-mode recovery: skip to the next statement boundary.

        Stop after the next ';' at the same nesting level, or just
        before a '}' that closes the current block. Braces opened while
        skipping are matched so a broken if/while body is skipped as a
        whole instead of cascading into spurious errors.
        """
        depth = 0
        while self.current.type != "EOF":
            value = self.current.value
            if value == "{":
                depth += 1
            elif value == "}":
                if depth == 0:
                    return
                depth -= 1
                self._advance()
                if depth == 0:
                    return
                continue
            elif value == ";" and depth == 0:
                self._advance()
                return
            self._advance()

    # -- entry point -------------------------------------------------------
    def parse_program(self) -> tuple[Node, list[CodeError]]:
        program = Node("Program", line=1, column=1)
        while self.current.type != "EOF":
            try:
                program.children.append(self._external_declaration())
            except ParseError as exc:
                self.errors.append(exc.error)
                before = self.pos
                self._synchronize()
                if self.pos == before:  # guarantee progress
                    self._advance()
        return program, self.errors

    def _external_declaration(self) -> Node:
        if self.current.value not in TYPE_KEYWORDS:
            raise ParseError(CodeError(
                self.current.line, self.current.column,
                f"expected a type (int, float, char, void, ...) but found "
                f"{self.current.describe()}"))
        type_tok = self._advance()
        name = self._expect_ident("after the type")

        if self._at("("):  # function definition or prototype
            self._advance()
            params = self._parameter_list()
            self._expect(")", "after the parameter list")
            func = Node("FunctionDef", name.value, params,
                        name.line, name.column,
                        {"type": type_tok.value, "prototype": False})
            if self._match(";"):
                func.extra["prototype"] = True
                return func
            func.children.append(self._block())
            return func

        # Global variable declaration: name already consumed.
        decl = Node("VarDecl", "", [self._declarator_rest(name)],
                    type_tok.line, type_tok.column, {"type": type_tok.value})
        while self._match(","):
            decl.children.append(
                self._declarator_rest(
                    self._expect_ident("after ',' in declaration")))
        self._expect(";", "at the end of the declaration")
        return decl

    def _parameter_list(self) -> list[Node]:
        params: list[Node] = []
        if self._at(")"):
            return params
        if self._at("void") and self.tokens[self.pos + 1].value == ")":
            self._advance()
            return params
        while True:
            if self.current.value not in TYPE_KEYWORDS:
                raise ParseError(CodeError(
                    self.current.line, self.current.column,
                    f"expected a parameter type but found "
                    f"{self.current.describe()}"))
            type_tok = self._advance()
            name = ""
            line, column = type_tok.line, type_tok.column
            if self.current.type == "IDENT":
                name_tok = self._advance()
                name, line, column = name_tok.value, name_tok.line, name_tok.column
            is_array = False
            if self._match("["):
                self._expect("]", "after '[' in parameter")
                is_array = True
            params.append(Node("Param", name, [], line, column,
                               {"type": type_tok.value, "is_array": is_array}))
            if not self._match(","):
                return params

    def _declaration(self) -> Node:
        """Local declaration, without the trailing ';' (caller adds it)."""
        type_tok = self._advance()  # type
        decl = Node("VarDecl", "",
                    [self._declarator_rest(
                        self._expect_ident("after the type in declaration"))],
                    type_tok.line, type_tok.column, {"type": type_tok.value})
        while self._match(","):
            decl.children.append(
                self._declarator_rest(
                    self._expect_ident("after ',' in declaration")))
        return decl

    def _declarator_rest(self, name: Token) -> Node:
        node = Node("Declarator", name.value, [], name.line, name.column,
                    {"is_array": False})
        if self._match("["):  # array declarator
            node.extra["is_array"] = True
            if not self._at("]"):
                node.children.append(Node("ArraySize", "",
                                          [self._expression()],
                                          name.line, name.column))
            self._expect("]", "after the array size")
        if self._match("="):
            if self._match("{"):  # initializer list {1, 2, 3}
                init_list = Node("InitList", "", [], name.line, name.column)
                if not self._at("}"):
                    init_list.children.append(self._expression())
                    while self._match(","):
                        init_list.children.append(self._expression())
                self._expect("}", "after the initializer list")
                node.children.append(Node("Init", "", [init_list],
                                          name.line, name.column))
            else:
                node.children.append(Node("Init", "", [self._expression()],
                                          name.line, name.column))
        return node

    # -- statements --------------------------------------------------------
    def _block(self) -> Node:
        open_tok = self._expect("{", "to start a block")
        block = Node("Block", "", [], open_tok.line, open_tok.column)
        while not self._at("}") and self.current.type != "EOF":
            try:
                block.children.append(self._statement())
            except ParseError as exc:
                self.errors.append(exc.error)
                before = self.pos
                self._synchronize()
                if self.pos == before and not self._at("}"):
                    self._advance()
        self._expect("}", "to close the block")
        return block

    def _statement(self) -> Node:
        tok = self.current

        if self._at("{"):
            return self._block()
        if tok.value == "if":
            self._advance()
            self._expect("(", "after 'if'")
            cond = self._expression()
            self._expect(")", "after the if condition")
            node = Node("If", "", [cond, self._statement()],
                        tok.line, tok.column)
            if self._match("else"):
                node.children.append(self._statement())
            return node
        if tok.value == "else":
            raise ParseError(CodeError(
                tok.line, tok.column, "'else' without a matching 'if'"))
        if tok.value == "while":
            self._advance()
            self._expect("(", "after 'while'")
            cond = self._expression()
            self._expect(")", "after the while condition")
            self.loop_depth += 1
            try:
                body = self._statement()
            finally:
                self.loop_depth -= 1
            return Node("While", "", [cond, body], tok.line, tok.column)
        if tok.value == "for":
            return self._for_statement()
        if tok.value == "return":
            self._advance()
            node = Node("Return", "", [], tok.line, tok.column)
            if not self._at(";"):
                node.children.append(self._expression())
            self._expect(";", "after the return statement")
            return node
        if tok.value in ("break", "continue"):
            if self.loop_depth == 0:
                raise ParseError(CodeError(
                    tok.line, tok.column,
                    f"'{tok.value}' used outside a loop"))
            self._advance()
            self._expect(";", f"after '{tok.value}'")
            return Node(tok.value.capitalize(), "", [], tok.line, tok.column)
        if tok.value in TYPE_KEYWORDS:
            decl = self._declaration()
            self._expect(";", "at the end of the declaration")
            return decl
        if self._match(";"):
            return Node("Empty", "", [], tok.line, tok.column)
        expr = self._expression()
        self._expect(";", "at the end of the statement")
        return Node("ExprStmt", "", [expr], expr.line, expr.column)

    def _for_statement(self) -> Node:
        tok = self._advance()  # for
        self._expect("(", "after 'for'")
        if self.current.value in TYPE_KEYWORDS:
            init = self._declaration()
        elif not self._at(";"):
            init = self._expression()
        else:
            init = Node("Empty", "", [], tok.line, tok.column)
        self._expect(";", "after the for-loop initializer")
        cond = (Node("Empty", "", [], tok.line, tok.column)
                if self._at(";") else self._expression())
        self._expect(";", "after the for-loop condition")
        update = (Node("Empty", "", [], tok.line, tok.column)
                  if self._at(")") else self._expression())
        self._expect(")", "after the for-loop header")
        self.loop_depth += 1
        try:
            body = self._statement()
        finally:
            self.loop_depth -= 1
        return Node("For", "", [init, cond, update, body],
                    tok.line, tok.column)

    # -- expressions (precedence climbing) ---------------------------------
    def _expression(self) -> Node:
        return self._assignment()

    def _assignment(self) -> Node:
        left = self._logic_or()
        if self.current.value in ("=", "+=", "-=", "*=", "/=", "%="):
            op = self._advance()
            right = self._assignment()  # right-associative
            return Node("Assign", op.value, [left, right],
                        op.line, op.column)
        return left

    def _binary_level(self, operand, operators: tuple[str, ...]) -> Node:
        left = operand()
        while self.current.value in operators and self.current.type == "OP":
            op = self._advance()
            right = operand()
            left = Node("Binary", op.value, [left, right],
                        op.line, op.column)
        return left

    def _logic_or(self) -> Node:
        return self._binary_level(self._logic_and, ("||",))

    def _logic_and(self) -> Node:
        return self._binary_level(self._equality, ("&&",))

    def _equality(self) -> Node:
        return self._binary_level(self._relational, ("==", "!="))

    def _relational(self) -> Node:
        return self._binary_level(self._additive, ("<", ">", "<=", ">="))

    def _additive(self) -> Node:
        return self._binary_level(self._term, ("+", "-"))

    def _term(self) -> Node:
        return self._binary_level(self._unary, ("*", "/", "%"))

    def _unary(self) -> Node:
        if self.current.value in ("!", "-", "+", "++", "--"):
            op = self._advance()
            return Node("Unary", op.value, [self._unary()],
                        op.line, op.column)
        return self._postfix()

    def _postfix(self) -> Node:
        node = self._primary()
        while True:
            if self._match("("):  # function call
                args: list[Node] = []
                if not self._at(")"):
                    args.append(self._expression())
                    while self._match(","):
                        args.append(self._expression())
                self._expect(")", "after the function arguments")
                name = node.value if node.kind == "Var" else ""
                node = Node("Call", name, args, node.line, node.column,
                            {"base_kind": node.kind})
            elif self._match("["):  # array indexing
                index = self._expression()
                self._expect("]", "after the array index")
                node = Node("Index", "", [node, index],
                            node.line, node.column)
            elif self.current.value in ("++", "--"):
                op = self._advance()
                node = Node("Unary", "post" + op.value, [node],
                            op.line, op.column)
            else:
                return node

    def _primary(self) -> Node:
        tok = self.current
        if tok.type == "NUMBER":
            self._advance()
            return Node("Number", tok.value, [], tok.line, tok.column)
        if tok.type == "STRING":
            self._advance()
            return Node("String", tok.value, [], tok.line, tok.column)
        if tok.type == "CHAR":
            self._advance()
            return Node("Char", tok.value, [], tok.line, tok.column)
        if tok.type == "IDENT":
            self._advance()
            return Node("Var", tok.value, [], tok.line, tok.column)
        if tok.value in ("true", "false"):
            self._advance()
            return Node("Bool", tok.value, [], tok.line, tok.column)
        if self._match("("):
            node = self._expression()
            self._expect(")", "after the parenthesized expression")
            return node
        raise ParseError(CodeError(
            tok.line, tok.column,
            f"expected an expression but found {tok.describe()}"))


# --------------------------------------------------------------------------
# Phase 3: Semantic analysis (scoped symbol table + type checking)
# --------------------------------------------------------------------------

NUMERIC_TYPES = {"int", "float", "double", "char", "bool"}

# Library functions MiniC programs may call without declaring them.
BUILTIN_FUNCTIONS = {
    "printf": "int", "scanf": "int", "puts": "int",
    "putchar": "int", "getchar": "int",
}


@dataclass
class Symbol:
    name: str
    type: str
    kind: str  # "variable", "array", "parameter", "function"
    scope: str
    line: int
    params: list = field(default_factory=list)  # parameter types (functions)
    variadic: bool = False
    defined: bool = True

    def to_dict(self) -> dict:
        return {"name": self.name, "type": self.type, "kind": self.kind,
                "scope": self.scope, "line": self.line}


class SemanticAnalyzer:
    """Walks the AST with a stack of scopes (the symbol table).

    Checks: undeclared variable/function, redeclaration in the same
    scope, invalid assignment target, simple type compatibility
    (numeric types interconvert; strings do not), function argument
    counts, array indexing, and return-type agreement.
    """

    def __init__(self):
        self.errors: list[CodeError] = []
        self.symbols: list[Symbol] = []       # every declaration, in order
        self.scopes: list[dict[str, Symbol]] = []
        self.scope_names: list[str] = []
        self.current_function: str = ""
        self.current_return_type: str = "void"
        self.block_counter = 0

    # -- symbol table plumbing ---------------------------------------------
    def _push_scope(self, name: str) -> None:
        self.scopes.append({})
        self.scope_names.append(name)

    def _pop_scope(self) -> None:
        self.scopes.pop()
        self.scope_names.pop()

    def _declare(self, symbol: Symbol, node: Node,
                 record: bool = True) -> Symbol | None:
        current = self.scopes[-1]
        existing = current.get(symbol.name)
        if existing is not None:
            # A prototype followed by a definition is fine.
            if (existing.kind == symbol.kind == "function"
                    and not existing.defined and symbol.defined):
                existing.defined = True
                existing.line = symbol.line
                return existing
            self._error(node, f"redeclaration of '{symbol.name}' "
                              f"(first declared on line {existing.line})")
            return None
        current[symbol.name] = symbol
        if record:
            self.symbols.append(symbol)
        return symbol

    def _lookup(self, name: str) -> Symbol | None:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def _error(self, node: Node, message: str) -> None:
        self.errors.append(CodeError(node.line, node.column, message,
                                     kind="Semantic"))

    # -- entry point ---------------------------------------------------------
    def analyze(self, program: Node) -> tuple[list[CodeError], list[Symbol]]:
        self._push_scope("global")
        for name, ret in BUILTIN_FUNCTIONS.items():
            self._declare(Symbol(name, ret, "function", "global", 0,
                                 variadic=True), program, record=False)
        for child in program.children:
            if child.kind == "FunctionDef":
                self._function(child)
            elif child.kind == "VarDecl":
                self._var_decl(child)
        self._pop_scope()
        return self.errors, self.symbols

    def _function(self, node: Node) -> None:
        params = [c for c in node.children if c.kind == "Param"]
        body = next((c for c in node.children if c.kind == "Block"), None)
        self._declare(Symbol(node.value, node.extra["type"], "function",
                             "global", node.line,
                             params=[p.extra["type"] for p in params],
                             defined=body is not None), node)
        if body is None:  # prototype only
            return
        self._push_scope(node.value)
        for param in params:
            if param.value:
                kind = "array" if param.extra["is_array"] else "parameter"
                self._declare(Symbol(param.value, param.extra["type"], kind,
                                     node.value, param.line), param)
        prev_func, prev_ret = self.current_function, self.current_return_type
        self.current_function = node.value
        self.current_return_type = node.extra["type"]
        for stmt in body.children:
            self._statement(stmt)
        self.current_function, self.current_return_type = prev_func, prev_ret
        self._pop_scope()

    def _var_decl(self, node: Node) -> None:
        decl_type = node.extra["type"]
        for declarator in node.children:
            for child in declarator.children:
                if child.kind == "ArraySize":
                    size_type = self._infer(child.children[0])
                    if size_type not in NUMERIC_TYPES | {"unknown"}:
                        self._error(child, "array size must be a number")
                elif child.kind == "Init":
                    init = child.children[0]
                    if init.kind == "InitList":
                        for element in init.children:
                            elem_type = self._infer(element)
                            self._check_assignable(declarator, decl_type,
                                                   elem_type)
                    else:
                        init_type = self._infer(init)
                        # char name[] = "text" is allowed.
                        if not (declarator.extra["is_array"]
                                and decl_type == "char"
                                and init_type == "string"):
                            self._check_assignable(declarator, decl_type,
                                                   init_type)
            kind = "array" if declarator.extra["is_array"] else "variable"
            self._declare(Symbol(declarator.value, decl_type, kind,
                                 self.scope_names[-1], declarator.line),
                          declarator)

    def _check_assignable(self, node: Node, target: str, source: str) -> None:
        if "unknown" in (target, source) or target == source:
            return
        if target in NUMERIC_TYPES and source in NUMERIC_TYPES:
            return
        self._error(node, f"type mismatch: cannot assign {source} "
                          f"to {target}")

    # -- statements ----------------------------------------------------------
    def _statement(self, node: Node) -> None:
        kind = node.kind
        if kind == "Block":
            self.block_counter += 1
            self._push_scope(f"{self.current_function}:block"
                             f"{self.block_counter}")
            for stmt in node.children:
                self._statement(stmt)
            self._pop_scope()
        elif kind == "VarDecl":
            self._var_decl(node)
        elif kind == "If":
            self._check_condition(node.children[0])
            self._statement(node.children[1])
            if len(node.children) > 2:
                self._statement(node.children[2])
        elif kind == "While":
            self._check_condition(node.children[0])
            self._statement(node.children[1])
        elif kind == "For":
            self.block_counter += 1
            self._push_scope(f"{self.current_function}:for"
                             f"{self.block_counter}")
            init, cond, update, body = node.children
            if init.kind == "VarDecl":
                self._var_decl(init)
            elif init.kind != "Empty":
                self._infer(init)
            if cond.kind != "Empty":
                self._check_condition(cond)
            if update.kind != "Empty":
                self._infer(update)
            self._statement(body)
            self._pop_scope()
        elif kind == "Return":
            if node.children:
                ret_type = self._infer(node.children[0])
                if self.current_return_type == "void":
                    self._error(node, f"void function "
                                      f"'{self.current_function}' "
                                      f"should not return a value")
                else:
                    self._check_assignable(node, self.current_return_type,
                                           ret_type)
            elif self.current_return_type != "void":
                self._error(node, f"function '{self.current_function}' "
                                  f"must return a value of type "
                                  f"{self.current_return_type}")
        elif kind == "ExprStmt":
            self._infer(node.children[0])
        # Break / Continue / Empty need no semantic check here.

    def _check_condition(self, node: Node) -> None:
        cond_type = self._infer(node)
        if cond_type not in NUMERIC_TYPES | {"unknown"}:
            self._error(node, f"condition must be a number, "
                              f"not {cond_type}")

    # -- expressions: infer type, reporting errors on the way ----------------
    def _infer(self, node: Node) -> str:
        kind = node.kind
        if kind == "Number":
            return "float" if "." in node.value else "int"
        if kind == "String":
            return "string"
        if kind == "Char":
            return "char"
        if kind == "Bool":
            return "bool"
        if kind == "Var":
            symbol = self._lookup(node.value)
            if symbol is None:
                self._error(node, f"use of undeclared variable "
                                  f"'{node.value}'")
                return "unknown"
            if symbol.kind == "function":
                self._error(node, f"function '{node.value}' used as a value")
                return "unknown"
            return symbol.type
        if kind == "Index":
            base, index = node.children
            index_type = self._infer(index)
            if index_type not in NUMERIC_TYPES | {"unknown"}:
                self._error(index, "array index must be a number")
            if base.kind == "Var":
                symbol = self._lookup(base.value)
                if symbol is None:
                    self._error(base, f"use of undeclared variable "
                                      f"'{base.value}'")
                    return "unknown"
                if symbol.kind != "array":
                    self._error(base, f"'{base.value}' is not an array")
                    return "unknown"
                return symbol.type
            self._infer(base)
            return "unknown"
        if kind == "Call":
            return self._call(node)
        if kind == "Assign":
            return self._assign(node)
        if kind == "Binary":
            left = self._infer(node.children[0])
            right = self._infer(node.children[1])
            for operand_type in (left, right):
                if operand_type not in NUMERIC_TYPES | {"unknown"}:
                    self._error(node, f"operator '{node.value}' cannot be "
                                      f"applied to {operand_type}")
                    break
            if node.value in ("==", "!=", "<", ">", "<=", ">=",
                              "&&", "||"):
                return "bool"
            if "double" in (left, right):
                return "double"
            if "float" in (left, right):
                return "float"
            return "int"
        if kind == "Unary":
            operand = node.children[0]
            operand_type = self._infer(operand)
            if node.value in ("++", "--", "post++", "post--"):
                if operand.kind not in ("Var", "Index"):
                    self._error(node, f"operand of '{node.value}' must be "
                                      f"a variable")
                return operand_type
            if operand_type not in NUMERIC_TYPES | {"unknown"}:
                self._error(node, f"operator '{node.value}' cannot be "
                                  f"applied to {operand_type}")
            return "bool" if node.value == "!" else operand_type
        return "unknown"

    def _call(self, node: Node) -> str:
        arg_types = [self._infer(arg) for arg in node.children]
        if not node.value:
            self._error(node, "called object is not a function")
            return "unknown"
        symbol = self._lookup(node.value)
        if symbol is None:
            self._error(node, f"call to undeclared function '{node.value}'")
            return "unknown"
        if symbol.kind != "function":
            self._error(node, f"'{node.value}' is not a function")
            return "unknown"
        if not symbol.variadic and len(arg_types) != len(symbol.params):
            self._error(node, f"function '{node.value}' expects "
                              f"{len(symbol.params)} argument(s) but "
                              f"{len(arg_types)} given")
        else:
            for arg, arg_type, param_type in zip(
                    node.children, arg_types, symbol.params):
                self._check_assignable(arg, param_type, arg_type)
        return symbol.type

    def _assign(self, node: Node) -> str:
        target, value = node.children
        value_type = self._infer(value)
        if target.kind == "Var":
            symbol = self._lookup(target.value)
            if symbol is None:
                self._error(target, f"assignment to undeclared variable "
                                    f"'{target.value}'")
                return "unknown"
            if symbol.kind == "array":
                self._error(target, f"cannot assign to array "
                                    f"'{target.value}' as a whole")
                return "unknown"
            if symbol.kind == "function":
                self._error(target, f"cannot assign to function "
                                    f"'{target.value}'")
                return "unknown"
            self._check_assignable(node, symbol.type, value_type)
            return symbol.type
        if target.kind == "Index":
            elem_type = self._infer(target)
            self._check_assignable(node, elem_type, value_type)
            return elem_type
        self._error(node, "invalid assignment target "
                          "(left side must be a variable)")
        return "unknown"


# --------------------------------------------------------------------------
# Phase 4: Intermediate code generation (three-address code)
# --------------------------------------------------------------------------


class TACGenerator:
    """Generates three-address code from the AST.

    Temporaries t1, t2, ... hold intermediate results; labels
    L1, L2, ... mark jump targets. && and || are emitted as plain
    binary operations (no short-circuit jumps) to keep the IR simple.
    """

    def __init__(self):
        self.lines: list[str] = []
        self.temp_count = 0
        self.label_count = 0
        self.loop_stack: list[tuple[str, str]] = []  # (break, continue)

    def _temp(self) -> str:
        self.temp_count += 1
        return f"t{self.temp_count}"

    def _label(self) -> str:
        self.label_count += 1
        return f"L{self.label_count}"

    def _emit(self, text: str) -> None:
        self.lines.append("    " + text)

    def _emit_label(self, label: str) -> None:
        self.lines.append(label + ":")

    def generate(self, program: Node) -> list[str]:
        globals_ = [c for c in program.children if c.kind == "VarDecl"]
        if globals_:
            self._emit_label("global")
            for decl in globals_:
                self._var_decl(decl)
        for child in program.children:
            if child.kind == "FunctionDef" and not child.extra["prototype"]:
                self._emit_label(child.value)
                body = next(c for c in child.children if c.kind == "Block")
                for stmt in body.children:
                    self._statement(stmt)
        return self.lines

    # -- statements ----------------------------------------------------------
    def _var_decl(self, node: Node) -> None:
        for declarator in node.children:
            for child in declarator.children:
                if child.kind != "Init":
                    continue
                init = child.children[0]
                if init.kind == "InitList":
                    for i, element in enumerate(init.children):
                        place = self._expr(element)
                        self._emit(f"{declarator.value}[{i}] = {place}")
                elif init.kind == "String" and declarator.extra["is_array"]:
                    self._emit(f"{declarator.value} = {init.value}")
                else:
                    place = self._expr(init)
                    self._emit(f"{declarator.value} = {place}")

    def _statement(self, node: Node) -> None:
        kind = node.kind
        if kind == "Block":
            for stmt in node.children:
                self._statement(stmt)
        elif kind == "VarDecl":
            self._var_decl(node)
        elif kind == "ExprStmt":
            self._expr(node.children[0])
        elif kind == "If":
            cond = self._expr(node.children[0])
            else_label = self._label()
            end_label = self._label()
            self._emit(f"ifFalse {cond} goto {else_label}")
            self._statement(node.children[1])
            self._emit(f"goto {end_label}")
            self._emit_label(else_label)
            if len(node.children) > 2:
                self._statement(node.children[2])
            self._emit_label(end_label)
        elif kind == "While":
            begin, end = self._label(), self._label()
            self._emit_label(begin)
            cond = self._expr(node.children[0])
            self._emit(f"ifFalse {cond} goto {end}")
            self.loop_stack.append((end, begin))
            self._statement(node.children[1])
            self.loop_stack.pop()
            self._emit(f"goto {begin}")
            self._emit_label(end)
        elif kind == "For":
            init, cond_node, update, body = node.children
            if init.kind == "VarDecl":
                self._var_decl(init)
            elif init.kind != "Empty":
                self._expr(init)
            begin, continue_label, end = (self._label(), self._label(),
                                          self._label())
            self._emit_label(begin)
            if cond_node.kind != "Empty":
                cond = self._expr(cond_node)
                self._emit(f"ifFalse {cond} goto {end}")
            self.loop_stack.append((end, continue_label))
            self._statement(body)
            self.loop_stack.pop()
            self._emit_label(continue_label)
            if update.kind != "Empty":
                self._expr(update)
            self._emit(f"goto {begin}")
            self._emit_label(end)
        elif kind == "Return":
            if node.children:
                place = self._expr(node.children[0])
                self._emit(f"return {place}")
            else:
                self._emit("return")
        elif kind == "Break" and self.loop_stack:
            self._emit(f"goto {self.loop_stack[-1][0]}")
        elif kind == "Continue" and self.loop_stack:
            self._emit(f"goto {self.loop_stack[-1][1]}")

    # -- expressions: return the "place" holding the value -------------------
    def _expr(self, node: Node) -> str:
        kind = node.kind
        if kind in ("Number", "String", "Char"):
            return node.value
        if kind == "Bool":
            return "1" if node.value == "true" else "0"
        if kind == "Var":
            return node.value
        if kind == "Index":
            base, index = node.children
            base_place = self._expr(base)
            index_place = self._expr(index)
            temp = self._temp()
            self._emit(f"{temp} = {base_place}[{index_place}]")
            return temp
        if kind == "Binary":
            left = self._expr(node.children[0])
            right = self._expr(node.children[1])
            temp = self._temp()
            self._emit(f"{temp} = {left} {node.value} {right}")
            return temp
        if kind == "Unary":
            return self._unary(node)
        if kind == "Assign":
            return self._assign(node)
        if kind == "Call":
            places = [self._expr(arg) for arg in node.children]
            for place in places:
                self._emit(f"param {place}")
            temp = self._temp()
            self._emit(f"{temp} = call {node.value}, {len(places)}")
            return temp
        return "0"

    def _unary(self, node: Node) -> str:
        operand = node.children[0]
        op = node.value
        if op in ("!", "-", "+"):
            place = self._expr(operand)
            if op == "+":
                return place
            temp = self._temp()
            self._emit(f"{temp} = {op}{place}")
            return temp
        # ++ / -- , prefix and postfix, on a variable or array element
        delta_op = "+" if op.endswith("++") else "-"
        if operand.kind == "Var":
            name = operand.value
            if op.startswith("post"):
                temp = self._temp()
                self._emit(f"{temp} = {name}")
                self._emit(f"{name} = {name} {delta_op} 1")
                return temp
            self._emit(f"{name} = {name} {delta_op} 1")
            return name
        place = self._expr(operand)  # array element value
        temp = self._temp()
        self._emit(f"{temp} = {place} {delta_op} 1")
        return temp

    def _assign(self, node: Node) -> str:
        target, value = node.children
        op = node.value
        if target.kind == "Index":
            base_place = self._expr(target.children[0])
            index_place = self._expr(target.children[1])
            value_place = self._expr(value)
            if op == "=":
                self._emit(f"{base_place}[{index_place}] = {value_place}")
                return value_place
            temp = self._temp()
            self._emit(f"{temp} = {base_place}[{index_place}]")
            result = self._temp()
            self._emit(f"{result} = {temp} {op[0]} {value_place}")
            self._emit(f"{base_place}[{index_place}] = {result}")
            return result
        name = target.value  # Var (semantic analysis guarantees this)
        value_place = self._expr(value)
        if op == "=":
            self._emit(f"{name} = {value_place}")
        else:
            self._emit(f"{name} = {name} {op[0]} {value_place}")
        return name


# --------------------------------------------------------------------------
# Public API + command-line interface
# --------------------------------------------------------------------------


@dataclass
class CheckResult:
    tokens: list[Token]
    errors: list[CodeError]
    ast: Node | None = None
    symbols: list[Symbol] = field(default_factory=list)
    tac: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def check_source(source: str) -> CheckResult:
    """Run all phases over a source string.

    Semantic analysis runs only if lexical+syntax phases are clean;
    TAC is generated only if there are no errors at all.
    """
    tokens, lexical_errors = Lexer(source).tokenize()
    ast, syntax_errors = Parser(tokens).parse_program()
    errors = lexical_errors + syntax_errors
    symbols: list[Symbol] = []
    tac: list[str] = []
    if not errors:
        semantic_errors, symbols = SemanticAnalyzer().analyze(ast)
        errors = semantic_errors
        if not errors:
            tac = TACGenerator().generate(ast)
    errors = sorted(errors, key=lambda e: (e.line, e.column))
    return CheckResult(tokens=tokens, errors=errors, ast=ast,
                       symbols=symbols, tac=tac)


def format_report(name: str, source: str, result: CheckResult,
                  show_tokens: bool = False, show_ast: bool = False,
                  show_symbols: bool = False, show_tac: bool = False) -> str:
    lines = source.splitlines()
    out = [
        "CodeOK - Simple Code Syntax Checker",
        f"File: {name}",
        f"Tokens scanned: {len(result.tokens) - 1}",  # minus EOF
    ]
    if show_tokens:
        out.append("\nToken table:")
        out.append(f"  {'#':<5}{'TYPE':<10}{'VALUE':<22}LINE:COL")
        for i, tok in enumerate(result.tokens, 1):
            out.append(f"  {i:<5}{tok.type:<10}{tok.value:<22}"
                       f"{tok.line}:{tok.column}")
    if show_ast and result.ast is not None:
        out.append("\nAbstract syntax tree:")
        out += ["  " + line for line in format_ast(result.ast)]
    if show_symbols:
        out.append("\nSymbol table:")
        if result.symbols:
            out.append(f"  {'NAME':<16}{'TYPE':<9}{'KIND':<11}"
                       f"{'SCOPE':<22}LINE")
            for sym in result.symbols:
                out.append(f"  {sym.name:<16}{sym.type:<9}{sym.kind:<11}"
                           f"{sym.scope:<22}{sym.line}")
        else:
            out.append("  (empty - semantic analysis did not run "
                       "or found no declarations)")
    if show_tac:
        out.append("\nThree-address code:")
        if result.tac:
            out += ["  " + line for line in result.tac]
        else:
            out.append("  (not generated - fix the errors below first)")
    if result.ok:
        out.append("\nResult: OK - no errors found. Your code is CodeOK!")
    else:
        out.append(f"\nResult: {len(result.errors)} error(s) found:")
        for error in result.errors:
            out.append(error.format(lines))
    return "\n".join(out)


DEMO_SOURCE = """\
#include <stdio.h>

int add(int a, int b) {
    return a + b;
}

int main() {
    int total = add(2, 3);
    if (total > 0) {
        printf("Total is %d\\n", total);
    } else {
        printf("No total\\n");
    }
    for (int i = 0; i < 3; i++) {
        total += i;
    }
    while (total > 10) {
        total = total - 1;
    }
    return 0;
}
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="codeok",
        description="CodeOK - syntax checker with semantic analysis "
                    "and three-address code generation for C-like code.")
    ap.add_argument("file", nargs="?", help="source file to check (.c)")
    ap.add_argument("--tokens", action="store_true",
                    help="also print the token table from the lexer")
    ap.add_argument("--ast", action="store_true",
                    help="also print the abstract syntax tree")
    ap.add_argument("--symbols", action="store_true",
                    help="also print the symbol table")
    ap.add_argument("--tac", action="store_true",
                    help="also print the three-address code")
    ap.add_argument("--all", action="store_true",
                    help="print tokens, AST, symbol table, and TAC")
    ap.add_argument("--json", action="store_true",
                    help="print the result as JSON")
    ap.add_argument("--demo", action="store_true",
                    help="check a small built-in demo program")
    args = ap.parse_args(argv)

    if args.demo:
        name, source = "<demo>", DEMO_SOURCE
    elif args.file:
        try:
            with open(args.file, encoding="utf-8") as fh:
                source = fh.read()
        except OSError as exc:
            print(f"CodeOK: cannot read '{args.file}': {exc.strerror}",
                  file=sys.stderr)
            return 2
        name = args.file
    else:
        ap.print_help()
        return 2

    result = check_source(source)

    if args.json:
        print(json.dumps({
            "file": name,
            "ok": result.ok,
            "tokens": len(result.tokens) - 1,
            "errors": [e.to_dict() for e in result.errors],
            "symbols": [s.to_dict() for s in result.symbols],
            "tac": result.tac,
        }, indent=2))
    else:
        print(format_report(
            name, source, result,
            show_tokens=args.tokens or args.all,
            show_ast=args.ast or args.all,
            show_symbols=args.symbols or args.all,
            show_tac=args.tac or args.all))

    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
