%{
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct ASTNode ASTNode;
#include "phase2_parser.tab.h"

int lex_col = 1;
int lex_token_count = 0;
int lex_error_count = 0;
int target_lang = 0;

static char *dup_lexeme(const char *s) {
    size_t len = strlen(s);
    char *p = (char *)malloc(len + 1);
    if (p) memcpy(p, s, len + 1);
    return p;
}

static void print_escaped(const char *s) {
    for (const char *p = s; *p; p++) {
        if (*p == '\\') fputs("\\\\", stdout);
        else if (*p == '\t') fputs("\\t", stdout);
        else if (*p == '\n') fputs("\\n", stdout);
        else if (*p == '\r') fputs("\\r", stdout);
        else putchar(*p);
    }
}

static void emit_token_record(const char *ttype, const char *lexeme, int line, int col) {
    lex_token_count++;
    printf("TOKEN\t%d\t%s\t%d\t%d\t", lex_token_count, ttype, line, col);
    print_escaped(lexeme);
    putchar('\n');
}

static void emit_lex_error(int line, int col, const char *msg) {
    lex_error_count++;
    printf("LEX_ERR\t%d\t%d\t", line, col);
    print_escaped(msg);
    putchar('\n');
}

#define EMIT_TOK(tok_id, ttype) do { \
    emit_token_record((ttype), yytext, yylineno, lex_col); \
    yylval.str = dup_lexeme(yytext); \
    lex_col += yyleng; \
    return (tok_id); \
} while (0)

#define EMIT_CHAR_TOK(ch, ttype) do { \
    emit_token_record((ttype), yytext, yylineno, lex_col); \
    lex_col += yyleng; \
    return (ch); \
} while (0)

int yywrap(void) {
    return 1;
}
%}

%option yylineno

%x BLOCK_COMMENT

DIGIT       [0-9]
HEX_DIGIT   [0-9a-fA-F]
BIN_DIGIT   [01]
ID_START    [a-zA-Z_$]
ID_CHAR     [a-zA-Z0-9_$]
EXP         [eE][+-]?{DIGIT}+

%%

[ \t\r\f\v]+            { lex_col += yyleng; }
\n                      { lex_col = 1; }

"//".*                  { lex_col += yyleng; }

"/*"                    { BEGIN(BLOCK_COMMENT); lex_col += 2; }
<BLOCK_COMMENT>"*/"     { BEGIN(INITIAL); lex_col += 2; }
<BLOCK_COMMENT>\n       { lex_col = 1; }
<BLOCK_COMMENT>.        { lex_col += 1; }
<BLOCK_COMMENT><<EOF>>  {
                            emit_lex_error(yylineno, lex_col, "Unterminated multi-line comment '/* ... */'.");
                            BEGIN(INITIAL);
                            return 0;
                        }

"#"[ \t]*[^\n]*         {
                            if (target_lang == 2) {
                                emit_lex_error(yylineno, lex_col, "Unexpected character '#' in Java source code.");
                                lex_col += yyleng;
                            } else {
                                EMIT_TOK(PREPROCESSOR, "PREPROCESSOR");
                            }
                        }

"@"{ID_START}{ID_CHAR}* {
                            if (target_lang != 2) {
                                emit_lex_error(yylineno, lex_col, "Unexpected character '@' in C/C++ source.");
                                lex_col += yyleng;
                            } else {
                                EMIT_TOK(ANNOTATION, "ANNOTATION");
                            }
                        }

\"([^\"\\\n]|\\.)*\"    { EMIT_TOK(STRING_LITERAL, "STRING_LITERAL"); }
\"([^\"\\\n]|\\.)*\n    {
                            emit_lex_error(yylineno - 1, lex_col, "Unterminated string literal.");
                            lex_col = 1;
                        }
\"([^\"\\\n]|\\.)*$     {
                            emit_lex_error(yylineno, lex_col, "Unterminated string literal.");
                            lex_col += yyleng;
                        }

\'([^\'\\\n]|\\.)+\'    { EMIT_TOK(CHAR_LITERAL, "CHAR_LITERAL"); }
\'\'                    {
                            emit_lex_error(yylineno, lex_col, "Empty character literal ''.");
                            lex_col += yyleng;
                        }
\'([^\'\\\n]|\\.)*\n    {
                            emit_lex_error(yylineno - 1, lex_col, "Unterminated character literal.");
                            lex_col = 1;
                        }

