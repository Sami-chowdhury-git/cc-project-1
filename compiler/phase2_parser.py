"""Phase 2: Syntax Analysis (Recursive Descent Parser & AST Builder) for C, C++, and Java."""

from __future__ import annotations

from typing import List, Optional, Set, Tuple

from .models import ASTNode, Diagnostic, Language, ParserResult, Token

MODIFIER_KEYWORDS: Set[str] = {
    "public", "private", "protected", "static", "final", "const", "constexpr",
    "virtual", "inline", "extern", "abstract", "synchronized", "override",
    "volatile", "register", "mutable", "explicit", "native", "transient",
}

TYPE_MODIFIER_KEYWORDS: Set[str] = {"unsigned", "signed", "short", "long"}

KNOWN_BUILTIN_TYPES: Set[str] = {
    "String", "Object", "Integer", "Double", "Float", "Long", "Boolean", "Character",
    "Scanner", "BufferedReader", "InputStreamReader", "StringBuilder", "StringBuffer",
    "ArrayList", "LinkedList", "HashMap", "HashSet", "List", "Map", "Set", "Arrays",
    "Math", "System", "Exception",
    "string", "vector", "map", "unordered_map", "set", "unordered_set", "pair",
    "size_t", "ptrdiff_t", "int8_t", "int16_t", "int32_t", "int64_t",
    "uint8_t", "uint16_t", "uint32_t", "uint64_t", "FILE",
}

ASSIGN_OPS: Set[str] = {
    "=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>=",
}


class ParseError(Exception):
    def __init__(self, message: str, token: Optional[Token]) -> None:
        super().__init__(message)
        self.message = message
        self.token = token


