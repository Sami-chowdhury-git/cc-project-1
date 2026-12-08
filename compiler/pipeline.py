from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .models import (
    ASTNode,
    CompilationResult,
    Diagnostic,
    Language,
    LexerResult,
    ParserResult,
    Token,
)
from .phase3_semantic import run_semantic_analysis
from .phase4_icg import run_intermediate_codegen
from .phase5_optimizer import run_code_optimization
from .phase6_codegen import run_code_generation

COMPILER_DIR = Path(__file__).resolve().parent
LEXER_L_PATH = COMPILER_DIR / "phase1_lexer.l"
PARSER_Y_PATH = COMPILER_DIR / "phase2_parser.y"

INPUT_PATTERNS = {
    Language.C: re.compile(r"\b(scanf|fscanf|gets|fgets|getchar|getc)\s*\("),
    Language.CPP: re.compile(r"\b(cin\s*>>|std::cin\s*>>|getline\s*\(|scanf\s*\()"),
    Language.JAVA: re.compile(r"\b(Scanner|BufferedReader|nextInt|nextDouble|nextFloat|nextLong|nextLine|next\s*\(|System\.in\.read)"),
}


SAMPLE_PROGRAMS: Dict[str, Dict[str, Dict[str, str]]] = {
    "c": {
        "io_calc": {
            "title": "Calculator with Input (scanf/printf)",
            "code": (
                '#include <stdio.h>\n\n'
                'int main() {\n'
                '    int a, b;\n'
                '    scanf("%d %d", &a, &b);\n'
                '    int factor = 2 + 3 * 4;\n'
                '    int sum = a + b;\n'
                '    int result = sum * 1 + factor;\n'
                '    printf("a = %d, b = %d\\n", a, b);\n'
                '    printf("Sum = %d\\n", sum);\n'
                '    printf("Result (with folded 2+3*4) = %d\\n", result);\n'
                '    return 0;\n'
                '}\n'
            ),
            "stdin": "10 25",
        },
        "loop_fact": {
            "title": "Factorial & Loop Demo",
            "code": (
                '#include <stdio.h>\n\n'
                'int factorial(int n) {\n'
                '    if (n <= 1) {\n'
                '        return 1;\n'
                '    }\n'
                '    return n * factorial(n - 1);\n'
                '}\n\n'
                'int main() {\n'
                '    int n;\n'
                '    scanf("%d", &n);\n'
                '    int fact = factorial(n);\n'
                '    printf("Factorial of %d is %d\\n", n, fact);\n'
                '    return 0;\n'
                '}\n'
            ),
            "stdin": "6",
        },
    },
    "cpp": {
        "io_calc": {
            "title": "Sum & Average with Input (cin/cout)",
            "code": (
                '#include <iostream>\n'
                'using namespace std;\n\n'
                'int main() {\n'
                '    int n;\n'
                '    cin >> n;\n'
                '    int sum = 0;\n'
                '    int bonus = 10 + 20 * 2;\n'
                '    for (int i = 1; i <= n; i++) {\n'
                '        int val;\n'
                '        cin >> val;\n'
                '        sum += val;\n'
                '    }\n'
                '    cout << "Sum = " << sum << endl;\n'
                '    cout << "Sum + folded bonus = " << (sum + bonus) << endl;\n'
                '    return 0;\n'
                '}\n'
            ),
            "stdin": "4\n10 20 30 40",
        },
        "fib": {
            "title": "Fibonacci Sequence",
            "code": (
                '#include <iostream>\n'
                'using namespace std;\n\n'
                'int main() {\n'
                '    int count;\n'
                '    cin >> count;\n'
                '    int a = 0, b = 1;\n'
                '    for (int i = 0; i < count; i++) {\n'
                '        cout << a << " ";\n'
                '        int next = a + b;\n'
                '        a = b;\n'
                '        b = next;\n'
                '    }\n'
                '    cout << endl;\n'
                '    return 0;\n'
                '}\n'
            ),
            "stdin": "8",
        },
    },
    "java": {
        "io_calc": {
            "title": "Grade & Score with Input (Scanner)",
            "code": (
                'import java.util.Scanner;\n\n'
                'public class Main {\n'
                '    public static int maxOfTwo(int x, int y) {\n'
                '        if (x > y) {\n'
                '            return x;\n'
                '        }\n'
                '        return y;\n'
                '    }\n\n'
                '    public static void main(String[] args) {\n'
                '        Scanner sc = new Scanner(System.in);\n'
                '        int a = sc.nextInt();\n'
                '        int b = sc.nextInt();\n'
                '        int scale = 4 * 5 + 0;\n'
                '        int total = a + b + scale;\n'
                '        int best = maxOfTwo(a, b);\n'
                '        System.out.println("Max = " + best);\n'
                '        System.out.println("Total = " + total);\n'
                '    }\n'
                '}\n'
            ),
            "stdin": "18 42",
        },
        "primes": {
            "title": "Prime Counter",
            "code": (
                'import java.util.Scanner;\n\n'
                'public class Main {\n'
                '    public static void main(String[] args) {\n'
                '        Scanner sc = new Scanner(System.in);\n'
                '        int limit = sc.nextInt();\n'
                '        int count = 0;\n'
                '        for (int n = 2; n <= limit; n++) {\n'
                '            boolean isPrime = true;\n'
                '            for (int d = 2; d * d <= n; d++) {\n'
                '                if (n % d == 0) {\n'
                '                    isPrime = false;\n'
                '                    break;\n'
                '                }\n'
                '            }\n'
                '            if (isPrime) {\n'
                '                count++;\n'
                '            }\n'
                '        }\n'
                '        System.out.println("Primes up to " + limit + ": " + count);\n'
                '    }\n'
                '}\n'
            ),
            "stdin": "30",
        },
    },
}


