# Multi-Language 6-Phase Compiler (C, C++, Java)

A full compiler workbench that compiles and executes **C**, **C++**, and **Java** programs while exposing all **6 classical compiler phases** in separate modules, complete with a **Source Code Editor**, **Input Box (`stdin`)**, **Output Box (`stdout / stderr`)**, and interactive **6-Phase Inspector**.

## Compiler Architecture (6 Separate Phase Files)

| Phase | Module | Responsibilities |
| :--- | :--- | :--- |
| **1. Lexical Analysis** | `compiler/phase1_lexer.l` (Flex) & `compiler/phase1_lexer.py` | Scans source code into tokens (`KEYWORD`, `TYPE_KEYWORD`, `IDENTIFIER`, `INT_LITERAL`, `FLOAT_LITERAL`, `STRING_LITERAL`, `CHAR_LITERAL`, `OPERATOR`, `DELIMITER`, `PREPROCESSOR`, `ANNOTATION`), tracks line/column, and detects lexical errors. |
| **2. Syntax Analysis** | `compiler/phase2_parser.y` (Bison/Yacc) & `compiler/phase2_parser.py` | Parses token streams into a structured AST for C, C++, and Java constructs (functions, classes/structs, loops, conditionals, expressions, generics, arrays, I/O) with exact syntax error reporting. |
| **3. Semantic Analysis** | `compiler/phase3_semantic.py` | Scoped Symbol Table builder and type checker checking undeclared identifiers, duplicate declarations, type compatibility, return types, function arity, and `break`/`continue` context. |
| **4. Intermediate Code Generation** | `compiler/phase4_icg.py` | Translates the annotated AST into Three-Address Code (TAC) and a Quadruples table (`op`, `arg1`, `arg2`, `result`) using temporaries and labels. |
| **5. Code Optimization** | `compiler/phase5_optimizer.py` | Performs multi-pass TAC optimizations: Constant Folding, Constant & Copy Propagation, Algebraic Simplification, Strength Reduction, Common Subexpression Elimination (CSE), Branch Optimization, Unreachable Code Elimination, and Dead Code Elimination. |
| **6. Code Generation** | `compiler/phase6_codegen.py` | Generates x86-64 Assembly from optimized TAC and executes compiled programs with `stdin` via either the **Native Toolchain** (`gcc` / `g++` / `javac` + `java`) or the **Built-in 6-Phase TAC Virtual Machine**. |

## Running the Web IDE

```powershell
python main.py
```

- Opens the Web IDE in your default browser (use `python main.py --no-browser --port 8765` to run headless).
- Choose **C**, **C++**, or **Java**, enter program input in the **Input Box (`stdin`)**, click **Compile & Run** (`Ctrl+Enter`), view program output in the **Output Box**, and inspect all 6 phases in the right panel.

## Running from CLI

```powershell
python cli.py path/to/file.c --stdin "10 25" --show-phases
```

## Building the Flex (`.l`) & Bison (`.y`) Frontend

```powershell
bison -d compiler/phase2_parser.y -o phase2_parser.tab.c
flex compiler/phase1_lexer.l
gcc -I. lex.yy.c phase2_parser.tab.c -o cc_frontend.exe
.\cc_frontend.exe path\to\program.c
```

## Running Tests

```powershell
python -m unittest discover -s tests -v
```
