%{
/*
 * Phase 1: Lexical Analysis (Flex specification for C, C++, and Java)
 * Compile with:
 *   bison -d compiler/phase2_parser.y
 *   flex -o lex.yy.c compiler/phase1_lexer.l
 *   gcc lex.yy.c phase2_parser.tab.c -o cc_frontend.exe
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "phase2_parser.tab.h"

int lex_col = 1;
int lex_token_count = 0;

static char *dup_lexeme(const char *s) {
    size_t len = strlen(s);
    char *p = (char *)malloc(len + 1);
    if (p) memcpy(p, s, len + 1);
    return p;
}

#define EMIT_TOK(tok_id) do { \
    lex_token_count++; \
    yylval.str = dup_lexeme(yytext); \
    lex_col += yyleng; \
    return (tok_id); \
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

"//".*                  { /* Single-line comment */ lex_col += yyleng; }

"/*"                    { BEGIN(BLOCK_COMMENT); lex_col += 2; }
<BLOCK_COMMENT>"*/"     { BEGIN(INITIAL); lex_col += 2; }
<BLOCK_COMMENT>\n       { lex_col = 1; }
<BLOCK_COMMENT>.        { lex_col += 1; }
<BLOCK_COMMENT><<EOF>>  {
                            fprintf(stderr, "[Lexical Analysis] ERROR (line %d, col %d): Unterminated multi-line comment.\n", yylineno, lex_col);
                            BEGIN(INITIAL);
                            return 0;
                        }

"#"[ \t]*[^\n]*         { EMIT_TOK(PREPROCESSOR); }
"@"{ID_START}{ID_CHAR}* { EMIT_TOK(ANNOTATION); }

\"([^\"\\\n]|\\.)*\"    { EMIT_TOK(STRING_LITERAL); }
\'([^\'\\\n]|\\.)+\'    { EMIT_TOK(CHAR_LITERAL); }

0[xX]{HEX_DIGIT}+[uUlL]*        { EMIT_TOK(INT_LITERAL); }
0[bB]{BIN_DIGIT}+[uUlL]*        { EMIT_TOK(INT_LITERAL); }
{DIGIT}+"."{DIGIT}*{EXP}?[fFdDlL]?  { EMIT_TOK(FLOAT_LITERAL); }
"."{DIGIT}+{EXP}?[fFdDlL]?          { EMIT_TOK(FLOAT_LITERAL); }
{DIGIT}+{EXP}[fFdDlL]?              { EMIT_TOK(FLOAT_LITERAL); }
{DIGIT}+[uUlL]*                     { EMIT_TOK(INT_LITERAL); }

"true"                  { EMIT_TOK(BOOL_LITERAL); }
"false"                 { EMIT_TOK(BOOL_LITERAL); }
"null"|"nullptr"|"NULL" { EMIT_TOK(NULL_LITERAL); }

"void"                  { EMIT_TOK(KW_VOID); }
"int"                   { EMIT_TOK(KW_INT); }
"float"                 { EMIT_TOK(KW_FLOAT); }
"double"                { EMIT_TOK(KW_DOUBLE); }
"char"                  { EMIT_TOK(KW_CHAR); }
"bool"|"boolean"        { EMIT_TOK(KW_BOOL); }
"byte"                  { EMIT_TOK(KW_BYTE); }
"short"                 { EMIT_TOK(KW_SHORT); }
"long"                  { EMIT_TOK(KW_LONG); }
"signed"                { EMIT_TOK(KW_SIGNED); }
"unsigned"              { EMIT_TOK(KW_UNSIGNED); }
"auto"                  { EMIT_TOK(KW_AUTO); }

"if"                    { EMIT_TOK(KW_IF); }
"else"                  { EMIT_TOK(KW_ELSE); }
"while"                 { EMIT_TOK(KW_WHILE); }
"for"                   { EMIT_TOK(KW_FOR); }
"do"                    { EMIT_TOK(KW_DO); }
"switch"                { EMIT_TOK(KW_SWITCH); }
"case"                  { EMIT_TOK(KW_CASE); }
"default"               { EMIT_TOK(KW_DEFAULT); }
"break"                 { EMIT_TOK(KW_BREAK); }
"continue"              { EMIT_TOK(KW_CONTINUE); }
"return"                { EMIT_TOK(KW_RETURN); }

"class"                 { EMIT_TOK(KW_CLASS); }
"interface"             { EMIT_TOK(KW_INTERFACE); }
"struct"                { EMIT_TOK(KW_STRUCT); }
"enum"                  { EMIT_TOK(KW_ENUM); }
"public"                { EMIT_TOK(KW_PUBLIC); }
"private"               { EMIT_TOK(KW_PRIVATE); }
"protected"             { EMIT_TOK(KW_PROTECTED); }
"static"                { EMIT_TOK(KW_STATIC); }
"final"                 { EMIT_TOK(KW_FINAL); }
"const"|"constexpr"     { EMIT_TOK(KW_CONST); }
"virtual"               { EMIT_TOK(KW_VIRTUAL); }
"inline"                { EMIT_TOK(KW_INLINE); }
"extern"                { EMIT_TOK(KW_EXTERN); }
"abstract"              { EMIT_TOK(KW_ABSTRACT); }
"override"              { EMIT_TOK(KW_OVERRIDE); }
"extends"               { EMIT_TOK(KW_EXTENDS); }
"implements"            { EMIT_TOK(KW_IMPLEMENTS); }