def _unescape_field(s: str) -> str:
    return (
        s.replace("\\t", "\t")
        .replace("\\n", "\n")
        .replace("\\r", "\r")
        .replace("\\\\", "\\")
    )


def _dict_to_ast(obj: Dict[str, Any]) -> ASTNode:
    return ASTNode(
        kind=obj["kind"],
        line=int(obj.get("line", 0)),
        column=int(obj.get("column", 0)),
        value=obj.get("value"),
        data_type=obj.get("data_type"),
        attributes=dict(obj.get("attributes") or {}),
        children=[_dict_to_ast(c) for c in (obj.get("children") or [])],
    )


def _count_nodes(node: ASTNode) -> int:
    return 1 + sum(_count_nodes(c) for c in node.children)


def _ensure_flex_bison_binary() -> Path:
    bison_bin = shutil.which("bison")
    flex_bin = shutil.which("flex")
    gcc_bin = shutil.which("gcc")
    if not (bison_bin and flex_bin and gcc_bin):
        raise RuntimeError("Required tools 'flex', 'bison', and 'gcc' must be installed on PATH.")

    l_bytes = LEXER_L_PATH.read_bytes()
    y_bytes = PARSER_Y_PATH.read_bytes()
    sig = hashlib.sha256(l_bytes + b"\0" + y_bytes).hexdigest()[:12]

    cache_dir = Path(tempfile.gettempdir()) / f"cc_flex_bison_{sig}"
    exe_name = "cc_frontend.exe" if os.name == "nt" else "cc_frontend"
    exe_path = cache_dir / exe_name
    if exe_path.exists():
        return exe_path

    cache_dir.mkdir(parents=True, exist_ok=True)
    bison_res = subprocess.run(
        [bison_bin, "-d", str(PARSER_Y_PATH), "-o", "phase2_parser.tab.c"],
        cwd=str(cache_dir),
        capture_output=True,
        text=True,
        timeout=20,
    )
    if bison_res.returncode != 0:
        raise RuntimeError(f"Bison failed: {bison_res.stderr}")

    flex_res = subprocess.run(
        [flex_bin, str(LEXER_L_PATH)],
        cwd=str(cache_dir),
        capture_output=True,
        text=True,
        timeout=20,
    )
    if flex_res.returncode != 0:
        raise RuntimeError(f"Flex failed: {flex_res.stderr}")

    gcc_res = subprocess.run(
        [gcc_bin, "-I.", "lex.yy.c", "phase2_parser.tab.c", "-o", str(exe_path)],
        cwd=str(cache_dir),
        capture_output=True,
        text=True,
        timeout=20,
    )
    if gcc_res.returncode != 0:
        raise RuntimeError(f"GCC failed building Flex/Bison frontend: {gcc_res.stderr}")

    return exe_path


