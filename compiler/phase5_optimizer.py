"""Phase 5: Code Optimization (Constant Folding, Propagation, Algebraic Simplification, CSE, DCE)."""

from __future__ import annotations

import copy
from typing import Dict, List, Optional, Set, Tuple

from .models import (
    Diagnostic,
    OptimizationPassLog,
    OptimizerResult,
    TACInstruction,
)

PURE_BINARY_OPS = {
    "+", "-", "*", "/", "%", "<", "<=", ">", ">=", "==", "!=",
    "&&", "||", "&", "|", "^", "<<", ">>",
}

SIDE_EFFECT_OPS = {
    "FUNC_BEGIN", "FUNC_END", "LABEL", "GOTO", "IF_FALSE", "IF_TRUE",
    "PARAM", "CALL", "RETURN", "PRINT", "READ", "ARRAY_DECL", "ARRAY_STORE",
}


def _is_int_lit(s: Optional[str]) -> bool:
    if s is None:
        return False
    cleaned = s.strip()
    if cleaned.startswith(("+", "-")):
        num = cleaned[1:]
    else:
        num = cleaned
    return num.isdigit()


def _is_float_lit(s: Optional[str]) -> bool:
    if s is None:
        return False
    cleaned = s.strip().rstrip("fFdDlL")
    if not cleaned:
        return False
    try:
        float(cleaned)
        return "." in cleaned or "e" in cleaned.lower()
    except ValueError:
        return False


def _is_bool_lit(s: Optional[str]) -> bool:
    return s in ("true", "false")


def _is_num_lit(s: Optional[str]) -> bool:
    return _is_int_lit(s) or _is_float_lit(s)


def _parse_num(s: str) -> Tuple[float | int, bool]:
    cleaned = s.strip()
    if _is_int_lit(cleaned):
        return int(cleaned), False
    return float(cleaned.rstrip("fFdDlL")), True


def _is_temp(name: Optional[str]) -> bool:
    return bool(name and name.startswith("t") and name[1:].isdigit())


