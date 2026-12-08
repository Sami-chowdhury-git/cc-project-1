"""Phase 3: Semantic Analysis (Symbol Table, Scope Resolution & Type Checking) for C, C++, and Java."""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Set, Tuple

from .models import ASTNode, Diagnostic, Language, SemanticResult, SymbolEntry

NUMERIC_TYPES: Set[str] = {
    "int", "long", "long int", "long long", "long long int",
    "short", "short int", "byte", "char", "float", "double", "long double",
    "unsigned", "unsigned int", "unsigned long", "unsigned long long",
    "signed", "signed int", "size_t",
}

FLOAT_TYPES: Set[str] = {"float", "double", "long double"}
INT_TYPES: Set[str] = NUMERIC_TYPES - FLOAT_TYPES
BOOL_TYPES: Set[str] = {"bool", "boolean"}
STRING_TYPES: Set[str] = {"string", "std::string", "String", "char*", "const char*"}

COMMON_BUILTINS = {
    "abs": "int",
    "sqrt": "double",
    "pow": "double",
    "sin": "double",
    "cos": "double",
    "tan": "double",
    "floor": "double",
    "ceil": "double",
    "round": "double",
    "log": "double",
    "exp": "double",
}

C_BUILTINS = {
    **COMMON_BUILTINS,
    "printf": "int",
    "scanf": "int",
    "fprintf": "int",
    "fscanf": "int",
    "sprintf": "int",
    "snprintf": "int",
    "sscanf": "int",
    "puts": "int",
    "gets": "char*",
    "fgets": "char*",
    "getchar": "int",
    "putchar": "int",
    "strlen": "int",
    "strcpy": "char*",
    "strncpy": "char*",
    "strcmp": "int",
    "strcat": "char*",
    "malloc": "void*",
    "calloc": "void*",
    "realloc": "void*",
    "free": "void",
    "exit": "void",
    "atoi": "int",
    "atof": "double",
    "labs": "long",
    "fabs": "double",
    "rand": "int",
    "srand": "void",
    "time": "long",
    "stdin": "FILE*",
    "stdout": "FILE*",
    "stderr": "FILE*",
    "NULL": "null",
    "EOF": "int",
    "INT_MAX": "int",
    "INT_MIN": "int",
}

CPP_BUILTINS = {
    **C_BUILTINS,
    "std": "namespace",
    "cout": "ostream",
    "cin": "istream",
    "cerr": "ostream",
    "clog": "ostream",
    "endl": "char",
    "getline": "istream",
    "string": "type",
    "vector": "type",
    "map": "type",
    "unordered_map": "type",
    "set": "type",
    "unordered_set": "type",
    "pair": "type",
    "min": "auto",
    "max": "auto",
    "swap": "void",
    "sort": "void",
    "reverse": "void",
    "to_string": "string",
    "stoi": "int",
    "stod": "double",
    "nullptr": "null",
    "fixed": "ios",
    "setprecision": "ios",
    "setw": "ios",
}

JAVA_BUILTINS = {
    **COMMON_BUILTINS,
    "System": "class",
    "Scanner": "class",
    "Math": "class",
    "String": "class",
    "Integer": "class",
    "Double": "class",
    "Float": "class",
    "Long": "class",
    "Boolean": "class",
    "Character": "class",
    "Object": "class",
    "Arrays": "class",
    "Collections": "class",
    "ArrayList": "class",
    "LinkedList": "class",
    "HashMap": "class",
    "HashSet": "class",
    "List": "class",
    "Map": "class",
    "Set": "class",
    "BufferedReader": "class",
    "InputStreamReader": "class",
    "StringBuilder": "class",
    "Exception": "class",
    "null": "null",
}


class Scope:
    def __init__(self, name: str, level: int, parent: Optional["Scope"] = None) -> None:
        self.name = name
        self.level = level
        self.parent = parent
        self.symbols: Dict[str, SymbolEntry] = {}

    def define(self, entry: SymbolEntry) -> bool:
        if entry.name in self.symbols:
            return False
        self.symbols[entry.name] = entry
        return True

    def lookup(self, name: str) -> Optional[SymbolEntry]:
        cur: Optional[Scope] = self
        while cur is not None:
            if name in cur.symbols:
                return cur.symbols[name]
            cur = cur.parent
        return None