0[xX]{HEX_DIGIT}+[uUlL]*        { EMIT_TOK(INT_LITERAL, "INT_LITERAL"); }
0[bB]{BIN_DIGIT}+[uUlL]*        { EMIT_TOK(INT_LITERAL, "INT_LITERAL"); }
{DIGIT}+"."{DIGIT}*{EXP}?[fFdDlL]?  { EMIT_TOK(FLOAT_LITERAL, "FLOAT_LITERAL"); }
"."{DIGIT}+{EXP}?[fFdDlL]?          { EMIT_TOK(FLOAT_LITERAL, "FLOAT_LITERAL"); }
{DIGIT}+{EXP}[fFdDlL]?              { EMIT_TOK(FLOAT_LITERAL, "FLOAT_LITERAL"); }
{DIGIT}+[uUlL]*[a-zA-Z_]{ID_CHAR}*  {
                            emit_lex_error(yylineno, lex_col, "Invalid numeric literal.");
                            lex_col += yyleng;
                        }
{DIGIT}+[uUlL]*                     { EMIT_TOK(INT_LITERAL, "INT_LITERAL"); }

"true"|"false"          { EMIT_TOK(BOOL_LITERAL, "BOOL_LITERAL"); }
"null"|"nullptr"|"NULL" { EMIT_TOK(NULL_LITERAL, "KEYWORD"); }

"void"                  { EMIT_TOK(KW_VOID, "TYPE_KEYWORD"); }
"int"                   { EMIT_TOK(KW_INT, "TYPE_KEYWORD"); }
"float"                 { EMIT_TOK(KW_FLOAT, "TYPE_KEYWORD"); }
"double"                { EMIT_TOK(KW_DOUBLE, "TYPE_KEYWORD"); }
"char"                  { EMIT_TOK(KW_CHAR, "TYPE_KEYWORD"); }
"bool"|"boolean"        { EMIT_TOK(KW_BOOL, "TYPE_KEYWORD"); }
"byte"                  { EMIT_TOK(KW_BYTE, "TYPE_KEYWORD"); }
"short"                 { EMIT_TOK(KW_SHORT, "TYPE_KEYWORD"); }
"long"                  { EMIT_TOK(KW_LONG, "TYPE_KEYWORD"); }
"signed"                { EMIT_TOK(KW_SIGNED, "TYPE_KEYWORD"); }
"unsigned"              { EMIT_TOK(KW_UNSIGNED, "TYPE_KEYWORD"); }
"auto"                  { EMIT_TOK(KW_AUTO, "TYPE_KEYWORD"); }

"if"                    { EMIT_TOK(KW_IF, "KEYWORD"); }
"else"                  { EMIT_TOK(KW_ELSE, "KEYWORD"); }
"while"                 { EMIT_TOK(KW_WHILE, "KEYWORD"); }
"for"                   { EMIT_TOK(KW_FOR, "KEYWORD"); }
"do"                    { EMIT_TOK(KW_DO, "KEYWORD"); }
"switch"                { EMIT_TOK(KW_SWITCH, "KEYWORD"); }
"case"                  { EMIT_TOK(KW_CASE, "KEYWORD"); }
"default"               { EMIT_TOK(KW_DEFAULT, "KEYWORD"); }
"break"                 { EMIT_TOK(KW_BREAK, "KEYWORD"); }
"continue"              { EMIT_TOK(KW_CONTINUE, "KEYWORD"); }
"return"                { EMIT_TOK(KW_RETURN, "KEYWORD"); }

"class"                 { EMIT_TOK(KW_CLASS, "KEYWORD"); }
"interface"             { EMIT_TOK(KW_INTERFACE, "KEYWORD"); }
"struct"                { EMIT_TOK(KW_STRUCT, "KEYWORD"); }
"enum"                  { EMIT_TOK(KW_ENUM, "KEYWORD"); }
"public"                { EMIT_TOK(KW_PUBLIC, "KEYWORD"); }
"private"               { EMIT_TOK(KW_PRIVATE, "KEYWORD"); }
"protected"             { EMIT_TOK(KW_PROTECTED, "KEYWORD"); }
"static"                { EMIT_TOK(KW_STATIC, "KEYWORD"); }
"final"                 { EMIT_TOK(KW_FINAL, "KEYWORD"); }
"const"|"constexpr"     { EMIT_TOK(KW_CONST, "KEYWORD"); }
"virtual"               { EMIT_TOK(KW_VIRTUAL, "KEYWORD"); }
"inline"                { EMIT_TOK(KW_INLINE, "KEYWORD"); }
"extern"                { EMIT_TOK(KW_EXTERN, "KEYWORD"); }
"abstract"              { EMIT_TOK(KW_ABSTRACT, "KEYWORD"); }
"override"              { EMIT_TOK(KW_OVERRIDE, "KEYWORD"); }
"extends"               { EMIT_TOK(KW_EXTENDS, "KEYWORD"); }
"implements"            { EMIT_TOK(KW_IMPLEMENTS, "KEYWORD"); }

