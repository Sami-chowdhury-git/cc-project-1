"""Phase 6: Code Generation (x86-64 Assembly Generator + TAC VM + Native gcc/g++/javac Driver)."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
from typing import Any, Dict, List, Optional, Tuple

from .models import CodeGenResult, Diagnostic, Language, TACInstruction


class CodeGenerator:
    """Generates x86-64 Assembly from optimized TAC and compiles/executes C, C++, or Java."""

    def generate_and_execute(
        self,
        source: str,
        language: Language,
        optimized_tac: List[TACInstruction],
        stdin_text: str = "",
        backend: str = "native",  # "native" | "tac_vm" | "assembly_only"
        execute: bool = True,
    ) -> CodeGenResult:
        diagnostics: List[Diagnostic] = []

        # 1. Always emit x86-64 Assembly from the Phase 5 Optimized TAC
        assembly = self._generate_x86_64(optimized_tac)

        if not execute or backend == "assembly_only":
            return CodeGenResult(
                success=True,
                assembly=assembly,
                execution_backend=backend,
                diagnostics=diagnostics,
                summary={
                    "assembly_lines": len(assembly.splitlines()),
                    "executed": False,
                },
            )

        if backend == "tac_vm":
            return self._execute_tac_vm(optimized_tac, assembly, stdin_text, diagnostics)

        # Default: Native compilation (gcc / g++ / javac+java)
        return self._compile_and_run_native(source, language, assembly, stdin_text, diagnostics)

    # ------------------------------------------------------------------
    # x86-64 Assembly Emission from Optimized TAC
    # ------------------------------------------------------------------
    def _generate_x86_64(self, insts: List[TACInstruction]) -> str:
        rodata: List[str] = []
        str_map: Dict[str, str] = {}
        text_lines: List[str] = []

        def intern_string(lit: str) -> str:
            if lit not in str_map:
                lbl = f".LC{len(str_map)}"
                str_map[lit] = lbl
                rodata.append(f"    {lbl}: .string {lit}")
            return str_map[lit]

        # Collect string literals first
        for inst in insts:
            for val in (inst.arg1, inst.arg2):
                if val and val.startswith('"') and val.endswith('"'):
                    intern_string(val)

        # Split instructions per function to allocate stack offsets
        fn_blocks: List[List[TACInstruction]] = []
        cur: List[TACInstruction] = []
        for inst in insts:
            if inst.op == "FUNC_BEGIN":
                if cur:
                    fn_blocks.append(cur)
                cur = [inst]
            elif inst.op == "FUNC_END":
                cur.append(inst)
                fn_blocks.append(cur)
                cur = []
            else:
                cur.append(inst)
        if cur:
            fn_blocks.append(cur)

        for block in fn_blocks:
            fn_name = "main"
            for b in block:
                if b.op == "FUNC_BEGIN" and b.arg1:
                    fn_name = b.arg1
                    break

            # Assign stack slots [rbp - offset] for local variables and temporaries
            slots: Dict[str, int] = {}
            offset = 0

            def slot_of(name: str) -> str:
                nonlocal offset
                if name not in slots:
                    offset += 8
                    slots[name] = offset
                return f"QWORD PTR [rbp - {slots[name]}]"

            def is_imm(val: str) -> bool:
                if val in ("true", "false"):
                    return True
                s = val.lstrip("+-")
                return s.isdigit()

            def operand_str(val: str) -> str:
                if val == "true":
                    return "1"
                if val == "false":
                    return "0"
                if val.startswith('"') and val.endswith('"'):
                    return f"OFFSET FLAT:{intern_string(val)}"
                if is_imm(val):
                    return val
                return slot_of(val)

            # Pre-scan variables in block to compute aligned frame size
            for inst in block:
                if inst.op in ("DECL", "ASSIGN", "UNARY", "CAST", "READ") and inst.result:
                    slot_of(inst.result)
                elif inst.op == "ARRAY_DECL" and inst.result:
                    try:
                        cnt = max(1, int(inst.arg2 or "8"))
                    except ValueError:
                        cnt = 16
                    offset += cnt * 8
                    slots[inst.result] = offset
                elif inst.result and inst.op not in ("LABEL", "GOTO", "IF_FALSE", "IF_TRUE", "ARRAY_STORE"):
                    slot_of(inst.result)

            frame_size = ((offset + 15) // 16) * 16
            if frame_size == 0:
                frame_size = 16

            text_lines.append(f".globl {fn_name}")
            text_lines.append(f"{fn_name}:")
            text_lines.append("    push rbp")
            text_lines.append("    mov rbp, rsp")
            text_lines.append(f"    sub rsp, {frame_size}")

            param_queue: List[str] = []
            arg_regs = ["rdi", "rsi", "rdx", "rcx", "r8", "r9"]

            for inst in block:
                op = inst.op
                if op in ("FUNC_BEGIN",):
                    continue
                if op == "FUNC_END":
                    text_lines.append(f".L_ret_{fn_name}:")
                    text_lines.append("    mov rsp, rbp")
                    text_lines.append("    pop rbp")
                    text_lines.append("    ret")
                    text_lines.append("")
                    continue
                if op == "LABEL":
                    text_lines.append(f"{inst.result}:")
                    continue
                if op == "GOTO":
                    text_lines.append(f"    jmp {inst.result}")
                    continue
                if op == "IF_FALSE":
                    text_lines.append(f"    mov rax, {operand_str(inst.arg1 or '0')}")
                    text_lines.append("    cmp rax, 0")
                    text_lines.append(f"    je {inst.result}")
                    continue
                if op == "IF_TRUE":
                    text_lines.append(f"    mov rax, {operand_str(inst.arg1 or '0')}")
                    text_lines.append("    cmp rax, 0")
                    text_lines.append(f"    jne {inst.result}")
                    continue
                if op == "DECL":
                    dst = slot_of(inst.result or "tmp")
                    if inst.arg2 is not None:
                        text_lines.append(f"    mov rax, {operand_str(inst.arg2)}")
                        text_lines.append(f"    mov {dst}, rax")
                    continue
                if op == "ASSIGN":
                    dst = slot_of(inst.result or "tmp")
                    text_lines.append(f"    mov rax, {operand_str(inst.arg1 or '0')}")
                    text_lines.append(f"    mov {dst}, rax")
                    continue
                if op == "UNARY":
                    dst = slot_of(inst.result or "tmp")
                    text_lines.append(f"    mov rax, {operand_str(inst.arg1 or '0')}")
                    if inst.arg2 == "-":
                        text_lines.append("    neg rax")
                    elif inst.arg2 == "!":
                        text_lines.append("    cmp rax, 0")
                        text_lines.append("    sete al")
                        text_lines.append("    movzx rax, al")
                    elif inst.arg2 == "~":
                        text_lines.append("    not rax")
                    text_lines.append(f"    mov {dst}, rax")
                    continue
                if op in ("+", "-", "*", "/", "%", "&", "|", "^", "<<", ">>"):
                    dst = slot_of(inst.result or "tmp")
                    text_lines.append(f"    mov rax, {operand_str(inst.arg1 or '0')}")
                    rhs = operand_str(inst.arg2 or "0")
                    if op == "+":
                        text_lines.append(f"    add rax, {rhs}")
                    elif op == "-":
                        text_lines.append(f"    sub rax, {rhs}")
                    elif op == "*":
                        text_lines.append(f"    imul rax, {rhs}")
                    elif op in ("/", "%"):
                        text_lines.append(f"    mov rbx, {rhs}")
                        text_lines.append("    cqo")
                        text_lines.append("    idiv rbx")
                        if op == "%":
                            text_lines.append("    mov rax, rdx")
                    elif op == "&":
                        text_lines.append(f"    and rax, {rhs}")
                    elif op == "|":
                        text_lines.append(f"    or rax, {rhs}")
                    elif op == "^":
                        text_lines.append(f"    xor rax, {rhs}")
                    elif op == "<<":
                        text_lines.append(f"    mov rcx, {rhs}")
                        text_lines.append("    shl rax, cl")
                    elif op == ">>":
                        text_lines.append(f"    mov rcx, {rhs}")
                        text_lines.append("    sar rax, cl")
                    text_lines.append(f"    mov {dst}, rax")
                    continue
                if op in ("<", "<=", ">", ">=", "==", "!="):
                    dst = slot_of(inst.result or "tmp")
                    set_inst = {
                        "<": "setl", "<=": "setle", ">": "setg",
                        ">=": "setge", "==": "sete", "!=": "setne",
                    }[op]
                    text_lines.append(f"    mov rax, {operand_str(inst.arg1 or '0')}")
                    text_lines.append(f"    cmp rax, {operand_str(inst.arg2 or '0')}")
                    text_lines.append(f"    {set_inst} al")
                    text_lines.append("    movzx rax, al")
                    text_lines.append(f"    mov {dst}, rax")
                    continue
                if op == "ARRAY_DECL":
                    text_lines.append(f"    ; allocate array {inst.result}[{inst.arg2}] at [rbp - {slots.get(inst.result or '', 0)}]")
                    continue
                if op == "ARRAY_LOAD":
                    dst = slot_of(inst.result or "tmp")
                    base_off = slots.get(inst.arg1 or "", 0)
                    text_lines.append(f"    mov rcx, {operand_str(inst.arg2 or '0')}")
                    text_lines.append(f"    mov rax, QWORD PTR [rbp - {base_off} + rcx*8]")
                    text_lines.append(f"    mov {dst}, rax")
                    continue
                if op == "ARRAY_STORE":
                    base_off = slots.get(inst.result or "", 0)
                    text_lines.append(f"    mov rcx, {operand_str(inst.arg1 or '0')}")
                    text_lines.append(f"    mov rax, {operand_str(inst.arg2 or '0')}")
                    text_lines.append(f"    mov QWORD PTR [rbp - {base_off} + rcx*8], rax")
                    continue
                if op == "PARAM":
                    param_queue.append(inst.arg1 or "0")
                    continue
                if op == "CALL":
                    nargs = int(inst.arg2 or "0") if str(inst.arg2 or "").isdigit() else len(param_queue)
                    call_args = param_queue[-nargs:] if nargs else []
                    param_queue = param_queue[:-nargs] if nargs else param_queue
                    for idx_a, aval in enumerate(call_args):
                        if idx_a < len(arg_regs):
                            text_lines.append(f"    mov {arg_regs[idx_a]}, {operand_str(aval)}")
                        else:
                            text_lines.append(f"    push {operand_str(aval)}")
                    if inst.arg1 == "printf":
                        text_lines.append("    xor eax, eax")
                    text_lines.append(f"    call {inst.arg1}")
                    if inst.result:
                        text_lines.append(f"    mov {slot_of(inst.result)}, rax")
                    continue
                if op == "PRINT":
                    val = inst.arg1 or '""'
                    if val.startswith('"'):
                        text_lines.append(f"    lea rdi, [rip + {intern_string(val)}]")
                        text_lines.append("    xor eax, eax")
                        text_lines.append("    call printf")
                    else:
                        fmt = intern_string('"%lld"')
                        text_lines.append(f"    mov rsi, {operand_str(val)}")
                        text_lines.append(f"    lea rdi, [rip + {fmt}]")
                        text_lines.append("    xor eax, eax")
                        text_lines.append("    call printf")
                    continue
                if op == "READ":
                    fmt = intern_string('"%lld"')
                    dst_slot = slots.get(inst.result or "tmp")
                    if dst_slot is None:
                        slot_of(inst.result or "tmp")
                        dst_slot = slots[inst.result or "tmp"]
                    text_lines.append(f"    lea rsi, [rbp - {dst_slot}]")
                    text_lines.append(f"    lea rdi, [rip + {fmt}]")
                    text_lines.append("    xor eax, eax")
                    text_lines.append("    call scanf")
                    continue
                if op == "RETURN":
                    if inst.arg1 is not None:
                        text_lines.append(f"    mov rax, {operand_str(inst.arg1)}")
                    text_lines.append(f"    jmp .L_ret_{fn_name}")
                    continue
                if op == "CAST":
                    dst = slot_of(inst.result or "tmp")
                    text_lines.append(f"    mov rax, {operand_str(inst.arg1 or '0')}")
                    text_lines.append(f"    mov {dst}, rax")

        header = [
            "; Generated by 6-Phase Multi-Language Compiler (Phase 6: x86-64 Code Generator)",
            ".intel_syntax noprefix",
            "",
        ]
        if rodata:
            header.append(".section .rodata")
            header.extend(rodata)
            header.append("")
        header.append(".section .text")
        header.extend(text_lines)
        return "\n".join(header)

    # ------------------------------------------------------------------
    # Native Compilation & Execution (gcc / g++ / javac + java)
    # ------------------------------------------------------------------
    def _compile_and_run_native(
        self,
        source: str,
        language: Language,
        assembly: str,
        stdin_text: str,
        diagnostics: List[Diagnostic],
    ) -> CodeGenResult:
        with tempfile.TemporaryDirectory(prefix="cc_compile_") as tmpdir:
            if language == Language.C:
                src_path = os.path.join(tmpdir, "program.c")
                exe_path = os.path.join(tmpdir, "program.exe" if os.name == "nt" else "program")
                with open(src_path, "w", encoding="utf-8") as f:
                    f.write(source)
                compiler = shutil.which("gcc")
                if not compiler:
                    return self._missing_tool_result("gcc", assembly, diagnostics)
                compile_cmd = [compiler, src_path, "-O2", "-o", exe_path, "-lm"]
                run_cmd = [exe_path]

            elif language == Language.CPP:
                src_path = os.path.join(tmpdir, "program.cpp")
                exe_path = os.path.join(tmpdir, "program.exe" if os.name == "nt" else "program")
                with open(src_path, "w", encoding="utf-8") as f:
                    f.write(source)
                compiler = shutil.which("g++")
                if not compiler:
                    return self._missing_tool_result("g++", assembly, diagnostics)
                compile_cmd = [compiler, "-std=c++14", src_path, "-O2", "-o", exe_path]
                run_cmd = [exe_path]

            else:  # Java
                class_name = self._detect_java_class_name(source)
                src_path = os.path.join(tmpdir, f"{class_name}.java")
                with open(src_path, "w", encoding="utf-8") as f:
                    f.write(source)
                javac = shutil.which("javac")
                java_bin = shutil.which("java")
                if not javac or not java_bin:
                    return self._missing_tool_result("javac/java", assembly, diagnostics)
                compile_cmd = [javac, src_path]
                run_cmd = [java_bin, "-cp", tmpdir, class_name]

            compile_cmd_str = " ".join(shlex.quote(c) for c in compile_cmd)
            t0 = time.perf_counter()
            try:
                comp = subprocess.run(
                    compile_cmd,
                    capture_output=True,
                    text=True,
                    timeout=15,
                    cwd=tmpdir,
                )
            except subprocess.TimeoutExpired:
                diagnostics.append(
                    Diagnostic(phase="Code Generation", severity="error", message="Native compilation timed out.")
                )
                return CodeGenResult(
                    success=False,
                    assembly=assembly,
                    execution_backend="native",
                    compile_command=compile_cmd_str,
                    compile_stderr="Compilation timed out after 15 seconds.",
                    diagnostics=diagnostics,
                )
            compile_ms = (time.perf_counter() - t0) * 1000.0

            if comp.returncode != 0:
                diagnostics.append(
                    Diagnostic(
                        phase="Code Generation",
                        severity="error",
                        message=f"Native compiler exited with code {comp.returncode}.",
                    )
                )
                return CodeGenResult(
                    success=False,
                    assembly=assembly,
                    execution_backend="native",
                    compile_command=compile_cmd_str,
                    compile_stdout=comp.stdout,
                    compile_stderr=comp.stderr,
                    exit_code=comp.returncode,
                    compile_time_ms=compile_ms,
                    diagnostics=diagnostics,
                    summary={
                        "assembly_lines": len(assembly.splitlines()),
                        "executed": False,
                        "native_status": "compile_error",
                    },
                )

            # Execute compiled program with user stdin_text
            t1 = time.perf_counter()
            try:
                run = subprocess.run(
                    run_cmd,
                    input=stdin_text,
                    capture_output=True,
                    text=True,
                    timeout=10,
                    cwd=tmpdir,
                )
                run_ms = (time.perf_counter() - t1) * 1000.0
            except subprocess.TimeoutExpired:
                run_ms = (time.perf_counter() - t1) * 1000.0
                diagnostics.append(
                    Diagnostic(
                        phase="Code Generation",
                        severity="error",
                        message="Program execution timed out after 10 seconds (check for infinite loops or missing input in Input Box).",
                    )
                )
                return CodeGenResult(
                    success=False,
                    assembly=assembly,
                    execution_backend="native",
                    compile_command=compile_cmd_str,
                    compile_stdout=comp.stdout,
                    compile_stderr=comp.stderr,
                    program_stderr="Execution timed out after 10s. If your program expects input (scanf/cin/Scanner), enter it in the Input Box.",
                    compile_time_ms=compile_ms,
                    run_time_ms=run_ms,
                    diagnostics=diagnostics,
                )

            return CodeGenResult(
                success=True,
                assembly=assembly,
                execution_backend="native",
                compile_command=compile_cmd_str,
                compile_stdout=comp.stdout,
                compile_stderr=comp.stderr,
                program_stdout=run.stdout,
                program_stderr=run.stderr,
                exit_code=run.returncode,
                compile_time_ms=compile_ms,
                run_time_ms=run_ms,
                diagnostics=diagnostics,
                summary={
                    "assembly_lines": len(assembly.splitlines()),
                    "executed": True,
                    "native_status": "ok",
                    "exit_code": run.returncode,
                },
            )

    def _missing_tool_result(self, tool: str, assembly: str, diagnostics: List[Diagnostic]) -> CodeGenResult:
        diagnostics.append(
            Diagnostic(
                phase="Code Generation",
                severity="error",
                message=f"Required native toolchain '{tool}' was not found on PATH. You can switch Runtime to 'Built-in TAC VM'.",
            )
        )
        return CodeGenResult(
            success=False,
            assembly=assembly,
            execution_backend="native",
            compile_stderr=f"Toolchain '{tool}' not found on PATH.",
            diagnostics=diagnostics,
        )

    def _detect_java_class_name(self, source: str) -> str:
        # Strip comments first
        stripped = re.sub(r"//.*?$", "", source, flags=re.MULTILINE)
        stripped = re.sub(r"/\*.*?\*/", "", stripped, flags=re.DOTALL)
        pub = re.search(r"\bpublic\s+(?:final\s+|abstract\s+)?class\s+([A-Za-z_][A-Za-z0-9_]*)", stripped)
        if pub:
            return pub.group(1)
        any_cls = re.search(r"\bclass\s+([A-Za-z_][A-Za-z0-9_]*)", stripped)
        if any_cls:
            return any_cls.group(1)
        return "Main"

    # ------------------------------------------------------------------
    # Built-in TAC Virtual Machine (executes Optimized TAC directly!)
    # ------------------------------------------------------------------
    def _execute_tac_vm(
        self,
        insts: List[TACInstruction],
        assembly: str,
        stdin_text: str,
        diagnostics: List[Diagnostic],
    ) -> CodeGenResult:
        t0 = time.perf_counter()
        # Index functions and labels
        func_starts: Dict[str, int] = {}
        func_ends: Dict[str, int] = {}
        labels: Dict[str, int] = {}
        for idx, inst in enumerate(insts):
            if inst.op == "FUNC_BEGIN" and inst.arg1:
                func_starts[inst.arg1] = idx
            elif inst.op == "FUNC_END" and inst.arg1:
                func_ends[inst.arg1] = idx
            elif inst.op == "LABEL" and inst.result:
                labels[inst.result] = idx

        if "main" not in func_starts:
            diagnostics.append(
                Diagnostic(phase="Code Generation", severity="error", message="TAC VM: No 'main' function found.")
            )
            return CodeGenResult(
                success=False,
                assembly=assembly,
                execution_backend="tac_vm",
                program_stderr="TAC VM error: No 'main' function found.",
                diagnostics=diagnostics,
            )

        # Prepare input token stream and lines from stdin_text
        input_tokens = stdin_text.split()
        input_pos = 0
        output_chunks: List[str] = []

        def read_next(kind: str = "") -> Any:
            nonlocal input_pos
            if input_pos >= len(input_tokens):
                return 0
            tok = input_tokens[input_pos]
            input_pos += 1
            if kind in ("next", "nextLine"):
                return tok
            try:
                if "." in tok:
                    return float(tok)
                return int(tok)
            except ValueError:
                return tok

        def decode_literal(val: Optional[str], env: Dict[str, Any]) -> Any:
            if val is None:
                return 0
            if val in env:
                return env[val]
            if val == "true":
                return True
            if val == "false":
                return False
            if val in ("null", "nullptr", "NULL"):
                return None
            if len(val) >= 2 and val.startswith('"') and val.endswith('"'):
                return bytes(val[1:-1], "utf-8").decode("unicode_escape")
            if len(val) >= 2 and val.startswith("'") and val.endswith("'"):
                return bytes(val[1:-1], "utf-8").decode("unicode_escape")
            try:
                if val.lower().startswith("0x"):
                    return int(val, 16)
                if val.lower().startswith("0b"):
                    return int(val, 2)
                if "." in val or "e" in val.lower():
                    return float(val.rstrip("fFdDlL"))
                return int(val.rstrip("uUlL"))
            except ValueError:
                return val

        def run_function(fn_name: str, args: List[Any], depth: int = 0) -> Any:
            if depth > 200:
                raise RuntimeError("TAC VM recursion depth exceeded.")
            pc = func_starts[fn_name] + 1
            end_pc = func_ends.get(fn_name, len(insts))
            env: Dict[str, Any] = {}
            arrays: Dict[str, List[Any]] = {}
            param_idx = 0
            call_params: List[Any] = []
            steps = 0

            while pc < end_pc:
                steps += 1
                if steps > 200000:
                    raise RuntimeError("TAC VM instruction limit exceeded (possible infinite loop).")
                inst = insts[pc]
                op = inst.op

                if op == "DECL":
                    if inst.comment == "param" and param_idx < len(args):
                        env[inst.result or ""] = args[param_idx]
                        param_idx += 1
                    elif inst.arg2 is not None:
                        env[inst.result or ""] = decode_literal(inst.arg2, env)
                    else:
                        env[inst.result or ""] = 0
                elif op == "ARRAY_DECL":
                    sz = int(decode_literal(inst.arg2, env) or 0)
                    arrays[inst.result or ""] = [0] * max(0, sz)
                elif op == "ARRAY_LOAD":
                    idx = int(decode_literal(inst.arg2, env))
                    arr = arrays.get(inst.arg1 or "", [])
                    env[inst.result or ""] = arr[idx] if 0 <= idx < len(arr) else 0
                elif op == "ARRAY_STORE":
                    idx = int(decode_literal(inst.arg1, env))
                    val = decode_literal(inst.arg2, env)
                    arr = arrays.get(inst.result or "", [])
                    if 0 <= idx < len(arr):
                        arr[idx] = val
                elif op == "ASSIGN":
                    env[inst.result or ""] = decode_literal(inst.arg1, env)
                elif op == "CAST":
                    val = decode_literal(inst.arg1, env)
                    t = (inst.arg2 or "").lower()
                    if "int" in t or "long" in t:
                        env[inst.result or ""] = int(val)
                    elif "float" in t or "double" in t:
                        env[inst.result or ""] = float(val)
                    else:
                        env[inst.result or ""] = val
                elif op == "UNARY":
                    val = decode_literal(inst.arg1, env)
                    u = inst.arg2 or ""
                    if u == "-":
                        env[inst.result or ""] = -val
                    elif u == "+":
                        env[inst.result or ""] = +val
                    elif u == "!":
                        env[inst.result or ""] = not bool(val)
                    elif u == "~":
                        env[inst.result or ""] = ~int(val)
                    else:
                        env[inst.result or ""] = val
                elif op in ("+", "-", "*", "/", "%", "<", "<=", ">", ">=", "==", "!=", "&&", "||", "&", "|", "^", "<<", ">>"):
                    a = decode_literal(inst.arg1, env)
                    b = decode_literal(inst.arg2, env)
                    if op == "+":
                        env[inst.result or ""] = (str(a) + str(b)) if (isinstance(a, str) or isinstance(b, str)) else (a + b)
                    elif op == "-":
                        env[inst.result or ""] = a - b
                    elif op == "*":
                        env[inst.result or ""] = a * b
                    elif op == "/":
                        env[inst.result or ""] = (a // b) if (isinstance(a, int) and isinstance(b, int)) else (a / b)
                    elif op == "%":
                        env[inst.result or ""] = a % b
                    elif op == "<":
                        env[inst.result or ""] = a < b
                    elif op == "<=":
                        env[inst.result or ""] = a <= b
                    elif op == ">":
                        env[inst.result or ""] = a > b
                    elif op == ">=":
                        env[inst.result or ""] = a >= b
                    elif op == "==":
                        env[inst.result or ""] = a == b
                    elif op == "!=":
                        env[inst.result or ""] = a != b
                    elif op == "&&":
                        env[inst.result or ""] = bool(a) and bool(b)
                    elif op == "||":
                        env[inst.result or ""] = bool(a) or bool(b)
                    elif op == "&":
                        env[inst.result or ""] = int(a) & int(b)
                    elif op == "|":
                        env[inst.result or ""] = int(a) | int(b)
                    elif op == "^":
                        env[inst.result or ""] = int(a) ^ int(b)
                    elif op == "<<":
                        env[inst.result or ""] = int(a) << int(b)
                    elif op == ">>":
                        env[inst.result or ""] = int(a) >> int(b)
                elif op == "GOTO":
                    pc = labels[inst.result or ""]
                    continue
                elif op == "IF_FALSE":
                    if not bool(decode_literal(inst.arg1, env)):
                        pc = labels[inst.result or ""]
                        continue
                elif op == "IF_TRUE":
                    if bool(decode_literal(inst.arg1, env)):
                        pc = labels[inst.result or ""]
                        continue
                elif op == "PARAM":
                    call_params.append(decode_literal(inst.arg1, env))
                elif op == "CALL":
                    nargs = int(inst.arg2 or "0") if str(inst.arg2 or "").isdigit() else len(call_params)
                    cargs = call_params[-nargs:] if nargs else []
                    call_params = call_params[:-nargs] if nargs else call_params
                    fn = inst.arg1 or ""
                    if fn in ("printf", "System.out.printf"):
                        fmt = str(cargs[0]) if cargs else ""
                        output_chunks.append(self._format_printf(fmt, cargs[1:]))
                    elif fn == "puts":
                        output_chunks.append(str(cargs[0] if cargs else "") + "\n")
                    elif fn in func_starts:
                        ret = run_function(fn, cargs, depth + 1)
                        if inst.result:
                            env[inst.result] = ret
                    elif fn in ("abs", "Math.abs") and cargs:
                        if inst.result:
                            env[inst.result] = abs(cargs[0])
                    elif fn in ("sqrt", "Math.sqrt") and cargs:
                        import math
                        if inst.result:
                            env[inst.result] = math.sqrt(cargs[0])
                    elif fn in ("pow", "Math.pow") and len(cargs) >= 2:
                        if inst.result:
                            env[inst.result] = pow(cargs[0], cargs[1])
                    elif fn in ("max", "Math.max") and len(cargs) >= 2:
                        if inst.result:
                            env[inst.result] = max(cargs[0], cargs[1])
                    elif fn in ("min", "Math.min") and len(cargs) >= 2:
                        if inst.result:
                            env[inst.result] = min(cargs[0], cargs[1])
                elif op == "PRINT":
                    val = decode_literal(inst.arg1, env)
                    if isinstance(val, bool):
                        output_chunks.append("true" if val else "false")
                    else:
                        output_chunks.append(str(val))
                elif op == "READ":
                    env[inst.result or ""] = read_next(inst.arg1 or "")
                elif op == "RETURN":
                    return decode_literal(inst.arg1, env) if inst.arg1 is not None else 0
                pc += 1
            return 0

        try:
            exit_val = run_function("main", [])
            run_ms = (time.perf_counter() - t0) * 1000.0
            exit_code = int(exit_val) if isinstance(exit_val, (int, float)) else 0
            return CodeGenResult(
                success=True,
                assembly=assembly,
                execution_backend="tac_vm",
                compile_command="Built-in 6-Phase TAC Virtual Machine",
                program_stdout="".join(output_chunks),
                exit_code=exit_code,
                run_time_ms=run_ms,
                diagnostics=diagnostics,
                summary={
                    "assembly_lines": len(assembly.splitlines()),
                    "executed": True,
                    "vm_status": "ok",
                    "exit_code": exit_code,
                },
            )
        except Exception as exc:
            run_ms = (time.perf_counter() - t0) * 1000.0
            diagnostics.append(Diagnostic(phase="Code Generation", severity="error", message=f"TAC VM runtime error: {exc}"))
            return CodeGenResult(
                success=False,
                assembly=assembly,
                execution_backend="tac_vm",
                compile_command="Built-in 6-Phase TAC Virtual Machine",
                program_stdout="".join(output_chunks),
                program_stderr=f"TAC VM Runtime Error: {exc}",
                exit_code=1,
                run_time_ms=run_ms,
                diagnostics=diagnostics,
            )

    def _format_printf(self, fmt: str, args: List[Any]) -> str:
        idx = 0

        def repl(m: re.Match[str]) -> str:
            nonlocal idx
            spec = m.group(0)
            if spec == "%%":
                return "%"
            if idx >= len(args):
                return spec
            val = args[idx]
            idx += 1
            try:
                if spec.endswith(("d", "i", "ld", "lld")):
                    return str(int(val))
                if spec.endswith(("f", "lf")):
                    prec_m = re.search(r"\.(\d+)", spec)
                    prec = int(prec_m.group(1)) if prec_m else 6
                    return f"{float(val):.{prec}f}"
                if spec.endswith("c"):
                    return val if isinstance(val, str) and len(val) == 1 else chr(int(val))
                if spec.endswith("s"):
                    return str(val)
            except Exception:
                return str(val)
            return str(val)

        return re.sub(r"%(?:%|[+-]?\d*(?:\.\d+)?(?:ll|l)?[diufcs])", repl, fmt)


def run_code_generation(
    source: str,
    language: Language,
    optimized_tac: List[TACInstruction],
    stdin_text: str = "",
    backend: str = "native",
    execute: bool = True,
) -> CodeGenResult:
    """Convenience entry point for Phase 6."""
    return CodeGenerator().generate_and_execute(
        source=source,
        language=language,
        optimized_tac=optimized_tac,
        stdin_text=stdin_text,
        backend=backend,
        execute=execute,
    )
