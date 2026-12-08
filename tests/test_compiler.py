"""Comprehensive test suite for the 6-phase C, C++, and Java compiler."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from compiler.models import Language
from compiler.phase1_lexer import run_lexical_analysis
from compiler.phase2_parser import run_syntax_analysis
from compiler.phase3_semantic import run_semantic_analysis
from compiler.phase4_icg import run_intermediate_codegen
from compiler.phase5_optimizer import run_code_optimization
from compiler.pipeline import CompilerPipeline, SAMPLE_PROGRAMS
from main import CompilerRequestHandler


class TestPhase1Lexer(unittest.TestCase):
    def test_c_cpp_java_tokens(self) -> None:
        c_res = run_lexical_analysis('#include <stdio.h>\nint x = 0x1A + 3.14f;\n// comment\n', Language.C)
        self.assertTrue(c_res.success)
        self.assertEqual(c_res.tokens[0].token_type, "PREPROCESSOR")
        self.assertTrue(any(t.token_type == "INT_LITERAL" and t.lexeme == "0x1A" for t in c_res.tokens))
        self.assertTrue(any(t.token_type == "FLOAT_LITERAL" and t.lexeme == "3.14f" for t in c_res.tokens))

        java_res = run_lexical_analysis('@Override\npublic boolean ok = true;\nint z = a >>> 1;\n', Language.JAVA)
        self.assertTrue(java_res.success)
        self.assertEqual(java_res.tokens[0].token_type, "ANNOTATION")
        self.assertTrue(any(t.token_type == "OPERATOR" and t.lexeme == ">>>" for t in java_res.tokens))

    def test_lexical_errors(self) -> None:
        bad_str = run_lexical_analysis('int main() { char *s = "unterminated; }', Language.C)
        self.assertFalse(bad_str.success)
        self.assertTrue(any("Unterminated string" in d.message for d in bad_str.diagnostics))

        bad_num = run_lexical_analysis('int x = 123abc;', Language.C)
        self.assertFalse(bad_num.success)

        bad_comment = run_lexical_analysis('int x = 1; /* unclosed', Language.CPP)
        self.assertFalse(bad_comment.success)


class TestPhase2Parser(unittest.TestCase):
    def test_parse_all_samples(self) -> None:
        for lang_key, presets in SAMPLE_PROGRAMS.items():
            lang = Language.normalize(lang_key)
            for name, sample in presets.items():
                p1 = run_lexical_analysis(sample["code"], lang)
                self.assertTrue(p1.success, f"Lexer failed on {lang_key}/{name}: {p1.diagnostics}")
                p2 = run_syntax_analysis(p1.tokens, lang)
                self.assertTrue(p2.success, f"Parser failed on {lang_key}/{name}: {p2.diagnostics}")
                self.assertIsNotNone(p2.ast)

    def test_syntax_error_missing_semicolon(self) -> None:
        code = "int main() {\n    int a = 5\n    return 0;\n}"
        p1 = run_lexical_analysis(code, Language.C)
        p2 = run_syntax_analysis(p1.tokens, Language.C)
        self.assertFalse(p2.success)
        self.assertTrue(any("Expected ';'" in d.message for d in p2.diagnostics))

    def test_cpp_templates_and_java_arrays(self) -> None:
        cpp = """
        #include <vector>
        using namespace std;
        int main() {
            vector<vector<int>> grid;
            int a = 5, b = 3;
            int prod = a * b;
            return 0;
        }
        """
        p1 = run_lexical_analysis(cpp, Language.CPP)
        p2 = run_syntax_analysis(p1.tokens, Language.CPP)
        self.assertTrue(p2.success, p2.diagnostics)

        java = """
        public class TestArr {
            public static void main(String[] args) {
                int[] nums = new int[5];
                nums[0] = 42;
                System.out.println(nums[0]);
            }
        }
        """
        jp1 = run_lexical_analysis(java, Language.JAVA)
        jp2 = run_syntax_analysis(jp1.tokens, Language.JAVA)
        self.assertTrue(jp2.success, jp2.diagnostics)


class TestPhase3Semantic(unittest.TestCase):
    def test_semantic_errors(self) -> None:
        # Undeclared variable
        code1 = "int main() { x = 10; return 0; }"
        p1 = run_lexical_analysis(code1, Language.C)
        p2 = run_syntax_analysis(p1.tokens, Language.C)
        p3 = run_semantic_analysis(p2.ast, Language.C)
        self.assertFalse(p3.success)
        self.assertTrue(any("Undeclared" in d.message for d in p3.diagnostics))

        # Redeclaration in same scope
        code2 = "int main() { int a = 1; int a = 2; return a; }"
        p3b = run_semantic_analysis(run_syntax_analysis(run_lexical_analysis(code2, Language.C).tokens, Language.C).ast, Language.C)
        self.assertFalse(p3b.success)
        self.assertTrue(any("Redeclaration" in d.message for d in p3b.diagnostics))

        # Java boolean condition requirement
        code3 = "public class A { public static void main(String[] args) { int x = 1; if (x) { System.out.println(x); } } }"
        p3c = run_semantic_analysis(run_syntax_analysis(run_lexical_analysis(code3, Language.JAVA).tokens, Language.JAVA).ast, Language.JAVA)
        self.assertFalse(p3c.success)
        self.assertTrue(any("boolean" in d.message for d in p3c.diagnostics))

        # Break outside loop
        code4 = "int main() { break; return 0; }"
        p3d = run_semantic_analysis(run_syntax_analysis(run_lexical_analysis(code4, Language.C).tokens, Language.C).ast, Language.C)
        self.assertFalse(p3d.success)
        self.assertTrue(any("break" in d.message for d in p3d.diagnostics))

        # Argument count mismatch
        code5 = "int add(int a, int b) { return a + b; } int main() { return add(1); }"
        p3e = run_semantic_analysis(run_syntax_analysis(run_lexical_analysis(code5, Language.C).tokens, Language.C).ast, Language.C)
        self.assertFalse(p3e.success)
        self.assertTrue(any("expects 2 argument" in d.message for d in p3e.diagnostics))


class TestPhase4And5ICGAndOptimizer(unittest.TestCase):
    def test_constant_folding_propagation_and_dce(self) -> None:
        code = """
        #include <stdio.h>
        int main() {
            int a = 2 + 3 * 4;
            int b = a * 1 + 0;
            int c = b * 2;
            printf("%d\\n", c);
            return 0;
        }
        """
        p1 = run_lexical_analysis(code, Language.C)
        p2 = run_syntax_analysis(p1.tokens, Language.C)
        p3 = run_semantic_analysis(p2.ast, Language.C)
        p4 = run_intermediate_codegen(p3.annotated_ast, Language.C)
        p5 = run_code_optimization(p4.instructions)

        self.assertTrue(p4.success)
        self.assertTrue(p5.success)
        self.assertLess(len(p5.optimized_instructions), len(p4.instructions))
        self.assertTrue(any(l.pass_name == "Constant Folding" for l in p5.logs))
        self.assertIn("28", p5.optimized_tac_text)


class TestEndToEndNativeAndTACVM(unittest.TestCase):
    def setUp(self) -> None:
        self.pipeline = CompilerPipeline()

    def test_c_native_and_tac_vm_with_input(self) -> None:
        sample = SAMPLE_PROGRAMS["c"]["io_calc"]
        res_native = self.pipeline.compile(sample["code"], "c", stdin_text=sample["stdin"], backend="native")
        self.assertTrue(res_native.success, res_native.diagnostics)
        self.assertIn("Sum = 35", res_native.phase6_codegen.program_stdout)
        self.assertIn("Result (with folded 2+3*4) = 49", res_native.phase6_codegen.program_stdout)

        res_vm = self.pipeline.compile(sample["code"], "c", stdin_text=sample["stdin"], backend="tac_vm")
        self.assertTrue(res_vm.success, res_vm.diagnostics)
        self.assertIn("Sum = 35", res_vm.phase6_codegen.program_stdout)
        self.assertIn("Result (with folded 2+3*4) = 49", res_vm.phase6_codegen.program_stdout)

    def test_c_factorial_recursion_native_and_vm(self) -> None:
        sample = SAMPLE_PROGRAMS["c"]["loop_fact"]
        res_native = self.pipeline.compile(sample["code"], "c", stdin_text=sample["stdin"], backend="native")
        self.assertTrue(res_native.success)
        self.assertIn("Factorial of 6 is 720", res_native.phase6_codegen.program_stdout)

        res_vm = self.pipeline.compile(sample["code"], "c", stdin_text=sample["stdin"], backend="tac_vm")
        self.assertTrue(res_vm.success, res_vm.diagnostics)
        self.assertIn("Factorial of 6 is 720", res_vm.phase6_codegen.program_stdout)

    def test_cpp_native_and_tac_vm_with_input(self) -> None:
        sample = SAMPLE_PROGRAMS["cpp"]["io_calc"]
        res_native = self.pipeline.compile(sample["code"], "cpp", stdin_text=sample["stdin"], backend="native")
        self.assertTrue(res_native.success, res_native.diagnostics)
        self.assertIn("Sum = 100", res_native.phase6_codegen.program_stdout)
        self.assertIn("Sum + folded bonus = 150", res_native.phase6_codegen.program_stdout)

        res_vm = self.pipeline.compile(sample["code"], "cpp", stdin_text=sample["stdin"], backend="tac_vm")
        self.assertTrue(res_vm.success, res_vm.diagnostics)
        self.assertIn("Sum = 100", res_vm.phase6_codegen.program_stdout)
        self.assertIn("Sum + folded bonus = 150", res_vm.phase6_codegen.program_stdout)

    def test_java_native_and_tac_vm_with_input(self) -> None:
        sample = SAMPLE_PROGRAMS["java"]["io_calc"]
        res_native = self.pipeline.compile(sample["code"], "java", stdin_text=sample["stdin"], backend="native")
        self.assertTrue(res_native.success, res_native.diagnostics)
        self.assertIn("Max = 42", res_native.phase6_codegen.program_stdout)
        self.assertIn("Total = 80", res_native.phase6_codegen.program_stdout)

        res_vm = self.pipeline.compile(sample["code"], "java", stdin_text=sample["stdin"], backend="tac_vm")
        self.assertTrue(res_vm.success, res_vm.diagnostics)
        self.assertIn("Max = 42", res_vm.phase6_codegen.program_stdout)
        self.assertIn("Total = 80", res_vm.phase6_codegen.program_stdout)

    def test_java_custom_public_class_name(self) -> None:
        code = """
        import java.util.Scanner;
        public class CustomGreeting {
            public static void main(String[] args) {
                Scanner sc = new Scanner(System.in);
                int n = sc.nextInt();
                System.out.println("Value=" + (n * 3));
            }
        }
        """
        res = self.pipeline.compile(code, "java", stdin_text="7", backend="native")
        self.assertTrue(res.success, res.diagnostics)
        self.assertIn("Value=21", res.phase6_codegen.program_stdout)


class TestWebServerAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), CompilerRequestHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def test_api_samples_and_compile(self) -> None:
        base = f"http://127.0.0.1:{self.port}"
        with urllib.request.urlopen(f"{base}/api/samples") as resp:
            self.assertEqual(resp.status, 200)
            samples_data = json.loads(resp.read().decode("utf-8"))
            self.assertIn("c", samples_data["samples"])
            self.assertIn("cpp", samples_data["samples"])
            self.assertIn("java", samples_data["samples"])

        payload = json.dumps({
            "language": "cpp",
            "source": SAMPLE_PROGRAMS["cpp"]["fib"]["code"],
            "stdin": "7",
            "backend": "native",
            "execute": True,
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{base}/api/compile",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            self.assertEqual(resp.status, 200)
            res = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(res["success"])
            self.assertIn("0 1 1 2 3 5 8", res["phase6_codegen"]["program_stdout"])
            self.assertIsNotNone(res["phase1_lexical"])
            self.assertIsNotNone(res["phase2_syntax"])
            self.assertIsNotNone(res["phase3_semantic"])
            self.assertIsNotNone(res["phase4_icg"])
            self.assertIsNotNone(res["phase5_optimization"])
            self.assertIsNotNone(res["phase6_codegen"])


class TestFlexAndBisonFrontend(unittest.TestCase):
    def test_flex_l_and_bison_y_compile_and_parse(self) -> None:
        if not (shutil.which("flex") and shutil.which("bison") and shutil.which("gcc")):
            self.skipTest("flex, bison, or gcc not available on PATH")

        root = Path(__file__).resolve().parent.parent
        lex_l = root / "compiler" / "phase1_lexer.l"
        yacc_y = root / "compiler" / "phase2_parser.y"

        with tempfile.TemporaryDirectory(prefix="cc_fb_") as tmpdir:
            bison_res = subprocess.run(
                ["bison", "-d", str(yacc_y), "-o", "phase2_parser.tab.c"],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(bison_res.returncode, 0, bison_res.stderr)

            flex_res = subprocess.run(
                ["flex", str(lex_l)],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(flex_res.returncode, 0, flex_res.stderr)

            exe = os.path.join(tmpdir, "cc_frontend.exe" if os.name == "nt" else "cc_frontend")
            gcc_res = subprocess.run(
                ["gcc", "-I.", "lex.yy.c", "phase2_parser.tab.c", "-o", exe],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(gcc_res.returncode, 0, gcc_res.stderr)

            for fname, code in [
                ("test.c", SAMPLE_PROGRAMS["c"]["io_calc"]["code"]),
                ("test.cpp", SAMPLE_PROGRAMS["cpp"]["io_calc"]["code"]),
                ("Main.java", SAMPLE_PROGRAMS["java"]["io_calc"]["code"]),
            ]:
                fpath = os.path.join(tmpdir, fname)
                with open(fpath, "w", encoding="utf-8") as f:
                    f.write(code)
                run_res = subprocess.run([exe, fpath], capture_output=True, text=True, timeout=10)
                self.assertEqual(run_res.returncode, 0, f"{fname} failed: {run_res.stderr}")
                self.assertIn("Syntax Errors: 0", run_res.stdout)


if __name__ == "__main__":
    unittest.main()
