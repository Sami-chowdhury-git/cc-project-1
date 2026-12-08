"""Shared data models for the 6-phase C / C++ / Java compiler."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class Language(str, Enum):
    C = "c"
    CPP = "cpp"
    JAVA = "java"

    @classmethod
    def normalize(cls, value: str) -> "Language":
        v = (value or "").strip().lower()
        if v in ("c",):
            return cls.C
        if v in ("cpp", "c++", "cc", "cxx"):
            return cls.CPP
        if v in ("java",):
            return cls.JAVA
        raise ValueError(f"Unsupported language: {value!r}. Expected 'c', 'cpp', or 'java'.")


@dataclass
class Diagnostic:
    phase: str
    severity: str  # "error" | "warning" | "info"
    message: str
    line: int = 0
    column: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def format(self) -> str:
        loc = f" (line {self.line}, col {self.column})" if self.line > 0 else ""
        return f"[{self.phase}] {self.severity.upper()}{loc}: {self.message}"


@dataclass
class Token:
    index: int
    token_type: str
    lexeme: str
    line: int
    column: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ASTNode:
    kind: str
    line: int = 0
    column: int = 0
    value: Optional[Any] = None
    data_type: Optional[str] = None
    attributes: Dict[str, Any] = field(default_factory=dict)
    children: List["ASTNode"] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "line": self.line,
            "column": self.column,
            "value": self.value,
            "data_type": self.data_type,
            "attributes": dict(self.attributes),
            "children": [c.to_dict() for c in self.children],
        }

    def format_tree(self, indent: int = 0) -> str:
        pad = "  " * indent
        parts = [self.kind]
        if self.value is not None:
            parts.append(repr(self.value))
        if self.data_type:
            parts.append(f"<{self.data_type}>")
        if self.attributes:
            attrs = ", ".join(f"{k}={v!r}" for k, v in self.attributes.items())
            parts.append(f"[{attrs}]")
        line_str = f" @L{self.line}:{self.column}" if self.line else ""
        lines = [f"{pad}{' '.join(parts)}{line_str}"]
        for child in self.children:
            lines.append(child.format_tree(indent + 1))
        return "\n".join(lines)


@dataclass
class SymbolEntry:
    name: str
    kind: str  # "variable" | "parameter" | "function" | "class" | "struct" | "array" | "builtin"
    data_type: str
    scope: str
    scope_level: int
    line: int
    column: int
    initialized: bool = False
    used: bool = False
    size: Optional[str] = None
    params: Optional[List[str]] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TACInstruction:
    index: int
    op: str
    arg1: Optional[str] = None
    arg2: Optional[str] = None
    result: Optional[str] = None
    raw: str = ""
    comment: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def format(self) -> str:
        if self.raw:
            return f"{self.raw}   # {self.comment}" if self.comment else self.raw
        text = self._render()
        return f"{text}   # {self.comment}" if self.comment else text

    def _render(self) -> str:
        op = self.op
        if op == "LABEL":
            return f"{self.result}:"
        if op == "FUNC_BEGIN":
            return f"FUNC_BEGIN {self.arg1}:"
        if op == "FUNC_END":
            return f"FUNC_END {self.arg1}"
        if op == "GOTO":
            return f"goto {self.result}"
        if op == "IF_FALSE":
            return f"if_false {self.arg1} goto {self.result}"
        if op == "IF_TRUE":
            return f"if_true {self.arg1} goto {self.result}"
        if op == "PARAM":
            return f"param {self.arg1}"
        if op == "CALL":
            if self.result:
                return f"{self.result} = call {self.arg1}, {self.arg2 or 0}"
            return f"call {self.arg1}, {self.arg2 or 0}"
        if op == "RETURN":
            return f"return {self.arg1}" if self.arg1 is not None else "return"
        if op == "PRINT":
            return f"print {self.arg1}"
        if op == "READ":
            return f"read {self.result}"
        if op == "DECL":
            return f"decl {self.arg1} {self.result}" + (f" = {self.arg2}" if self.arg2 is not None else "")
        if op == "ARRAY_DECL":
            return f"array {self.arg1} {self.result}[{self.arg2}]"
        if op == "ARRAY_LOAD":
            return f"{self.result} = {self.arg1}[{self.arg2}]"
        if op == "ARRAY_STORE":
            return f"{self.result}[{self.arg1}] = {self.arg2}"
        if op == "ASSIGN":
            return f"{self.result} = {self.arg1}"
        if op == "UNARY":
            return f"{self.result} = {self.arg2} {self.arg1}"
        if op == "CAST":
            return f"{self.result} = ({self.arg2}) {self.arg1}"
        if op == "NOP":
            return "nop"
        if self.arg2 is not None and self.result is not None:
            return f"{self.result} = {self.arg1} {op} {self.arg2}"
        if self.result is not None and self.arg1 is not None:
            return f"{self.result} = {op} {self.arg1}"
        return f"{op} {self.arg1 or ''} {self.arg2 or ''} {self.result or ''}".strip()


@dataclass
class OptimizationPassLog:
    pass_name: str
    description: str
    before: str
    after: str
    line_index: int = -1

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class LexerResult:
    success: bool
    tokens: List[Token] = field(default_factory=list)
    diagnostics: List[Diagnostic] = field(default_factory=list)
    summary: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "tokens": [t.to_dict() for t in self.tokens],
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "summary": dict(self.summary),
        }


@dataclass
class ParserResult:
    success: bool
    ast: Optional[ASTNode] = None
    ast_text: str = ""
    diagnostics: List[Diagnostic] = field(default_factory=list)
    summary: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "ast": self.ast.to_dict() if self.ast else None,
            "ast_text": self.ast_text,
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "summary": dict(self.summary),
        }


@dataclass
class SemanticResult:
    success: bool
    symbols: List[SymbolEntry] = field(default_factory=list)
    annotated_ast: Optional[ASTNode] = None
    diagnostics: List[Diagnostic] = field(default_factory=list)
    summary: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "symbols": [s.to_dict() for s in self.symbols],
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "summary": dict(self.summary),
        }


@dataclass
class ICGResult:
    success: bool
    instructions: List[TACInstruction] = field(default_factory=list)
    quadruples: List[Dict[str, Any]] = field(default_factory=list)
    tac_text: str = ""
    diagnostics: List[Diagnostic] = field(default_factory=list)
    summary: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "instructions": [i.to_dict() for i in self.instructions],
            "quadruples": list(self.quadruples),
            "tac_text": self.tac_text,
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "summary": dict(self.summary),
        }


@dataclass
class OptimizerResult:
    success: bool
    original_instructions: List[TACInstruction] = field(default_factory=list)
    optimized_instructions: List[TACInstruction] = field(default_factory=list)
    original_tac_text: str = ""
    optimized_tac_text: str = ""
    logs: List[OptimizationPassLog] = field(default_factory=list)
    diagnostics: List[Diagnostic] = field(default_factory=list)
    summary: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "original_instructions": [i.to_dict() for i in self.original_instructions],
            "optimized_instructions": [i.to_dict() for i in self.optimized_instructions],
            "original_tac_text": self.original_tac_text,
            "optimized_tac_text": self.optimized_tac_text,
            "logs": [l.to_dict() for l in self.logs],
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "summary": dict(self.summary),
        }


@dataclass
class CodeGenResult:
    success: bool
    assembly: str = ""
    target_language: str = "x86-64 Assembly (AT&T/Intel-style)"
    execution_backend: str = "native"
    compile_command: str = ""
    compile_stdout: str = ""
    compile_stderr: str = ""
    program_stdout: str = ""
    program_stderr: str = ""
    exit_code: Optional[int] = None
    compile_time_ms: float = 0.0
    run_time_ms: float = 0.0
    diagnostics: List[Diagnostic] = field(default_factory=list)
    summary: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "assembly": self.assembly,
            "target_language": self.target_language,
            "execution_backend": self.execution_backend,
            "compile_command": self.compile_command,
            "compile_stdout": self.compile_stdout,
            "compile_stderr": self.compile_stderr,
            "program_stdout": self.program_stdout,
            "program_stderr": self.program_stderr,
            "exit_code": self.exit_code,
            "compile_time_ms": round(self.compile_time_ms, 2),
            "run_time_ms": round(self.run_time_ms, 2),
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "summary": dict(self.summary),
        }


@dataclass
class CompilationResult:
    language: str
    success: bool
    failed_phase: Optional[str] = None
    phase1_lexical: Optional[LexerResult] = None
    phase2_syntax: Optional[ParserResult] = None
    phase3_semantic: Optional[SemanticResult] = None
    phase4_icg: Optional[ICGResult] = None
    phase5_optimization: Optional[OptimizerResult] = None
    phase6_codegen: Optional[CodeGenResult] = None
    diagnostics: List[Diagnostic] = field(default_factory=list)
    expects_input: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "language": self.language,
            "success": self.success,
            "failed_phase": self.failed_phase,
            "expects_input": self.expects_input,
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "phase1_lexical": self.phase1_lexical.to_dict() if self.phase1_lexical else None,
            "phase2_syntax": self.phase2_syntax.to_dict() if self.phase2_syntax else None,
            "phase3_semantic": self.phase3_semantic.to_dict() if self.phase3_semantic else None,
            "phase4_icg": self.phase4_icg.to_dict() if self.phase4_icg else None,
            "phase5_optimization": self.phase5_optimization.to_dict() if self.phase5_optimization else None,
            "phase6_codegen": self.phase6_codegen.to_dict() if self.phase6_codegen else None,
        }
