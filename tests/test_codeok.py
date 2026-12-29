"""Unit tests for CodeOK. Run from the CodeOK folder:

    python3 -m unittest discover -s tests -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from codeok import Lexer, check_source  # noqa: E402


def errors_of(source: str):
    return check_source(source).errors


class LexerTests(unittest.TestCase):
    def test_token_types(self):
        tokens, errors = Lexer('int x = 42 + 3.5; // note').tokenize()
        self.assertEqual(errors, [])
        self.assertEqual(
            [(t.type, t.value) for t in tokens[:-1]],
            [("KEYWORD", "int"), ("IDENT", "x"), ("OP", "="),
             ("NUMBER", "42"), ("OP", "+"), ("NUMBER", "3.5"),
             ("PUNCT", ";")])

    def test_unterminated_string_is_lexical_error(self):
        _, errors = Lexer('printf("oops);').tokenize()
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].kind, "Lexical")

    def test_unterminated_block_comment(self):
        _, errors = Lexer("int x; /* never closed").tokenize()
        self.assertEqual(len(errors), 1)
        self.assertIn("unterminated block comment", errors[0].message)

    def test_illegal_character(self):
        _, errors = Lexer("int x = 5 @ 3;").tokenize()
        self.assertEqual(len(errors), 1)
        self.assertIn("illegal character", errors[0].message)

    def test_invalid_number(self):
        _, errors = Lexer("int x = 12abc;").tokenize()
        self.assertEqual(len(errors), 1)
        self.assertIn("invalid number", errors[0].message)


class ParserTests(unittest.TestCase):
    def test_valid_program(self):
        source = """
        int add(int a, int b) { return a + b; }
        int main() {
            int total = add(2, 3);
            if (total > 0) { total++; } else { total = 0; }
            for (int i = 0; i < 3; i++) { total += i; }
            while (total > 10) { total = total - 1; }
            return 0;
        }
        """
        self.assertEqual(errors_of(source), [])

    def test_missing_semicolon(self):
        errors = errors_of("int main() { int x = 10 return 0; }")
        self.assertTrue(any("expected ';'" in e.message for e in errors))

    def test_missing_closing_brace(self):
        errors = errors_of("int main() { int x = 10;")
        self.assertTrue(any("expected '}'" in e.message for e in errors))

    def test_missing_closing_paren(self):
        errors = errors_of("int main() { if (1 > 0 { return 1; } return 0; }")
        self.assertTrue(any("expected ')'" in e.message for e in errors))

    def test_missing_expression(self):
        errors = errors_of("int main() { int y = ; return 0; }")
        self.assertTrue(any("expected an expression" in e.message
                            for e in errors))

    def test_else_without_if(self):
        errors = errors_of("int main() { else { return 1; } }")
        self.assertTrue(any("without a matching 'if'" in e.message
                            for e in errors))

    def test_break_outside_loop(self):
        errors = errors_of("int main() { break; return 0; }")
        self.assertTrue(any("outside a loop" in e.message for e in errors))

    def test_error_recovery_reports_multiple_errors(self):
        source = """
        int main() {
            int a = ;
            int b = ;
            return 0;
        }
        """
        self.assertGreaterEqual(len(errors_of(source)), 2)

    def test_error_location_is_reported(self):
        errors = errors_of("int main() {\n    int x = ;\n}\n")
        self.assertEqual(errors[0].line, 2)

    def test_arrays_and_calls(self):
        source = """
        int main() {
            int a[3] = {1, 2, 3};
            printf("%d", a[0] + a[1]);
            return 0;
        }
        """
        self.assertEqual(errors_of(source), [])

    def test_operator_precedence_expression(self):
        source = "int main() { int x = 1 + 2 * 3 == 7 && !false || true; return x; }"
        self.assertEqual(errors_of(source), [])


class SemanticTests(unittest.TestCase):
    def test_undeclared_variable(self):
        errors = errors_of("int main() { return missing; }")
        self.assertTrue(any(e.kind == "Semantic" and "undeclared" in e.message
                            for e in errors))

    def test_redeclaration_same_scope(self):
        errors = errors_of("int main() { int x = 1; int x = 2; return x; }")
        self.assertTrue(any("redeclaration" in e.message for e in errors))

    def test_shadowing_in_inner_scope_is_allowed(self):
        source = "int main() { int x = 1; { int x = 2; } return x; }"
        self.assertEqual(errors_of(source), [])

    def test_type_mismatch_string_to_int(self):
        errors = errors_of('int main() { int y = "hello"; return y; }')
        self.assertTrue(any("type mismatch" in e.message for e in errors))

    def test_wrong_argument_count(self):
        source = ("int square(int n) { return n * n; }"
                  "int main() { return square(2, 3); }")
        errors = errors_of(source)
        self.assertTrue(any("expects 1 argument" in e.message
                            for e in errors))

    def test_undeclared_function(self):
        errors = errors_of("int main() { return nosuch(1); }")
        self.assertTrue(any("undeclared function" in e.message
                            for e in errors))

    def test_invalid_assignment_target(self):
        errors = errors_of("int main() { int x = 1; x + 1 = 5; return x; }")
        self.assertTrue(any("invalid assignment target" in e.message
                            for e in errors))

    def test_return_type_mismatch(self):
        errors = errors_of('int main() { return "nope"; }')
        self.assertTrue(any("type mismatch" in e.message for e in errors))

    def test_indexing_non_array(self):
        errors = errors_of("int main() { int x = 1; return x[0]; }")
        self.assertTrue(any("is not an array" in e.message for e in errors))

    def test_semantic_phase_skipped_after_syntax_error(self):
        # 'missing' is undeclared, but the syntax error stops the pipeline
        # before semantic analysis, so only the syntax error is reported.
        errors = errors_of("int main() { int x = ; return missing; }")
        self.assertTrue(errors)
        self.assertTrue(all(e.kind != "Semantic" for e in errors))

    def test_symbol_table_records_declarations(self):
        result = check_source(
            "int g = 1; int main() { int x = g; return x; }")
        names = {(s.name, s.kind, s.scope) for s in result.symbols}
        self.assertIn(("g", "variable", "global"), names)
        self.assertIn(("main", "function", "global"), names)
        self.assertIn(("x", "variable", "main"), names)


class AstAndTacTests(unittest.TestCase):
    SOURCE = """
    int add(int a, int b) { return a + b; }
    int main() {
        int total = add(2, 3);
        if (total > 0) { total = total - 1; }
        while (total > 10) { total--; }
        return total;
    }
    """

    def test_ast_structure(self):
        result = check_source(self.SOURCE)
        self.assertEqual(result.ast.kind, "Program")
        funcs = [c.value for c in result.ast.children
                 if c.kind == "FunctionDef"]
        self.assertEqual(funcs, ["add", "main"])

    def test_tac_has_temporaries_labels_and_calls(self):
        result = check_source(self.SOURCE)
        tac = "\n".join(result.tac)
        self.assertIn("t1 = a + b", tac)
        self.assertIn("call add, 2", tac)
        self.assertIn("ifFalse", tac)
        self.assertIn("goto L", tac)
        self.assertIn("return total", tac)

    def test_tac_not_generated_when_errors(self):
        result = check_source("int main() { return missing; }")
        self.assertEqual(result.tac, [])

    def test_array_init_list_tac(self):
        result = check_source(
            "int main() { int a[3] = {1, 2, 3}; return a[1]; }")
        tac = "\n".join(result.tac)
        self.assertIn("a[0] = 1", tac)
        self.assertIn("a[2] = 3", tac)


if __name__ == "__main__":
    unittest.main()