"import"                { EMIT_TOK(KW_IMPORT, "KEYWORD"); }
"package"               { EMIT_TOK(KW_PACKAGE, "KEYWORD"); }
"using"                 { EMIT_TOK(KW_USING, "KEYWORD"); }
"namespace"             { EMIT_TOK(KW_NAMESPACE, "KEYWORD"); }
"typedef"               { EMIT_TOK(KW_TYPEDEF, "KEYWORD"); }

"new"                   { EMIT_TOK(KW_NEW, "KEYWORD"); }
"delete"                { EMIT_TOK(KW_DELETE, "KEYWORD"); }
"sizeof"                { EMIT_TOK(KW_SIZEOF, "KEYWORD"); }
"instanceof"            { EMIT_TOK(KW_INSTANCEOF, "KEYWORD"); }
"this"                  { EMIT_TOK(KW_THIS, "KEYWORD"); }
"super"                 { EMIT_TOK(KW_SUPER, "KEYWORD"); }
"try"                   { EMIT_TOK(KW_TRY, "KEYWORD"); }
"catch"                 { EMIT_TOK(KW_CATCH, "KEYWORD"); }
"finally"               { EMIT_TOK(KW_FINALLY, "KEYWORD"); }
"throw"|"throws"        { EMIT_TOK(KW_THROW, "KEYWORD"); }

"String"|"Scanner"|"Object"|"Integer"|"Double"|"Float"|"Boolean"|"Character"|"ArrayList"|"HashMap"|"string"|"vector"|"size_t" { EMIT_TOK(TYPE_NAME, "IDENTIFIER"); }

{ID_START}{ID_CHAR}*    { EMIT_TOK(IDENTIFIER, "IDENTIFIER"); }

"<<="                   { EMIT_TOK(OP_SHL_ASSIGN, "OPERATOR"); }
">>="                   { EMIT_TOK(OP_SHR_ASSIGN, "OPERATOR"); }
">>>"                   { EMIT_TOK(OP_USHR, "OPERATOR"); }
"..."                   { EMIT_TOK(OP_ELLIPSIS, "OPERATOR"); }

"++"                    { EMIT_TOK(OP_INC, "OPERATOR"); }
"--"                    { EMIT_TOK(OP_DEC, "OPERATOR"); }
"=="                    { EMIT_TOK(OP_EQ, "OPERATOR"); }
"!="                    { EMIT_TOK(OP_NE, "OPERATOR"); }
"<="                    { EMIT_TOK(OP_LE, "OPERATOR"); }
">="                    { EMIT_TOK(OP_GE, "OPERATOR"); }
"&&"                    { EMIT_TOK(OP_AND, "OPERATOR"); }
"||"                    { EMIT_TOK(OP_OR, "OPERATOR"); }
"+="                    { EMIT_TOK(OP_ADD_ASSIGN, "OPERATOR"); }
"-="                    { EMIT_TOK(OP_SUB_ASSIGN, "OPERATOR"); }
"*="                    { EMIT_TOK(OP_MUL_ASSIGN, "OPERATOR"); }
"/="                    { EMIT_TOK(OP_DIV_ASSIGN, "OPERATOR"); }
"%="                    { EMIT_TOK(OP_MOD_ASSIGN, "OPERATOR"); }
"&="                    { EMIT_TOK(OP_AND_ASSIGN, "OPERATOR"); }
"|="                    { EMIT_TOK(OP_OR_ASSIGN, "OPERATOR"); }
"^="                    { EMIT_TOK(OP_XOR_ASSIGN, "OPERATOR"); }
"<<"                    { EMIT_TOK(OP_SHL, "OPERATOR"); }
">>"                    { EMIT_TOK(OP_SHR, "OPERATOR"); }
"::"                    { EMIT_TOK(OP_SCOPE, "OPERATOR"); }
"->"                    { EMIT_TOK(OP_ARROW, "OPERATOR"); }

"+"|"-"|"*"|"/"|"%"|"="|"<"|">"|"!"|"&"|"|"|"^"|"~"|"?"|":"|"." { EMIT_CHAR_TOK(yytext[0], "OPERATOR"); }

"("|")"|"{"|"}"|"["|"]"|";"|"," { EMIT_CHAR_TOK(yytext[0], "DELIMITER"); }

.                       {
                            emit_lex_error(yylineno, lex_col, "Invalid or unexpected character.");
                            lex_col += yyleng;
                        }

%%
