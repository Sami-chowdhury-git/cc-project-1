"""Phase 1: Lexical Analysis for C, C++, and Java."""

from __future__ import annotations

from collections import Counter
from typing import Dict, List, Set

from .models import Diagnostic, Language, LexerResult, Token

COMMON_KEYWORDS: Set[str] = {
    "break", "case", "char", "const", "continue", "default", "do", "double",
    "else", "enum", "false", "float", "for", "if", "int", "long", "return",
    "short", "static", "switch", "true", "void", "while",
}

C_KEYWORDS: Set[str] = COMMON_KEYWORDS | {
    "auto", "extern", "goto", "register", "signed", "sizeof", "struct",
    "typedef", "union", "unsigned", "volatile", "NULL",
}

CPP_KEYWORDS: Set[str] = C_KEYWORDS | {
    "bool", "catch", "class", "constexpr", "delete", "explicit", "friend",
    "inline", "mutable", "namespace", "new", "nullptr", "operator", "override",
    "private", "protected", "public", "template", "this", "throw", "try",
    "typename", "using", "virtual", "wchar_t",
}

JAVA_KEYWORDS: Set[str] = COMMON_KEYWORDS | {
    "abstract", "assert", "boolean", "byte", "catch", "class", "extends",
    "final", "finally", "implements", "import", "instanceof", "interface",
    "native", "new", "null", "package", "private", "protected", "public",
    "super", "synchronized", "this", "throw", "throws", "transient", "try",
    "volatile",
}

TYPE_KEYWORDS: Set[str] = {
    "void", "int", "float", "double", "char", "bool", "boolean", "byte",
    "short", "long", "signed", "unsigned", "auto", "wchar_t",
}

THREE_CHAR_OPS = {"<<=", ">>=", ">>>", "..."}
TWO_CHAR_OPS = {
    "++", "--", "==", "!=", "<=", ">=", "&&", "||", "+=", "-=", "*=",
    "/=", "%=", "&=", "|=", "^=", "<<", ">>", "::", "->",
}
ONE_CHAR_OPS = set("+-*/%=<>!&|^~?:.")
DELIMITERS = set("(){}[];,")


