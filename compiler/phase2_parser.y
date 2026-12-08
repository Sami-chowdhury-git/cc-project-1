%{
/*
 * Phase 2: Syntax Analysis (Bison / Yacc specification for C, C++, and Java)
 * Compile with:
 *   bison -d compiler/phase2_parser.y
 *   flex -o lex.yy.c compiler/phase1_lexer.l
 *   gcc lex.yy.c phase2_parser.tab.c -o cc_frontend.exe
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern int yylex(void);
extern int yylineno;
extern int lex_col;
extern int lex_token_count;
extern FILE *yyin;

int parse_error_count = 0;
int ast_node_count = 0;

void yyerror(const char *msg) {
    parse_error_count++;
    fprintf(stderr, "[Syntax Analysis] ERROR (line %d, col %d): %s\n", yylineno, lex_col, msg);
}

static void log_node(const char *kind, const char *detail) {
    ast_node_count++;
    if (detail && detail[0] != '\0') {
        printf("  AST: %-20s (%s) @L%d\n", kind, detail, yylineno);
    } else {
        printf("  AST: %-20s @L%d\n", kind, yylineno);
    }
}
%}

%union {
    char *str;
}

%token <str> IDENTIFIER TYPE_NAME INT_LITERAL FLOAT_LITERAL CHAR_LITERAL STRING_LITERAL BOOL_LITERAL NULL_LITERAL
%token <str> PREPROCESSOR ANNOTATION
%token <str> KW_VOID KW_INT KW_FLOAT KW_DOUBLE KW_CHAR KW_BOOL KW_BYTE KW_SHORT KW_LONG
%token <str> KW_SIGNED KW_UNSIGNED KW_AUTO
%token <str> KW_IF KW_ELSE KW_WHILE KW_FOR KW_DO KW_SWITCH KW_CASE KW_DEFAULT
%token <str> KW_BREAK KW_CONTINUE KW_RETURN
%token <str> KW_CLASS KW_INTERFACE KW_STRUCT KW_ENUM
%token <str> KW_PUBLIC KW_PRIVATE KW_PROTECTED KW_STATIC KW_FINAL KW_CONST
%token <str> KW_VIRTUAL KW_INLINE KW_EXTERN KW_ABSTRACT KW_OVERRIDE KW_EXTENDS KW_IMPLEMENTS
%token <str> KW_IMPORT KW_PACKAGE KW_USING KW_NAMESPACE KW_TYPEDEF
%token <str> KW_NEW KW_DELETE KW_SIZEOF KW_INSTANCEOF KW_THIS KW_SUPER
%token <str> KW_TRY KW_CATCH KW_FINALLY KW_THROW

%token OP_SHL_ASSIGN OP_SHR_ASSIGN OP_USHR OP_ELLIPSIS
%token OP_INC OP_DEC OP_EQ OP_NE OP_LE OP_GE OP_AND OP_OR
%token OP_ADD_ASSIGN OP_SUB_ASSIGN OP_MUL_ASSIGN OP_DIV_ASSIGN OP_MOD_ASSIGN
%token OP_AND_ASSIGN OP_OR_ASSIGN OP_XOR_ASSIGN OP_SHL OP_SHR OP_SCOPE OP_ARROW

/* Operator precedence (lowest to highest) */
%right '=' OP_ADD_ASSIGN OP_SUB_ASSIGN OP_MUL_ASSIGN OP_DIV_ASSIGN OP_MOD_ASSIGN OP_AND_ASSIGN OP_OR_ASSIGN OP_XOR_ASSIGN OP_SHL_ASSIGN OP_SHR_ASSIGN
%right '?' ':'
%left OP_OR
%left OP_AND
%left '|'
%left '^'
%left '&'
%left OP_EQ OP_NE
%left '<' '>' OP_LE OP_GE KW_INSTANCEOF
%left OP_SHL OP_SHR OP_USHR
%left '+' '-'
%left '*' '/' '%'
%right UNARY_PREFIX '!' '~'
%left OP_INC OP_DEC '.' '[' '(' OP_ARROW OP_SCOPE

%nonassoc LOWER_THAN_ELSE
%nonassoc KW_ELSE

%start program

%%

program
    : top_level_list
        { log_node("Program", "root"); }
    ;

top_level_list
    : /* empty */
    | top_level_list top_level_item
    ;

top_level_item
    : PREPROCESSOR
        { log_node("PreprocessorDirective", $1); }
    | KW_PACKAGE qualified_name ';'
        { log_node("PackageDecl", ""); }
    | KW_IMPORT optional_static import_path ';'
        { log_node("ImportDecl", ""); }
    | KW_USING KW_NAMESPACE qualified_name ';'
        { log_node("UsingNamespace", ""); }
    | KW_USING qualified_name ';'
        { log_node("UsingDecl", ""); }
    | class_decl
    | struct_decl
    | enum_decl
    | function_decl
    | var_decl
    | ';'
    ;

optional_static
    : /* empty */
    | KW_STATIC
    ;

import_path
    : qualified_name
    | qualified_name '.' '*'
    ;

qualified_name
    : IDENTIFIER
    | qualified_name '.' IDENTIFIER
    | qualified_name '.' TYPE_NAME
    | qualified_name OP_SCOPE IDENTIFIER
    | qualified_name OP_SCOPE TYPE_NAME
    ;

optional_modifiers
    : /* empty */
    | optional_modifiers modifier
    ;

modifier
    : ANNOTATION
    | KW_PUBLIC
    | KW_PRIVATE
    | KW_PROTECTED
    | KW_STATIC
    | KW_FINAL
    | KW_CONST
    | KW_VIRTUAL
    | KW_INLINE
    | KW_EXTERN
    | KW_ABSTRACT
    | KW_OVERRIDE
    ;

class_decl
    : optional_modifiers KW_CLASS IDENTIFIER optional_bases '{' class_members '}' optional_semi
        { log_node("ClassDecl", $3); }
    | optional_modifiers KW_INTERFACE IDENTIFIER optional_bases '{' class_members '}' optional_semi
        { log_node("InterfaceDecl", $3); }
    ;

optional_bases
    : /* empty */
    | KW_EXTENDS qualified_name
    | KW_IMPLEMENTS qualified_name
    | KW_EXTENDS qualified_name KW_IMPLEMENTS qualified_name
    | ':' optional_access qualified_name
    ;

optional_access
    : /* empty */
    | KW_PUBLIC
    | KW_PRIVATE
    | KW_PROTECTED
    ;

optional_semi
    : /* empty */
    | ';'
    ;

class_members
    : /* empty */
    | class_members class_member
    ;

class_member
    : optional_modifiers ':'
    | function_decl
    | var_decl
    | class_decl
    | struct_decl
    | enum_decl
    | ';'
    ;

struct_decl
    : optional_modifiers KW_STRUCT IDENTIFIER '{' struct_fields '}' optional_semi
        { log_node("StructDecl", $3); }
    ;

struct_fields
    : /* empty */
    | struct_fields var_decl
    | struct_fields function_decl
    ;

enum_decl
    : optional_modifiers KW_ENUM IDENTIFIER '{' enum_list '}' optional_semi
        { log_node("EnumDecl", $3); }
    ;

enum_list
    : IDENTIFIER
    | IDENTIFIER '=' expr
    | enum_list ',' IDENTIFIER
    | enum_list ',' IDENTIFIER '=' expr
    ;

/* Types: builtin primitive types and class/qualified types */
builtin_type
    : KW_VOID
    | KW_INT
    | KW_FLOAT
    | KW_DOUBLE
    | KW_CHAR
    | KW_BOOL
    | KW_BYTE
    | KW_SHORT
    | KW_LONG
    | KW_LONG KW_LONG
    | KW_LONG KW_DOUBLE
    | KW_UNSIGNED KW_INT
    | KW_UNSIGNED KW_LONG
    | KW_SIGNED KW_INT
    | KW_AUTO
    ;

type_spec
    : builtin_type type_suffix
    | TYPE_NAME type_suffix
    | TYPE_NAME '<' type_arg_list '>' type_suffix
    ;

type_arg_list
    : type_spec
    | type_arg_list ',' type_spec
    ;

type_suffix
    : /* empty */
    | type_suffix '*'
    | type_suffix '&'
    | type_suffix '[' ']'
    ;

array_brackets
    : /* empty */
    | array_brackets '[' ']'
    ;

/* Function & Variable declarations */
function_decl
    : optional_modifiers type_spec IDENTIFIER '(' param_list ')' compound_stmt
        { log_node("FunctionDecl", $3); }
    | optional_modifiers type_spec IDENTIFIER '(' param_list ')' ';'
        { log_node("FunctionPrototype", $3); }
    ;

param_list
    : /* empty */
    | KW_VOID
    | param_items
    ;

param_items
    : param_item
    | param_items ',' param_item
    ;

param_item
    : optional_modifiers type_spec IDENTIFIER array_brackets
        { log_node("Param", $3); }
    | OP_ELLIPSIS
    ;

var_decl
    : optional_modifiers type_spec init_declarator_list ';'
        { log_node("VarDecl", ""); }
    ;

init_declarator_list
    : init_declarator
    | init_declarator_list ',' init_declarator
    ;

init_declarator
    : optional_ptr IDENTIFIER array_dims
        { log_node("VarDeclarator", $2); }
    | optional_ptr IDENTIFIER array_dims '=' initializer
        { log_node("VarDeclarator", $2); }
    ;

optional_ptr
    : /* empty */
    | optional_ptr '*'
    | optional_ptr '&'
    ;

array_dims
    : /* empty */
    | array_dims '[' ']'
    | array_dims '[' expr ']'
    ;

initializer
    : expr
    | '{' initializer_list '}'
    ;

initializer_list
    : initializer
    | initializer_list ',' initializer
    ;

/* Statements */
compound_stmt
    : '{' stmt_list '}'
        { log_node("Block", ""); }
    ;

stmt_list
    : /* empty */
    | stmt_list stmt
    ;

stmt
    : ';'
    | compound_stmt
    | var_decl
    | expr ';'
        { log_node("ExprStmt", ""); }
    | KW_IF '(' expr ')' stmt %prec LOWER_THAN_ELSE
        { log_node("IfStmt", ""); }
    | KW_IF '(' expr ')' stmt KW_ELSE stmt
        { log_node("IfElseStmt", ""); }
    | KW_WHILE '(' expr ')' stmt
        { log_node("WhileStmt", ""); }
    | KW_DO stmt KW_WHILE '(' expr ')' ';'
        { log_node("DoWhileStmt", ""); }
    | KW_FOR '(' for_init for_cond ';' for_update ')' stmt
        { log_node("ForStmt", ""); }
    | KW_SWITCH '(' expr ')' '{' switch_body '}'
        { log_node("SwitchStmt", ""); }
    | KW_RETURN ';'
        { log_node("ReturnStmt", "void"); }
    | KW_RETURN expr ';'
        { log_node("ReturnStmt", "value"); }
    | KW_BREAK ';'
        { log_node("BreakStmt", ""); }
    | KW_CONTINUE ';'
        { log_node("ContinueStmt", ""); }
    | KW_TRY compound_stmt catch_clauses optional_finally
        { log_node("TryStmt", ""); }
    ;

for_init
    : ';'
    | var_decl
    | expr ';'
    ;

for_cond
    : /* empty */
    | expr
    ;

for_update
    : /* empty */
    | expr
    | for_update ',' expr
    ;

switch_body
    : /* empty */
    | switch_body KW_CASE expr ':'
    | switch_body KW_DEFAULT ':'
    | switch_body stmt
    ;

catch_clauses
    : KW_CATCH '(' param_item ')' compound_stmt
    | catch_clauses KW_CATCH '(' param_item ')' compound_stmt
    ;

optional_finally
    : /* empty */
    | KW_FINALLY compound_stmt
    ;

/* Expressions */
expr
    : INT_LITERAL
    | FLOAT_LITERAL
    | CHAR_LITERAL
    | STRING_LITERAL
    | BOOL_LITERAL
    | NULL_LITERAL
    | IDENTIFIER
    | KW_THIS
    | KW_SUPER
    | '(' expr ')'
    | expr '=' expr
    | expr OP_ADD_ASSIGN expr
    | expr OP_SUB_ASSIGN expr
    | expr OP_MUL_ASSIGN expr
    | expr OP_DIV_ASSIGN expr
    | expr OP_MOD_ASSIGN expr
    | expr OP_AND_ASSIGN expr
    | expr OP_OR_ASSIGN expr
    | expr OP_XOR_ASSIGN expr
    | expr OP_SHL_ASSIGN expr
    | expr OP_SHR_ASSIGN expr
    | expr '?' expr ':' expr
    | expr OP_OR expr
    | expr OP_AND expr
    | expr '|' expr
    | expr '^' expr
    | expr '&' expr
    | expr OP_EQ expr
    | expr OP_NE expr
    | expr '<' expr
    | expr '>' expr
    | expr OP_LE expr
    | expr OP_GE expr
    | expr KW_INSTANCEOF type_spec
    | expr OP_SHL expr
    | expr OP_SHR expr
    | expr OP_USHR expr
    | expr '+' expr
    | expr '-' expr
    | expr '*' expr
    | expr '/' expr
    | expr '%' expr
    | '+' expr %prec UNARY_PREFIX
    | '-' expr %prec UNARY_PREFIX
    | '!' expr %prec UNARY_PREFIX
    | '~' expr %prec UNARY_PREFIX
    | '*' expr %prec UNARY_PREFIX
    | '&' expr %prec UNARY_PREFIX
    | OP_INC expr %prec UNARY_PREFIX
    | OP_DEC expr %prec UNARY_PREFIX
    | expr OP_INC
    | expr OP_DEC
    | expr '(' arg_list ')'
        { log_node("CallExpr", ""); }
    | expr '[' expr ']'
        { log_node("IndexExpr", ""); }
    | expr '.' IDENTIFIER
    | expr OP_ARROW IDENTIFIER
    | expr OP_SCOPE IDENTIFIER
    | KW_SIZEOF '(' type_spec ')'
    | KW_SIZEOF '(' expr ')'
    | KW_NEW qualified_name '(' arg_list ')'
        { log_node("NewExpr", ""); }
    | KW_NEW TYPE_NAME '(' arg_list ')'
        { log_node("NewExpr", ""); }
    | KW_NEW type_spec '[' expr ']'
        { log_node("NewArrayExpr", ""); }
    ;

arg_list
    : /* empty */
    | arg_items
    ;

arg_items
    : expr
    | arg_items ',' expr
    ;

%%

int main(int argc, char **argv) {
    if (argc > 1) {
        yyin = fopen(argv[1], "r");
        if (!yyin) {
            perror("fopen");
            return 1;
        }
    }
    printf("=== Flex (.l) + Bison (.y) Frontend ===\n");
    int rc = yyparse();
    if (yyin && yyin != stdin) {
        fclose(yyin);
    }
    printf("Tokens: %d | AST Nodes: %d | Syntax Errors: %d\n",
           lex_token_count, ast_node_count, parse_error_count);
    return (rc == 0 && parse_error_count == 0) ? 0 : 1;
}
