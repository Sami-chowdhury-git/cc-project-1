"""CLI interface for running the 6-phase C / C++ / Java compiler."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from compiler.pipeline import CompilerPipeline


def detect_language(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".c":
        return "c"
    if ext in (".cpp", ".cc", ".cxx"):
        return "cpp"
    if ext == ".java":
        return "java"
    raise ValueError(f"Cannot infer language from extension '{ext}'. Pass --lang explicitly.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile & run C, C++, or Java through all 6 phases.")
    parser.add_argument("file", help="Path to source file (.c, .cpp, .java)")
    parser.add_argument("--lang", choices=["c", "cpp", "java"], help="Source language")
    parser.add_argument("--stdin", default="", help="Input string passed to program stdin")
    parser.add_argument("--stdin-file", help="Path to file containing program stdin")
    parser.add_argument("--backend", choices=["native", "tac_vm"], default="native", help="Execution backend")
    parser.add_argument("--no-run", action="store_true", help="Run Phases 1-6 without executing")
    parser.add_argument("--show-phases", action="store_true", help="Print detailed output of all 6 phases")
    args = parser.parse_args()

    src_path = Path(args.file)
    if not src_path.exists():
        print(f"Error: file not found: {src_path}", file=sys.stderr)
        return 1

    lang = args.lang or detect_language(src_path)
    source = src_path.read_text(encoding="utf-8")
    stdin_text = Path(args.stdin_file).read_text(encoding="utf-8") if args.stdin_file else args.stdin

    pipeline = CompilerPipeline()
    res = pipeline.compile(
        source=source,
        language=lang,
        stdin_text=stdin_text,
        backend=args.backend,
        execute=not args.no_run,
    )

    if args.show_phases or not res.success:
        print("=== PHASE 1: LEXICAL ANALYSIS ===")
        if res.phase1_lexical:
            for t in res.phase1_lexical.tokens:
                print(f"  {t.index:03d} [{t.line}:{t.column}] {t.token_type:15s} {t.lexeme}")

        if res.phase2_syntax:
            print("\n=== PHASE 2: SYNTAX ANALYSIS (AST) ===")
            print(res.phase2_syntax.ast_text)

        if res.phase3_semantic:
            print("\n=== PHASE 3: SEMANTIC ANALYSIS (SYMBOL TABLE) ===")
            for s in res.phase3_semantic.symbols:
                if s.kind != "builtin":
                    print(f"  {s.name:15s} {s.kind:10s} {s.data_type:12s} scope={s.scope} L{s.line}")

        if res.phase4_icg:
            print("\n=== PHASE 4: INTERMEDIATE CODE GENERATION (TAC) ===")
            print(res.phase4_icg.tac_text)

        if res.phase5_optimization:
            print("\n=== PHASE 5: CODE OPTIMIZATION ===")
            print(res.phase5_optimization.optimized_tac_text)
            if res.phase5_optimization.logs:
                print("-- Applied Passes --")
                for lg in res.phase5_optimization.logs:
                    print(f"  [{lg.pass_name}] {lg.before}  ==>  {lg.after}")

        if res.phase6_codegen:
            print("\n=== PHASE 6: CODE GENERATION (x86-64 ASSEMBLY) ===")
            print(res.phase6_codegen.assembly)

    if not res.success:
        print(f"\nCompilation failed at {res.failed_phase}:", file=sys.stderr)
        for d in res.diagnostics:
            if d.severity == "error":
                print(f"  {d.format()}", file=sys.stderr)
        if res.phase6_codegen and res.phase6_codegen.compile_stderr:
            print(res.phase6_codegen.compile_stderr, file=sys.stderr)
        return 1

    if res.phase6_codegen and not args.no_run:
        print("\n=== PROGRAM OUTPUT ===")
        print(res.phase6_codegen.program_stdout, end="")
        if res.phase6_codegen.program_stderr:
            print(res.phase6_codegen.program_stderr, file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