class LexicalAnalyzer:
    """Character-by-character scanner producing tokens for C, C++, and Java."""

    def __init__(self, language: Language) -> None:
        self.language = language
        if language == Language.C:
            self.keywords = C_KEYWORDS
        elif language == Language.CPP:
            self.keywords = CPP_KEYWORDS
        else:
            self.keywords = JAVA_KEYWORDS

    def tokenize(self, source: str) -> LexerResult:
        tokens: List[Token] = []
        diagnostics: List[Diagnostic] = []

        n = len(source)
        i = 0
        line = 1
        col = 1
        token_idx = 0

        def advance(count: int = 1) -> None:
            nonlocal i, line, col
            for _ in range(count):
                if i < n:
                    if source[i] == "\n":
                        line += 1
                        col = 1
                    else:
                        col += 1
                    i += 1

        def add_token(ttype: str, lexeme: str, start_line: int, start_col: int) -> None:
            nonlocal token_idx
            token_idx += 1
            tokens.append(
                Token(
                    index=token_idx,
                    token_type=ttype,
                    lexeme=lexeme,
                    line=start_line,
                    column=start_col,
                )
            )

        while i < n:
            ch = source[i]

            # Whitespace
            if ch in " \t\r\n\f\v":
                advance(1)
                continue

            start_line, start_col = line, col

            # Single-line comment //
            if ch == "/" and i + 1 < n and source[i + 1] == "/":
                while i < n and source[i] != "\n":
                    advance(1)
                continue

            # Multi-line comment /* ... */
            if ch == "/" and i + 1 < n and source[i + 1] == "*":
                advance(2)
                closed = False
                while i < n:
                    if source[i] == "*" and i + 1 < n and source[i + 1] == "/":
                        advance(2)
                        closed = True
                        break
                    advance(1)
                if not closed:
                    diagnostics.append(
                        Diagnostic(
                            phase="Lexical Analysis",
                            severity="error",
                            message="Unterminated multi-line comment '/* ... */'.",
                            line=start_line,
                            column=start_col,
                        )
                    )
                continue

            # C / C++ Preprocessor directive (#include, #define, etc.)
            if ch == "#":
                if self.language in (Language.C, Language.CPP):
                    buf = []
                    while i < n and source[i] != "\n":
                        # Handle line continuation backslash
                        if source[i] == "\\" and i + 1 < n and source[i + 1] == "\n":
                            buf.append("\\\n")
                            advance(2)
                            continue
                        if source[i] == "\\" and i + 2 < n and source[i + 1] == "\r" and source[i + 2] == "\n":
                            buf.append("\\\r\n")
                            advance(3)
                            continue
                        buf.append(source[i])
                        advance(1)
                    add_token("PREPROCESSOR", "".join(buf).strip(), start_line, start_col)
                    continue
                else:
                    diagnostics.append(
                        Diagnostic(
                            phase="Lexical Analysis",
                            severity="error",
                            message="Unexpected character '#' in Java source code.",
                            line=start_line,
                            column=start_col,
                        )
                    )
                    advance(1)
                    continue

            # Java annotations (@Override, etc.)
            if ch == "@":
                if self.language == Language.JAVA:
                    advance(1)
                    ident = []
                    while i < n and (source[i].isalnum() or source[i] == "_"):
                        ident.append(source[i])
                        advance(1)
                    add_token("ANNOTATION", "@" + "".join(ident), start_line, start_col)
                    continue
                diagnostics.append(
                    Diagnostic(
                        phase="Lexical Analysis",
                        severity="error",
                        message=f"Unexpected character '@' in {self.language.value.upper()} source.",
                        line=start_line,
                        column=start_col,
                    )
                )
                advance(1)
                continue

            # String literal "..."
            if ch == '"':
                buf = ['"']
                advance(1)
                closed = False
                while i < n:
                    c = source[i]
                    if c == "\n":
                        break
                    if c == "\\":
                        buf.append(c)
                        advance(1)
                        if i < n:
                            buf.append(source[i])
                            advance(1)
                        continue
                    buf.append(c)
                    advance(1)
                    if c == '"':
                        closed = True
                        break
                if not closed:
                    diagnostics.append(
                        Diagnostic(
                            phase="Lexical Analysis",
                            severity="error",
                            message="Unterminated string literal.",
                            line=start_line,
                            column=start_col,
                        )
                    )
                else:
                    add_token("STRING_LITERAL", "".join(buf), start_line, start_col)
                continue

            # Char literal '...'
            if ch == "'":
                buf = ["'"]
                advance(1)
                closed = False
                while i < n:
                    c = source[i]
                    if c == "\n":
                        break
                    if c == "\\":
                        buf.append(c)
                        advance(1)
                        if i < n:
                            buf.append(source[i])
                            advance(1)
                        continue
                    buf.append(c)
                    advance(1)
                    if c == "'":
                        closed = True
                        break
                if not closed:
                    diagnostics.append(
                        Diagnostic(
                            phase="Lexical Analysis",
                            severity="error",
                            message="Unterminated character literal.",
                            line=start_line,
                            column=start_col,
                        )
                    )
                elif len("".join(buf)) == 2:
                    diagnostics.append(
                        Diagnostic(
                            phase="Lexical Analysis",
                            severity="error",
                            message="Empty character literal ''.",
                            line=start_line,
                            column=start_col,
                        )
                    )
                else:
                    add_token("CHAR_LITERAL", "".join(buf), start_line, start_col)
                continue

            # Numeric literals (int or float, including .5)
            if ch.isdigit() or (ch == "." and i + 1 < n and source[i + 1].isdigit()):
                lexeme, is_float, err = self._scan_number(source, i)
                advance(len(lexeme))
                if err:
                    diagnostics.append(
                        Diagnostic(
                            phase="Lexical Analysis",
                            severity="error",
                            message=err,
                            line=start_line,
                            column=start_col,
                        )
                    )
                else:
                    add_token(
                        "FLOAT_LITERAL" if is_float else "INT_LITERAL",
                        lexeme,
                        start_line,
                        start_col,
                    )
                continue

            # Identifiers and Keywords
            if ch.isalpha() or ch in ("_", "$"):
                start = i
                while i < n and (source[i].isalnum() or source[i] in ("_", "$")):
                    advance(1)
                lexeme = source[start:i]
                if lexeme in ("true", "false"):
                    add_token("BOOL_LITERAL", lexeme, start_line, start_col)
                elif lexeme in TYPE_KEYWORDS:
                    add_token("TYPE_KEYWORD", lexeme, start_line, start_col)
                elif lexeme in self.keywords:
                    add_token("KEYWORD", lexeme, start_line, start_col)
                else:
                    add_token("IDENTIFIER", lexeme, start_line, start_col)
                continue

            # 3-char operators
            if i + 3 <= n and source[i : i + 3] in THREE_CHAR_OPS:
                op = source[i : i + 3]
                advance(3)
                add_token("OPERATOR", op, start_line, start_col)
                continue

            # 2-char operators
            if i + 2 <= n and source[i : i + 2] in TWO_CHAR_OPS:
                op = source[i : i + 2]
                advance(2)
                add_token("OPERATOR", op, start_line, start_col)
                continue

            # 1-char operators
            if ch in ONE_CHAR_OPS:
                advance(1)
                add_token("OPERATOR", ch, start_line, start_col)
                continue

            # Delimiters / Punctuators
            if ch in DELIMITERS:
                advance(1)
                add_token("DELIMITER", ch, start_line, start_col)
                continue

            # Invalid character
            diagnostics.append(
                Diagnostic(
                    phase="Lexical Analysis",
                    severity="error",
                    message=f"Invalid or unexpected character {ch!r}.",
                    line=start_line,
                    column=start_col,
                )
            )
            advance(1)

        counts = Counter(t.token_type for t in tokens)
        has_errors = any(d.severity == "error" for d in diagnostics)
        return LexerResult(
            success=not has_errors,
            tokens=tokens,
            diagnostics=diagnostics,
            summary={
                "total_tokens": len(tokens),
                "by_type": dict(counts),
                "lines_scanned": line,
                "error_count": sum(1 for d in diagnostics if d.severity == "error"),
            },
        )

    def _scan_number(self, source: str, start: int) -> tuple[str, bool, str | None]:
        n = len(source)
        i = start
        is_float = False

        # Hex / Binary / Octal
        if source[i] == "0" and i + 1 < n and source[i + 1] in ("x", "X"):
            i += 2
            hex_start = i
            while i < n and (source[i] in "0123456789abcdefABCDEF_"):
                i += 1
            if i == hex_start:
                return source[start:i], False, "Invalid hexadecimal literal."
            while i < n and source[i] in ("u", "U", "l", "L"):
                i += 1
            if i < n and (source[i].isalpha() or source[i] == "_"):
                while i < n and (source[i].isalnum() or source[i] == "_"):
                    i += 1
                return source[start:i], False, f"Invalid suffix on hexadecimal literal '{source[start:i]}'."
            return source[start:i], False, None

        if source[i] == "0" and i + 1 < n and source[i + 1] in ("b", "B"):
            i += 2
            bin_start = i
            while i < n and source[i] in ("0", "1", "_"):
                i += 1
            if i == bin_start:
                return source[start:i], False, "Invalid binary literal."
            while i < n and source[i] in ("u", "U", "l", "L"):
                i += 1
            if i < n and (source[i].isalnum() or source[i] == "_"):
                while i < n and (source[i].isalnum() or source[i] == "_"):
                    i += 1
                return source[start:i], False, f"Invalid binary literal '{source[start:i]}'."
            return source[start:i], False, None

        # Decimal digits before dot
        while i < n and (source[i].isdigit() or source[i] == "_"):
            i += 1

        # Fractional part
        if i < n and source[i] == ".":
            if i + 1 < n and source[i + 1] == ".":
                # Could be '..' or '...'
                return source[start:i], False, None
            is_float = True
            i += 1
            while i < n and (source[i].isdigit() or source[i] == "_"):
                i += 1

        # Exponent part
        if i < n and source[i] in ("e", "E"):
            is_float = True
            i += 1
            if i < n and source[i] in ("+", "-"):
                i += 1
            exp_start = i
            while i < n and (source[i].isdigit() or source[i] == "_"):
                i += 1
            if i == exp_start:
                return source[start:i], True, f"Malformed floating-point exponent '{source[start:i]}'."

        # Type suffixes
        if is_float:
            if i < n and source[i] in ("f", "F", "d", "D", "l", "L"):
                i += 1
        else:
            while i < n and source[i] in ("u", "U", "l", "L"):
                i += 1

        # Stray alphanumeric right after number (e.g. 123abc)
        if i < n and (source[i].isalpha() or source[i] == "_"):
            while i < n and (source[i].isalnum() or source[i] == "_"):
                i += 1
            return source[start:i], is_float, f"Invalid numeric literal '{source[start:i]}'."

        return source[start:i], is_float, None


def run_lexical_analysis(source: str, language: Language) -> LexerResult:
    """Convenience entry point for Phase 1."""
    return LexicalAnalyzer(language).tokenize(source)
