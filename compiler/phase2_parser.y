%{
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct ASTNode {
    char *kind;
    int line;
    int column;
    char *value;
    char *data_type;
    int is_array;
    int has_prefix;
    int prefix_val;
    char *access_op;
    struct ASTNode **children;
    int child_count;
    int child_cap;
} ASTNode;

extern int yylex(void);
extern int yylineno;
extern int lex_col;
extern int lex_token_count;
extern int lex_error_count;
extern int target_lang;
extern FILE *yyin;

int parse_error_count = 0;
ASTNode *ast_root = NULL;

static char *sdup(const char *s) {
    if (!s) return NULL;
    size_t n = strlen(s);
    char *p = (char *)malloc(n + 1);
    if (p) memcpy(p, s, n + 1);
    return p;
}

static char *sjoin(const char *a, const char *sep, const char *b) {
    size_t la = a ? strlen(a) : 0;
    size_t ls = sep ? strlen(sep) : 0;
    size_t lb = b ? strlen(b) : 0;
    char *p = (char *)malloc(la + ls + lb + 1);
    if (!p) return NULL;
    p[0] = '\0';
    if (a) strcat(p, a);
    if (sep) strcat(p, sep);
    if (b) strcat(p, b);
    return p;
}

static ASTNode *mk(const char *kind, int line, const char *val, const char *dtype) {
    ASTNode *n = (ASTNode *)calloc(1, sizeof(ASTNode));
    n->kind = sdup(kind);
    n->line = line;
    n->column = 1;
    n->value = val ? sdup(val) : NULL;
    n->data_type = dtype ? sdup(dtype) : NULL;
    return n;
}

static ASTNode *add_ch(ASTNode *parent, ASTNode *child) {
    if (!parent || !child) return parent;
    if (parent->child_count == parent->child_cap) {
        parent->child_cap = parent->child_cap ? parent->child_cap * 2 : 4;
        parent->children = (ASTNode **)realloc(parent->children, sizeof(ASTNode *) * parent->child_cap);
    }
    parent->children[parent->child_count++] = child;
    return parent;
}

static ASTNode *absorb_children(ASTNode *target, ASTNode *list_node) {
    if (!target || !list_node) return target;
    for (int i = 0; i < list_node->child_count; i++) {
        add_ch(target, list_node->children[i]);
    }
    return target;
}

static void print_json_str(const char *s) {
    if (!s) {
        fputs("null", stdout);
        return;
    }
    putchar('"');
    for (const char *p = s; *p; p++) {
        unsigned char c = (unsigned char)*p;
        if (c == '"') fputs("\\\"", stdout);
        else if (c == '\\') fputs("\\\\", stdout);
        else if (c == '\n') fputs("\\n", stdout);
        else if (c == '\r') fputs("\\r", stdout);
        else if (c == '\t') fputs("\\t", stdout);
        else if (c < 0x20) printf("\\u%04x", c);
        else putchar(c);
    }
    putchar('"');
}

static void print_ast_json(ASTNode *n) {
    if (!n) {
        fputs("null", stdout);
        return;
    }
    fputs("{\"kind\":", stdout);
    print_json_str(n->kind);
    printf(",\"line\":%d,\"column\":%d,\"value\":", n->line, n->column);
    print_json_str(n->value);
    fputs(",\"data_type\":", stdout);
    print_json_str(n->data_type);
    fputs(",\"attributes\":{", stdout);
    int first_attr = 1;
    if (n->is_array) {
        fputs("\"is_array\":true", stdout);
        first_attr = 0;
    }
    if (n->has_prefix) {
        if (!first_attr) putchar(',');
        printf("\"prefix\":%s", n->prefix_val ? "true" : "false");
        first_attr = 0;
    }
    if (n->access_op) {
        if (!first_attr) putchar(',');
        fputs("\"access_op\":", stdout);
        print_json_str(n->access_op);
    }
    fputs("},\"children\":[", stdout);
    for (int i = 0; i < n->child_count; i++) {
        if (i > 0) putchar(',');
        print_ast_json(n->children[i]);
    }
    fputs("]}", stdout);
}

void yyerror(const char *msg) {
    parse_error_count++;
    printf("SYNTAX_ERR\t%d\t%d\t%s\n", yylineno, lex_col, msg);
}
%}

