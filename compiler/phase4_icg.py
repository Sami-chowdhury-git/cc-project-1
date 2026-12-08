"""Phase 4: Intermediate Code Generation (Three-Address Code & Quadruples)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .models import ASTNode, Diagnostic, ICGResult, Language, TACInstruction


class IntermediateCodeGenerator:
    """Translates the semantically validated AST into Three-Address Code (TAC) and Quadruples."""

    def __init__(self, language: Language) -> None:
        self.language = language
        self.instructions: List[TACInstruction] = []
        self.diagnostics: List[Diagnostic] = []
        self.temp_counter = 0
        self.label_counter = 0
        self.loop_stack: List[Tuple[str, str]] = []  # (continue_label, break_label)

    def generate(self, ast: Optional[ASTNode]) -> ICGResult:
        self.instructions = []
        self.diagnostics = []
        self.temp_counter = 0
        self.label_counter = 0
        self.loop_stack = []

        if ast is None:
            self.diagnostics.append(
                Diagnostic(phase="Intermediate Code Generation", severity="error", message="No AST provided.")
            )
            return ICGResult(success=False, diagnostics=self.diagnostics)

        self._gen_program(ast)

        quadruples = [
            {
                "index": inst.index,
                "op": inst.op,
                "arg1": inst.arg1 if inst.arg1 is not None else "-",
                "arg2": inst.arg2 if inst.arg2 is not None else "-",
                "result": inst.result if inst.result is not None else "-",
                "tac": inst.format(),
            }
            for inst in self.instructions
        ]

        tac_text = "\n".join(f"{inst.index:03d}:  {inst.format()}" for inst in self.instructions)
        return ICGResult(
            success=True,
            instructions=self.instructions,
            quadruples=quadruples,
            tac_text=tac_text,
            diagnostics=self.diagnostics,
            summary={
                "total_instructions": len(self.instructions),
                "temporaries_created": self.temp_counter,
                "labels_created": self.label_counter,
            },
        )

    def _new_temp(self) -> str:
        name = f"t{self.temp_counter}"
        self.temp_counter += 1
        return name

    def _new_label(self, prefix: str = "L") -> str:
        name = f"{prefix}{self.label_counter}"
        self.label_counter += 1
        return name

    def _emit(
        self,
        op: str,
        arg1: Optional[str] = None,
        arg2: Optional[str] = None,
        result: Optional[str] = None,
        comment: Optional[str] = None,
    ) -> TACInstruction:
        inst = TACInstruction(
            index=len(self.instructions),
            op=op,
            arg1=arg1,
            arg2=arg2,
            result=result,
            comment=comment,
        )
        self.instructions.append(inst)
        return inst

    # ------------------------------------------------------------------
    # AST lowering
    # ------------------------------------------------------------------
    def _gen_program(self, program: ASTNode) -> None:
        for child in program.children:
            if child.kind == "FunctionDecl":
                self._gen_function(child)
            elif child.kind in ("ClassDecl", "InterfaceDecl", "StructDecl"):
                self._gen_class(child)
            elif child.kind == "VarDecl":
                self._gen_var_decl(child)

    def _gen_class(self, cls: ASTNode) -> None:
        for member in cls.children:
            if member.kind == "FunctionDecl":
                self._gen_function(member)
            elif member.kind == "VarDecl":
                self._gen_var_decl(member)
            elif member.kind in ("ClassDecl", "InterfaceDecl", "StructDecl"):
                self._gen_class(member)

    def _gen_function(self, func: ASTNode) -> None:
        body = next((c for c in func.children if c.kind == "Block"), None)
        if body is None:
            return
        fname = str(func.value or "fn")
        self._emit("FUNC_BEGIN", arg1=fname)
        param_list = next((c for c in func.children if c.kind == "ParamList"), None)
        if param_list:
            for p in param_list.children:
                if p.kind == "Param" and p.value and p.value != "<unnamed>":
                    self._emit("DECL", arg1=str(p.data_type or "var"), result=str(p.value), comment="param")
        self._gen_block(body)
        # Ensure explicit termination
        if not self.instructions or self.instructions[-1].op != "RETURN":
            self._emit("RETURN", arg1="0" if fname == "main" and self.language != Language.JAVA else None)
        self._emit("FUNC_END", arg1=fname)

    def _gen_block(self, block: ASTNode) -> None:
        for stmt in block.children:
            self._gen_stmt(stmt)

    def _gen_stmt(self, node: ASTNode) -> None:
        kind = node.kind
        if kind == "EmptyStmt":
            return
        if kind == "Block":
            self._gen_block(node)
        elif kind == "VarDecl":
            self._gen_var_decl(node)
        elif kind == "ExprStmt":
            if node.children:
                self._gen_expr(node.children[0])
        elif kind == "IfStmt":
            self._gen_if(node)
        elif kind == "WhileStmt":
            self._gen_while(node)
        elif kind == "DoWhileStmt":
            self._gen_do_while(node)
        elif kind == "ForStmt":
            self._gen_for(node)
        elif kind == "ForEachStmt":
            self._gen_foreach(node)
        elif kind == "SwitchStmt":
            self._gen_switch(node)
        elif kind == "TryStmt":
            for c in node.children:
                if c.kind == "Block":
                    self._gen_block(c)
                elif c.kind in ("CatchClause", "FinallyClause"):
                    blk = next((x for x in c.children if x.kind == "Block"), None)
                    if blk:
                        self._gen_block(blk)
        elif kind == "ReturnStmt":
            if node.children:
                val = self._gen_expr(node.children[0])
                self._emit("RETURN", arg1=val)
            else:
                self._emit("RETURN")
        elif kind == "BreakStmt":
            if self.loop_stack:
                self._emit("GOTO", result=self.loop_stack[-1][1], comment="break")
        elif kind == "ContinueStmt":
            if self.loop_stack:
                for cont_lbl, _ in reversed(self.loop_stack):
                    if cont_lbl:
                        self._emit("GOTO", result=cont_lbl, comment="continue")
                        break

    def _gen_var_decl(self, node: ASTNode) -> None:
        for decl in node.children:
            if decl.kind != "VarDeclarator":
                continue
            vname = str(decl.value or "")
            vtype = str(decl.data_type or node.data_type or "int")
            dims = [c for c in decl.children if c.kind == "ArrayDim"]
            inits = [c for c in decl.children if c.kind != "ArrayDim"]

            if dims:
                size_expr = "0"
                if dims[0].children:
                    size_expr = self._gen_expr(dims[0].children[0])
                elif inits and inits[0].kind == "InitializerList":
                    size_expr = str(len(inits[0].children))
                elif inits and inits[0].kind == "NewArrayExpr" and inits[0].children:
                    first_dim = inits[0].children[0]
                    if first_dim.kind != "EmptyDim":
                        size_expr = self._gen_expr(first_dim)
                self._emit("ARRAY_DECL", arg1=vtype.replace("[]", ""), arg2=size_expr, result=vname)
                if inits and inits[0].kind == "InitializerList":
                    for idx, item in enumerate(inits[0].children):
                        val = self._gen_expr(item)
                        self._emit("ARRAY_STORE", arg1=str(idx), arg2=val, result=vname)
                continue

            if inits:
                init_node = inits[0]
                if init_node.kind == "DirectInit" and init_node.children:
                    val = self._gen_expr(init_node.children[0])
                    self._emit("DECL", arg1=vtype, arg2=val, result=vname)
                elif init_node.kind == "InitializerList":
                    self._emit("DECL", arg1=vtype, result=vname)
                else:
                    val = self._gen_expr(init_node)
                    self._emit("DECL", arg1=vtype, arg2=val, result=vname)
            else:
                self._emit("DECL", arg1=vtype, result=vname)

    def _gen_if(self, node: ASTNode) -> None:
        cond = self._gen_expr(node.children[0])
        has_else = len(node.children) > 2
        else_lbl = self._new_label("L_ELSE_") if has_else else self._new_label("L_END_")
        end_lbl = self._new_label("L_END_") if has_else else else_lbl

        self._emit("IF_FALSE", arg1=cond, result=else_lbl)
        if len(node.children) > 1:
            self._gen_stmt(node.children[1])
        if has_else:
            self._emit("GOTO", result=end_lbl)
            self._emit("LABEL", result=else_lbl)
            self._gen_stmt(node.children[2])
        self._emit("LABEL", result=end_lbl)

    def _gen_while(self, node: ASTNode) -> None:
        start_lbl = self._new_label("L_WHILE_")
        end_lbl = self._new_label("L_ENDWHILE_")
        self._emit("LABEL", result=start_lbl)
        cond = self._gen_expr(node.children[0])
        self._emit("IF_FALSE", arg1=cond, result=end_lbl)
        self.loop_stack.append((start_lbl, end_lbl))
        if len(node.children) > 1:
            self._gen_stmt(node.children[1])
        self.loop_stack.pop()
        self._emit("GOTO", result=start_lbl)
        self._emit("LABEL", result=end_lbl)

    def _gen_do_while(self, node: ASTNode) -> None:
        start_lbl = self._new_label("L_DO_")
        cond_lbl = self._new_label("L_DOCOND_")
        end_lbl = self._new_label("L_ENDDO_")
        self._emit("LABEL", result=start_lbl)
        self.loop_stack.append((cond_lbl, end_lbl))
        if len(node.children) > 1:
            self._gen_stmt(node.children[0])
        self.loop_stack.pop()
        self._emit("LABEL", result=cond_lbl)
        cond = self._gen_expr(node.children[-1])
        self._emit("IF_TRUE", arg1=cond, result=start_lbl)
        self._emit("LABEL", result=end_lbl)

    def _gen_for(self, node: ASTNode) -> None:
        init, cond, upd = node.children[0], node.children[1], node.children[2]
        if init.kind == "VarDecl":
            self._gen_var_decl(init)
        elif init.kind not in ("EmptyStmt", "EmptyExpr"):
            self._gen_expr(init)

        cond_lbl = self._new_label("L_FOR_")
        step_lbl = self._new_label("L_FORSTEP_")
        end_lbl = self._new_label("L_ENDFOR_")

        self._emit("LABEL", result=cond_lbl)
        if cond.kind != "EmptyExpr":
            cval = self._gen_expr(cond)
            self._emit("IF_FALSE", arg1=cval, result=end_lbl)

        self.loop_stack.append((step_lbl, end_lbl))
        if len(node.children) > 3:
            self._gen_stmt(node.children[3])
        self.loop_stack.pop()

        self._emit("LABEL", result=step_lbl)
        if upd.kind != "EmptyExpr":
            self._gen_expr(upd)
        self._emit("GOTO", result=cond_lbl)
        self._emit("LABEL", result=end_lbl)

    def _gen_foreach(self, node: ASTNode) -> None:
        var_decl, iterable = node.children[0], node.children[1]
        self._gen_var_decl(var_decl)
        var_name = str(var_decl.children[0].value)
        arr_name = self._gen_expr(iterable)
        idx_temp = self._new_temp()
        self._emit("ASSIGN", arg1="0", result=idx_temp)
        start_lbl = self._new_label("L_FOREACH_")
        step_lbl = self._new_label("L_FOREACH_STEP_")
        end_lbl = self._new_label("L_ENDFOREACH_")
        len_temp = self._new_temp()
        self._emit("CALL", arg1="len", arg2="1", result=len_temp, comment=f"length of {arr_name}")
        self._emit("LABEL", result=start_lbl)
        cmp_t = self._new_temp()
        self._emit("<", arg1=idx_temp, arg2=len_temp, result=cmp_t)
        self._emit("IF_FALSE", arg1=cmp_t, result=end_lbl)
        self._emit("ARRAY_LOAD", arg1=arr_name, arg2=idx_temp, result=var_name)
        self.loop_stack.append((step_lbl, end_lbl))
        if len(node.children) > 2:
            self._gen_stmt(node.children[2])
        self.loop_stack.pop()
        self._emit("LABEL", result=step_lbl)
        inc_t = self._new_temp()
        self._emit("+", arg1=idx_temp, arg2="1", result=inc_t)
        self._emit("ASSIGN", arg1=inc_t, result=idx_temp)
        self._emit("GOTO", result=start_lbl)
        self._emit("LABEL", result=end_lbl)

    def _gen_switch(self, node: ASTNode) -> None:
        switch_val = self._gen_expr(node.children[0])
        end_lbl = self._new_label("L_ENDSWITCH_")
        case_labels: List[Tuple[ASTNode, str]] = []
        default_lbl: Optional[str] = None
        default_clause: Optional[ASTNode] = None

        for clause in node.children[1:]:
            if clause.kind == "CaseClause":
                lbl = self._new_label("L_CASE_")
                case_labels.append((clause, lbl))
                cval = self._gen_expr(clause.children[0])
                t = self._new_temp()
                self._emit("==", arg1=switch_val, arg2=cval, result=t)
                self._emit("IF_TRUE", arg1=t, result=lbl)
            elif clause.kind == "DefaultClause":
                default_lbl = self._new_label("L_DEFAULT_")
                default_clause = clause

        self._emit("GOTO", result=default_lbl or end_lbl)
        self.loop_stack.append(("", end_lbl))
        for clause, lbl in case_labels:
            self._emit("LABEL", result=lbl)
            for s in clause.children[1:]:
                self._gen_stmt(s)
        if default_clause and default_lbl:
            self._emit("LABEL", result=default_lbl)
            for s in default_clause.children:
                self._gen_stmt(s)
        self.loop_stack.pop()
        self._emit("LABEL", result=end_lbl)

    # ------------------------------------------------------------------
    # Expressions
    # ------------------------------------------------------------------
    def _gen_expr(self, node: ASTNode) -> str:
        kind = node.kind
        if kind == "Literal":
            return str(node.value)
        if kind == "Identifier":
            return str(node.value)

        if kind == "ExprList":
            last = "0"
            for ch in node.children:
                last = self._gen_expr(ch)
            return last

        if kind == "AssignExpr":
            lhs, rhs = node.children[0], node.children[1]
            op = str(node.value or "=")
            rhs_val = self._gen_expr(rhs)
            if lhs.kind == "IndexExpr":
                arr = self._gen_expr(lhs.children[0])
                idx = self._gen_expr(lhs.children[1])
                if op == "=":
                    self._emit("ARRAY_STORE", arg1=idx, arg2=rhs_val, result=arr)
                    return rhs_val
                cur = self._new_temp()
                self._emit("ARRAY_LOAD", arg1=arr, arg2=idx, result=cur)
                res = self._new_temp()
                self._emit(op[:-1], arg1=cur, arg2=rhs_val, result=res)
                self._emit("ARRAY_STORE", arg1=idx, arg2=res, result=arr)
                return res
            target = self._gen_lvalue(lhs)
            if op == "=":
                self._emit("ASSIGN", arg1=rhs_val, result=target)
            else:
                res = self._new_temp()
                self._emit(op[:-1], arg1=target, arg2=rhs_val, result=res)
                self._emit("ASSIGN", arg1=res, result=target)
            return target

        if kind == "BinaryExpr":
            op = str(node.value or "")
            lhs, rhs = node.children[0], node.children[1]
            # Handle C++ cout << ...
            if op == "<<" and self._is_stream_root(lhs, "cout", "cerr", "clog"):
                self._emit_cout_chain(node)
                return "cout"
            # Handle C++ cin >> ...
            if op == ">>" and self._is_stream_root(lhs, "cin"):
                self._emit_cin_chain(node)
                return "cin"

            lval = self._gen_expr(lhs)
            rval = self._gen_expr(rhs)
            t = self._new_temp()
            self._emit(op, arg1=lval, arg2=rval, result=t)
            return t

        if kind == "UnaryExpr":
            op = str(node.value or "")
            operand = node.children[0]
            is_prefix = bool(node.attributes.get("prefix", True))
            if op in ("++", "--"):
                delta_op = "+" if op == "++" else "-"
                if operand.kind == "IndexExpr":
                    arr = self._gen_expr(operand.children[0])
                    idx = self._gen_expr(operand.children[1])
                    cur = self._new_temp()
                    self._emit("ARRAY_LOAD", arg1=arr, arg2=idx, result=cur)
                    nxt = self._new_temp()
                    self._emit(delta_op, arg1=cur, arg2="1", result=nxt)
                    self._emit("ARRAY_STORE", arg1=idx, arg2=nxt, result=arr)
                    return nxt if is_prefix else cur
                target = self._gen_lvalue(operand)
                if is_prefix:
                    t = self._new_temp()
                    self._emit(delta_op, arg1=target, arg2="1", result=t)
                    self._emit("ASSIGN", arg1=t, result=target)
                    return target
                old = self._new_temp()
                self._emit("ASSIGN", arg1=target, result=old)
                t = self._new_temp()
                self._emit(delta_op, arg1=target, arg2="1", result=t)
                self._emit("ASSIGN", arg1=t, result=target)
                return old

            val = self._gen_expr(operand)
            t = self._new_temp()
            self._emit("UNARY", arg1=val, arg2=op, result=t)
            return t

        if kind == "TernaryExpr":
            cond = self._gen_expr(node.children[0])
            false_lbl = self._new_label("L_TERN_F_")
            end_lbl = self._new_label("L_TERN_END_")
            res = self._new_temp()
            self._emit("IF_FALSE", arg1=cond, result=false_lbl)
            tval = self._gen_expr(node.children[1])
            self._emit("ASSIGN", arg1=tval, result=res)
            self._emit("GOTO", result=end_lbl)
            self._emit("LABEL", result=false_lbl)
            fval = self._gen_expr(node.children[2])
            self._emit("ASSIGN", arg1=fval, result=res)
            self._emit("LABEL", result=end_lbl)
            return res

        if kind == "CastExpr":
            val = self._gen_expr(node.children[0])
            t = self._new_temp()
            self._emit("CAST", arg1=val, arg2=str(node.data_type or "auto"), result=t)
            return t

        if kind == "IndexExpr":
            arr = self._gen_expr(node.children[0])
            idx = self._gen_expr(node.children[1])
            t = self._new_temp()
            self._emit("ARRAY_LOAD", arg1=arr, arg2=idx, result=t)
            return t

        if kind == "MemberExpr":
            base = self._gen_expr(node.children[0])
            return f"{base}{node.attributes.get('access_op', '.')}{node.value}"

        if kind == "CallExpr":
            return self._gen_call(node)

        if kind == "NewExpr":
            args = [self._gen_expr(a) for a in node.children]
            for a in args:
                self._emit("PARAM", arg1=a)
            t = self._new_temp()
            self._emit("CALL", arg1=f"new {node.data_type}", arg2=str(len(args)), result=t)
            return t

        if kind == "NewArrayExpr":
            dim = self._gen_expr(node.children[0]) if node.children and node.children[0].kind != "EmptyDim" else "0"
            t = self._new_temp()
            self._emit("ARRAY_DECL", arg1=str(node.data_type or "int").replace("[]", ""), arg2=dim, result=t)
            return t

        if kind == "SizeofExpr":
            t = self._new_temp()
            arg = str(node.value) if node.value else (self._gen_expr(node.children[0]) if node.children else "int")
            self._emit("CALL", arg1="sizeof", arg2=arg, result=t)
            return t

        return "0"

    def _gen_lvalue(self, node: ASTNode) -> str:
        if node.kind == "Identifier":
            return str(node.value)
        if node.kind == "MemberExpr":
            return f"{self._gen_lvalue(node.children[0])}.{node.value}"
        if node.kind == "UnaryExpr" and node.value == "*":
            return "*" + self._gen_expr(node.children[0])
        return self._gen_expr(node)

    def _gen_call(self, node: ASTNode) -> str:
        callee = node.children[0]
        args = node.children[1:]
        callee_name = self._flatten_callee(callee)

        # Java System.out.println / System.out.print
        if callee_name in ("System.out.println", "System.out.print"):
            for a in args:
                val = self._gen_expr(a)
                self._emit("PRINT", arg1=val)
            if callee_name.endswith("println"):
                self._emit("PRINT", arg1='"\\n"')
            return "void"

        # Java Scanner input methods: sc.nextInt(), sc.nextDouble(), sc.next(), sc.nextLine()
        if callee.kind == "MemberExpr" and callee.value in ("nextInt", "nextLong", "nextDouble", "nextFloat", "next", "nextLine"):
            t = self._new_temp()
            self._emit("READ", arg1=str(callee.value), result=t)
            return t

        # C scanf("%d %d", &a, &b)
        if callee_name == "scanf" and len(args) >= 2:
            for a in args[1:]:
                if a.kind == "UnaryExpr" and a.value == "&":
                    target = self._gen_lvalue(a.children[0])
                else:
                    target = self._gen_lvalue(a)
                self._emit("READ", arg1="scanf", result=target)
            return "int"

        arg_vals = [self._gen_expr(a) for a in args]
        for av in arg_vals:
            self._emit("PARAM", arg1=av)

        ret_t = "void" if callee_name in ("printf", "puts", "System.out.printf") else self._new_temp()
        if ret_t == "void":
            self._emit("CALL", arg1=callee_name, arg2=str(len(arg_vals)))
            return "0"
        self._emit("CALL", arg1=callee_name, arg2=str(len(arg_vals)), result=ret_t)
        return ret_t

    def _flatten_callee(self, node: ASTNode) -> str:
        if node.kind == "Identifier":
            return str(node.value or "")
        if node.kind == "MemberExpr":
            return f"{self._flatten_callee(node.children[0])}.{node.value}"
        return "fn"

    def _is_stream_root(self, node: ASTNode, *names: str) -> bool:
        if node.kind == "Identifier" and node.value in names:
            return True
        if node.kind == "MemberExpr" and node.value in names:
            return True
        if node.kind == "BinaryExpr" and node.value in ("<<", ">>") and node.children:
            return self._is_stream_root(node.children[0], *names)
        return False

    def _emit_cout_chain(self, node: ASTNode) -> None:
        if node.kind == "BinaryExpr" and node.value == "<<":
            self._emit_cout_chain(node.children[0])
            rhs = node.children[1]
            if (rhs.kind == "Identifier" and rhs.value == "endl") or (
                rhs.kind == "MemberExpr" and rhs.value == "endl"
            ):
                self._emit("PRINT", arg1='"\\n"')
            else:
                val = self._gen_expr(rhs)
                self._emit("PRINT", arg1=val)

    def _emit_cin_chain(self, node: ASTNode) -> None:
        if node.kind == "BinaryExpr" and node.value == ">>":
            self._emit_cin_chain(node.children[0])
            rhs = node.children[1]
            target = self._gen_lvalue(rhs)
            self._emit("READ", arg1="cin", result=target)


def run_intermediate_codegen(ast: Optional[ASTNode], language: Language) -> ICGResult:
    """Convenience entry point for Phase 4."""
    return IntermediateCodeGenerator(language).generate(ast)