class SemanticAnalyzer:
    """Builds scoped symbol tables and performs type & semantic checks."""

    def __init__(self, language: Language) -> None:
        self.language = language
        self.diagnostics: List[Diagnostic] = []
        self.all_symbols: List[SymbolEntry] = []
        self.current_scope = Scope("global", 0)
        self.loop_depth = 0
        self.switch_depth = 0
        self.current_function_return: Optional[str] = None
        self.current_function_name: Optional[str] = None
        self.current_class: Optional[str] = None
        self.type_definitions: Set[str] = set()
        self.block_counter = 0

    def analyze(self, ast: Optional[ASTNode]) -> SemanticResult:
        self.diagnostics = []
        self.all_symbols = []
        self.current_scope = Scope("global", 0)
        self.loop_depth = 0
        self.switch_depth = 0
        self.current_function_return = None
        self.current_function_name = None
        self.current_class = None
        self.type_definitions = set()
        self.block_counter = 0

        if ast is None:
            self.diagnostics.append(
                Diagnostic(phase="Semantic Analysis", severity="error", message="No AST provided for semantic analysis.")
            )
            return SemanticResult(success=False, diagnostics=self.diagnostics)

        self._seed_builtins()
        # Pass 1: Pre-register top-level types, macros, and function/class signatures
        self._preregister_program(ast)
        # Pass 2: Full semantic walk
        self._visit_program(ast)

        # Post-check: warn about unused user variables (non-builtin, non-main)
        for sym in self.all_symbols:
            if sym.kind == "variable" and not sym.used and sym.name not in ("args",):
                self.diagnostics.append(
                    Diagnostic(
                        phase="Semantic Analysis",
                        severity="warning",
                        message=f"Variable '{sym.name}' declared in scope '{sym.scope}' is never used.",
                        line=sym.line,
                        column=sym.column,
                    )
                )

        # Verify at least one main entry point exists (warning if missing, not fatal for libraries)
        has_main = any(s.kind == "function" and s.name == "main" for s in self.all_symbols)
        if not has_main:
            self.diagnostics.append(
                Diagnostic(
                    phase="Semantic Analysis",
                    severity="warning",
                    message="No 'main' entry-point function found.",
                    line=1,
                    column=1,
                )
            )

        err_count = sum(1 for d in self.diagnostics if d.severity == "error")
        warn_count = sum(1 for d in self.diagnostics if d.severity == "warning")
        return SemanticResult(
            success=err_count == 0,
            symbols=self.all_symbols,
            annotated_ast=ast,
            diagnostics=self.diagnostics,
            summary={
                "total_symbols": len(self.all_symbols),
                "user_symbols": sum(1 for s in self.all_symbols if s.kind != "builtin"),
                "error_count": err_count,
                "warning_count": warn_count,
                "has_main": has_main,
            },
        )

    # ------------------------------------------------------------------
    # Scope and symbol helpers
    # ------------------------------------------------------------------
    def _seed_builtins(self) -> None:
        if self.language == Language.C:
            table = C_BUILTINS
        elif self.language == Language.CPP:
            table = CPP_BUILTINS
        else:
            table = JAVA_BUILTINS

        for name, dtype in table.items():
            entry = SymbolEntry(
                name=name,
                kind="builtin",
                data_type=dtype,
                scope="builtin",
                scope_level=0,
                line=0,
                column=0,
                initialized=True,
                used=True,
            )
            self.current_scope.define(entry)
            if dtype in ("type", "class"):
                self.type_definitions.add(name)

    def _enter_scope(self, name: str) -> Scope:
        self.current_scope = Scope(name, self.current_scope.level + 1, parent=self.current_scope)
        return self.current_scope

    def _exit_scope(self) -> None:
        if self.current_scope.parent is not None:
            self.current_scope = self.current_scope.parent

    def _declare_symbol(self, entry: SymbolEntry, allow_redeclare_fn: bool = False) -> None:
        existing = self.current_scope.symbols.get(entry.name)
        if existing is not None:
            if allow_redeclare_fn and existing.kind == "function" and entry.kind == "function":
                # Allow prototype followed by definition (or overloading in C++/Java)
                return
            if existing.kind == "builtin":
                self.current_scope.symbols[entry.name] = entry
                self.all_symbols.append(entry)
                return
            self.diagnostics.append(
                Diagnostic(
                    phase="Semantic Analysis",
                    severity="error",
                    message=f"Redeclaration of '{entry.name}' in scope '{self.current_scope.name}' (previously declared at line {existing.line}).",
                    line=entry.line,
                    column=entry.column,
                )
            )
            return
        self.current_scope.define(entry)
        self.all_symbols.append(entry)

    def _preregister_program(self, program: ASTNode) -> None:
        for child in program.children:
            if child.kind == "PreprocessorDirective":
                text = str(child.value or "")
                # Extract #define NAME value
                m = re.match(r"^#\s*define\s+([A-Za-z_][A-Za-z0-9_]*)\b(.*)$", text)
                if m:
                    macro_name = m.group(1)
                    rest = m.group(2).strip()
                    dtype = "int" if re.match(r"^-?\d+$", rest) else "double" if re.match(r"^-?\d+\.\d+$", rest) else "macro"
                    self._declare_symbol(
                        SymbolEntry(
                            name=macro_name,
                            kind="constant",
                            data_type=dtype,
                            scope="global",
                            scope_level=0,
                            line=child.line,
                            column=child.column,
                            initialized=True,
                            used=True,
                        )
                    )
            elif child.kind in ("ClassDecl", "InterfaceDecl", "StructDecl", "EnumDecl"):
                name = str(child.value or "")
                if name and name != "<anonymous>":
                    self.type_definitions.add(name)
                    self._declare_symbol(
                        SymbolEntry(
                            name=name,
                            kind="class" if child.kind in ("ClassDecl", "InterfaceDecl") else "struct",
                            data_type=name,
                            scope="global",
                            scope_level=0,
                            line=child.line,
                            column=child.column,
                            initialized=True,
                            used=True,
                        )
                    )
            elif child.kind == "TypedefDecl":
                alias = str(child.value or "")
                if alias:
                    self.type_definitions.add(alias)
                    self._declare_symbol(
                        SymbolEntry(
                            name=alias,
                            kind="typedef",
                            data_type=alias,
                            scope="global",
                            scope_level=0,
                            line=child.line,
                            column=child.column,
                            initialized=True,
                            used=True,
                        )
                    )
            elif child.kind == "FunctionDecl":
                self._register_function_signature(child, scope_name="global", scope_level=0)

    def _register_function_signature(self, node: ASTNode, scope_name: str, scope_level: int) -> None:
        fname = str(node.value or "")
        param_list = next((c for c in node.children if c.kind == "ParamList"), None)
        param_types = [str(p.data_type or "unknown") for p in (param_list.children if param_list else [])]
        entry = SymbolEntry(
            name=fname,
            kind="function",
            data_type=str(node.data_type or "void"),
            scope=scope_name,
            scope_level=scope_level,
            line=node.line,
            column=node.column,
            initialized=True,
            used=(fname == "main"),
            params=param_types,
        )
        self._declare_symbol(entry, allow_redeclare_fn=True)

    # ------------------------------------------------------------------
    # Visitors
    # ------------------------------------------------------------------
    def _visit_program(self, program: ASTNode) -> None:
        for child in program.children:
            self._visit_top_level(child)

    def _visit_top_level(self, node: ASTNode) -> None:
        kind = node.kind
        if kind in ("PreprocessorDirective", "PackageDecl", "ImportDecl", "UsingDecl", "TypedefDecl"):
            return
        if kind in ("ClassDecl", "InterfaceDecl"):
            self._visit_class(node)
        elif kind == "StructDecl":
            self._visit_struct(node)
        elif kind == "EnumDecl":
            self._visit_enum(node)
        elif kind == "FunctionDecl":
            self._visit_function(node)
        elif kind == "VarDecl":
            self._visit_var_decl(node)

    def _visit_class(self, node: ASTNode) -> None:
        cname = str(node.value or "")
        prev_class = self.current_class
        self.current_class = cname
        self._enter_scope(f"class:{cname}")

        # Pre-register fields & methods in class (important for Java forward references!)
        for m in node.children:
            if m.kind == "FunctionDecl":
                self._register_function_signature(m, scope_name=f"class:{cname}", scope_level=self.current_scope.level)
            elif m.kind == "VarDecl":
                self._visit_var_decl(m)

        for m in node.children:
            if m.kind == "FunctionDecl":
                self._visit_function(m)
            elif m.kind in ("ClassDecl", "InterfaceDecl"):
                self._visit_class(m)
            elif m.kind == "StructDecl":
                self._visit_struct(m)
            elif m.kind == "EnumDecl":
                self._visit_enum(m)
            elif m.kind == "StaticInitializer" and m.children:
                self._visit_block(m.children[0], new_scope=True)

        self._exit_scope()
        self.current_class = prev_class

    def _visit_struct(self, node: ASTNode) -> None:
        sname = str(node.value or "<anonymous>")
        self._enter_scope(f"struct:{sname}")
        for m in node.children:
            if m.kind == "VarDecl":
                self._visit_var_decl(m)
            elif m.kind == "FunctionDecl":
                self._visit_function(m)
        self._exit_scope()
        # Register trailing variables e.g. `struct Node { ... } head;`
        for var_name in node.attributes.get("trailing_vars", []):
            self._declare_symbol(
                SymbolEntry(
                    name=var_name,
                    kind="variable",
                    data_type=f"struct {sname}",
                    scope=self.current_scope.name,
                    scope_level=self.current_scope.level,
                    line=node.line,
                    column=node.column,
                    initialized=True,
                )
            )

    def _visit_enum(self, node: ASTNode) -> None:
        for item in node.children:
            if item.kind == "EnumMember":
                self._declare_symbol(
                    SymbolEntry(
                        name=str(item.value),
                        kind="constant",
                        data_type=str(node.value or "int"),
                        scope=self.current_scope.name,
                        scope_level=self.current_scope.level,
                        line=item.line,
                        column=item.column,
                        initialized=True,
                        used=True,
                    )
                )

    def _visit_function(self, node: ASTNode) -> None:
        fname = str(node.value or "")
        ret_type = str(node.data_type or "void")
        param_list = next((c for c in node.children if c.kind == "ParamList"), None)
        body = next((c for c in node.children if c.kind == "Block"), None)

        if body is None:
            return  # Prototype only

        prev_ret = self.current_function_return
        prev_fn = self.current_function_name
        self.current_function_return = ret_type
        self.current_function_name = fname

        self._enter_scope(f"func:{fname}")
        if param_list:
            for p in param_list.children:
                if p.kind == "Param" and p.value and p.value != "<unnamed>":
                    self._declare_symbol(
                        SymbolEntry(
                            name=str(p.value),
                            kind="parameter",
                            data_type=str(p.data_type or "unknown"),
                            scope=self.current_scope.name,
                            scope_level=self.current_scope.level,
                            line=p.line,
                            column=p.column,
                            initialized=True,
                            used=(fname == "main" and str(p.value) == "args"),
                        )
                    )

        self._visit_block(body, new_scope=False)
        self._exit_scope()

        self.current_function_return = prev_ret
        self.current_function_name = prev_fn

    def _visit_block(self, block: ASTNode, new_scope: bool = True) -> None:
        if new_scope:
            self.block_counter += 1
            self._enter_scope(f"block_{self.block_counter}")
        for stmt in block.children:
            self._visit_statement(stmt)
        if new_scope:
            self._exit_scope()

    def _visit_statement(self, node: ASTNode) -> None:
        kind = node.kind
        if kind == "EmptyStmt":
            return
        if kind == "Block":
            self._visit_block(node, new_scope=True)
        elif kind == "VarDecl":
            self._visit_var_decl(node)
        elif kind == "ExprStmt":
            if node.children:
                self._visit_expr(node.children[0])
        elif kind == "IfStmt":
            cond = node.children[0]
            cond_type = self._visit_expr(cond)
            self._check_condition_type(cond_type, cond)
            for branch in node.children[1:]:
                self._visit_statement(branch)
        elif kind == "WhileStmt":
            cond = node.children[0]
            cond_type = self._visit_expr(cond)
            self._check_condition_type(cond_type, cond)
            self.loop_depth += 1
            if len(node.children) > 1:
                self._visit_statement(node.children[1])
            self.loop_depth -= 1
        elif kind == "DoWhileStmt":
            self.loop_depth += 1
            if len(node.children) > 1:
                self._visit_statement(node.children[0])
            self.loop_depth -= 1
            cond = node.children[-1]
            cond_type = self._visit_expr(cond)
            self._check_condition_type(cond_type, cond)
        elif kind == "ForStmt":
            self.block_counter += 1
            self._enter_scope(f"for_{self.block_counter}")
            init, cond, upd = node.children[0], node.children[1], node.children[2]
            if init.kind == "VarDecl":
                self._visit_var_decl(init)
            elif init.kind not in ("EmptyStmt", "EmptyExpr"):
                self._visit_expr(init)
            if cond.kind not in ("EmptyExpr",):
                ctype = self._visit_expr(cond)
                self._check_condition_type(ctype, cond)
            if upd.kind not in ("EmptyExpr",):
                self._visit_expr(upd)
            self.loop_depth += 1
            if len(node.children) > 3:
                self._visit_statement(node.children[3])
            self.loop_depth -= 1
            self._exit_scope()
        elif kind == "ForEachStmt":
            self.block_counter += 1
            self._enter_scope(f"foreach_{self.block_counter}")
            var_decl, iterable = node.children[0], node.children[1]
            self._visit_var_decl(var_decl, force_initialized=True)
            self._visit_expr(iterable)
            self.loop_depth += 1
            if len(node.children) > 2:
                self._visit_statement(node.children[2])
            self.loop_depth -= 1
            self._exit_scope()
        elif kind == "SwitchStmt":
            self._visit_expr(node.children[0])
            self.switch_depth += 1
            for clause in node.children[1:]:
                if clause.kind == "CaseClause":
                    self._visit_expr(clause.children[0])
                    for s in clause.children[1:]:
                        self._visit_statement(s)
                elif clause.kind == "DefaultClause":
                    for s in clause.children:
                        self._visit_statement(s)
                else:
                    self._visit_statement(clause)
            self.switch_depth -= 1
        elif kind == "TryStmt":
            for child in node.children:
                if child.kind == "Block":
                    self._visit_block(child, new_scope=True)
                elif child.kind == "CatchClause":
                    self.block_counter += 1
                    self._enter_scope(f"catch_{self.block_counter}")
                    for c in child.children:
                        if c.kind == "Param" and c.value and c.value != "<unnamed>":
                            self._declare_symbol(
                                SymbolEntry(
                                    name=str(c.value),
                                    kind="parameter",
                                    data_type=str(c.data_type or "Exception"),
                                    scope=self.current_scope.name,
                                    scope_level=self.current_scope.level,
                                    line=c.line,
                                    column=c.column,
                                    initialized=True,
                                    used=True,
                                )
                            )
                        elif c.kind == "Block":
                            self._visit_block(c, new_scope=False)
                    self._exit_scope()
                elif child.kind == "FinallyClause" and child.children:
                    self._visit_block(child.children[0], new_scope=True)
        elif kind == "BreakStmt":
            if self.loop_depth == 0 and self.switch_depth == 0:
                self.diagnostics.append(
                    Diagnostic(
                        phase="Semantic Analysis",
                        severity="error",
                        message="'break' statement not within a loop or switch.",
                        line=node.line,
                        column=node.column,
                    )
                )
        elif kind == "ContinueStmt":
            if self.loop_depth == 0:
                self.diagnostics.append(
                    Diagnostic(
                        phase="Semantic Analysis",
                        severity="error",
                        message="'continue' statement not within a loop.",
                        line=node.line,
                        column=node.column,
                    )
                )
        elif kind == "ReturnStmt":
            self._visit_return(node)
        elif kind == "ThrowStmt" and node.children:
            self._visit_expr(node.children[0])

    def _visit_return(self, node: ASTNode) -> None:
        expected = self._normalize_type(self.current_function_return or "void")
        if not node.children:
            if expected != "void":
                self.diagnostics.append(
                    Diagnostic(
                        phase="Semantic Analysis",
                        severity="error",
                        message=f"Function '{self.current_function_name}' with return type '{expected}' must return a value.",
                        line=node.line,
                        column=node.column,
                    )
                )
            return

        val_node = node.children[0]
        actual = self._visit_expr(val_node)
        if expected == "void":
            self.diagnostics.append(
                Diagnostic(
                    phase="Semantic Analysis",
                    severity="error",
                    message=f"'void' function '{self.current_function_name}' cannot return a value.",
                    line=node.line,
                    column=node.column,
                )
            )
            return
        self._check_assignment_compat(expected, actual, val_node, context="return value")

    def _visit_var_decl(self, node: ASTNode, force_initialized: bool = False) -> None:
        for decl in node.children:
            if decl.kind != "VarDeclarator":
                continue
            vname = str(decl.value or "")
            vtype = str(decl.data_type or node.data_type or "unknown")
            is_array = bool(decl.attributes.get("is_array")) or vtype.endswith("[]")

            # Visit array dimension expressions
            dim_sizes: List[str] = []
            init_node: Optional[ASTNode] = None
            for ch in decl.children:
                if ch.kind == "ArrayDim":
                    if ch.children:
                        dt = self._visit_expr(ch.children[0])
                        if not self._is_integral(dt) and dt != "unknown":
                            self.diagnostics.append(
                                Diagnostic(
                                    phase="Semantic Analysis",
                                    severity="error",
                                    message=f"Array size expression must have integer type, got '{dt}'.",
                                    line=ch.line,
                                    column=ch.column,
                                )
                            )
                        dim_sizes.append(str(ch.children[0].value or "expr"))
                    else:
                        dim_sizes.append("?")
                else:
                    init_node = ch

            initialized = force_initialized or (init_node is not None) or is_array
            if init_node is not None:
                if init_node.kind == "InitializerList":
                    for item in init_node.children:
                        self._visit_expr(item)
                elif init_node.kind == "DirectInit":
                    for arg in init_node.children:
                        self._visit_expr(arg)
                else:
                    rhs_type = self._visit_expr(init_node)
                    self._check_assignment_compat(vtype, rhs_type, init_node, context=f"initialization of '{vname}'")

            entry = SymbolEntry(
                name=vname,
                kind="array" if is_array else "variable",
                data_type=vtype,
                scope=self.current_scope.name,
                scope_level=self.current_scope.level,
                line=decl.line,
                column=decl.column,
                initialized=initialized,
                used=False,
                size="x".join(dim_sizes) if dim_sizes else None,
            )
            self._declare_symbol(entry)

    # ------------------------------------------------------------------
    # Expression type checking
    # ------------------------------------------------------------------
    def _visit_expr(self, node: ASTNode) -> str:
        kind = node.kind
        if kind == "Literal":
            return str(node.data_type or "unknown")

        if kind == "Identifier":
            name = str(node.value or "")
            if name in ("this", "super"):
                node.data_type = self.current_class or "object"
                return node.data_type
            sym = self.current_scope.lookup(name)
            if sym is None:
                self.diagnostics.append(
                    Diagnostic(
                        phase="Semantic Analysis",
                        severity="error",
                        message=f"Undeclared identifier '{name}'.",
                        line=node.line,
                        column=node.column,
                    )
                )
                node.data_type = "unknown"
                return "unknown"
            sym.used = True
            if not sym.initialized and sym.kind == "variable":
                self.diagnostics.append(
                    Diagnostic(
                        phase="Semantic Analysis",
                        severity="warning",
                        message=f"Variable '{name}' may be used before initialization.",
                        line=node.line,
                        column=node.column,
                    )
                )
            node.data_type = sym.data_type
            return sym.data_type

        if kind == "AssignExpr":
            lhs, rhs = node.children[0], node.children[1]
            op = str(node.value or "=")
            # Mark LHS variable as initialized on simple '='
            rhs_type = self._visit_expr(rhs)
            if lhs.kind == "Identifier":
                sym = self.current_scope.lookup(str(lhs.value))
                if sym is None:
                    self.diagnostics.append(
                        Diagnostic(
                            phase="Semantic Analysis",
                            severity="error",
                            message=f"Undeclared variable '{lhs.value}' on left-hand side of assignment.",
                            line=lhs.line,
                            column=lhs.column,
                        )
                    )
                    node.data_type = "unknown"
                    return "unknown"
                if op == "=":
                    sym.initialized = True
                elif not sym.initialized:
                    self.diagnostics.append(
                        Diagnostic(
                            phase="Semantic Analysis",
                            severity="warning",
                            message=f"Variable '{sym.name}' modified with '{op}' before initialization.",
                            line=lhs.line,
                            column=lhs.column,
                        )
                    )
                sym.used = True
                lhs_type = sym.data_type
                lhs.data_type = lhs_type
            else:
                lhs_type = self._visit_expr(lhs)

            if op == "=":
                self._check_assignment_compat(lhs_type, rhs_type, rhs, context="assignment")
            else:
                base_op = op[:-1]
                self._combine_binary_types(base_op, lhs_type, rhs_type, node)
            node.data_type = lhs_type
            return lhs_type

        if kind == "BinaryExpr":
            op = str(node.value or "")
            lhs, rhs = node.children[0], node.children[1]
            # Handle C++ stream chains (`cout << a << b`, `cin >> a >> b`)
            if op == "<<" and self._is_stream_chain(lhs, "cout", "cerr", "clog"):
                self._visit_expr(lhs)
                self._visit_expr(rhs)
                node.data_type = "ostream"
                return "ostream"
            if op == ">>" and self._is_stream_chain(lhs, "cin"):
                self._visit_expr(lhs)
                self._mark_read_target(rhs)
                node.data_type = "istream"
                return "istream"

            ltype = self._visit_expr(lhs)
            rtype = self._visit_expr(rhs)

            # Check literal division/modulo by zero
            if op in ("/", "%") and rhs.kind == "Literal":
                try:
                    if float(str(rhs.value).rstrip("fFdDlLuU")) == 0.0:
                        self.diagnostics.append(
                            Diagnostic(
                                phase="Semantic Analysis",
                                severity="error",
                                message=f"Division/modulo by zero in '{op}' operation.",
                                line=node.line,
                                column=node.column,
                            )
                        )
                except ValueError:
                    pass

            res = self._combine_binary_types(op, ltype, rtype, node)
            node.data_type = res
            return res

        if kind == "UnaryExpr":
            op = str(node.value or "")
            operand = node.children[0]
            if op == "&" and operand.kind == "Identifier":
                # Address-of in scanf("%d", &a) initializes `a`
                sym = self.current_scope.lookup(str(operand.value))
                if sym is not None:
                    sym.initialized = True
                    sym.used = True
                    operand.data_type = sym.data_type
                    node.data_type = sym.data_type + "*"
                    return node.data_type
            otype = self._visit_expr(operand)
            if op in ("++", "--") and operand.kind == "Identifier":
                sym = self.current_scope.lookup(str(operand.value))
                if sym:
                    sym.used = True
            if op == "!":
                node.data_type = "boolean" if self.language == Language.JAVA else "bool"
                return node.data_type
            if op == "*":
                node.data_type = otype[:-1].strip() if otype.endswith("*") else otype
                return node.data_type
            node.data_type = otype
            return otype

        if kind == "TernaryExpr":
            cond_type = self._visit_expr(node.children[0])
            self._check_condition_type(cond_type, node.children[0])
            t1 = self._visit_expr(node.children[1])
            t2 = self._visit_expr(node.children[2])
            res = self._widen_numeric(t1, t2) or t1
            node.data_type = res
            return res

        if kind == "CastExpr":
            self._visit_expr(node.children[0])
            node.data_type = str(node.data_type or "unknown")
            return node.data_type

        if kind == "SizeofExpr":
            if node.children:
                self._visit_expr(node.children[0])
            node.data_type = "int"
            return "int"

        if kind == "NewExpr":
            for arg in node.children:
                self._visit_expr(arg)
            node.data_type = str(node.data_type or "object")
            return node.data_type

        if kind == "NewArrayExpr":
            for ch in node.children:
                if ch.kind not in ("EmptyDim", "InitializerList"):
                    dt = self._visit_expr(ch)
                    if not self._is_integral(dt) and dt != "unknown":
                        self.diagnostics.append(
                            Diagnostic(
                                phase="Semantic Analysis",
                                severity="error",
                                message=f"Array dimension must be an integer type, got '{dt}'.",
                                line=ch.line,
                                column=ch.column,
                            )
                        )
                elif ch.kind == "InitializerList":
                    for item in ch.children:
                        self._visit_expr(item)
            return str(node.data_type or "unknown[]")

        if kind == "IndexExpr":
            arr_node, idx_node = node.children[0], node.children[1]
            arr_type = self._visit_expr(arr_node)
            idx_type = self._visit_expr(idx_node)
            if not self._is_integral(idx_type) and idx_type != "unknown":
                self.diagnostics.append(
                    Diagnostic(
                        phase="Semantic Analysis",
                        severity="error",
                        message=f"Array subscript must be an integer, got '{idx_type}'.",
                        line=idx_node.line,
                        column=idx_node.column,
                    )
                )
            if arr_type.endswith("[]"):
                res = arr_type[:-2]
            elif arr_type.endswith("*"):
                res = arr_type[:-1].strip()
            elif self._normalize_type(arr_type) in ("string", "std::string", "String"):
                res = "char"
            elif arr_type != "unknown":
                # Could be a container with operator[] like std::vector<int>
                m = re.search(r"<(.+)>", arr_type)
                res = m.group(1).strip() if m else "unknown"
                if not m and "<" not in arr_type and arr_type not in ("auto",):
                    self.diagnostics.append(
                        Diagnostic(
                            phase="Semantic Analysis",
                            severity="error",
                            message=f"Subscripted value of type '{arr_type}' is not an array or pointer.",
                            line=arr_node.line,
                            column=arr_node.column,
                        )
                    )
            else:
                res = "unknown"
            node.data_type = res
            return res

        if kind == "MemberExpr":
            base = node.children[0]
            base_type = self._visit_expr(base)
            member = str(node.value or "")
            # Common builtin member types
            if member in ("length", "size"):
                node.data_type = "int"
                return "int"
            if member in ("out", "err"):
                node.data_type = "PrintStream"
                return "PrintStream"
            if member == "in":
                node.data_type = "InputStream"
                return "InputStream"
            if member in ("cout", "cerr"):
                node.data_type = "ostream"
                return "ostream"
            if member == "cin":
                node.data_type = "istream"
                return "istream"
            if member == "endl":
                node.data_type = "char"
                return "char"
            node.data_type = base_type if base_type in ("ostream", "istream") else "unknown"
            return node.data_type

        if kind == "CallExpr":
            callee = node.children[0]
            args = node.children[1:]
            arg_types = [self._visit_expr(a) for a in args]

            if callee.kind == "Identifier":
                fname = str(callee.value or "")
                sym = self.current_scope.lookup(fname)
                if sym is None:
                    self.diagnostics.append(
                        Diagnostic(
                            phase="Semantic Analysis",
                            severity="error",
                            message=f"Call to undeclared function '{fname}'.",
                            line=callee.line,
                            column=callee.column,
                        )
                    )
                    node.data_type = "unknown"
                    return "unknown"
                sym.used = True
                if sym.kind == "function" and sym.params is not None:
                    # Check arity unless varargs '...'
                    if "..." not in sym.params and len(args) != len(sym.params):
                        self.diagnostics.append(
                            Diagnostic(
                                phase="Semantic Analysis",
                                severity="error",
                                message=f"Function '{fname}' expects {len(sym.params)} argument(s), got {len(args)}.",
                                line=node.line,
                                column=node.column,
                            )
                        )
                node.data_type = sym.data_type
                return sym.data_type

            if callee.kind == "MemberExpr":
                self._visit_expr(callee.children[0])
                mname = str(callee.value or "")
                ret = self._infer_builtin_method_return(mname)
                node.data_type = ret
                return ret

            self._visit_expr(callee)
            node.data_type = "unknown"
            return "unknown"

        if kind == "ExprList":
            last_t = "unknown"
            for ch in node.children:
                last_t = self._visit_expr(ch)
            return last_t

        for ch in node.children:
            self._visit_expr(ch)
        return str(node.data_type or "unknown")

    # ------------------------------------------------------------------
    # Type checking helpers
    # ------------------------------------------------------------------
    def _is_stream_chain(self, node: ASTNode, *names: str) -> bool:
        if node.kind == "Identifier" and node.value in names:
            return True
        if node.kind == "MemberExpr" and node.value in names:
            return True
        if node.kind == "BinaryExpr" and node.value in ("<<", ">>") and node.children:
            return self._is_stream_chain(node.children[0], *names)
        return False

    def _mark_read_target(self, node: ASTNode) -> None:
        if node.kind == "Identifier":
            sym = self.current_scope.lookup(str(node.value))
            if sym is None:
                self.diagnostics.append(
                    Diagnostic(
                        phase="Semantic Analysis",
                        severity="error",
                        message=f"Undeclared variable '{node.value}' in cin >> statement.",
                        line=node.line,
                        column=node.column,
                    )
                )
            else:
                sym.initialized = True
                sym.used = True
                node.data_type = sym.data_type
        else:
            self._visit_expr(node)

    def _normalize_type(self, t: str) -> str:
        cleaned = t.replace("const ", "").replace("final ", "").replace("static ", "").strip()
        return cleaned

    def _is_numeric(self, t: str) -> bool:
        nt = self._normalize_type(t)
        return nt in NUMERIC_TYPES

    def _is_integral(self, t: str) -> bool:
        nt = self._normalize_type(t)
        return nt in INT_TYPES

    def _is_string(self, t: str) -> bool:
        nt = self._normalize_type(t)
        return nt in STRING_TYPES

    def _is_bool(self, t: str) -> bool:
        nt = self._normalize_type(t)
        return nt in BOOL_TYPES

    def _widen_numeric(self, t1: str, t2: str) -> Optional[str]:
        n1, n2 = self._normalize_type(t1), self._normalize_type(t2)
        if not (self._is_numeric(n1) and self._is_numeric(n2)):
            return None
        if "long double" in (n1, n2):
            return "long double"
        if "double" in (n1, n2):
            return "double"
        if "float" in (n1, n2):
            return "float"
        if "long long" in (n1, n2):
            return "long long"
        if "long" in (n1, n2):
            return "long"
        return "int"

    def _combine_binary_types(self, op: str, ltype: str, rtype: str, node: ASTNode) -> str:
        nl, nr = self._normalize_type(ltype), self._normalize_type(rtype)
        if "unknown" in (nl, nr) or "auto" in (nl, nr):
            return "boolean" if (op in ("==", "!=", "<", "<=", ">", ">=", "&&", "||") and self.language == Language.JAVA) else nl if nl != "unknown" else nr

        if op in ("==", "!=", "<", "<=", ">", ">=", "&&", "||", "instanceof"):
            return "boolean" if self.language == Language.JAVA else "bool"

        if op == "+" and (self._is_string(nl) or self._is_string(nr)):
            return "String" if self.language == Language.JAVA else "string"

        if op in ("+", "-", "*", "/", "%", "&", "|", "^", "<<", ">>", ">>>"):
            widened = self._widen_numeric(nl, nr)
            if widened:
                return widened
            if nl.endswith("*") and self._is_integral(nr) and op in ("+", "-"):
                return nl
            if not (self._is_numeric(nl) and self._is_numeric(nr)):
                self.diagnostics.append(
                    Diagnostic(
                        phase="Semantic Analysis",
                        severity="error",
                        message=f"Invalid operand types '{ltype}' and '{rtype}' for operator '{op}'.",
                        line=node.line,
                        column=node.column,
                    )
                )
        return "unknown"

    def _check_assignment_compat(self, target: str, source: str, node: ASTNode, context: str) -> None:
        nt = self._normalize_type(target)
        ns = self._normalize_type(source)
        if "unknown" in (nt, ns) or "auto" in (nt, ns) or ns == "null":
            return
        if nt == ns:
            return
        if self._is_string(nt) and self._is_string(ns):
            return
        if self._is_bool(nt) and self._is_bool(ns):
            return
        if self._is_numeric(nt) and self._is_numeric(ns):
            if nt in INT_TYPES and ns in FLOAT_TYPES:
                if self.language == Language.JAVA:
                    self.diagnostics.append(
                        Diagnostic(
                            phase="Semantic Analysis",
                            severity="error",
                            message=f"Type mismatch in {context}: possible lossy conversion from '{source}' to '{target}'.",
                            line=node.line,
                            column=node.column,
                        )
                    )
                else:
                    self.diagnostics.append(
                        Diagnostic(
                            phase="Semantic Analysis",
                            severity="warning",
                            message=f"Implicit narrowing conversion from '{source}' to '{target}' in {context}.",
                            line=node.line,
                            column=node.column,
                        )
                    )
            return
        if nt.endswith("*") and (ns.endswith("*") or ns.endswith("[]")):
            return
        if nt == "void*" or ns == "void*":
            return
        # Allow class / generic assignments cleanly
        if "<" in nt or "<" in ns or nt in self.type_definitions or ns in self.type_definitions:
            return
        if nt in ("String", "string", "std::string") and not self._is_string(ns):
            self.diagnostics.append(
                Diagnostic(
                    phase="Semantic Analysis",
                    severity="error",
                    message=f"Incompatible type '{source}' cannot be converted to '{target}' in {context}.",
                    line=node.line,
                    column=node.column,
                )
            )
            return
        if self._is_numeric(nt) and self._is_string(ns):
            self.diagnostics.append(
                Diagnostic(
                    phase="Semantic Analysis",
                    severity="error",
                    message=f"Incompatible type '{source}' cannot be assigned to '{target}' in {context}.",
                    line=node.line,
                    column=node.column,
                )
            )

    def _check_condition_type(self, cond_type: str, node: ASTNode) -> None:
        nc = self._normalize_type(cond_type)
        if nc in ("unknown", "auto"):
            return
        if self.language == Language.JAVA and not self._is_bool(nc):
            self.diagnostics.append(
                Diagnostic(
                    phase="Semantic Analysis",
                    severity="error",
                    message=f"Incompatible condition type '{cond_type}' in Java; expected 'boolean'.",
                    line=node.line,
                    column=node.column,
                )
            )

    def _infer_builtin_method_return(self, mname: str) -> str:
        if mname in ("nextInt", "length", "size", "compareTo", "indexOf", "parseInt", "hashCode"):
            return "int"
        if mname in ("nextLong", "parseLong"):
            return "long"
        if mname in ("nextDouble", "parseDouble", "sqrt", "pow", "sin", "cos", "abs", "floor", "ceil"):
            return "double"
        if mname in ("nextFloat", "parseFloat"):
            return "float"
        if mname in ("nextBoolean", "equals", "hasNext", "hasNextInt", "hasNextLine", "isEmpty", "contains"):
            return "boolean"
        if mname in ("next", "nextLine", "toString", "substring", "valueOf", "trim", "toLowerCase", "toUpperCase"):
            return "String" if self.language == Language.JAVA else "string"
        if mname in ("charAt",):
            return "char"
        if mname in ("println", "print", "printf", "push_back", "clear", "close"):
            return "void"
        sym = self.current_scope.lookup(mname)
        if sym:
            return sym.data_type
        return "unknown"


def run_semantic_analysis(ast: Optional[ASTNode], language: Language) -> SemanticResult:
    """Convenience entry point for Phase 3."""
    return SemanticAnalyzer(language).analyze(ast)