class SyntaxAnalyzer:
    """Recursive descent parser building an AST for C, C++, and Java."""

    def __init__(self, language: Language) -> None:
        self.language = language
        self.tokens: List[Token] = []
        self.pos: int = 0
        self.diagnostics: List[Diagnostic] = []
        self.known_types: Set[str] = set(KNOWN_BUILTIN_TYPES)
        self.pending_gt_count: int = 0  # Tracks split '>>' inside generic type arguments

    def parse(self, tokens: List[Token]) -> ParserResult:
        self.tokens = list(tokens)
        self.pos = 0
        self.diagnostics = []
        self.known_types = set(KNOWN_BUILTIN_TYPES)
        self.pending_gt_count = 0

        children: List[ASTNode] = []
        while not self._at_end():
            try:
                node = self._parse_top_level()
                if node is not None:
                    children.append(node)
            except ParseError as err:
                tok = err.token or self._last_token()
                line = tok.line if tok else 1
                col = tok.column if tok else 1
                self.diagnostics.append(
                    Diagnostic(
                        phase="Syntax Analysis",
                        severity="error",
                        message=err.message,
                        line=line,
                        column=col,
                    )
                )
                self._synchronize_top_level()

        program = ASTNode(
            kind="Program",
            line=tokens[0].line if tokens else 1,
            column=tokens[0].column if tokens else 1,
            attributes={"language": self.language.value},
            children=children,
        )

        has_errors = any(d.severity == "error" for d in self.diagnostics)
        node_count = self._count_nodes(program)
        return ParserResult(
            success=not has_errors,
            ast=program,
            ast_text=program.format_tree(),
            diagnostics=self.diagnostics,
            summary={
                "total_ast_nodes": node_count,
                "top_level_items": len(children),
                "error_count": sum(1 for d in self.diagnostics if d.severity == "error"),
            },
        )

    # ------------------------------------------------------------------
    # Token navigation helpers
    # ------------------------------------------------------------------
    def _at_end(self) -> bool:
        return self.pos >= len(self.tokens) and self.pending_gt_count == 0

    def _peek(self, offset: int = 0) -> Optional[Token]:
        idx = self.pos + offset
        if 0 <= idx < len(self.tokens):
            return self.tokens[idx]
        return None

    def _last_token(self) -> Optional[Token]:
        if self.tokens:
            idx = max(0, min(self.pos - 1, len(self.tokens) - 1))
            return self.tokens[idx]
        return None

    def _advance(self) -> Token:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def _check(self, lexeme: str, offset: int = 0) -> bool:
        tok = self._peek(offset)
        return tok is not None and tok.lexeme == lexeme

    def _check_type(self, ttype: str, offset: int = 0) -> bool:
        tok = self._peek(offset)
        return tok is not None and tok.token_type == ttype

    def _match(self, *lexemes: str) -> Optional[Token]:
        tok = self._peek()
        if tok is not None and tok.lexeme in lexemes:
            self.pos += 1
            return tok
        return None

    def _expect(self, lexeme: str, msg: Optional[str] = None) -> Token:
        tok = self._peek()
        if tok is not None and tok.lexeme == lexeme:
            self.pos += 1
            return tok
        found = f"'{tok.lexeme}'" if tok else "end of file"
        raise ParseError(msg or f"Expected '{lexeme}', got {found}.", tok)

    def _expect_type(self, ttype: str, desc: str) -> Token:
        tok = self._peek()
        if tok is not None and tok.token_type == ttype:
            self.pos += 1
            return tok
        found = f"'{tok.lexeme}'" if tok else "end of file"
        raise ParseError(f"Expected {desc}, got {found}.", tok)

    def _synchronize_top_level(self) -> None:
        while not self._at_end():
            tok = self._peek()
            if tok and tok.lexeme in (";", "}"):
                self._advance()
                return
            if tok and tok.lexeme in ("class", "struct", "enum", "public", "private", "int", "void", "import", "package"):
                return
            self._advance()

    def _synchronize_stmt(self) -> None:
        while not self._at_end():
            tok = self._peek()
            if tok and tok.lexeme == ";":
                self._advance()
                return
            if tok and tok.lexeme == "}":
                return
            if tok and tok.lexeme in ("if", "while", "for", "do", "switch", "return", "break", "continue"):
                return
            self._advance()

    # ------------------------------------------------------------------
    # Top-level parsing
    # ------------------------------------------------------------------
    def _parse_top_level(self) -> Optional[ASTNode]:
        tok = self._peek()
        if tok is None:
            return None

        if tok.token_type == "PREPROCESSOR":
            self._advance()
            return ASTNode(
                kind="PreprocessorDirective",
                line=tok.line,
                column=tok.column,
                value=tok.lexeme,
            )

        if tok.lexeme == ";":
            self._advance()
            return None

        if tok.lexeme == "package":
            return self._parse_package_decl()

        if tok.lexeme == "import":
            return self._parse_import_decl()

        if tok.lexeme == "using":
            return self._parse_using_decl()

        if tok.lexeme == "typedef":
            return self._parse_typedef_decl()

        # Annotations and modifiers
        annotations, modifiers, first_tok = self._parse_modifiers()
        next_tok = self._peek()
        if next_tok is None:
            raise ParseError("Unexpected end of file after modifiers.", first_tok)

        if next_tok.lexeme == "class":
            return self._parse_class_decl(modifiers, annotations)
        if next_tok.lexeme == "interface":
            return self._parse_class_decl(modifiers, annotations, is_interface=True)
        if next_tok.lexeme == "struct":
            # Could be `struct Point { ... };` or `struct Point p;` or `struct Point foo()`
            if self._looks_like_struct_or_enum_def("struct"):
                return self._parse_struct_decl(modifiers)
        if next_tok.lexeme == "enum":
            if self._looks_like_struct_or_enum_def("enum"):
                return self._parse_enum_decl(modifiers)

        # Otherwise: Function declaration/definition or global variable declaration
        return self._parse_decl_or_function(modifiers, annotations)

    def _looks_like_struct_or_enum_def(self, kw: str) -> bool:
        # struct Name { ... } or struct { ... }
        t1 = self._peek(1)
        t2 = self._peek(2)
        if t1 and t1.lexeme == "{":
            return True
        if t1 and t1.token_type == "IDENTIFIER" and t2 and t2.lexeme in ("{", ":"):
            return True
        return False

    def _parse_package_decl(self) -> ASTNode:
        kw = self._expect("package")
        parts = [self._expect_type("IDENTIFIER", "package name").lexeme]
        while self._match("."):
            parts.append(self._expect_type("IDENTIFIER", "package segment").lexeme)
        self._expect(";")
        return ASTNode(kind="PackageDecl", line=kw.line, column=kw.column, value=".".join(parts))

    def _parse_import_decl(self) -> ASTNode:
        kw = self._expect("import")
        is_static = bool(self._match("static"))
        parts: List[str] = []
        parts.append(self._expect_type("IDENTIFIER", "import path").lexeme)
        while self._match("."):
            if self._match("*"):
                parts.append("*")
                break
            parts.append(self._expect_type("IDENTIFIER", "import segment").lexeme)
        self._expect(";")
        return ASTNode(
            kind="ImportDecl",
            line=kw.line,
            column=kw.column,
            value=".".join(parts),
            attributes={"static": is_static},
        )

    def _parse_using_decl(self) -> ASTNode:
        kw = self._expect("using")
        is_namespace = bool(self._match("namespace"))
        parts: List[str] = []
        tok = self._peek()
        while tok and tok.lexeme != ";":
            parts.append(self._advance().lexeme)
            tok = self._peek()
        self._expect(";")
        return ASTNode(
            kind="UsingDecl",
            line=kw.line,
            column=kw.column,
            value="".join(parts),
            attributes={"namespace": is_namespace},
        )

    def _parse_typedef_decl(self) -> ASTNode:
        kw = self._expect("typedef")
        tokens_text: List[str] = []
        last_ident: Optional[str] = None
        # Handle typedef struct ... { ... } Alias;
        brace_depth = 0
        while not self._at_end():
            t = self._peek()
            if t.lexeme == "{":
                brace_depth += 1
            elif t.lexeme == "}":
                brace_depth = max(0, brace_depth - 1)
            elif t.lexeme == ";" and brace_depth == 0:
                self._advance()
                break
            if t.token_type == "IDENTIFIER":
                last_ident = t.lexeme
            tokens_text.append(self._advance().lexeme)
        if last_ident:
            self.known_types.add(last_ident)
        return ASTNode(
            kind="TypedefDecl",
            line=kw.line,
            column=kw.column,
            value=last_ident or "",
            attributes={"definition": " ".join(tokens_text)},
        )

    def _parse_modifiers(self) -> Tuple[List[str], List[str], Optional[Token]]:
        annotations: List[str] = []
        modifiers: List[str] = []
        first_tok: Optional[Token] = None
        while not self._at_end():
            tok = self._peek()
            if tok.token_type == "ANNOTATION":
                first_tok = first_tok or tok
                annotations.append(self._advance().lexeme)
                # Optional annotation arguments @SuppressWarnings("all")
                if self._check("("):
                    self._skip_parens()
            elif tok.lexeme in MODIFIER_KEYWORDS:
                first_tok = first_tok or tok
                modifiers.append(self._advance().lexeme)
            else:
                break
        return annotations, modifiers, first_tok

    def _skip_parens(self) -> None:
        self._expect("(")
        depth = 1
        while not self._at_end() and depth > 0:
            t = self._advance()
            if t.lexeme == "(":
                depth += 1
            elif t.lexeme == ")":
                depth -= 1

    def _parse_class_decl(
        self,
        modifiers: List[str],
        annotations: List[str],
        is_interface: bool = False,
    ) -> ASTNode:
        kw = self._advance()  # class or interface
        name_tok = self._expect_type("IDENTIFIER", "class name")
        self.known_types.add(name_tok.lexeme)

        # Optional generic type parameters <T, U>
        if self._check("<"):
            self._parse_generic_bracket_text()

        bases: List[str] = []
        if self._match("extends"):
            bases.append(self._parse_type_string())
            while self._match(","):
                bases.append(self._parse_type_string())
        if self._match("implements"):
            bases.append(self._parse_type_string())
            while self._match(","):
                bases.append(self._parse_type_string())
        if self._match(":"):  # C++ inheritance `class Dog : public Animal`
            while not self._at_end() and not self._check("{"):
                if self._match("public", "private", "protected", "virtual"):
                    continue
                bases.append(self._parse_type_string())
                if not self._match(","):
                    break

        self._expect("{")
        members: List[ASTNode] = []
        while not self._at_end() and not self._check("}"):
            if self._match(";"):
                continue
            # C++ access label `public:` / `private:` / `protected:`
            t0 = self._peek()
            t1 = self._peek(1)
            if t0 and t0.lexeme in ("public", "private", "protected") and t1 and t1.lexeme == ":":
                self._advance()
                self._advance()
                members.append(ASTNode(kind="AccessSpecifier", line=t0.line, column=t0.column, value=t0.lexeme))
                continue
            try:
                member = self._parse_class_member(name_tok.lexeme)
                if member is not None:
                    members.append(member)
            except ParseError as err:
                tok = err.token or self._last_token()
                self.diagnostics.append(
                    Diagnostic(
                        phase="Syntax Analysis",
                        severity="error",
                        message=err.message,
                        line=tok.line if tok else 1,
                        column=tok.column if tok else 1,
                    )
                )
                self._synchronize_stmt()

        self._expect("}", f"Unclosed class '{name_tok.lexeme}'. Expected '}}'.")
        if self.language in (Language.C, Language.CPP):
            self._match(";")  # Optional/standard trailing semicolon in C++

        return ASTNode(
            kind="InterfaceDecl" if is_interface else "ClassDecl",
            line=kw.line,
            column=kw.column,
            value=name_tok.lexeme,
            attributes={
                "modifiers": modifiers,
                "annotations": annotations,
                "bases": bases,
            },
            children=members,
        )

    def _parse_class_member(self, class_name: str) -> Optional[ASTNode]:
        if self._check("static") and self._peek(1) and self._peek(1).lexeme == "{":
            kw = self._advance()
            blk = self._parse_block()
            return ASTNode(kind="StaticInitializer", line=kw.line, column=kw.column, children=[blk])

        annotations, modifiers, _ = self._parse_modifiers()
        tok = self._peek()
        if tok is None:
            return None

        if tok.lexeme == "class":
            return self._parse_class_decl(modifiers, annotations)
        if tok.lexeme == "struct" and self._looks_like_struct_or_enum_def("struct"):
            return self._parse_struct_decl(modifiers)
        if tok.lexeme == "enum" and self._looks_like_struct_or_enum_def("enum"):
            return self._parse_enum_decl(modifiers)

        # C++ Destructor ~ClassName()
        if tok.lexeme == "~":
            tilde = self._advance()
            dname = self._expect_type("IDENTIFIER", "destructor name")
            self._expect("(")
            params = self._parse_param_list()
            self._expect(")")
            body = None if self._match(";") else self._parse_block()
            return ASTNode(
                kind="FunctionDecl",
                line=tilde.line,
                column=tilde.column,
                value=f"~{dname.lexeme}",
                data_type="void",
                attributes={"modifiers": modifiers, "is_destructor": True},
                children=[ASTNode(kind="ParamList", children=params)] + ([body] if body else []),
            )

        # Constructor: ClassName(...)
        if tok.lexeme == class_name and self._peek(1) and self._peek(1).lexeme == "(":
            cname = self._advance()
            self._expect("(")
            params = self._parse_param_list()
            self._expect(")")
            if self._match(":"):
                # C++ member initializer list `: x(a), y(b)`
                while not self._at_end() and not self._check("{") and not self._check(";"):
                    self._advance()
            body = None if self._match(";") else self._parse_block()
            return ASTNode(
                kind="FunctionDecl",
                line=cname.line,
                column=cname.column,
                value=cname.lexeme,
                data_type=class_name,
                attributes={"modifiers": modifiers, "annotations": annotations, "is_constructor": True},
                children=[ASTNode(kind="ParamList", children=params)] + ([body] if body else []),
            )

        return self._parse_decl_or_function(modifiers, annotations)

    def _parse_struct_decl(self, modifiers: List[str]) -> ASTNode:
        kw = self._expect("struct")
        name = ""
        if self._check_type("IDENTIFIER"):
            name = self._advance().lexeme
            self.known_types.add(name)
        self._expect("{")
        fields: List[ASTNode] = []
        while not self._at_end() and not self._check("}"):
            if self._match(";"):
                continue
            ann, mods, _ = self._parse_modifiers()
            fields.append(self._parse_decl_or_function(mods, ann))
        self._expect("}", "Expected '}' closing struct.")
        # Optional variable declarators after struct `struct Node { ... } head;`
        trailing_vars: List[str] = []
        if not self._check(";"):
            while not self._at_end() and not self._check(";"):
                if self._check_type("IDENTIFIER"):
                    trailing_vars.append(self._advance().lexeme)
                elif self._match(",", "*"):
                    continue
                else:
                    break
        self._match(";")
        return ASTNode(
            kind="StructDecl",
            line=kw.line,
            column=kw.column,
            value=name or "<anonymous>",
            attributes={"modifiers": modifiers, "trailing_vars": trailing_vars},
            children=fields,
        )

    def _parse_enum_decl(self, modifiers: List[str]) -> ASTNode:
        kw = self._expect("enum")
        is_class = bool(self._match("class"))
        name = self._advance().lexeme if self._check_type("IDENTIFIER") else "<anonymous>"
        if name != "<anonymous>":
            self.known_types.add(name)
        self._expect("{")
        items: List[ASTNode] = []
        while not self._at_end() and not self._check("}"):
            item_tok = self._expect_type("IDENTIFIER", "enum constant")
            val_node: Optional[ASTNode] = None
            if self._match("="):
                val_node = self._parse_expr()
            elif self._check("("):  # Java enum constructor args
                self._skip_parens()
            items.append(
                ASTNode(
                    kind="EnumMember",
                    line=item_tok.line,
                    column=item_tok.column,
                    value=item_tok.lexeme,
                    children=[val_node] if val_node else [],
                )
            )
            if not self._match(","):
                break
        # Handle optional methods after ';' in Java enums
        if self._match(";"):
            while not self._at_end() and not self._check("}"):
                self._advance()
        self._expect("}", "Expected '}' closing enum.")
        self._match(";")
        return ASTNode(
            kind="EnumDecl",
            line=kw.line,
            column=kw.column,
            value=name,
            attributes={"modifiers": modifiers, "enum_class": is_class},
            children=items,
        )

    def _parse_decl_or_function(self, modifiers: List[str], annotations: List[str]) -> ASTNode:
        start_tok = self._peek()
        base_type = self._parse_type_string()
        # Handle pointer(s) or reference on declarator if attached
        ptr_prefix = ""
        while self._check("*") or self._check("&"):
            ptr_prefix += self._advance().lexeme

        name_tok = self._expect_type("IDENTIFIER", "identifier name")

        # Function / Method declaration: Type name ( params ) ...
        if self._check("("):
            self._expect("(")
            params = self._parse_param_list()
            self._expect(")", "Expected ')' after parameter list.")

            # Optional `const`, `override`, `throws ...`
            while self._check("const") or self._check("override"):
                modifiers.append(self._advance().lexeme)
            if self._match("throws"):
                self._parse_type_string()
                while self._match(","):
                    self._parse_type_string()

            body: Optional[ASTNode] = None
            is_prototype = False
            if self._match(";"):
                is_prototype = True
            elif self._check("{"):
                body = self._parse_block()
            else:
                raise ParseError("Expected function body '{...}' or ';'.", self._peek())

            full_type = base_type + ptr_prefix
            children = [ASTNode(kind="ParamList", line=name_tok.line, column=name_tok.column, children=params)]
            if body is not None:
                children.append(body)

            return ASTNode(
                kind="FunctionDecl",
                line=name_tok.line,
                column=name_tok.column,
                value=name_tok.lexeme,
                data_type=full_type,
                attributes={
                    "modifiers": modifiers,
                    "annotations": annotations,
                    "prototype": is_prototype,
                },
                children=children,
            )

        # Otherwise: Variable declaration (possibly multiple declarators `int a = 1, b = 2;`)
        return self._finish_var_decl(
            start_tok=start_tok or name_tok,
            base_type=base_type,
            first_ptr=ptr_prefix,
            first_name=name_tok,
            modifiers=modifiers,
        )

    def _finish_var_decl(
        self,
        start_tok: Token,
        base_type: str,
        first_ptr: str,
        first_name: Token,
        modifiers: List[str],
    ) -> ASTNode:
        declarators: List[ASTNode] = []

        def parse_rest_of_declarator(ptr: str, name_tok: Token) -> ASTNode:
            dims: List[Optional[ASTNode]] = []
            while self._match("["):
                if self._match("]"):
                    dims.append(None)
                else:
                    dims.append(self._parse_expr())
                    self._expect("]", "Expected ']' in array declarator.")
            init: Optional[ASTNode] = None
            if self._match("="):
                init = self._parse_initializer()
            elif self._check("(") and self.language == Language.CPP:
                # C++ direct initialization `int x(5);`
                self._advance()
                args = self._parse_arg_list()
                self._expect(")")
                init = ASTNode(kind="DirectInit", line=name_tok.line, column=name_tok.column, children=args)

            eff_type = base_type + ptr + ("[]" * len(dims))
            children: List[ASTNode] = []
            for d in dims:
                if d is not None:
                    children.append(ASTNode(kind="ArrayDim", line=d.line, column=d.column, children=[d]))
                else:
                    children.append(ASTNode(kind="ArrayDim", line=name_tok.line, column=name_tok.column))
            if init is not None:
                children.append(init)
            return ASTNode(
                kind="VarDeclarator",
                line=name_tok.line,
                column=name_tok.column,
                value=name_tok.lexeme,
                data_type=eff_type,
                attributes={"is_array": len(dims) > 0, "dim_count": len(dims)},
                children=children,
            )

        declarators.append(parse_rest_of_declarator(first_ptr, first_name))
        while self._match(","):
            ptr = ""
            while self._check("*") or self._check("&"):
                ptr += self._advance().lexeme
            nxt_name = self._expect_type("IDENTIFIER", "variable name after ','")
            declarators.append(parse_rest_of_declarator(ptr, nxt_name))

        self._expect(";", "Expected ';' at end of variable declaration.")
        return ASTNode(
            kind="VarDecl",
            line=start_tok.line,
            column=start_tok.column,
            data_type=base_type,
            attributes={"modifiers": modifiers},
            children=declarators,
        )

    def _parse_initializer(self) -> ASTNode:
        if self._check("{"):
            lb = self._advance()
            items: List[ASTNode] = []
            if not self._check("}"):
                items.append(self._parse_initializer())
                while self._match(","):
                    if self._check("}"):
                        break
                    items.append(self._parse_initializer())
            self._expect("}", "Expected '}' closing initializer list.")
            return ASTNode(kind="InitializerList", line=lb.line, column=lb.column, children=items)
        return self._parse_expr()

    def _parse_param_list(self) -> List[ASTNode]:
        params: List[ASTNode] = []
        if self._check(")"):
            return params
        # Handle C `int main(void)`
        if self._check("void") and self._peek(1) and self._peek(1).lexeme == ")":
            self._advance()
            return params

        while True:
            if self._match("..."):
                tok = self._last_token()
                params.append(ASTNode(kind="VarArgsParam", line=tok.line, column=tok.column, value="..."))
                break
            _, mods, _ = self._parse_modifiers()
            ptype = self._parse_type_string()
            ptr = ""
            while self._check("*") or self._check("&"):
                ptr += self._advance().lexeme
            # Optional varargs `String... args`
            if self._match("..."):
                ptype += "..."
            pname = ""
            ptok = self._peek()
            if ptok and ptok.token_type == "IDENTIFIER":
                pname = self._advance().lexeme
            # Array brackets after parameter name (`String args[]` or `int arr[]`)
            while self._match("["):
                if not self._check("]"):
                    self._parse_expr()
                self._expect("]")
                ptype += "[]"
            default_val: Optional[ASTNode] = None
            if self._match("="):
                default_val = self._parse_expr()

            params.append(
                ASTNode(
                    kind="Param",
                    line=ptok.line if ptok else 0,
                    column=ptok.column if ptok else 0,
                    value=pname or "<unnamed>",
                    data_type=ptype + ptr,
                    attributes={"modifiers": mods},
                    children=[default_val] if default_val else [],
                )
            )
            if not self._match(","):
                break
        return params

    # ------------------------------------------------------------------
    # Type parsing
    # ------------------------------------------------------------------
    def _parse_type_string(self) -> str:
        parts: List[str] = []

        if self._match("struct", "enum", "class"):
            parts.append(self._last_token().lexeme)

        # Handle combinations like unsigned long long int, long double, etc.
        saw_type_mod = False
        while self._peek() and self._peek().lexeme in TYPE_MODIFIER_KEYWORDS:
            saw_type_mod = True
            parts.append(self._advance().lexeme)

        if saw_type_mod:
            if self._peek() and self._peek().lexeme in ("int", "char", "double"):
                parts.append(self._advance().lexeme)
        elif self._peek() and self._peek().token_type == "TYPE_KEYWORD":
            parts.append(self._advance().lexeme)
        elif self._peek() and self._peek().token_type == "IDENTIFIER":
            qname = [self._advance().lexeme]
            while self._peek() and self._peek().lexeme in ("::", "."):
                sep = self._advance().lexeme
                nxt = self._expect_type("IDENTIFIER", "type segment")
                qname.append(sep + nxt.lexeme)
            parts.append("".join(qname))
            # Optional template/generic arguments <...>
            if self._check("<"):
                parts[-1] += self._parse_generic_bracket_text()
        elif not parts:
            tok = self._peek()
            found = f"'{tok.lexeme}'" if tok else "end of file"
            raise ParseError(f"Expected type name, got {found}.", tok)

        # Optional pointers/refs attached directly to type
        while self._check("*") or self._check("&"):
            parts.append(self._advance().lexeme)

        # Optional Java array brackets on type (`int[]`, `String[][]`)
        while self._check("[") and self._peek(1) and self._peek(1).lexeme == "]":
            self._advance()
            self._advance()
            parts.append("[]")

        return " ".join(parts).replace(" []", "[]").replace(" *", "*").replace(" &", "&")

    def _parse_generic_bracket_text(self) -> str:
        """Consume balanced <...> generic arguments, splitting '>>' if needed."""
        self._expect("<")
        buf = ["<"]
        depth = 1
        while not self._at_end() and depth > 0:
            if self.pending_gt_count > 0:
                self.pending_gt_count -= 1
                buf.append(">")
                depth -= 1
                continue
            tok = self._advance()
            if tok.lexeme == "<":
                depth += 1
                buf.append("<")
            elif tok.lexeme == ">":
                depth -= 1
                buf.append(">")
            elif tok.lexeme == ">>":
                if depth >= 2:
                    depth -= 2
                    buf.append(">>")
                else:
                    depth -= 1
                    buf.append(">")
                    self.pending_gt_count += 1
            elif tok.lexeme == ">>>":
                take = min(depth, 3)
                depth -= take
                buf.append(">" * take)
                self.pending_gt_count += 3 - take
            else:
                buf.append(tok.lexeme)
        return "".join(buf)

    # ------------------------------------------------------------------
    # Statements
    # ------------------------------------------------------------------
    def _parse_block(self) -> ASTNode:
        lb = self._expect("{")
        stmts: List[ASTNode] = []
        while not self._at_end() and not self._check("}"):
            try:
                stmt = self._parse_statement()
                if stmt is not None:
                    stmts.append(stmt)
            except ParseError as err:
                tok = err.token or self._last_token()
                self.diagnostics.append(
                    Diagnostic(
                        phase="Syntax Analysis",
                        severity="error",
                        message=err.message,
                        line=tok.line if tok else 1,
                        column=tok.column if tok else 1,
                    )
                )
                self._synchronize_stmt()
        self._expect("}", "Expected '}' at end of block.")
        return ASTNode(kind="Block", line=lb.line, column=lb.column, children=stmts)

    def _parse_statement(self) -> Optional[ASTNode]:
        tok = self._peek()
        if tok is None:
            return None

        if tok.lexeme == ";":
            self._advance()
            return ASTNode(kind="EmptyStmt", line=tok.line, column=tok.column)

        if tok.lexeme == "{":
            return self._parse_block()

        if tok.lexeme == "if":
            return self._parse_if_stmt()

        if tok.lexeme == "while":
            return self._parse_while_stmt()

        if tok.lexeme == "do":
            return self._parse_do_while_stmt()

        if tok.lexeme == "for":
            return self._parse_for_stmt()

        if tok.lexeme == "switch":
            return self._parse_switch_stmt()

        if tok.lexeme == "try":
            return self._parse_try_stmt()

        if tok.lexeme == "return":
            return self._parse_return_stmt()

        if tok.lexeme == "break":
            kw = self._advance()
            self._expect(";", "Expected ';' after 'break'.")
            return ASTNode(kind="BreakStmt", line=kw.line, column=kw.column)

        if tok.lexeme == "continue":
            kw = self._advance()
            self._expect(";", "Expected ';' after 'continue'.")
            return ASTNode(kind="ContinueStmt", line=kw.line, column=kw.column)

        if tok.lexeme == "throw":
            kw = self._advance()
            expr = self._parse_expr()
            self._expect(";", "Expected ';' after throw expression.")
            return ASTNode(kind="ThrowStmt", line=kw.line, column=kw.column, children=[expr])

        if self._is_var_decl_start():
            annotations, modifiers, _ = self._parse_modifiers()
            base_type = self._parse_type_string()
            ptr = ""
            while self._check("*") or self._check("&"):
                ptr += self._advance().lexeme
            name_tok = self._expect_type("IDENTIFIER", "variable name")
            return self._finish_var_decl(tok, base_type, ptr, name_tok, modifiers)

        expr = self._parse_expr()
        self._expect(";", f"Expected ';' after expression on line {expr.line}.")
        return ASTNode(kind="ExprStmt", line=expr.line, column=expr.column, children=[expr])

    def _is_var_decl_start(self) -> bool:
        """Lookahead to distinguish variable declarations from expression statements."""
        save_pos = self.pos
        save_gt = self.pending_gt_count
        try:
            tok = self._peek()
            if tok is None:
                return False

            if tok.token_type == "ANNOTATION" or tok.lexeme in MODIFIER_KEYWORDS:
                return True

            if tok.lexeme in ("struct", "enum"):
                return True

            if tok.lexeme in TYPE_MODIFIER_KEYWORDS or tok.token_type == "TYPE_KEYWORD":
                # Verify it's not something like `int(x);` functional cast
                try:
                    self._parse_type_string()
                    while self._check("*") or self._check("&"):
                        self._advance()
                    nxt = self._peek()
                    return nxt is not None and nxt.token_type == "IDENTIFIER"
                except ParseError:
                    return False

            if tok.token_type == "IDENTIFIER":
                first_name = tok.lexeme
                self._advance()
                has_scope = False
                while self._peek() and self._peek().lexeme in ("::", "."):
                    has_scope = True
                    self._advance()
                    if not self._check_type("IDENTIFIER"):
                        return False
                    first_name = self._advance().lexeme

                has_generic = False
                if self._check("<"):
                    # Only treat `<` as generic if balanced and followed by `[]` or IDENTIFIER
                    try:
                        self._parse_generic_bracket_text()
                        has_generic = True
                    except ParseError:
                        return False

                has_brackets = False
                while self._check("[") and self._peek(1) and self._peek(1).lexeme == "]":
                    has_brackets = True
                    self._advance()
                    self._advance()

                has_ptr = False
                while self._check("*") or self._check("&"):
                    has_ptr = True
                    self._advance()

                nxt = self._peek()
                if nxt is None or nxt.token_type != "IDENTIFIER":
                    return False

                # Disambiguate `a * b;` vs `Node *head;`
                if has_ptr and not has_generic and not has_brackets and not has_scope:
                    return first_name in self.known_types
                return True

            return False
        finally:
            self.pos = save_pos
            self.pending_gt_count = save_gt

    def _parse_if_stmt(self) -> ASTNode:
        kw = self._expect("if")
        self._expect("(", "Expected '(' after 'if'.")
        cond = self._parse_expr()
        self._expect(")", "Expected ')' after 'if' condition.")
        then_branch = self._parse_statement()
        children = [cond]
        if then_branch:
            children.append(then_branch)
        if self._match("else"):
            else_branch = self._parse_statement()
            if else_branch:
                children.append(else_branch)
        return ASTNode(kind="IfStmt", line=kw.line, column=kw.column, children=children)

    def _parse_while_stmt(self) -> ASTNode:
        kw = self._expect("while")
        self._expect("(", "Expected '(' after 'while'.")
        cond = self._parse_expr()
        self._expect(")", "Expected ')' after 'while' condition.")
        body = self._parse_statement()
        children = [cond] + ([body] if body else [])
        return ASTNode(kind="WhileStmt", line=kw.line, column=kw.column, children=children)

    def _parse_do_while_stmt(self) -> ASTNode:
        kw = self._expect("do")
        body = self._parse_statement()
        self._expect("while", "Expected 'while' after 'do' body.")
        self._expect("(")
        cond = self._parse_expr()
        self._expect(")")
        self._expect(";", "Expected ';' after do-while condition.")
        children = ([body] if body else []) + [cond]
        return ASTNode(kind="DoWhileStmt", line=kw.line, column=kw.column, children=children)

    def _parse_for_stmt(self) -> ASTNode:
        kw = self._expect("for")
        self._expect("(", "Expected '(' after 'for'.")

        # Check range-based for: `for (Type var : container)`
        if self._looks_like_range_for():
            _, mods, _ = self._parse_modifiers()
            vtype = self._parse_type_string()
            while self._check("*") or self._check("&"):
                vtype += self._advance().lexeme
            vname = self._expect_type("IDENTIFIER", "loop variable")
            self._expect(":")
            iterable = self._parse_expr()
            self._expect(")")
            body = self._parse_statement()
            var_node = ASTNode(kind="VarDecl", line=vname.line, column=vname.column, data_type=vtype, children=[
                ASTNode(kind="VarDeclarator", line=vname.line, column=vname.column, value=vname.lexeme, data_type=vtype)
            ])
            children = [var_node, iterable] + ([body] if body else [])
            return ASTNode(kind="ForEachStmt", line=kw.line, column=kw.column, children=children)

        # Standard for (init; cond; update)
        init_node: ASTNode
        if self._match(";"):
            init_node = ASTNode(kind="EmptyStmt", line=kw.line, column=kw.column)
        elif self._is_var_decl_start():
            _, mods, _ = self._parse_modifiers()
            base_type = self._parse_type_string()
            ptr = ""
            while self._check("*") or self._check("&"):
                ptr += self._advance().lexeme
            name_tok = self._expect_type("IDENTIFIER", "loop variable name")
            init_node = self._finish_var_decl(name_tok, base_type, ptr, name_tok, mods)
        else:
            init_exprs = self._parse_comma_exprs()
            self._expect(";", "Expected ';' after 'for' initializer.")
            init_node = init_exprs[0] if len(init_exprs) == 1 else ASTNode(kind="ExprList", children=init_exprs)

        cond_node: ASTNode
        if self._check(";"):
            cond_node = ASTNode(kind="EmptyExpr", line=kw.line, column=kw.column)
        else:
            cond_node = self._parse_expr()
        self._expect(";", "Expected ';' after 'for' condition.")

        update_node: ASTNode
        if self._check(")"):
            update_node = ASTNode(kind="EmptyExpr", line=kw.line, column=kw.column)
        else:
            upd_exprs = self._parse_comma_exprs()
            update_node = upd_exprs[0] if len(upd_exprs) == 1 else ASTNode(kind="ExprList", children=upd_exprs)
        self._expect(")", "Expected ')' after 'for' header.")

        body = self._parse_statement()
        children = [init_node, cond_node, update_node] + ([body] if body else [])
        return ASTNode(kind="ForStmt", line=kw.line, column=kw.column, children=children)

    def _looks_like_range_for(self) -> bool:
        save_pos = self.pos
        save_gt = self.pending_gt_count
        try:
            if not self._is_var_decl_start():
                return False
            self._parse_modifiers()
            self._parse_type_string()
            while self._check("*") or self._check("&"):
                self._advance()
            if not self._check_type("IDENTIFIER"):
                return False
            self._advance()
            return self._check(":")
        except ParseError:
            return False
        finally:
            self.pos = save_pos
            self.pending_gt_count = save_gt

    def _parse_comma_exprs(self) -> List[ASTNode]:
        exprs = [self._parse_expr()]
        while self._match(","):
            exprs.append(self._parse_expr())
        return exprs

    def _parse_switch_stmt(self) -> ASTNode:
        kw = self._expect("switch")
        self._expect("(")
        expr = self._parse_expr()
        self._expect(")")
        self._expect("{")
        cases: List[ASTNode] = []
        while not self._at_end() and not self._check("}"):
            if self._match("case"):
                ctok = self._last_token()
                val = self._parse_expr()
                self._expect(":")
                stmts: List[ASTNode] = []
                while not self._at_end() and not self._check("case") and not self._check("default") and not self._check("}"):
                    s = self._parse_statement()
                    if s:
                        stmts.append(s)
                cases.append(ASTNode(kind="CaseClause", line=ctok.line, column=ctok.column, children=[val] + stmts))
            elif self._match("default"):
                dtok = self._last_token()
                self._expect(":")
                stmts = []
                while not self._at_end() and not self._check("case") and not self._check("default") and not self._check("}"):
                    s = self._parse_statement()
                    if s:
                        stmts.append(s)
                cases.append(ASTNode(kind="DefaultClause", line=dtok.line, column=dtok.column, children=stmts))
            else:
                s = self._parse_statement()
                if s:
                    cases.append(s)
        self._expect("}")
        return ASTNode(kind="SwitchStmt", line=kw.line, column=kw.column, children=[expr] + cases)

    def _parse_try_stmt(self) -> ASTNode:
        kw = self._expect("try")
        try_block = self._parse_block()
        children = [try_block]
        while self._match("catch"):
            ctok = self._last_token()
            self._expect("(")
            params = self._parse_param_list()
            self._expect(")")
            cblock = self._parse_block()
            children.append(ASTNode(kind="CatchClause", line=ctok.line, column=ctok.column, children=params + [cblock]))
        if self._match("finally"):
            ftok = self._last_token()
            fblock = self._parse_block()
            children.append(ASTNode(kind="FinallyClause", line=ftok.line, column=ftok.column, children=[fblock]))
        return ASTNode(kind="TryStmt", line=kw.line, column=kw.column, children=children)

    def _parse_return_stmt(self) -> ASTNode:
        kw = self._expect("return")
        if self._match(";"):
            return ASTNode(kind="ReturnStmt", line=kw.line, column=kw.column)
        expr = self._parse_expr()
        self._expect(";", "Expected ';' after return value.")
        return ASTNode(kind="ReturnStmt", line=kw.line, column=kw.column, children=[expr])

    # ------------------------------------------------------------------
    # Expressions (full precedence hierarchy)
    # ------------------------------------------------------------------
    def _parse_expr(self) -> ASTNode:
        return self._parse_assignment()

    def _parse_assignment(self) -> ASTNode:
        left = self._parse_ternary()
        tok = self._peek()
        if tok and tok.lexeme in ASSIGN_OPS:
            op = self._advance()
            right = self._parse_assignment()
            return ASTNode(
                kind="AssignExpr",
                line=op.line,
                column=op.column,
                value=op.lexeme,
                children=[left, right],
            )
        return left

    def _parse_ternary(self) -> ASTNode:
        cond = self._parse_logical_or()
        if self._match("?"):
            q = self._last_token()
            t_expr = self._parse_expr()
            self._expect(":", "Expected ':' in ternary expression.")
            f_expr = self._parse_ternary()
            return ASTNode(kind="TernaryExpr", line=q.line, column=q.column, children=[cond, t_expr, f_expr])
        return cond

    def _parse_logical_or(self) -> ASTNode:
        node = self._parse_logical_and()
        while self._match("||"):
            op = self._last_token()
            right = self._parse_logical_and()
            node = ASTNode(kind="BinaryExpr", line=op.line, column=op.column, value="||", children=[node, right])
        return node

    def _parse_logical_and(self) -> ASTNode:
        node = self._parse_bit_or()
        while self._match("&&"):
            op = self._last_token()
            right = self._parse_bit_or()
            node = ASTNode(kind="BinaryExpr", line=op.line, column=op.column, value="&&", children=[node, right])
        return node

    def _parse_bit_or(self) -> ASTNode:
        node = self._parse_bit_xor()
        while self._match("|"):
            op = self._last_token()
            right = self._parse_bit_xor()
            node = ASTNode(kind="BinaryExpr", line=op.line, column=op.column, value="|", children=[node, right])
        return node

    def _parse_bit_xor(self) -> ASTNode:
        node = self._parse_bit_and()
        while self._match("^"):
            op = self._last_token()
            right = self._parse_bit_and()
            node = ASTNode(kind="BinaryExpr", line=op.line, column=op.column, value="^", children=[node, right])
        return node

    def _parse_bit_and(self) -> ASTNode:
        node = self._parse_equality()
        while self._match("&"):
            op = self._last_token()
            right = self._parse_equality()
            node = ASTNode(kind="BinaryExpr", line=op.line, column=op.column, value="&", children=[node, right])
        return node

    def _parse_equality(self) -> ASTNode:
        node = self._parse_relational()
        while self._match("==", "!="):
            op = self._last_token()
            right = self._parse_relational()
            node = ASTNode(kind="BinaryExpr", line=op.line, column=op.column, value=op.lexeme, children=[node, right])
        return node

    def _parse_relational(self) -> ASTNode:
        node = self._parse_shift()
        while self._match("<", "<=", ">", ">=", "instanceof"):
            op = self._last_token()
            right = self._parse_shift()
            node = ASTNode(kind="BinaryExpr", line=op.line, column=op.column, value=op.lexeme, children=[node, right])
        return node

    def _parse_shift(self) -> ASTNode:
        node = self._parse_additive()
        while self._match("<<", ">>", ">>>"):
            op = self._last_token()
            right = self._parse_additive()
            node = ASTNode(kind="BinaryExpr", line=op.line, column=op.column, value=op.lexeme, children=[node, right])
        return node

    def _parse_additive(self) -> ASTNode:
        node = self._parse_multiplicative()
        while self._match("+", "-"):
            op = self._last_token()
            right = self._parse_multiplicative()
            node = ASTNode(kind="BinaryExpr", line=op.line, column=op.column, value=op.lexeme, children=[node, right])
        return node

    def _parse_multiplicative(self) -> ASTNode:
        node = self._parse_unary()
        while self._match("*", "/", "%"):
            op = self._last_token()
            right = self._parse_unary()
            node = ASTNode(kind="BinaryExpr", line=op.line, column=op.column, value=op.lexeme, children=[node, right])
        return node

    def _parse_unary(self) -> ASTNode:
        tok = self._peek()
        if tok is None:
            raise ParseError("Unexpected end of file in expression.", self._last_token())

        # Cast expression: (Type) expr
        if tok.lexeme == "(" and self._looks_like_cast():
            lp = self._advance()
            target_type = self._parse_type_string()
            self._expect(")")
            operand = self._parse_unary()
            return ASTNode(
                kind="CastExpr",
                line=lp.line,
                column=lp.column,
                data_type=target_type,
                children=[operand],
            )

        if tok.lexeme in ("++", "--", "+", "-", "!", "~", "*", "&"):
            op = self._advance()
            operand = self._parse_unary()
            return ASTNode(
                kind="UnaryExpr",
                line=op.line,
                column=op.column,
                value=op.lexeme,
                attributes={"prefix": True},
                children=[operand],
            )

        if tok.lexeme == "sizeof":
            kw = self._advance()
            if self._match("("):
                if self._peek() and (self._peek().token_type == "TYPE_KEYWORD" or self._peek().lexeme in self.known_types):
                    tname = self._parse_type_string()
                    self._expect(")")
                    return ASTNode(kind="SizeofExpr", line=kw.line, column=kw.column, value=tname)
                expr = self._parse_expr()
                self._expect(")")
                return ASTNode(kind="SizeofExpr", line=kw.line, column=kw.column, children=[expr])
            expr = self._parse_unary()
            return ASTNode(kind="SizeofExpr", line=kw.line, column=kw.column, children=[expr])

        if tok.lexeme == "new":
            return self._parse_new_expr()

        if tok.lexeme == "delete":
            kw = self._advance()
            is_arr = bool(self._match("[") and self._expect("]"))
            expr = self._parse_unary()
            return ASTNode(kind="DeleteExpr", line=kw.line, column=kw.column, attributes={"array": is_arr}, children=[expr])

        return self._parse_postfix()

    def _looks_like_cast(self) -> bool:
        save_pos = self.pos
        save_gt = self.pending_gt_count
        try:
            self._advance()  # '('
            t0 = self._peek()
            if t0 is None:
                return False
            is_prim = t0.token_type == "TYPE_KEYWORD" or t0.lexeme in TYPE_MODIFIER_KEYWORDS
            is_known = t0.token_type == "IDENTIFIER" and t0.lexeme in self.known_types
            if not (is_prim or is_known):
                return False
            self._parse_type_string()
            if not self._match(")"):
                return False
            after = self._peek()
            if after is None:
                return False
            # For primitive types, (int) -x is a cast; for non-prim, ensure not `(T) + b`
            if after.lexeme in (";", ")", ",", "]", "}", "+", "-", "*", "/", "%", "==", "!=", "<", ">", "&&", "||"):
                if is_prim and after.lexeme in ("+", "-", "!", "~", "("):
                    return True
                return False
            return True
        except ParseError:
            return False
        finally:
            self.pos = save_pos
            self.pending_gt_count = save_gt

    def _parse_new_expr(self) -> ASTNode:
        kw = self._expect("new")
        # Parse base class/primitive name
        parts: List[str] = []
        if self._peek() and self._peek().token_type == "TYPE_KEYWORD":
            parts.append(self._advance().lexeme)
        else:
            parts.append(self._expect_type("IDENTIFIER", "type name after 'new'").lexeme)
            while self._peek() and self._peek().lexeme in ("::", "."):
                sep = self._advance().lexeme
                parts.append(sep + self._expect_type("IDENTIFIER", "type segment").lexeme)
            if self._check("<"):
                parts.append(self._parse_generic_bracket_text())
        type_name = "".join(parts)

        # Array allocation: new int[n] or new int[]{1, 2}
        if self._check("["):
            dims: List[ASTNode] = []
            while self._match("["):
                if self._match("]"):
                    dims.append(ASTNode(kind="EmptyDim", line=kw.line, column=kw.column))
                else:
                    dims.append(self._parse_expr())
                    self._expect("]")
            init = self._parse_initializer() if self._check("{") else None
            children = dims + ([init] if init else [])
            return ASTNode(
                kind="NewArrayExpr",
                line=kw.line,
                column=kw.column,
                data_type=type_name + ("[]" * len(dims)),
                children=children,
            )

        # Object construction: new Scanner(System.in)
        args: List[ASTNode] = []
        if self._match("("):
            args = self._parse_arg_list()
            self._expect(")")
        return ASTNode(
            kind="NewExpr",
            line=kw.line,
            column=kw.column,
            data_type=type_name,
            children=args,
        )

    def _parse_postfix(self) -> ASTNode:
        node = self._parse_primary()
        while True:
            if self._match("++", "--"):
                op = self._last_token()
                node = ASTNode(
                    kind="UnaryExpr",
                    line=op.line,
                    column=op.column,
                    value=op.lexeme,
                    attributes={"prefix": False},
                    children=[node],
                )
            elif self._match("("):
                lp = self._last_token()
                args = self._parse_arg_list()
                self._expect(")", "Expected ')' after function arguments.")
                node = ASTNode(
                    kind="CallExpr",
                    line=lp.line,
                    column=lp.column,
                    children=[node] + args,
                )
            elif self._match("["):
                lb = self._last_token()
                idx_expr = self._parse_expr()
                self._expect("]", "Expected ']' after array index.")
                node = ASTNode(
                    kind="IndexExpr",
                    line=lb.line,
                    column=lb.column,
                    children=[node, idx_expr],
                )
            elif self._match(".", "->", "::"):
                op = self._last_token()
                member = self._expect_type("IDENTIFIER", f"member name after '{op.lexeme}'")
                node = ASTNode(
                    kind="MemberExpr",
                    line=op.line,
                    column=op.column,
                    value=member.lexeme,
                    attributes={"access_op": op.lexeme},
                    children=[node],
                )
            else:
                break
        return node

    def _parse_arg_list(self) -> List[ASTNode]:
        args: List[ASTNode] = []
        if self._check(")"):
            return args
        args.append(self._parse_expr())
        while self._match(","):
            args.append(self._parse_expr())
        return args

    def _parse_primary(self) -> ASTNode:
        tok = self._peek()
        if tok is None:
            raise ParseError("Unexpected end of file while parsing expression.", self._last_token())

        if tok.token_type == "INT_LITERAL":
            self._advance()
            return ASTNode(kind="Literal", line=tok.line, column=tok.column, value=tok.lexeme, data_type="int")

        if tok.token_type == "FLOAT_LITERAL":
            self._advance()
            t = "float" if tok.lexeme.lower().endswith("f") else "double"
            return ASTNode(kind="Literal", line=tok.line, column=tok.column, value=tok.lexeme, data_type=t)

        if tok.token_type == "CHAR_LITERAL":
            self._advance()
            return ASTNode(kind="Literal", line=tok.line, column=tok.column, value=tok.lexeme, data_type="char")

        if tok.token_type == "STRING_LITERAL":
            self._advance()
            # Handle adjacent string literals in C/C++ `"hello " "world"`
            combined = tok.lexeme
            while self._check_type("STRING_LITERAL"):
                nxt = self._advance()
                combined = combined[:-1] + nxt.lexeme[1:]
            stype = "String" if self.language == Language.JAVA else "string"
            return ASTNode(kind="Literal", line=tok.line, column=tok.column, value=combined, data_type=stype)

        if tok.token_type == "BOOL_LITERAL":
            self._advance()
            btype = "boolean" if self.language == Language.JAVA else "bool"
            return ASTNode(kind="Literal", line=tok.line, column=tok.column, value=tok.lexeme, data_type=btype)

        if tok.lexeme in ("null", "nullptr", "NULL"):
            self._advance()
            return ASTNode(kind="Literal", line=tok.line, column=tok.column, value=tok.lexeme, data_type="null")

        if tok.lexeme in ("this", "super"):
            self._advance()
            return ASTNode(kind="Identifier", line=tok.line, column=tok.column, value=tok.lexeme)

        if tok.token_type == "IDENTIFIER":
            self._advance()
            return ASTNode(kind="Identifier", line=tok.line, column=tok.column, value=tok.lexeme)

        if tok.lexeme == "(":
            self._advance()
            expr = self._parse_expr()
            self._expect(")", "Expected ')' after parenthesized expression.")
            return expr

        if tok.lexeme == "{":
            return self._parse_initializer()

        raise ParseError(f"Unexpected token '{tok.lexeme}' in expression.", tok)

    def _count_nodes(self, node: ASTNode) -> int:
        return 1 + sum(self._count_nodes(c) for c in node.children)


def run_syntax_analysis(tokens: List[Token], language: Language) -> ParserResult:
    """Convenience entry point for Phase 2."""
    return SyntaxAnalyzer(language).parse(tokens)