class CodeOptimizer:
    """Applies multi-pass TAC optimizations across basic blocks."""

    def optimize(self, instructions: List[TACInstruction]) -> OptimizerResult:
        original = [copy.deepcopy(inst) for inst in instructions]
        original_text = "\n".join(f"{inst.index:03d}:  {inst.format()}" for inst in original)

        work = [copy.deepcopy(inst) for inst in instructions]
        logs: List[OptimizationPassLog] = []
        diagnostics: List[Diagnostic] = []

        for _iteration in range(5):
            changed = False

            work, c1 = self._pass_algebraic_and_const_fold(work, logs)
            changed = changed or c1

            work, c2 = self._pass_propagate_and_cse(work, logs)
            changed = changed or c2

            work, c3 = self._pass_branch_and_unreachable(work, logs)
            changed = changed or c3

            work, c4 = self._pass_dead_code_elimination(work, logs)
            changed = changed or c4

            if not changed:
                break

        # Re-index final optimized instructions cleanly
        for idx, inst in enumerate(work):
            inst.index = idx

        optimized_text = "\n".join(f"{inst.index:03d}:  {inst.format()}" for inst in work)
        orig_count = len(original)
        opt_count = len(work)
        reduction_pct = round(((orig_count - opt_count) / orig_count * 100.0), 1) if orig_count else 0.0

        pass_counts: Dict[str, int] = {}
        for lg in logs:
            pass_counts[lg.pass_name] = pass_counts.get(lg.pass_name, 0) + 1

        return OptimizerResult(
            success=True,
            original_instructions=original,
            optimized_instructions=work,
            original_tac_text=original_text,
            optimized_tac_text=optimized_text,
            logs=logs,
            diagnostics=diagnostics,
            summary={
                "original_instructions": orig_count,
                "optimized_instructions": opt_count,
                "instructions_removed": orig_count - opt_count,
                "reduction_percent": reduction_pct,
                "optimizations_applied": len(logs),
                "by_pass": pass_counts,
            },
        )

    # ------------------------------------------------------------------
    # Pass 1: Algebraic Simplification & Constant Folding
    # ------------------------------------------------------------------
    def _pass_algebraic_and_const_fold(
        self,
        insts: List[TACInstruction],
        logs: List[OptimizationPassLog],
    ) -> Tuple[List[TACInstruction], bool]:
        changed = False
        out: List[TACInstruction] = []

        for inst in insts:
            before = inst.format()

            # Unary constant folding
            if inst.op == "UNARY" and inst.arg1 is not None and inst.result is not None:
                val_s = inst.arg1
                uop = inst.arg2 or ""
                folded: Optional[str] = None
                if uop == "-" and _is_num_lit(val_s):
                    num, is_f = _parse_num(val_s)
                    folded = str(-num)
                elif uop == "+" and _is_num_lit(val_s):
                    folded = val_s
                elif uop == "!" and (_is_bool_lit(val_s) or _is_int_lit(val_s)):
                    if val_s in ("true", "1"):
                        folded = "false" if val_s == "true" else "0"
                    elif val_s in ("false", "0"):
                        folded = "true" if val_s == "false" else "1"
                if folded is not None:
                    new_inst = TACInstruction(index=inst.index, op="ASSIGN", arg1=folded, result=inst.result)
                    logs.append(
                        OptimizationPassLog(
                            pass_name="Constant Folding",
                            description=f"Evaluated unary constant expression '{uop}{val_s}' -> {folded}",
                            before=before,
                            after=new_inst.format(),
                            line_index=inst.index,
                        )
                    )
                    out.append(new_inst)
                    changed = True
                    continue

            # Binary constant folding & algebraic simplification
            if inst.op in PURE_BINARY_OPS and inst.arg1 is not None and inst.arg2 is not None and inst.result is not None:
                a, b, op = inst.arg1, inst.arg2, inst.op

                # Constant folding when both operands are numeric/bool literals
                if _is_num_lit(a) and _is_num_lit(b):
                    res_val = self._eval_binary_const(op, a, b)
                    if res_val is not None:
                        new_inst = TACInstruction(index=inst.index, op="ASSIGN", arg1=res_val, result=inst.result)
                        logs.append(
                            OptimizationPassLog(
                                pass_name="Constant Folding",
                                description=f"Folded constant expression '{a} {op} {b}' -> {res_val}",
                                before=before,
                                after=new_inst.format(),
                                line_index=inst.index,
                            )
                        )
                        out.append(new_inst)
                        changed = True
                        continue

                if _is_bool_lit(a) and _is_bool_lit(b) and op in ("&&", "||", "==", "!="):
                    ba = a == "true"
                    bb = b == "true"
                    res_b = {
                        "&&": ba and bb,
                        "||": ba or bb,
                        "==": ba == bb,
                        "!=": ba != bb,
                    }[op]
                    res_val = "true" if res_b else "false"
                    new_inst = TACInstruction(index=inst.index, op="ASSIGN", arg1=res_val, result=inst.result)
                    logs.append(
                        OptimizationPassLog(
                            pass_name="Constant Folding",
                            description=f"Folded boolean expression '{a} {op} {b}' -> {res_val}",
                            before=before,
                            after=new_inst.format(),
                            line_index=inst.index,
                        )
                    )
                    out.append(new_inst)
                    changed = True
                    continue

                # Algebraic identities
                simplified: Optional[TACInstruction] = None
                desc = ""
                if op == "+" and b in ("0", "0.0"):
                    simplified = TACInstruction(index=inst.index, op="ASSIGN", arg1=a, result=inst.result)
                    desc = f"Identity '{a} + 0' -> {a}"
                elif op == "+" and a in ("0", "0.0"):
                    simplified = TACInstruction(index=inst.index, op="ASSIGN", arg1=b, result=inst.result)
                    desc = f"Identity '0 + {b}' -> {b}"
                elif op == "-" and b in ("0", "0.0"):
                    simplified = TACInstruction(index=inst.index, op="ASSIGN", arg1=a, result=inst.result)
                    desc = f"Identity '{a} - 0' -> {a}"
                elif op == "-" and a == b:
                    simplified = TACInstruction(index=inst.index, op="ASSIGN", arg1="0", result=inst.result)
                    desc = f"Identity '{a} - {a}' -> 0"
                elif op == "*" and b in ("1", "1.0"):
                    simplified = TACInstruction(index=inst.index, op="ASSIGN", arg1=a, result=inst.result)
                    desc = f"Identity '{a} * 1' -> {a}"
                elif op == "*" and a in ("1", "1.0"):
                    simplified = TACInstruction(index=inst.index, op="ASSIGN", arg1=b, result=inst.result)
                    desc = f"Identity '1 * {b}' -> {b}"
                elif op == "*" and (a in ("0", "0.0") or b in ("0", "0.0")):
                    simplified = TACInstruction(index=inst.index, op="ASSIGN", arg1="0", result=inst.result)
                    desc = f"Annihilation '{a} * {b}' -> 0"
                elif op == "/" and b in ("1", "1.0"):
                    simplified = TACInstruction(index=inst.index, op="ASSIGN", arg1=a, result=inst.result)
                    desc = f"Identity '{a} / 1' -> {a}"
                elif op == "*" and b == "2":
                    simplified = TACInstruction(index=inst.index, op="+", arg1=a, arg2=a, result=inst.result)
                    desc = f"Strength reduction '{a} * 2' -> {a} + {a}"
                elif op == "*" and a == "2":
                    simplified = TACInstruction(index=inst.index, op="+", arg1=b, arg2=b, result=inst.result)
                    desc = f"Strength reduction '2 * {b}' -> {b} + {b}"

                if simplified is not None:
                    pass_name = "Strength Reduction" if "Strength reduction" in desc else "Algebraic Simplification"
                    logs.append(
                        OptimizationPassLog(
                            pass_name=pass_name,
                            description=desc,
                            before=before,
                            after=simplified.format(),
                            line_index=inst.index,
                        )
                    )
                    out.append(simplified)
                    changed = True
                    continue

            out.append(inst)
        return out, changed

    def _eval_binary_const(self, op: str, a_str: str, b_str: str) -> Optional[str]:
        a, af = _parse_num(a_str)
        b, bf = _parse_num(b_str)
        both_int = not af and not bf
        try:
            if op == "+":
                res = a + b
            elif op == "-":
                res = a - b
            elif op == "*":
                res = a * b
            elif op == "/":
                if b == 0:
                    return None
                res = a // b if (both_int and ((a >= 0) == (b >= 0))) else (int(a / b) if both_int else a / b)
            elif op == "%":
                if b == 0 or not both_int:
                    return None
                res = a % b
            elif op == "<<":
                if not both_int or b < 0 or b > 63:
                    return None
                res = int(a) << int(b)
            elif op == ">>":
                if not both_int or b < 0 or b > 63:
                    return None
                res = int(a) >> int(b)
            elif op == "&":
                if not both_int:
                    return None
                res = int(a) & int(b)
            elif op == "|":
                if not both_int:
                    return None
                res = int(a) | int(b)
            elif op == "^":
                if not both_int:
                    return None
                res = int(a) ^ int(b)
            elif op in ("<", "<=", ">", ">=", "==", "!="):
                cmp_res = {
                    "<": a < b,
                    "<=": a <= b,
                    ">": a > b,
                    ">=": a >= b,
                    "==": a == b,
                    "!=": a != b,
                }[op]
                return "1" if cmp_res else "0"
            elif op == "&&":
                return "1" if (bool(a) and bool(b)) else "0"
            elif op == "||":
                return "1" if (bool(a) or bool(b)) else "0"
            else:
                return None

            if isinstance(res, float):
                return f"{res:.6g}" if res != int(res) else f"{res}"
            return str(res)
        except Exception:
            return None

    # ------------------------------------------------------------------
    # Pass 2: Basic-Block Constant/Copy Propagation & CSE
    # ------------------------------------------------------------------
    def _pass_propagate_and_cse(
        self,
        insts: List[TACInstruction],
        logs: List[OptimizationPassLog],
    ) -> Tuple[List[TACInstruction], bool]:
        changed = False
        out: List[TACInstruction] = []

        # Per-basic-block environments
        const_map: Dict[str, str] = {}
        copy_map: Dict[str, str] = {}
        expr_map: Dict[Tuple[str, str, str], str] = {}

        def reset_block_env() -> None:
            const_map.clear()
            copy_map.clear()
            expr_map.clear()

        def invalidate_var(var: str) -> None:
            const_map.pop(var, None)
            copy_map.pop(var, None)
            # Remove any copy pointing to `var`
            for k in [k for k, v in copy_map.items() if v == var]:
                copy_map.pop(k, None)
            # Remove any CSE entry using or producing `var`
            for ek in [ek for ek, ev in expr_map.items() if ev == var or ek[1] == var or ek[2] == var]:
                expr_map.pop(ek, None)

        def resolve_operand(val: Optional[str]) -> Optional[str]:
            if val is None:
                return None
            if val in const_map:
                return const_map[val]
            if val in copy_map:
                return copy_map[val]
            return val

        for inst in insts:
            # Block boundaries start fresh
            if inst.op in ("FUNC_BEGIN", "FUNC_END", "LABEL"):
                reset_block_env()
                out.append(inst)
                continue

            before = inst.format()
            new_inst = copy.deepcopy(inst)

            # Substitute inputs from const_map / copy_map
            if new_inst.op in PURE_BINARY_OPS or new_inst.op in ("ASSIGN", "UNARY", "IF_FALSE", "IF_TRUE", "RETURN", "PARAM", "PRINT", "CAST"):
                sub1 = resolve_operand(new_inst.arg1)
                if sub1 != new_inst.arg1:
                    pass_n = "Constant Propagation" if (_is_num_lit(sub1) or _is_bool_lit(sub1)) else "Copy Propagation"
                    new_inst.arg1 = sub1
                    logs.append(
                        OptimizationPassLog(
                            pass_name=pass_n,
                            description=f"Replaced '{inst.arg1}' with '{sub1}'",
                            before=before,
                            after=new_inst.format(),
                            line_index=inst.index,
                        )
                    )
                    changed = True

                if new_inst.op in PURE_BINARY_OPS:
                    sub2 = resolve_operand(new_inst.arg2)
                    if sub2 != new_inst.arg2:
                        pass_n = "Constant Propagation" if (_is_num_lit(sub2) or _is_bool_lit(sub2)) else "Copy Propagation"
                        before2 = new_inst.format()
                        new_inst.arg2 = sub2
                        logs.append(
                            OptimizationPassLog(
                                pass_name=pass_n,
                                description=f"Replaced '{inst.arg2}' with '{sub2}'",
                                before=before2,
                                after=new_inst.format(),
                                line_index=inst.index,
                            )
                        )
                        changed = True

            elif new_inst.op == "DECL" and new_inst.arg2 is not None:
                sub2 = resolve_operand(new_inst.arg2)
                if sub2 != new_inst.arg2:
                    pass_n = "Constant Propagation" if (_is_num_lit(sub2) or _is_bool_lit(sub2)) else "Copy Propagation"
                    new_inst.arg2 = sub2
                    logs.append(
                        OptimizationPassLog(
                            pass_name=pass_n,
                            description=f"Replaced '{inst.arg2}' with '{sub2}' in declaration of '{new_inst.result}'",
                            before=before,
                            after=new_inst.format(),
                            line_index=inst.index,
                        )
                    )
                    changed = True

            elif new_inst.op == "ARRAY_LOAD":
                sub2 = resolve_operand(new_inst.arg2)
                if sub2 != new_inst.arg2:
                    new_inst.arg2 = sub2
                    changed = True

            elif new_inst.op == "ARRAY_STORE":
                sub1 = resolve_operand(new_inst.arg1)
                sub2 = resolve_operand(new_inst.arg2)
                if sub1 != new_inst.arg1 or sub2 != new_inst.arg2:
                    new_inst.arg1 = sub1
                    new_inst.arg2 = sub2
                    changed = True

            # Common Subexpression Elimination (CSE)
            if new_inst.op in PURE_BINARY_OPS and new_inst.arg1 is not None and new_inst.arg2 is not None and new_inst.result is not None:
                key = (new_inst.op, new_inst.arg1, new_inst.arg2)
                if key in expr_map:
                    prev_res = expr_map[key]
                    before_cse = new_inst.format()
                    new_inst = TACInstruction(index=new_inst.index, op="ASSIGN", arg1=prev_res, result=new_inst.result)
                    logs.append(
                        OptimizationPassLog(
                            pass_name="Common Subexpression Elimination",
                            description=f"Reused '{prev_res}' for repeated '{key[1]} {key[0]} {key[2]}'",
                            before=before_cse,
                            after=new_inst.format(),
                            line_index=inst.index,
                        )
                    )
                    changed = True

            # Eliminate redundant self-assignment x = x
            if new_inst.op == "ASSIGN" and new_inst.arg1 == new_inst.result:
                logs.append(
                    OptimizationPassLog(
                        pass_name="Dead Code Elimination",
                        description=f"Removed redundant self-assignment '{new_inst.result} = {new_inst.arg1}'",
                        before=new_inst.format(),
                        after="<removed>",
                        line_index=inst.index,
                    )
                )
                changed = True
                continue

            # Update environment after instruction
            if new_inst.op == "DECL" and new_inst.result:
                invalidate_var(new_inst.result)
                if new_inst.arg2 is not None:
                    if _is_num_lit(new_inst.arg2) or _is_bool_lit(new_inst.arg2):
                        const_map[new_inst.result] = new_inst.arg2
                    elif new_inst.arg2 != new_inst.result and not new_inst.arg2.startswith('"'):
                        copy_map[new_inst.result] = new_inst.arg2

            elif new_inst.op == "ASSIGN" and new_inst.result and new_inst.arg1 is not None:
                invalidate_var(new_inst.result)
                if _is_num_lit(new_inst.arg1) or _is_bool_lit(new_inst.arg1):
                    const_map[new_inst.result] = new_inst.arg1
                elif new_inst.arg1 != new_inst.result and not new_inst.arg1.startswith('"'):
                    copy_map[new_inst.result] = new_inst.arg1

            elif new_inst.op in PURE_BINARY_OPS and new_inst.result and new_inst.arg1 and new_inst.arg2:
                invalidate_var(new_inst.result)
                expr_map[(new_inst.op, new_inst.arg1, new_inst.arg2)] = new_inst.result

            elif new_inst.op in ("READ", "ARRAY_LOAD", "UNARY", "CAST") and new_inst.result:
                invalidate_var(new_inst.result)

            elif new_inst.op == "CALL":
                # Calls may modify global variables or reference parameters; preserve only pure temps?
                # Safest: clear variable mappings on CALL, keep temp mappings untouched unless call overwrites result.
                res = new_inst.result
                for k in [k for k in const_map if not _is_temp(k)]:
                    const_map.pop(k, None)
                for k in [k for k, v in list(copy_map.items()) if not _is_temp(k) or not _is_temp(v)]:
                    copy_map.pop(k, None)
                for ek in [ek for ek in list(expr_map.keys()) if not _is_temp(ek[1]) or not _is_temp(ek[2])]:
                    expr_map.pop(ek, None)
                if res:
                    invalidate_var(res)

            out.append(new_inst)

            # Jumps end the basic block
            if new_inst.op in ("GOTO", "IF_FALSE", "IF_TRUE", "RETURN"):
                reset_block_env()

        return out, changed

    # ------------------------------------------------------------------
    # Pass 3: Constant Branch Folding & Unreachable Code Elimination
    # ------------------------------------------------------------------
    def _pass_branch_and_unreachable(
        self,
        insts: List[TACInstruction],
        logs: List[OptimizationPassLog],
    ) -> Tuple[List[TACInstruction], bool]:
        changed = False
        step1: List[TACInstruction] = []

        for inst in insts:
            before = inst.format()
            if inst.op == "IF_FALSE" and inst.arg1 is not None:
                if inst.arg1 in ("0", "false"):
                    g = TACInstruction(index=inst.index, op="GOTO", result=inst.result)
                    logs.append(
                        OptimizationPassLog(
                            pass_name="Branch Optimization",
                            description=f"Condition '{inst.arg1}' is always false; replaced conditional jump with 'goto {inst.result}'",
                            before=before,
                            after=g.format(),
                            line_index=inst.index,
                        )
                    )
                    step1.append(g)
                    changed = True
                    continue
                if inst.arg1 in ("1", "true"):
                    logs.append(
                        OptimizationPassLog(
                            pass_name="Branch Optimization",
                            description=f"Condition '{inst.arg1}' is always true; removed unreachable branch to '{inst.result}'",
                            before=before,
                            after="<removed>",
                            line_index=inst.index,
                        )
                    )
                    changed = True
                    continue
            elif inst.op == "IF_TRUE" and inst.arg1 is not None:
                if inst.arg1 in ("1", "true"):
                    g = TACInstruction(index=inst.index, op="GOTO", result=inst.result)
                    logs.append(
                        OptimizationPassLog(
                            pass_name="Branch Optimization",
                            description=f"Condition '{inst.arg1}' is always true; replaced conditional jump with 'goto {inst.result}'",
                            before=before,
                            after=g.format(),
                            line_index=inst.index,
                        )
                    )
                    step1.append(g)
                    changed = True
                    continue
                if inst.arg1 in ("0", "false"):
                    logs.append(
                        OptimizationPassLog(
                            pass_name="Branch Optimization",
                            description=f"Condition '{inst.arg1}' is always false; removed dead branch to '{inst.result}'",
                            before=before,
                            after="<removed>",
                            line_index=inst.index,
                        )
                    )
                    changed = True
                    continue
            step1.append(inst)

        # Eliminate unreachable code after GOTO or RETURN until next LABEL / FUNC_END
        out: List[TACInstruction] = []
        unreachable = False
        for inst in step1:
            if inst.op in ("LABEL", "FUNC_END", "FUNC_BEGIN"):
                unreachable = False
                out.append(inst)
                continue
            if unreachable:
                logs.append(
                    OptimizationPassLog(
                        pass_name="Unreachable Code Elimination",
                        description="Removed unreachable instruction after unconditional jump/return",
                        before=inst.format(),
                        after="<removed>",
                        line_index=inst.index,
                    )
                )
                changed = True
                continue
            out.append(inst)
            if inst.op in ("GOTO", "RETURN"):
                unreachable = True

        # Remove unused labels (labels not referenced by any jump)
        used_labels: Set[str] = {
            inst.result
            for inst in out
            if inst.op in ("GOTO", "IF_FALSE", "IF_TRUE") and inst.result
        }
        final: List[TACInstruction] = []
        for inst in out:
            if inst.op == "LABEL" and inst.result not in used_labels:
                logs.append(
                    OptimizationPassLog(
                        pass_name="Dead Code Elimination",
                        description=f"Removed unreferenced label '{inst.result}'",
                        before=inst.format(),
                        after="<removed>",
                        line_index=inst.index,
                    )
                )
                changed = True
                continue
            final.append(inst)

        return final, changed

    # ------------------------------------------------------------------
    # Pass 4: Dead Code Elimination for unused temporaries
    # ------------------------------------------------------------------
    def _pass_dead_code_elimination(
        self,
        insts: List[TACInstruction],
        logs: List[OptimizationPassLog],
    ) -> Tuple[List[TACInstruction], bool]:
        changed = False
        used_vars: Set[str] = set()

        for inst in insts:
            if inst.op in ("DECL",):
                if inst.arg2:
                    used_vars.add(inst.arg2)
            elif inst.op == "ARRAY_DECL":
                if inst.arg2:
                    used_vars.add(inst.arg2)
            elif inst.op == "ARRAY_STORE":
                if inst.arg1:
                    used_vars.add(inst.arg1)
                if inst.arg2:
                    used_vars.add(inst.arg2)
                if inst.result:
                    used_vars.add(inst.result)
            else:
                if inst.arg1:
                    used_vars.add(inst.arg1)
                if inst.arg2:
                    used_vars.add(inst.arg2)

        out: List[TACInstruction] = []
        for inst in insts:
            # Eliminate definitions of temporary variables `t0, t1, ...` that are never read
            if (
                inst.op not in SIDE_EFFECT_OPS
                and inst.op not in ("DECL", "ARRAY_DECL", "READ")
                and inst.result is not None
                and _is_temp(inst.result)
                and inst.result not in used_vars
            ):
                logs.append(
                    OptimizationPassLog(
                        pass_name="Dead Code Elimination",
                        description=f"Removed dead computation for unused temporary '{inst.result}'",
                        before=inst.format(),
                        after="<removed>",
                        line_index=inst.index,
                    )
                )
                changed = True
                continue
            out.append(inst)

        return out, changed


def run_code_optimization(instructions: List[TACInstruction]) -> OptimizerResult:
    """Convenience entry point for Phase 5."""
    return CodeOptimizer().optimize(instructions)