"import"                { EMIT_TOK(KW_IMPORT); }
"package"               { EMIT_TOK(KW_PACKAGE); }
"using"                 { EMIT_TOK(KW_USING); }
"namespace"             { EMIT_TOK(KW_NAMESPACE); }
"typedef"               { EMIT_TOK(KW_TYPEDEF); }

"new"                   { EMIT_TOK(KW_NEW); }
"delete"                { EMIT_TOK(KW_DELETE); }
"sizeof"                { EMIT_TOK(KW_SIZEOF); }
"instanceof"            { EMIT_TOK(KW_INSTANCEOF); }
"this"                  { EMIT_TOK(KW_THIS); }
"super"                 { EMIT_TOK(KW_SUPER); }
"try"                   { EMIT_TOK(KW_TRY); }
"catch"                 { EMIT_TOK(KW_CATCH); }
"finally"               { EMIT_TOK(KW_FINALLY); }
"throw"|"throws"        { EMIT_TOK(KW_THROW); }

"String"|"Scanner"|"Object"|"Integer"|"Double"|"Float"|"Boolean"|"Character"|"ArrayList"|"HashMap"|"string"|"vector"|"size_t" { EMIT_TOK(TYPE_NAME); }

{ID_START}{ID_CHAR}*    { EMIT_TOK(IDENTIFIER); }

"<<="                   { EMIT_TOK(OP_SHL_ASSIGN); }
">>="                   { EMIT_TOK(OP_SHR_ASSIGN); }
">>>"                   { EMIT_TOK(OP_USHR); }
"..."                   { EMIT_TOK(OP_ELLIPSIS); }

"++"                    { EMIT_TOK(OP_INC); }
"--"                    { EMIT_TOK(OP_DEC); }
"=="                    { EMIT_TOK(OP_EQ); }
"!="                    { EMIT_TOK(OP_NE); }
"<="                    { EMIT_TOK(OP_LE); }
">="                    { EMIT_TOK(OP_GE); }
"&&"                    { EMIT_TOK(OP_AND); }
"||"                    { EMIT_TOK(OP_OR); }
"+="                    { EMIT_TOK(OP_ADD_ASSIGN); }
"-="                    { EMIT_TOK(OP_SUB_ASSIGN); }
"*="                    { EMIT_TOK(OP_MUL_ASSIGN); }
"/="                    { EMIT_TOK(OP_DIV_ASSIGN); }
"%="                    { EMIT_TOK(OP_MOD_ASSIGN); }
"&="                    { EMIT_TOK(OP_AND_ASSIGN); }
"|="                    { EMIT_TOK(OP_OR_ASSIGN); }
"^="                    { EMIT_TOK(OP_XOR_ASSIGN); }
"<<"                    { EMIT_TOK(OP_SHL); }
">>"                    { EMIT_TOK(OP_SHR); }
"::"                    { EMIT_TOK(OP_SCOPE); }
"->"                    { EMIT_TOK(OP_ARROW); }

"+"                     { lex_col++; lex_token_count++; return '+'; }
"-"                     { lex_col++; lex_token_count++; return '-'; }
"*"                     { lex_col++; lex_token_count++; return '*'; }
"/"                     { lex_col++; lex_token_count++; return '/'; }
"%"                     { lex_col++; lex_token_count++; return '%'; }
"="                     { lex_col++; lex_token_count++; return '='; }
"<"                     { lex_col++; lex_token_count++; return '<'; }
">"                     { lex_col++; lex_token_count++; return '>'; }
"!"                     { lex_col++; lex_token_count++; return '!'; }
"&"                     { lex_col++; lex_token_count++; return '&'; }
"|"                     { lex_col++; lex_token_count++; return '|'; }
"^"                     { lex_col++; lex_token_count++; return '^'; }
"~"                     { lex_col++; lex_token_count++; return '~'; }
"?"                     { lex_col++; lex_token_count++; return '?'; }
":"                     { lex_col++; lex_token_count++; return ':'; }
"."                     { lex_col++; lex_token_count++; return '.'; }

"("                     { lex_col++; lex_token_count++; return '('; }
")"                     { lex_col++; lex_token_count++; return ')'; }
"{"                     { lex_col++; lex_token_count++; return '{'; }
"}"                     { lex_col++; lex_token_count++; return '}'; }
"["                     { lex_col++; lex_token_count++; return '['; }
"]"                     { lex_col++; lex_token_count++; return ']'; }
";"                     { lex_col++; lex_token_count++; return ';'; }
","                     { lex_col++; lex_token_count++; return ','; }

.                       {
                            fprintf(stderr, "[Lexical Analysis] ERROR (line %d, col %d): Unexpected character '%s'.\n",
                                    yylineno, lex_col, yytext);
                            lex_col += yyleng;
                        }

%%
