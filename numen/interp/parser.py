"""numen parser — token stream → AST.

Recursive descent. Hand-written for clarity. Error messages include line numbers.
"""

from __future__ import annotations

from .ast import (
    BinOp,
    Block,
    BudgetExpr,
    BudgetGrade,
    Call,
    CapExpr,
    CapRef,
    CoeffectSig,
    ConstDecl,
    CtorDecl,
    Decl,
    ExprStmt,
    Expr,
    FitnessArticle,
    FitnessExpr,
    FnDecl,
    Ident,
    IntLit,
    Let,
    LetStmt,
    ListLit,
    Match,
    MatchArm,
    ModuleDecl,
    Param,
    PatCtor,
    PatLit,
    PatVar,
    PatWildcard,
    Path,
    Pattern,
    Program,
    RunStmt,
    Stmt,
    StringLit,
    TypeDecl,
    TypeRef,
    UseDecl,
)
from .lexer import lex
from .tokens import TokKind, Token


class ParseError(Exception):
    pass


class Parser:
    def __init__(self, tokens: list[Token], filename: str = "<inline>") -> None:
        self.tokens = tokens
        self.pos = 0
        self.filename = filename

    # ─── primitives ───

    def _peek(self, offset: int = 0) -> Token:
        return self.tokens[min(self.pos + offset, len(self.tokens) - 1)]

    def _advance(self) -> Token:
        tok = self.tokens[self.pos]
        if tok.kind != TokKind.EOF:
            self.pos += 1
        return tok

    def _match(self, *kinds: TokKind) -> bool:
        if self._peek().kind in kinds:
            self._advance()
            return True
        return False

    def _expect(self, kind: TokKind, msg: str | None = None) -> Token:
        tok = self._peek()
        if tok.kind != kind:
            raise ParseError(
                f"{self.filename}:{tok.line}: expected {kind.name} "
                f"({msg}) but got {tok.kind.name} {tok.text!r}"
            )
        return self._advance()

    def _at_end(self) -> bool:
        return self._peek().kind == TokKind.EOF

    # ─── entry ───

    def parse(self) -> Program:
        prog = Program(filename=self.filename)
        while not self._at_end():
            decl = self._parse_decl()
            if decl is not None:
                prog.decls.append(decl)
        return prog

    def _parse_decl(self) -> Decl | None:
        kind = self._peek().kind
        if kind == TokKind.FN:
            return self._parse_fn()
        if kind == TokKind.USE:
            return self._parse_use()
        if kind == TokKind.MODULE:
            return self._parse_module()
        if kind == TokKind.CONST:
            return self._parse_const()
        if kind == TokKind.TYPE:
            return self._parse_type_decl()
        if kind == TokKind.RUN:
            return self._parse_run()
        # Skip stray semicolons / unexpected tokens with a tight error.
        tok = self._advance()
        if tok.kind == TokKind.SEMI:
            return None
        raise ParseError(
            f"{self.filename}:{tok.line}: top-level expects fn/use/module/const/run, "
            f"got {tok.kind.name} {tok.text!r}"
        )

    # ─── fn ───

    def _parse_fn(self) -> FnDecl:
        kw = self._expect(TokKind.FN)
        name = self._expect(TokKind.IDENT, "function name").text
        self._expect(TokKind.LPAREN, "after fn name")
        params: list[Param] = []
        if self._peek().kind != TokKind.RPAREN:
            params.append(self._parse_param())
            while self._match(TokKind.COMMA):
                if self._peek().kind == TokKind.RPAREN:
                    break  # trailing comma
                params.append(self._parse_param())
        self._expect(TokKind.RPAREN, "to close params")

        ret_type: TypeRef | None = None
        if self._match(TokKind.RETURNS):
            ret_type = self._parse_type()

        coeffects = self._parse_coeffects_or_none()

        if self._match(TokKind.SEMI):
            return FnDecl(
                name, tuple(params), ret_type, coeffects, body=None, line=kw.line
            )

        self._expect(TokKind.LBRACE, "fn body or `;` for primitive")
        body = self._parse_block_after_lbrace()
        return FnDecl(name, tuple(params), ret_type, coeffects, body=body, line=kw.line)

    def _parse_param(self) -> Param:
        name = self._expect(TokKind.IDENT, "param name").text
        self._expect(TokKind.COLON, "type annotation")
        ann = self._parse_type()
        return Param(name, ann)

    def _parse_type(self) -> TypeRef:
        name_tok = self._expect(TokKind.IDENT, "type name")
        args: list[TypeRef] = []
        if self._match(TokKind.LT):
            args.append(self._parse_type())
            while self._match(TokKind.COMMA):
                args.append(self._parse_type())
            # Type may be a union: Allowed<T> | Refused
            self._expect(TokKind.GT, "to close type args")
        # Allow optional union with PIPE
        # We don't model unions properly in v0.2 — just consume the tokens.
        while self._match(TokKind.PIPE):
            # Consume one more type and discard for now
            self._parse_type()
        return TypeRef(name=name_tok.text, args=tuple(args))

    # ─── coeffect signature ───

    def _parse_coeffects_or_none(self) -> CoeffectSig | None:
        if self._peek().kind not in (TokKind.NEEDS, TokKind.COSTS, TokKind.SATISFIES):
            return None
        cap_list: list[CapRef] = []
        budget_grades: list[BudgetGrade] = []
        fitness_articles: list[FitnessArticle] = []
        while self._peek().kind in (TokKind.NEEDS, TokKind.COSTS, TokKind.SATISFIES):
            t = self._advance()
            if t.kind == TokKind.NEEDS:
                cap_list.extend(self._parse_cap_expr().caps)
            elif t.kind == TokKind.COSTS:
                budget_grades.extend(self._parse_budget_expr().grades)
            else:
                fitness_articles.extend(self._parse_fitness_expr().articles)
        return CoeffectSig(
            caps=CapExpr(tuple(cap_list)),
            budget=BudgetExpr(tuple(budget_grades)),
            fitness=FitnessExpr(tuple(fitness_articles)),
        )

    def _parse_cap_expr(self) -> CapExpr:
        caps: list[CapRef] = [self._parse_cap_ref()]
        while self._match(TokKind.AMP):
            caps.append(self._parse_cap_ref())
        return CapExpr(tuple(caps))

    def _parse_cap_ref(self) -> CapRef:
        head = self._expect(TokKind.IDENT, "capability name")
        parts = [head.text]
        while self._match(TokKind.DOT):
            nxt = self._peek()
            if nxt.kind == TokKind.IDENT:
                parts.append(self._advance().text)
            else:
                break
        return CapRef(tuple(parts))

    def _parse_budget_expr(self) -> BudgetExpr:
        grades: list[BudgetGrade] = [self._parse_budget_grade()]
        while self._match(TokKind.AMP):
            grades.append(self._parse_budget_grade())
        return BudgetExpr(tuple(grades))

    def _parse_budget_grade(self) -> BudgetGrade:
        meter = self._expect(TokKind.IDENT, "budget meter").text
        self._expect(TokKind.LE, "budget bound (use `<=`)")
        upper = self._parse_simple_expr()
        return BudgetGrade(meter, upper)

    def _parse_fitness_expr(self) -> FitnessExpr:
        arts: list[FitnessArticle] = [self._parse_fitness_article()]
        while self._match(TokKind.AMP):
            arts.append(self._parse_fitness_article())
        return FitnessExpr(tuple(arts))

    def _parse_fitness_article(self) -> FitnessArticle:
        # Art.<sub_key> or Art.<INT>_<sub_key>
        head = self._expect(TokKind.IDENT, 'article id (must start with "Art")')
        if head.text != "Art":
            raise ParseError(
                f"{self.filename}:{head.line}: fitness articles must start with 'Art' "
                f"(got {head.text!r})"
            )
        self._expect(TokKind.DOT, "article id requires a '.'")
        # next is either INT (e.g. `4`) or IDENT (e.g. `Foo_bar`)
        sub_tok = self._peek()
        if sub_tok.kind == TokKind.INT:
            sub_text = self._advance().text
            # The IDENT after the INT is part of the same identifier in source
            # but the lexer split because of the `_` after the digit becoming
            # an identifier continuation. We need to consume the trailing
            # identifier part as well if it follows directly without whitespace.
            if self._peek().kind == TokKind.IDENT:
                # e.g. `4_dream_loop_sole_writer` lexed as INT('4') IDENT('_dream...')
                tail = self._advance().text
                sub_id = sub_text + tail
            else:
                sub_id = sub_text
        elif sub_tok.kind == TokKind.IDENT:
            sub_id = self._advance().text
        else:
            raise ParseError(
                f"{self.filename}:{sub_tok.line}: expected article sub-id, got {sub_tok.kind.name}"
            )
        article_id = f"Art.{sub_id}"
        self._expect(TokKind.AT, "constitution-hash binding `@`")
        hash_tok = self._expect(TokKind.STRING, "hash literal")
        return FitnessArticle(article_id=article_id, declared_hash=hash_tok.text)

    # ─── block / statements ───

    def _parse_block_after_lbrace(self) -> Block:
        stmts: list[Stmt] = []
        trailing: Expr | None = None
        while not self._at_end() and self._peek().kind != TokKind.RBRACE:
            if self._peek().kind == TokKind.LET:
                stmts.append(self._parse_let_stmt())
                continue
            # Parse an expression; if followed by SEMI it's a statement,
            # otherwise it's the trailing-expr.
            expr = self._parse_expr()
            if self._match(TokKind.SEMI):
                stmts.append(ExprStmt(expr))
            else:
                trailing = expr
                break
        self._expect(TokKind.RBRACE, "to close block")
        return Block(tuple(stmts), trailing)

    def _parse_let_stmt(self) -> LetStmt:
        self._expect(TokKind.LET, "let binding")
        name = self._expect(TokKind.IDENT, "binding name").text
        ann: TypeRef | None = None
        if self._match(TokKind.COLON):
            ann = self._parse_type()
        self._expect(TokKind.EQ, "let binding = value")
        value = self._parse_expr()
        self._expect(TokKind.SEMI, "after let")
        return LetStmt(Let(name, ann, value))

    # ─── expressions ───

    def _parse_expr(self) -> Expr:
        return self._parse_binop_add()

    def _parse_binop_add(self) -> Expr:
        lhs = self._parse_postfix()
        op_map = {
            TokKind.PLUS: "+",
            TokKind.MINUS: "-",
            TokKind.SLASH: "/",
            TokKind.STAR: "*",
        }
        while self._peek().kind in op_map:
            op = op_map[self._advance().kind]
            rhs = self._parse_postfix()
            lhs = BinOp(op, lhs, rhs)
        return lhs

    def _parse_postfix(self) -> Expr:
        """Atom followed by zero or more (call) suffixes."""
        node = self._parse_atom()
        while True:
            if self._match(TokKind.LPAREN):
                args: list[Expr] = []
                kwargs: list[tuple[str, Expr]] = []
                if self._peek().kind != TokKind.RPAREN:
                    self._parse_arg(args, kwargs)
                    while self._match(TokKind.COMMA):
                        if self._peek().kind == TokKind.RPAREN:
                            break
                        self._parse_arg(args, kwargs)
                self._expect(TokKind.RPAREN, "to close call")
                node = Call(node, tuple(args), tuple(kwargs))
            else:
                break
        return node

    def _parse_arg(self, args: list[Expr], kwargs: list[tuple[str, Expr]]) -> None:
        # Could be `name: value` (kwarg) or just an expression (positional)
        if self._peek().kind == TokKind.IDENT and self._peek(1).kind == TokKind.COLON:
            name = self._advance().text
            self._advance()  # consume colon
            val = self._parse_expr()
            kwargs.append((name, val))
        else:
            args.append(self._parse_expr())

    def _parse_atom(self) -> Expr:
        t = self._peek()
        if t.kind == TokKind.INT:
            self._advance()
            return IntLit(int(t.text))
        if t.kind == TokKind.STRING:
            self._advance()
            return StringLit(t.text)
        if t.kind == TokKind.MATCH:
            return self._parse_match_expr()
        if t.kind == TokKind.IDENT:
            return self._parse_path_or_ident()
        if t.kind == TokKind.LPAREN:
            self._advance()
            e = self._parse_expr()
            self._expect(TokKind.RPAREN, "to close paren expression")
            return e
        if t.kind == TokKind.LBRACE:
            self._advance()
            return self._parse_block_after_lbrace()
        if t.kind == TokKind.LBRACK:
            self._advance()
            items: list[Expr] = []
            if self._peek().kind != TokKind.RBRACK:
                items.append(self._parse_expr())
                while self._match(TokKind.COMMA):
                    if self._peek().kind == TokKind.RBRACK:
                        break
                    items.append(self._parse_expr())
            self._expect(TokKind.RBRACK, "to close list literal")
            return ListLit(items=tuple(items))
        raise ParseError(
            f"{self.filename}:{t.line}: expected expression, got {t.kind.name} {t.text!r}"
        )

    # ─── match expressions (v0.4) ───

    def _parse_match_expr(self) -> Match:
        self._expect(TokKind.MATCH)
        scrutinee = self._parse_expr()
        self._expect(TokKind.LBRACE, "to start match arms")
        arms: list[MatchArm] = []
        while self._peek().kind != TokKind.RBRACE and not self._at_end():
            pat = self._parse_pattern()
            self._expect(TokKind.FAT_ARROW, "match arm requires `=>`")
            body = self._parse_expr()
            arms.append(MatchArm(pattern=pat, guard=None, body=body))
            # Comma between arms (optional after last arm)
            self._match(TokKind.COMMA)
        self._expect(TokKind.RBRACE, "to close match")
        return Match(scrutinee=scrutinee, arms=tuple(arms))

    def _parse_pattern(self) -> Pattern:
        t = self._peek()
        # Wildcard
        if t.kind == TokKind.IDENT and t.text == "_":
            self._advance()
            return PatWildcard()
        # Integer literal pattern
        if t.kind == TokKind.INT:
            self._advance()
            return PatLit(value=int(t.text))
        # String literal pattern
        if t.kind == TokKind.STRING:
            self._advance()
            return PatLit(value=t.text)
        # Identifier — either a constructor `Allowed(x)` or a binding `x`.
        # Constructor IFF the next token is LPAREN.
        if t.kind == TokKind.IDENT:
            name = self._advance().text
            if self._match(TokKind.LPAREN):
                subs: list[Pattern] = []
                if self._peek().kind != TokKind.RPAREN:
                    subs.append(self._parse_pattern())
                    while self._match(TokKind.COMMA):
                        if self._peek().kind == TokKind.RPAREN:
                            break
                        subs.append(self._parse_pattern())
                self._expect(TokKind.RPAREN, "to close ctor pattern args")
                return PatCtor(ctor=name, subs=tuple(subs))
            # Convention: starts with capital → nullary ctor (None, Refused with 0 args)
            if name and name[0].isupper():
                return PatCtor(ctor=name, subs=())
            return PatVar(name=name)
        raise ParseError(
            f"{self.filename}:{t.line}: expected pattern, got {t.kind.name} {t.text!r}"
        )

    def _parse_path_or_ident(self) -> Expr:
        head = self._advance().text
        parts = [head]
        while self._peek().kind == TokKind.DOT and self._peek(1).kind == TokKind.IDENT:
            self._advance()  # dot
            parts.append(self._advance().text)
        if len(parts) == 1:
            return Ident(head)
        return Path(tuple(parts))

    def _parse_simple_expr(self) -> Expr:
        """Used in budget-grade upper bound — accepts int, ident, call, +."""
        return self._parse_binop_add()

    # ─── other top-level forms ───

    def _parse_use(self) -> UseDecl:
        self._expect(TokKind.USE)
        parts = [self._expect(TokKind.IDENT, "module path").text]
        while self._match(TokKind.DOT):
            parts.append(self._expect(TokKind.IDENT, "module path part").text)
        imports: list[str] = []
        if self._match(TokKind.LBRACE):
            imports.append(self._expect(TokKind.IDENT, "import name").text)
            while self._match(TokKind.COMMA):
                if self._peek().kind == TokKind.RBRACE:
                    break
                imports.append(self._expect(TokKind.IDENT, "import name").text)
            self._expect(TokKind.RBRACE, "to close use list")
        self._match(TokKind.SEMI)
        return UseDecl(tuple(parts), tuple(imports))

    def _parse_module(self) -> ModuleDecl:
        self._expect(TokKind.MODULE)
        parts = [self._expect(TokKind.IDENT, "module path").text]
        while self._match(TokKind.DOT):
            parts.append(self._expect(TokKind.IDENT, "module path part").text)
        self._match(TokKind.SEMI)
        return ModuleDecl(tuple(parts))

    def _parse_const(self) -> ConstDecl:
        self._expect(TokKind.CONST)
        name = self._expect(TokKind.IDENT, "const name").text
        self._expect(TokKind.COLON)
        ann = self._parse_type()
        self._expect(TokKind.EQ)
        val = self._parse_expr()
        self._match(TokKind.SEMI)
        return ConstDecl(name, ann, val)

    def _parse_run(self) -> RunStmt:
        self._expect(TokKind.RUN)
        e = self._parse_expr()
        self._match(TokKind.SEMI)
        return RunStmt(e)

    def _parse_type_decl(self) -> TypeDecl:
        """`type Maybe<T> = Allowed(T) | None | Refused(Reason);`"""
        self._expect(TokKind.TYPE)
        name = self._expect(TokKind.IDENT, "type name").text
        type_params: list[str] = []
        if self._match(TokKind.LT):
            type_params.append(self._expect(TokKind.IDENT, "type param").text)
            while self._match(TokKind.COMMA):
                type_params.append(self._expect(TokKind.IDENT, "type param").text)
            self._expect(TokKind.GT, "to close type params")
        self._expect(TokKind.EQ, "type body")
        ctors: list[CtorDecl] = [self._parse_ctor_decl()]
        while self._match(TokKind.PIPE):
            ctors.append(self._parse_ctor_decl())
        self._match(TokKind.SEMI)
        return TypeDecl(name=name, type_params=tuple(type_params), ctors=tuple(ctors))

    def _parse_ctor_decl(self) -> CtorDecl:
        cname = self._expect(TokKind.IDENT, "constructor name").text
        arity = 0
        if self._match(TokKind.LPAREN):
            if self._peek().kind != TokKind.RPAREN:
                self._parse_type()
                arity = 1
                while self._match(TokKind.COMMA):
                    if self._peek().kind == TokKind.RPAREN:
                        break
                    self._parse_type()
                    arity += 1
            self._expect(TokKind.RPAREN, "to close ctor args")
        return CtorDecl(name=cname, arity=arity)


def parse(source: str, filename: str = "<inline>") -> Program:
    """Convenience: source text → AST."""
    tokens = lex(source, filename)
    return Parser(tokens, filename).parse()
