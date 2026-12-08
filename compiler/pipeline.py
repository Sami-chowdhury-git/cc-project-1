"""Compiler Pipeline orchestrating all 6 phases for C, C++, and Java."""

from __future__ import annotations

import re
from typing import Dict

from .models import CompilationResult, Diagnostic, Language
from .phase1_lexer import run_lexical_analysis
from .phase2_parser import run_syntax_analysis
from .phase3_semantic import run_semantic_analysis
from .phase4_icg import run_intermediate_codegen
from .phase5_optimizer import run_code_optimization
from .phase6_codegen import run_code_generation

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


class CompilerPipeline:
    """Runs all 6 compiler phases sequentially and returns structured results."""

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

        # Phase 1: Lexical Analysis
        p1 = run_lexical_analysis(source, lang)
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

        # Phase 2: Syntax Analysis
        p2 = run_syntax_analysis(p1.tokens, lang)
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

        # Phase 3: Semantic Analysis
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

        # Phase 4: Intermediate Code Generation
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

        # Phase 5: Code Optimization
        p5 = run_code_optimization(p4.instructions)
        all_diags.extend(p5.diagnostics)

        # Phase 6: Code Generation (+ optional execution with stdin_text)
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