def run_flex_bison_frontend(source: str, language: Language) -> Tuple[LexerResult, ParserResult]:
    exe_path = _ensure_flex_bison_binary()
    with tempfile.NamedTemporaryFile("w", suffix=f".{language.value}", delete=False, encoding="utf-8") as tmp:
        tmp.write(source)
        tmp_path = tmp.name

    try:
        proc = subprocess.run(
            [str(exe_path), "--lang", language.value, tmp_path],
            capture_output=True,
            text=True,
            timeout=15,
        )
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    tokens: List[Token] = []
    lex_diags: List[Diagnostic] = []
    syn_diags: List[Diagnostic] = []
    ast_node: Optional[ASTNode] = None

    for line in proc.stdout.splitlines():
        if line.startswith("TOKEN\t"):
            parts = line.split("\t", 5)
            if len(parts) == 6:
                tokens.append(
                    Token(
                        index=int(parts[1]),
                        token_type=parts[2],
                        line=int(parts[3]),
                        column=int(parts[4]),
                        lexeme=_unescape_field(parts[5]),
                    )
                )
        elif line.startswith("LEX_ERR\t"):
            parts = line.split("\t", 3)
            if len(parts) == 4:
                lex_diags.append(
                    Diagnostic(
                        phase="Lexical Analysis",
                        severity="error",
                        line=int(parts[1]),
                        column=int(parts[2]),
                        message=_unescape_field(parts[3]),
                    )
                )
        elif line.startswith("SYNTAX_ERR\t"):
            parts = line.split("\t", 3)
            if len(parts) == 4:
                syn_diags.append(
                    Diagnostic(
                        phase="Syntax Analysis",
                        severity="error",
                        line=int(parts[1]),
                        column=int(parts[2]),
                        message=_unescape_field(parts[3]),
                    )
                )
        elif line.startswith("AST_JSON\t"):
            raw_json = line.split("\t", 1)[1]
            ast_node = _dict_to_ast(json.loads(raw_json))
            ast_node.attributes["language"] = language.value

    counts = Counter(t.token_type for t in tokens)
    lines_scanned = source.count("\n") + (1 if source else 0)
    lexer_result = LexerResult(
        success=len(lex_diags) == 0,
        tokens=tokens,
        diagnostics=lex_diags,
        summary={
            "total_tokens": len(tokens),
            "by_type": dict(counts),
            "lines_scanned": lines_scanned,
            "error_count": len(lex_diags),
        },
    )

    if ast_node is not None and len(syn_diags) == 0:
        parser_result = ParserResult(
            success=True,
            ast=ast_node,
            ast_text=ast_node.format_tree(),
            diagnostics=syn_diags,
            summary={
                "total_ast_nodes": _count_nodes(ast_node),
                "top_level_items": len(ast_node.children),
                "error_count": 0,
            },
        )
    else:
        if len(syn_diags) == 0 and len(lex_diags) == 0 and proc.returncode != 0:
            syn_diags.append(
                Diagnostic(
                    phase="Syntax Analysis",
                    severity="error",
                    message=proc.stderr.strip() or "Syntax error.",
                    line=1,
                    column=1,
                )
            )
        parser_result = ParserResult(
            success=False,
            ast=ast_node,
            ast_text=ast_node.format_tree() if ast_node else "",
            diagnostics=syn_diags,
            summary={
                "total_ast_nodes": _count_nodes(ast_node) if ast_node else 0,
                "top_level_items": len(ast_node.children) if ast_node else 0,
                "error_count": len(syn_diags),
            },
        )

    return lexer_result, parser_result


class CompilerPipeline:
    def compile(
        self,
        source: str,
        language: str,
        stdin_text: str = "",
        backend: str = "native",
        execute: bool = True,
    ) -> CompilationResult:
        lang = Language.normalize(language)
        expects_input = bool(INPUT_PATTERNS[lang].search(source))
        all_diags: list[Diagnostic] = []

        p1, p2 = run_flex_bison_frontend(source, lang)
        all_diags.extend(p1.diagnostics)
        if not p1.success:
            return CompilationResult(
                language=lang.value,
                success=False,
                failed_phase="Phase 1: Lexical Analysis",
                expects_input=expects_input,
                phase1_lexical=p1,
                diagnostics=all_diags,
            )

        all_diags.extend(p2.diagnostics)
        if not p2.success:
            return CompilationResult(
                language=lang.value,
                success=False,
                failed_phase="Phase 2: Syntax Analysis",
                expects_input=expects_input,
                phase1_lexical=p1,
                phase2_syntax=p2,
                diagnostics=all_diags,
            )

        p3 = run_semantic_analysis(p2.ast, lang)
        all_diags.extend(p3.diagnostics)
        if not p3.success:
            return CompilationResult(
                language=lang.value,
                success=False,
                failed_phase="Phase 3: Semantic Analysis",
                expects_input=expects_input,
                phase1_lexical=p1,
                phase2_syntax=p2,
                phase3_semantic=p3,
                diagnostics=all_diags,
            )

        p4 = run_intermediate_codegen(p3.annotated_ast, lang)
        all_diags.extend(p4.diagnostics)
        if not p4.success:
            return CompilationResult(
                language=lang.value,
                success=False,
                failed_phase="Phase 4: Intermediate Code Generation",
                expects_input=expects_input,
                phase1_lexical=p1,
                phase2_syntax=p2,
                phase3_semantic=p3,
                phase4_icg=p4,
                diagnostics=all_diags,
            )

        p5 = run_code_optimization(p4.instructions)
        all_diags.extend(p5.diagnostics)

        p6 = run_code_generation(
            source=source,
            language=lang,
            optimized_tac=p5.optimized_instructions,
            stdin_text=stdin_text,
            backend=backend,
            execute=execute,
        )
        all_diags.extend(p6.diagnostics)

        return CompilationResult(
            language=lang.value,
            success=p6.success,
            failed_phase=None if p6.success else "Phase 6: Code Generation",
            expects_input=expects_input,
            phase1_lexical=p1,
            phase2_syntax=p2,
            phase3_semantic=p3,
            phase4_icg=p4,
            phase5_optimization=p5,
            phase6_codegen=p6,
            diagnostics=all_diags,
        )