%union {
    char *str;
    struct ASTNode *node;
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

%token <str> OP_SHL_ASSIGN OP_SHR_ASSIGN OP_USHR OP_ELLIPSIS
%token <str> OP_INC OP_DEC OP_EQ OP_NE OP_LE OP_GE OP_AND OP_OR
%token <str> OP_ADD_ASSIGN OP_SUB_ASSIGN OP_MUL_ASSIGN OP_DIV_ASSIGN OP_MOD_ASSIGN
%token <str> OP_AND_ASSIGN OP_OR_ASSIGN OP_XOR_ASSIGN OP_SHL OP_SHR OP_SCOPE OP_ARROW

%type <node> program top_level_list top_level_item class_decl struct_decl enum_decl
%type <node> class_members class_member struct_fields enum_list
%type <node> function_decl param_list param_items param_item
%type <node> var_decl init_declarator_list init_declarator array_dims initializer initializer_list
%type <node> compound_stmt stmt_list stmt for_init for_cond for_update switch_body catch_clauses optional_finally
%type <node> expr arg_list arg_items
%type <str> qualified_name import_path builtin_type type_spec type_arg_list type_suffix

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
        {
            ast_root = $1;
            $$ = ast_root;
        }
    ;

top_level_list
    :
        { $$ = mk("Program", 1, NULL, NULL); }
    | top_level_list top_level_item
        {
            if ($2) add_ch($1, $2);
            $$ = $1;
        }
    ;

top_level_item
    : PREPROCESSOR
        { $$ = mk("PreprocessorDirective", yylineno, $1, NULL); }
    | KW_PACKAGE qualified_name ';'
        { $$ = mk("PackageDecl", yylineno, $2, NULL); }
    | KW_IMPORT optional_static import_path ';'
        { $$ = mk("ImportDecl", yylineno, $3, NULL); }
    | KW_USING KW_NAMESPACE qualified_name ';'
        { $$ = mk("UsingDecl", yylineno, $3, NULL); }
    | KW_USING qualified_name ';'
        { $$ = mk("UsingDecl", yylineno, $2, NULL); }
    | class_decl
        { $$ = $1; }
    | struct_decl
        { $$ = $1; }
    | enum_decl
        { $$ = $1; }
    | function_decl
        { $$ = $1; }
    | var_decl
        { $$ = $1; }
    | ';'
        { $$ = NULL; }
    ;

optional_static
    :
    | KW_STATIC
    ;

import_path
    : qualified_name
        { $$ = $1; }
    | qualified_name '.' '*'
        { $$ = sjoin($1, ".", "*"); }
    ;

qualified_name
    : IDENTIFIER
        { $$ = $1; }
    | qualified_name '.' IDENTIFIER
        { $$ = sjoin($1, ".", $3); }
    | qualified_name '.' TYPE_NAME
        { $$ = sjoin($1, ".", $3); }
    | qualified_name OP_SCOPE IDENTIFIER
        { $$ = sjoin($1, "::", $3); }
    | qualified_name OP_SCOPE TYPE_NAME
        { $$ = sjoin($1, "::", $3); }
    ;

optional_modifiers
    :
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
        {
            ASTNode *c = mk("ClassDecl", yylineno, $3, NULL);
            $$ = absorb_children(c, $6);
        }
    | optional_modifiers KW_INTERFACE IDENTIFIER optional_bases '{' class_members '}' optional_semi
        {
            ASTNode *c = mk("InterfaceDecl", yylineno, $3, NULL);
            $$ = absorb_children(c, $6);
        }
    ;

optional_bases
    :
    | KW_EXTENDS qualified_name
    | KW_IMPLEMENTS qualified_name
    | KW_EXTENDS qualified_name KW_IMPLEMENTS qualified_name
    | ':' optional_access qualified_name
    ;

optional_access
    :
    | KW_PUBLIC
    | KW_PRIVATE
    | KW_PROTECTED
    ;

optional_semi
    :
    | ';'
    ;

class_members
    :
        { $$ = mk("List", yylineno, NULL, NULL); }
    | class_members class_member
        {
            if ($2) add_ch($1, $2);
            $$ = $1;
        }
    ;

class_member
    : optional_modifiers ':'
        { $$ = NULL; }
    | function_decl
        { $$ = $1; }
    | var_decl
        { $$ = $1; }
    | class_decl
        { $$ = $1; }
    | struct_decl
        { $$ = $1; }
    | enum_decl
        { $$ = $1; }
    | ';'
        { $$ = NULL; }
    ;

struct_decl
    : optional_modifiers KW_STRUCT IDENTIFIER '{' struct_fields '}' optional_semi
        {
            ASTNode *s = mk("StructDecl", yylineno, $3, NULL);
            $$ = absorb_children(s, $5);
        }
    ;

struct_fields
    :
        { $$ = mk("List", yylineno, NULL, NULL); }
    | struct_fields var_decl
        {
            add_ch($1, $2);
            $$ = $1;
        }
    | struct_fields function_decl
        {
            add_ch($1, $2);
            $$ = $1;
        }
    ;

enum_decl
    : optional_modifiers KW_ENUM IDENTIFIER '{' enum_list '}' optional_semi
        {
            ASTNode *e = mk("EnumDecl", yylineno, $3, NULL);
            $$ = absorb_children(e, $5);
        }
    ;

enum_list
    : IDENTIFIER
        {
            ASTNode *l = mk("List", yylineno, NULL, NULL);
            add_ch(l, mk("EnumMember", yylineno, $1, NULL));
            $$ = l;
        }
    | IDENTIFIER '=' expr
        {
            ASTNode *l = mk("List", yylineno, NULL, NULL);
            ASTNode *m = mk("EnumMember", yylineno, $1, NULL);
            add_ch(m, $3);
            add_ch(l, m);
            $$ = l;
        }
    | enum_list ',' IDENTIFIER
        {
            add_ch($1, mk("EnumMember", yylineno, $3, NULL));
            $$ = $1;
        }
    | enum_list ',' IDENTIFIER '=' expr
        {
            ASTNode *m = mk("EnumMember", yylineno, $3, NULL);
            add_ch(m, $5);
            add_ch($1, m);
            $$ = $1;
        }
    ;

builtin_type
    : KW_VOID       { $$ = sdup("void"); }
    | KW_INT        { $$ = sdup("int"); }
    | KW_FLOAT      { $$ = sdup("float"); }
    | KW_DOUBLE     { $$ = sdup("double"); }
    | KW_CHAR       { $$ = sdup("char"); }
    | KW_BOOL       { $$ = sdup(target_lang == 2 ? "boolean" : "bool"); }
    | KW_BYTE       { $$ = sdup("byte"); }
    | KW_SHORT      { $$ = sdup("short"); }
    | KW_LONG       { $$ = sdup("long"); }
    | KW_LONG KW_LONG   { $$ = sdup("long long"); }
    | KW_LONG KW_DOUBLE { $$ = sdup("long double"); }
    | KW_UNSIGNED KW_INT  { $$ = sdup("unsigned int"); }
    | KW_UNSIGNED KW_LONG { $$ = sdup("unsigned long"); }
    | KW_SIGNED KW_INT    { $$ = sdup("signed int"); }
    | KW_AUTO       { $$ = sdup("auto"); }
    ;

type_spec
    : builtin_type type_suffix
        { $$ = sjoin($1, "", $2); }
    | TYPE_NAME type_suffix
        { $$ = sjoin($1, "", $2); }
    | TYPE_NAME '<' type_arg_list '>' type_suffix
        {
            char *g = sjoin($1, "<", $3);
            char *g2 = sjoin(g, ">", $5);
            $$ = g2;
        }
    ;

type_arg_list
    : type_spec
        { $$ = $1; }
    | type_arg_list ',' type_spec
        { $$ = sjoin($1, ", ", $3); }
    ;

type_suffix
    :
        { $$ = sdup(""); }
    | type_suffix '*'
        { $$ = sjoin($1, "", "*"); }
    | type_suffix '&'
        { $$ = sjoin($1, "", "&"); }
    | type_suffix '[' ']'
        { $$ = sjoin($1, "", "[]"); }
    ;

function_decl
    : optional_modifiers type_spec IDENTIFIER '(' param_list ')' compound_stmt
        {
            ASTNode *fn = mk("FunctionDecl", $7->line, $3, $2);
            add_ch(fn, $5);
            add_ch(fn, $7);
            $$ = fn;
        }
    | optional_modifiers type_spec IDENTIFIER '(' param_list ')' ';'
        {
            ASTNode *fn = mk("FunctionDecl", yylineno, $3, $2);
            add_ch(fn, $5);
            $$ = fn;
        }
    ;

param_list
    :
        { $$ = mk("ParamList", yylineno, NULL, NULL); }
    | KW_VOID
        { $$ = mk("ParamList", yylineno, NULL, NULL); }
    | param_items
        { $$ = $1; }
    ;

param_items
    : param_item
        {
            ASTNode *pl = mk("ParamList", yylineno, NULL, NULL);
            add_ch(pl, $1);
            $$ = pl;
        }
    | param_items ',' param_item
        {
            add_ch($1, $3);
            $$ = $1;
        }
    ;

param_item
    : optional_modifiers type_spec IDENTIFIER type_suffix
        {
            $$ = mk("Param", yylineno, $3, sjoin($2, "", $4));
        }
    | OP_ELLIPSIS
        {
            $$ = mk("VarArgsParam", yylineno, "...", NULL);
        }
    ;

var_decl
    : optional_modifiers type_spec init_declarator_list ';'
        {
            ASTNode *vd = mk("VarDecl", yylineno, NULL, $2);
            for (int i = 0; i < $3->child_count; i++) {
                ASTNode *d = $3->children[i];
                if (!d->data_type) {
                    d->data_type = d->is_array ? sjoin($2, "", "[]") : sdup($2);
                }
                add_ch(vd, d);
            }
            $$ = vd;
        }
    ;

init_declarator_list
    : init_declarator
        {
            ASTNode *l = mk("List", yylineno, NULL, NULL);
            add_ch(l, $1);
            $$ = l;
        }
    | init_declarator_list ',' init_declarator
        {
            add_ch($1, $3);
            $$ = $1;
        }
    ;

init_declarator
    : IDENTIFIER array_dims
        {
            ASTNode *d = mk("VarDeclarator", yylineno, $1, NULL);
            if ($2->child_count > 0) d->is_array = 1;
            absorb_children(d, $2);
            $$ = d;
        }
    | IDENTIFIER array_dims '=' initializer
        {
            ASTNode *d = mk("VarDeclarator", yylineno, $1, NULL);
            if ($2->child_count > 0) d->is_array = 1;
            absorb_children(d, $2);
            add_ch(d, $4);
            $$ = d;
        }
    | '*' IDENTIFIER array_dims
        {
            ASTNode *d = mk("VarDeclarator", yylineno, $2, NULL);
            if ($3->child_count > 0) d->is_array = 1;
            absorb_children(d, $3);
            $$ = d;
        }
    | '*' IDENTIFIER array_dims '=' initializer
        {
            ASTNode *d = mk("VarDeclarator", yylineno, $2, NULL);
            if ($3->child_count > 0) d->is_array = 1;
            absorb_children(d, $3);
            add_ch(d, $5);
            $$ = d;
        }
    ;

array_dims
    :
        { $$ = mk("List", yylineno, NULL, NULL); }
    | array_dims '[' ']'
        {
            add_ch($1, mk("ArrayDim", yylineno, NULL, NULL));
            $$ = $1;
        }
    | array_dims '[' expr ']'
        {
            ASTNode *dim = mk("ArrayDim", yylineno, NULL, NULL);
            add_ch(dim, $3);
            add_ch($1, dim);
            $$ = $1;
        }
    ;

initializer
    : expr
        { $$ = $1; }
    | '{' initializer_list '}'
        { $$ = $2; }
    ;

initializer_list
    : initializer
        {
            ASTNode *il = mk("InitializerList", yylineno, NULL, NULL);
            add_ch(il, $1);
            $$ = il;
        }
    | initializer_list ',' initializer
        {
            add_ch($1, $3);
            $$ = $1;
        }
    ;

compound_stmt
    : '{' stmt_list '}'
        { $$ = $2; }
    ;

stmt_list
    :
        { $$ = mk("Block", yylineno, NULL, NULL); }
    | stmt_list stmt
        {
            if ($2) add_ch($1, $2);
            $$ = $1;
        }
    ;

stmt
    : ';'
        { $$ = mk("EmptyStmt", yylineno, NULL, NULL); }
    | compound_stmt
        { $$ = $1; }
    | var_decl
        { $$ = $1; }
    | expr ';'
        {
            ASTNode *es = mk("ExprStmt", $1->line, NULL, NULL);
            add_ch(es, $1);
            $$ = es;
        }
    | KW_IF '(' expr ')' stmt %prec LOWER_THAN_ELSE
        {
            ASTNode *n = mk("IfStmt", $3->line, NULL, NULL);
            add_ch(n, $3);
            add_ch(n, $5);
            $$ = n;
        }
    | KW_IF '(' expr ')' stmt KW_ELSE stmt
        {
            ASTNode *n = mk("IfStmt", $3->line, NULL, NULL);
            add_ch(n, $3);
            add_ch(n, $5);
            add_ch(n, $7);
            $$ = n;
        }
    | KW_WHILE '(' expr ')' stmt
        {
            ASTNode *n = mk("WhileStmt", $3->line, NULL, NULL);
            add_ch(n, $3);
            add_ch(n, $5);
            $$ = n;
        }
    | KW_DO stmt KW_WHILE '(' expr ')' ';'
        {
            ASTNode *n = mk("DoWhileStmt", $5->line, NULL, NULL);
            add_ch(n, $2);
            add_ch(n, $5);
            $$ = n;
        }
    | KW_FOR '(' for_init for_cond ';' for_update ')' stmt
        {
            ASTNode *n = mk("ForStmt", $3->line, NULL, NULL);
            add_ch(n, $3);
            add_ch(n, $4);
            add_ch(n, $6);
            add_ch(n, $8);
            $$ = n;
        }
    | KW_SWITCH '(' expr ')' '{' switch_body '}'
        {
            ASTNode *n = mk("SwitchStmt", $3->line, NULL, NULL);
            add_ch(n, $3);
            absorb_children(n, $6);
            $$ = n;
        }
    | KW_RETURN ';'
        { $$ = mk("ReturnStmt", yylineno, NULL, NULL); }
    | KW_RETURN expr ';'
        {
            ASTNode *n = mk("ReturnStmt", yylineno, NULL, NULL);
            add_ch(n, $2);
            $$ = n;
        }
    | KW_BREAK ';'
        { $$ = mk("BreakStmt", yylineno, NULL, NULL); }
    | KW_CONTINUE ';'
        { $$ = mk("ContinueStmt", yylineno, NULL, NULL); }
    | KW_TRY compound_stmt catch_clauses optional_finally
        {
            ASTNode *n = mk("TryStmt", $2->line, NULL, NULL);
            add_ch(n, $2);
            absorb_children(n, $3);
            if ($4) add_ch(n, $4);
            $$ = n;
        }
    ;

for_init
    : ';'
        { $$ = mk("EmptyStmt", yylineno, NULL, NULL); }
    | var_decl
        { $$ = $1; }
    | expr ';'
        { $$ = $1; }
    ;

for_cond
    :
        { $$ = mk("EmptyExpr", yylineno, NULL, NULL); }
    | expr
        { $$ = $1; }
    ;

for_update
    :
        { $$ = mk("EmptyExpr", yylineno, NULL, NULL); }
    | expr
        { $$ = $1; }
    | for_update ',' expr
        {
            ASTNode *el = ($1->kind && strcmp($1->kind, "ExprList") == 0) ? $1 : add_ch(mk("ExprList", yylineno, NULL, NULL), $1);
            add_ch(el, $3);
            $$ = el;
        }
    ;

switch_body
    :
        { $$ = mk("List", yylineno, NULL, NULL); }
    | switch_body KW_CASE expr ':'
        {
            ASTNode *c = mk("CaseClause", yylineno, NULL, NULL);
            add_ch(c, $3);
            add_ch($1, c);
            $$ = $1;
        }
    | switch_body KW_DEFAULT ':'
        {
            add_ch($1, mk("DefaultClause", yylineno, NULL, NULL));
            $$ = $1;
        }
    | switch_body stmt
        {
            if ($1->child_count > 0 && (strcmp($1->children[$1->child_count - 1]->kind, "CaseClause") == 0 || strcmp($1->children[$1->child_count - 1]->kind, "DefaultClause") == 0)) {
                add_ch($1->children[$1->child_count - 1], $2);
            } else {
                add_ch($1, $2);
            }
            $$ = $1;
        }
    ;

catch_clauses
    : KW_CATCH '(' param_item ')' compound_stmt
        {
            ASTNode *l = mk("List", yylineno, NULL, NULL);
            ASTNode *cc = mk("CatchClause", yylineno, NULL, NULL);
            add_ch(cc, $3);
            add_ch(cc, $5);
            add_ch(l, cc);
            $$ = l;
        }
    | catch_clauses KW_CATCH '(' param_item ')' compound_stmt
        {
            ASTNode *cc = mk("CatchClause", yylineno, NULL, NULL);
            add_ch(cc, $4);
            add_ch(cc, $6);
            add_ch($1, cc);
            $$ = $1;
        }
    ;

optional_finally
    :
        { $$ = NULL; }
    | KW_FINALLY compound_stmt
        {
            ASTNode *fc = mk("FinallyClause", yylineno, NULL, NULL);
            add_ch(fc, $2);
            $$ = fc;
        }
    ;

expr
    : INT_LITERAL
        { $$ = mk("Literal", yylineno, $1, "int"); }
    | FLOAT_LITERAL
        { $$ = mk("Literal", yylineno, $1, "double"); }
    | CHAR_LITERAL
        { $$ = mk("Literal", yylineno, $1, "char"); }
    | STRING_LITERAL
        { $$ = mk("Literal", yylineno, $1, target_lang == 2 ? "String" : "string"); }
    | BOOL_LITERAL
        { $$ = mk("Literal", yylineno, $1, target_lang == 2 ? "boolean" : "bool"); }
    | NULL_LITERAL
        { $$ = mk("Literal", yylineno, $1, "null"); }
    | IDENTIFIER
        { $$ = mk("Identifier", yylineno, $1, NULL); }
    | KW_THIS
        { $$ = mk("Identifier", yylineno, "this", NULL); }
    | KW_SUPER
        { $$ = mk("Identifier", yylineno, "super", NULL); }
    | '(' expr ')'
        { $$ = $2; }
    | '(' builtin_type ')' expr %prec UNARY_PREFIX
        {
            ASTNode *c = mk("CastExpr", yylineno, NULL, $2);
            add_ch(c, $4);
            $$ = c;
        }
    | '(' TYPE_NAME ')' expr %prec UNARY_PREFIX
        {
            ASTNode *c = mk("CastExpr", yylineno, NULL, $2);
            add_ch(c, $4);
            $$ = c;
        }
    | expr '=' expr
        { ASTNode *n = mk("AssignExpr", $1->line, "=", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_ADD_ASSIGN expr
        { ASTNode *n = mk("AssignExpr", $1->line, "+=", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_SUB_ASSIGN expr
        { ASTNode *n = mk("AssignExpr", $1->line, "-=", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_MUL_ASSIGN expr
        { ASTNode *n = mk("AssignExpr", $1->line, "*=", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_DIV_ASSIGN expr
        { ASTNode *n = mk("AssignExpr", $1->line, "/=", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_MOD_ASSIGN expr
        { ASTNode *n = mk("AssignExpr", $1->line, "%=", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_AND_ASSIGN expr
        { ASTNode *n = mk("AssignExpr", $1->line, "&=", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_OR_ASSIGN expr
        { ASTNode *n = mk("AssignExpr", $1->line, "|=", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_XOR_ASSIGN expr
        { ASTNode *n = mk("AssignExpr", $1->line, "^=", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_SHL_ASSIGN expr
        { ASTNode *n = mk("AssignExpr", $1->line, "<<=", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_SHR_ASSIGN expr
        { ASTNode *n = mk("AssignExpr", $1->line, ">>=", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr '?' expr ':' expr
        { ASTNode *n = mk("TernaryExpr", $1->line, NULL, NULL); add_ch(n, $1); add_ch(n, $3); add_ch(n, $5); $$ = n; }
    | expr OP_OR expr
        { ASTNode *n = mk("BinaryExpr", $1->line, "||", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_AND expr
        { ASTNode *n = mk("BinaryExpr", $1->line, "&&", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr '|' expr
        { ASTNode *n = mk("BinaryExpr", $1->line, "|", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr '^' expr
        { ASTNode *n = mk("BinaryExpr", $1->line, "^", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr '&' expr
        { ASTNode *n = mk("BinaryExpr", $1->line, "&", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_EQ expr
        { ASTNode *n = mk("BinaryExpr", $1->line, "==", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_NE expr
        { ASTNode *n = mk("BinaryExpr", $1->line, "!=", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr '<' expr
        { ASTNode *n = mk("BinaryExpr", $1->line, "<", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr '>' expr
        { ASTNode *n = mk("BinaryExpr", $1->line, ">", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_LE expr
        { ASTNode *n = mk("BinaryExpr", $1->line, "<=", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_GE expr
        { ASTNode *n = mk("BinaryExpr", $1->line, ">=", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr KW_INSTANCEOF type_spec
        { ASTNode *n = mk("BinaryExpr", $1->line, "instanceof", NULL); add_ch(n, $1); add_ch(n, mk("Identifier", $1->line, $3, NULL)); $$ = n; }
    | expr OP_SHL expr
        { ASTNode *n = mk("BinaryExpr", $1->line, "<<", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_SHR expr
        { ASTNode *n = mk("BinaryExpr", $1->line, ">>", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr OP_USHR expr
        { ASTNode *n = mk("BinaryExpr", $1->line, ">>>", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr '+' expr
        { ASTNode *n = mk("BinaryExpr", $1->line, "+", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr '-' expr
        { ASTNode *n = mk("BinaryExpr", $1->line, "-", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr '*' expr
        { ASTNode *n = mk("BinaryExpr", $1->line, "*", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr '/' expr
        { ASTNode *n = mk("BinaryExpr", $1->line, "/", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | expr '%' expr
        { ASTNode *n = mk("BinaryExpr", $1->line, "%", NULL); add_ch(n, $1); add_ch(n, $3); $$ = n; }
    | '+' expr %prec UNARY_PREFIX
        { ASTNode *n = mk("UnaryExpr", $2->line, "+", NULL); n->has_prefix = 1; n->prefix_val = 1; add_ch(n, $2); $$ = n; }
    | '-' expr %prec UNARY_PREFIX
        { ASTNode *n = mk("UnaryExpr", $2->line, "-", NULL); n->has_prefix = 1; n->prefix_val = 1; add_ch(n, $2); $$ = n; }
    | '!' expr %prec UNARY_PREFIX
        { ASTNode *n = mk("UnaryExpr", $2->line, "!", NULL); n->has_prefix = 1; n->prefix_val = 1; add_ch(n, $2); $$ = n; }
    | '~' expr %prec UNARY_PREFIX
        { ASTNode *n = mk("UnaryExpr", $2->line, "~", NULL); n->has_prefix = 1; n->prefix_val = 1; add_ch(n, $2); $$ = n; }
    | '*' expr %prec UNARY_PREFIX
        { ASTNode *n = mk("UnaryExpr", $2->line, "*", NULL); n->has_prefix = 1; n->prefix_val = 1; add_ch(n, $2); $$ = n; }
    | '&' expr %prec UNARY_PREFIX
        { ASTNode *n = mk("UnaryExpr", $2->line, "&", NULL); n->has_prefix = 1; n->prefix_val = 1; add_ch(n, $2); $$ = n; }
    | OP_INC expr %prec UNARY_PREFIX
        { ASTNode *n = mk("UnaryExpr", $2->line, "++", NULL); n->has_prefix = 1; n->prefix_val = 1; add_ch(n, $2); $$ = n; }
    | OP_DEC expr %prec UNARY_PREFIX
        { ASTNode *n = mk("UnaryExpr", $2->line, "--", NULL); n->has_prefix = 1; n->prefix_val = 1; add_ch(n, $2); $$ = n; }
    | expr OP_INC
        { ASTNode *n = mk("UnaryExpr", $1->line, "++", NULL); n->has_prefix = 1; n->prefix_val = 0; add_ch(n, $1); $$ = n; }
    | expr OP_DEC
        { ASTNode *n = mk("UnaryExpr", $1->line, "--", NULL); n->has_prefix = 1; n->prefix_val = 0; add_ch(n, $1); $$ = n; }
    | expr '(' arg_list ')'
        {
            ASTNode *n = mk("CallExpr", $1->line, NULL, NULL);
            add_ch(n, $1);
            absorb_children(n, $3);
            $$ = n;
        }
    | expr '[' expr ']'
        {
            ASTNode *n = mk("IndexExpr", $1->line, NULL, NULL);
            add_ch(n, $1);
            add_ch(n, $3);
            $$ = n;
        }
    | expr '.' IDENTIFIER
        {
            ASTNode *n = mk("MemberExpr", $1->line, $3, NULL);
            n->access_op = sdup(".");
            add_ch(n, $1);
            $$ = n;
        }
    | expr OP_ARROW IDENTIFIER
        {
            ASTNode *n = mk("MemberExpr", $1->line, $3, NULL);
            n->access_op = sdup("->");
            add_ch(n, $1);
            $$ = n;
        }
    | expr OP_SCOPE IDENTIFIER
        {
            ASTNode *n = mk("MemberExpr", $1->line, $3, NULL);
            n->access_op = sdup("::");
            add_ch(n, $1);
            $$ = n;
        }
    | KW_SIZEOF '(' type_spec ')'
        { $$ = mk("SizeofExpr", yylineno, $3, NULL); }
    | KW_SIZEOF '(' expr ')'
        {
            ASTNode *n = mk("SizeofExpr", yylineno, NULL, NULL);
            add_ch(n, $3);
            $$ = n;
        }
    | KW_NEW qualified_name '(' arg_list ')'
        {
            ASTNode *n = mk("NewExpr", yylineno, NULL, $2);
            absorb_children(n, $4);
            $$ = n;
        }
    | KW_NEW TYPE_NAME '(' arg_list ')'
        {
            ASTNode *n = mk("NewExpr", yylineno, NULL, $2);
            absorb_children(n, $4);
            $$ = n;
        }
    | KW_NEW builtin_type '[' expr ']'
        {
            ASTNode *n = mk("NewArrayExpr", yylineno, NULL, sjoin($2, "", "[]"));
            add_ch(n, $4);
            $$ = n;
        }
    | KW_NEW TYPE_NAME '[' expr ']'
        {
            ASTNode *n = mk("NewArrayExpr", yylineno, NULL, sjoin($2, "", "[]"));
            add_ch(n, $4);
            $$ = n;
        }
    ;

arg_list
    :
        { $$ = mk("List", yylineno, NULL, NULL); }
    | arg_items
        { $$ = $1; }
    ;

arg_items
    : expr
        {
            ASTNode *l = mk("List", yylineno, NULL, NULL);
            add_ch(l, $1);
            $$ = l;
        }
    | arg_items ',' expr
        {
            add_ch($1, $3);
            $$ = $1;
        }
    ;

%%

int main(int argc, char **argv) {
    const char *file_path = NULL;
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--lang") == 0 && i + 1 < argc) {
            const char *lang = argv[++i];
            if (strcmp(lang, "cpp") == 0) target_lang = 1;
            else if (strcmp(lang, "java") == 0) target_lang = 2;
            else target_lang = 0;
        } else {
            file_path = argv[i];
        }
    }
    if (file_path) {
        yyin = fopen(file_path, "r");
        if (!yyin) {
            perror("fopen");
            return 1;
        }
    }
    int rc = yyparse();
    if (yyin && yyin != stdin) {
        fclose(yyin);
    }
    if (rc == 0 && parse_error_count == 0 && lex_error_count == 0 && ast_root) {
        fputs("AST_JSON\t", stdout);
        print_ast_json(ast_root);
        putchar('\n');
    }
    printf("SUMMARY\t%d\t%d\t%d\n", lex_token_count, lex_error_count, parse_error_count);
    return (rc == 0 && parse_error_count == 0 && lex_error_count == 0) ? 0 : 1;
}
