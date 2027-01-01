#!/usr/bin/env python3
"""The reference recognizer: an Earley parser built from GRAMMAR.md's fences.

    python compiler/tests/grammar/recognize.py FILE... | --list LISTFILE [--root DIR]
    python compiler/tests/grammar/recognize.py --trees [--record] [--start NT] (FILE... | --text T)

The chart reads the self-hosted lexer's tokens (`lexdump`) after `prepare`
applies section 2.4's newline rules and the generic-close split. Its
derivations become trees, shaped by `node=`, after the section-13 rules in
PREFERENCES and FILTERS; a text is accepted only when a tree survives them, and
more than one tree is a finding. A refused text whose refusal the productions
encode is named by the rule STOPS reads at the token where the chart stops
(`Stops`). A text whose tree nests deeper than section 11
allows is refused at the opener of the level past the limit (`depth_refusal`).
`--trees` prints each tree as the canonical dump of
compiler/tests/parse/README.md (dump.py).
A `Record` is one tree's coverage data: `alternatives` counts each alternative
name the derivation used, and `cells` lists each context-matrix construct as
(construct, section-12 context, parenthesized, "line:col"), the contexts coming
from `contexts.py`. `source_parses` adds a file's interpolation segments, each a
parse of its own.
"""
import argparse
import collections
import itertools
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "tools"))

import contexts  # noqa: E402
import gate_jobs  # noqa: E402
import extract  # noqa: E402
import lexdump  # noqa: E402
from lexdump import Token  # noqa: E402

# Distinct trees kept per span. Two already make a finding, so the cap bounds
# the enumeration without hiding one.
TREE_CAP = 8
# Tree building recurses once per element of the longest list in a file.
RECURSION_LIMIT = 50000
# Productions written `operand ( op operand )*` build their node only with a
# second operand (section 1, Nodes).
CHAINS = {"Binary", "Coalesce", "Cast", "Range"}
# Productions whose `?` suffixes wrap the type before them, in the node
# syntax.type.suffix names.
SUFFIXED = {"syntax.type.type", "syntax.type.cast-target"}
OPTIONAL_TYPE = "OptionalType"
NEVER = "__NEVER"
# Terminals that are never a leaf, and the punctuation that is one only in a
# production the tree needs it for (Grammar.shown); separators never are.
LAYOUT = ("NEWLINE", "EOF")
PUNCTUATION = ("(", ")", "[", "]", "{", "}", "<", ">", ",", ";", ":", ".", "->", "@")
SEPARATORS = (",", ";")
# Section-13 rules that choose between readings of one span: nonterminal ->
# (the alternative kept when it is one of the readings, the rules it applies).
PREFERENCES = {
    "generic-arg": ("syntax.generic.arg.type", ("syntax.rule.generic-arg-value",)),
    "pattern": ("syntax.pat.pattern.wildcard", ("syntax.rule.name-pattern",)),
    "borrows-effect": ("syntax.decl.borrows-effect.sync", ("syntax.rule.borrows-root",)),
    "non-expr-statement": ("syntax.stmt.non-expr.optional-assign",
                           ("syntax.rule.optional-chain-run",)),
    "import-target": ("syntax.decl.import-target.effect-only",
                      ("syntax.rule.import-effect-only",)),
}
# Rules that refuse a derivation: (nonterminal, method of Forest, rule). The
# method returns None when the derivation stands, else the index of the token
# the rule refuses it at. A text the chart accepts is refused when no tree
# survives these, so they decide acceptance as well as trees.
FILTERS = [
    ("compare-expr", "_generic_or_less", "syntax.rule.generic-or-less"),
    ("cast-target", "_cast_list", "syntax.rule.generic-or-less"),
    ("name-expr", "_generic_kept", "syntax.rule.generic-or-less"),
    ("member-hop", "_generic_kept", "syntax.rule.generic-or-less"),
    ("optional-hop", "_generic_kept", "syntax.rule.generic-or-less"),
    ("postfix-expr", "_trailing_closure", "syntax.rule.trailing-closure"),
    ("projection-target", "_trailing_closure", "syntax.rule.trailing-closure"),
    ("call-target", "_trailing_closure", "syntax.rule.trailing-closure"),
    ("optional-chain-target", "_trailing_closure", "syntax.rule.trailing-closure"),
    ("head-expr", "_head_restriction", "syntax.rule.head-restriction"),
    ("binding-subject", "_head_restriction", "syntax.rule.head-restriction"),
    ("binding-value", "_head_restriction", "syntax.rule.head-restriction"),
    ("chain-condition", "_head_restriction", "syntax.rule.head-restriction"),
    ("borrow-place", "_borrow_form", "syntax.rule.borrow-form"),
    ("if-head", "_head_binding", "syntax.rule.borrow-form"),
    ("while-expr", "_head_binding", "syntax.rule.borrow-form"),
    ("guard-condition", "_head_binding", "syntax.rule.borrow-form"),
    ("condition-chain", "_head_binding", "syntax.rule.borrow-form"),
    ("guard-chain", "_head_binding", "syntax.rule.borrow-form"),
    ("condition-chain", "_chain_assignment", "syntax.rule.chain-assignment"),
    ("guard-chain", "_chain_assignment", "syntax.rule.chain-assignment"),
    ("while-expr", "_loop_assignment", "syntax.rule.chain-assignment"),
    ("try-expr", "_try_block", "syntax.rule.try-block"),
    ("while-expr", "_infinite_loop", "syntax.rule.infinite-loop"),
    ("refused-brace-condition", "_brace_condition", "syntax.rule.infinite-loop"),
    ("lends-expr", "_lends_word", "syntax.rule.contextual-words"),
    ("statement", "_static_assert_word", "syntax.rule.contextual-words"),
    ("arm-body", "_static_assert_word", "syntax.rule.contextual-words"),
    ("arm-body", "_arm_body", "syntax.rule.arm-body"),
    ("statement", "_block_tail", "syntax.rule.block-tail"),
    ("arm-body", "_block_tail", "syntax.rule.block-tail"),
    ("cast-suffix", "_cast_question", "syntax.rule.cast-target-question"),
    ("range-from", "_range_open_end", "syntax.rule.range-open-end"),
    ("range-upto", "_range_open_end", "syntax.rule.range-open-end"),
    ("let-stmt", "_discard_binding", "syntax.rule.discard-binding"),
    ("var-binding-pattern", "_discard_binding", "syntax.rule.discard-binding"),
    ("reference-binding-pattern", "_discard_binding", "syntax.rule.discard-binding"),
    ("borrow-binding-pattern", "_discard_binding", "syntax.rule.discard-binding"),
    ("optional-binding", "_discard_binding", "syntax.rule.discard-binding"),
    ("while-let-expr", "_discard_binding", "syntax.rule.discard-binding"),
    ("guard-stmt", "_discard_binding", "syntax.rule.discard-binding"),
    ("borrow-binding", "_discard_binding", "syntax.rule.discard-binding"),
    ("reference-binding", "_discard_binding", "syntax.rule.discard-binding"),
    ("borrow-unwrap", "_discard_binding", "syntax.rule.discard-binding"),
    ("for-expr", "_discard_binding", "syntax.rule.discard-binding"),
    ("for-borrow", "_discard_binding", "syntax.rule.discard-binding"),
    ("extern-block", "_extern_abi", "syntax.rule.extern-abi"),
    ("declaration-item", "_attribute_position", "syntax.rule.attribute-position"),
    ("attributed-local", "_attribute_position", "syntax.rule.attribute-position"),
    ("extension-member", "_attribute_position", "syntax.rule.attribute-position"),
    ("requirement", "_attribute_position", "syntax.rule.attribute-position"),
    ("lint-name", "_name_touch", "syntax.rule.lint-name"),
    ("rule-name", "_name_touch", "syntax.rule.lint-name"),
    ("test-warns", "_warns_none", "syntax.rule.test-form"),
    ("func-decl", "_receiver_and_static", "syntax.rule.receiver-and-static"),
    ("init-decl", "_receiver_and_static", "syntax.rule.receiver-and-static"),
    ("method-decl", "_receiver_and_static", "syntax.rule.receiver-and-static"),
    ("requirement", "_receiver_and_static", "syntax.rule.receiver-and-static"),
    ("init-requirement", "_receiver_and_static", "syntax.rule.receiver-and-static"),
    ("func-decl", "_effect_placement", "syntax.rule.effect-slot"),
    ("init-decl", "_effect_placement", "syntax.rule.effect-slot"),
    ("init-requirement", "_effect_placement", "syntax.rule.effect-slot"),
    ("method-decl", "_effect_placement", "syntax.rule.effect-slot"),
    ("requirement", "_requirement_consumes", "syntax.rule.requirement-borrows"),
    ("try-route", "_try_route_case", "syntax.rule.try-route-case"),
    ("import-target", "_import_names", "syntax.rule.import-names"),
    ("import-symbol", "_import_effect_only", "syntax.rule.import-effect-only"),
    ("import-decl", "_import_effect_only", "syntax.rule.import-effect-only"),
    ("field", "_attribute_position", "syntax.rule.attribute-position"),
]
# Every alternative that binds a name with `var`, and how many tokens after the
# alternative's first the name stands; each one's production has a
# `_discard_binding` row above (syntax.rule.discard-binding).
VAR_BINDINGS = {
    "syntax.stmt.let.mutable": 1,
    "syntax.pat.var-binding": 1,
    "syntax.pat.reference-binding": 2,
    "syntax.pat.borrow-binding.var": 2,
    "syntax.expr.optional-binding.var": 1,
    "syntax.expr.while-let.var": 2,
    "syntax.stmt.guard.var": 2,
    "syntax.borrow.binding.var": 1,
    "syntax.expr.reference-binding.name": 2,
    "syntax.borrow.unwrap.var": 2,
    "syntax.expr.for.var": 2,
    "syntax.expr.for.reference": 3,
    "syntax.borrow.for.var": 3,
}
# The filters that decide by the token after the derivation they refuse, even
# when they report a token inside it; the others decide by its own tokens, and
# so do these wherever the refused token lies past the derivation.
LOOKAHEAD_FILTERS = ("_generic_or_less", "_cast_list", "_generic_kept", "_borrow_form",
                     "_cast_question", "_range_open_end")
# A rule a parser reports over any other that refuses another reading of the
# same text (GRAMMAR.md section 13, syntax.rule.head-restriction).
PRECEDENCE = ("syntax.rule.head-restriction",)
# Rules applied outside the two tables: in `prepare`, in the chart's terminals,
# in the head walk, against the doc comments, and over each tree's nesting.
DEPTH_RULE = "syntax.rule.depth-limit"
OTHER_RULES = ("syntax.rule.generic-close-split", "syntax.rule.head-reset",
               "syntax.lex.shift-adjacent", "syntax.lex.module-doc", "syntax.lex.doc-attach",
               DEPTH_RULE)
# The rules outside FILTERS that `check` names in a refusal.
NAMED_RULES = (DEPTH_RULE,)
# Rules the tests switch off, one at a time, to see each one decide something.
DISABLED = set()


def applies(rule):
    return rule not in DISABLED


# A trailing closure's callee: a name, an implicit member (these two primaries),
# a member or an optional member (syntax.rule.trailing-closure).
TRAILING_CALLEES = {"syntax.expr.primary.name", "syntax.expr.primary.implicit-member"}
# The hop productions a hop derivation bottoms out in, by the kind of callee
# each makes; every other hop makes a callee that takes no trailing closure.
LEAF_HOPS = {"member-hop": "member", "optional-hop": "member", "call-hop": "call",
             "trailing-hop": "trailing"}
# The loops, which never continue as an operand after starting a statement
# (syntax.rule.block-tail).
LOOPS = ("while-expr", "while-let-expr", "for-expr")
# Inside a head, these start a fresh level where trailing closures attach again
# (syntax.rule.head-reset): the brackets, a call's arguments, and each nested
# brace-delimited block: a closure body, a match's arms, and every construct's
# `block`.
HEAD_RESETS = ("paren-expr", "tuple-expr", "array-literal", "repeat-literal",
               "closure-literal", "arg-list", "subscript-hop", "block", "match-arm-list")
# Where a generic list after a name or member is kept in an expression, and so
# is speculative until it closes (syntax.rule.generic-or-less).
GENERIC_HOSTS = ("name-expr", "member-hop", "optional-hop")
GENERIC_FOLLOW = ("(", ".", "{")
# A generic argument list, which a `<` after a name, member or cast target is
# speculated as.
LIST_START = "generic-args"
COMPARE_OP = "compare-op"
# A type whose `<` is speculative, as an expression name's is.
CAST_TARGET = "cast-target"
# The brackets whose contents `Grammar.depth_terms` counts one level deeper.
DEPTH_OPENERS = ('"("', '"["')
DEPTH_CLOSERS = ('")"', '"]"')
# The start symbols the recognizer parses from, which FOLLOW sets are taken over.
STARTS = ("source-file", "interp-segment", "refusal-unit")
# The tokens after `..` that let a range omit its upper bound, besides a line
# break and the end of input (syntax.rule.range-open-end).
OPEN_END_FOLLOW = ("]", ")", ",", ";", "}")
# The open ranges, (nonterminal, alternative or None for every one), and the
# place forms a binding's `=` refuses, which a restricted chart completes only
# where syntax.rule.range-open-end and syntax.rule.borrow-form allow them.
OPEN_ENDS = (("range-from", None), ("range-upto", "syntax.expr.range-upto.full"))
PLACE_FORMS = ("syntax.borrow.place.shared", "syntax.borrow.place.var")
# attribute alternative -> its name, and the names each attributed declaration
# takes (syntax.rule.attribute-position).
ATTRIBUTE_NAMES = {
    "syntax.attr.attribute.export": "export",
    "syntax.attr.attribute.export-symbol": "export",
    "syntax.attr.attribute.section": "section",
    "syntax.attr.attribute.synthesize": "synthesize",
    "syntax.attr.attribute.align": "align",
    "syntax.attr.attribute.weak": "weak",
    "syntax.attr.attribute.inline-always": "inline",
    "syntax.attr.attribute.inline-never": "inline",
    "syntax.attr.attribute.lint": "lint",
    "syntax.attr.attribute.synthesize-shared": "synthesize-shared",
}
ATTRIBUTE_HOSTS = {
    "syntax.decl.item.func": ("export", "section", "weak", "inline", "lint"),
    "syntax.decl.item.static": ("export", "section", "align", "lint"),
    "syntax.decl.item.extension": ("synthesize", "lint"),
    "syntax.decl.item.struct": ("synthesize", "lint"),
    "syntax.decl.item.enum": ("synthesize", "lint"),
    "syntax.decl.item.trait": ("lint",),
    "syntax.decl.item.type-alias": ("lint",),
    "syntax.stmt.attributed-local": ("align", "lint"),
    "syntax.decl.extension-member.method": ("inline", "lint"),
    "syntax.decl.extension-member.synthesized-method": ("inline", "lint"),
    "syntax.decl.extension-member.init": ("inline", "lint"),
    "syntax.decl.requirement": ("inline", "lint"),
    "syntax.decl.field": ("lint",),
}
# The hosts whose attributes stand only on a declaration that has a body, and
# the child that is the body; `@lint` stands on one with none.
ATTRIBUTE_NEEDS_BODY = {"syntax.decl.requirement": "default-body"}
# The attributes that may stand more than once; their names union.
ATTRIBUTE_REPEATS = ("lint",)
# The productions whose tokens are one name, a single leaf of the tree.
JOINED_NAMES = ("syntax.attr.lint-name", "syntax.test.rule-name")
# A refused receiver is still receiver-shaped, so that the rule on where
# receivers stand leaves its own refusal to it.
RECEIVERS = ("syntax.decl.param.receiver", "syntax.decl.param.refused-receiver")
# The declarations a `///` run documents: an alternative, or a whole production
# (syntax.lex.doc-attach).
DOCUMENTED = {"syntax.decl.item.func", "syntax.decl.item.static",
              "syntax.decl.item.extension", "syntax.decl.item.struct",
              "syntax.decl.item.enum", "syntax.decl.item.trait",
              "syntax.decl.item.type-alias", "syntax.decl.extension-member.method",
              "syntax.decl.extension-member.synthesized-method",
              "syntax.decl.extension-member.init", "syntax.decl.trait-member.requirement",
              "syntax.decl.trait-member.init-requirement",
              "syntax.decl.field", "syntax.decl.case"}
TEST_ONLY_DECLARATION = "syntax.test.declaration.item"
# The productions that hold a declaration's own attributes.
ATTRIBUTE_LISTS = ("attribute-list", "synthesize-shared-attr")


class _Nonterminals(dict):
    """Whether each symbol asked about is a nonterminal, by its spelling."""

    def __missing__(self, sym):
        self[sym] = sym.startswith("__") or bool(extract.NONTERMINAL_RE.match(sym))
        return self[sym]


_NONTERMINALS = _Nonterminals()
# A function of the spelling alone, which the chart and the forest ask of every
# symbol they meet.
is_nonterminal = _NONTERMINALS.__getitem__


class Grammar:
    """The productions as Earley rules: nonterminal -> [symbol tuple, ...].

    Groups and suffixes become auxiliary nonterminals named `__...`, each owned
    by the alternative it was written in (`owner`). A `removed` production is
    unreachable unless named in `enable` ("all" enables every one).
    """

    def __init__(self, model, enable=()):
        self.model = model
        self.prods = {}
        self.owner = {}   # aux nonterminal -> (nonterminal, alternative index)
        self.info = {}    # nonterminal -> Production
        self.counter = 0
        status = {p.nonterminal: p.status for p in model.productions if p.nonterminal}
        disabled = {nt for nt, st in status.items() if st == "removed"
                    and enable != "all" and nt not in enable}
        for p in model.productions:
            if p.nonterminal is None:
                continue
            self.info[p.nonterminal] = p
            out = []
            for ai, alt in enumerate(p.alternatives):
                seq = self._sequence(alt.items, disabled, (p.nonterminal, ai))
                out.append(tuple(seq))
            self.prods[p.nonterminal] = out
        self.nullable = self._nullable()
        self.derivable = self._derivable()
        self.first = self._first()
        self.flagged = self._flagged()
        by_name = {p.name: p for p in model.productions}
        self.run_opens = {by_name[n].node for n in RUN_OPENS}
        self.run_closes = {by_name[n].node for n in RUN_CLOSES}
        self.cast_list_follow = self._local_follow(CAST_TARGET, "generic-args",
                                                   self._follow(STARTS)[CAST_TARGET])
        self.depth_limit, self.charges = depth_charges(model)
        self._list_scan = None
        self.terminals = frozenset(s for alts in self.prods.values() for alt in alts for s in alt
                                   if not is_nonterminal(s))
        self._begins = None
        self._predicted = {}
        # The completions a restricted chart makes only where their lookahead
        # rule allows them (Chart, `restrict`).
        self.open_ends = {(nt, ai) for nt, name in OPEN_ENDS
                          for ai, alt in enumerate(self.info[nt].alternatives)
                          if name is None or alt.effective_name == name}
        self.place_forms = {("borrow-place", ai)
                            for ai, alt in enumerate(self.info["borrow-place"].alternatives)
                            if alt.effective_name in PLACE_FORMS}

    def list_scan(self):
        """The terminals the pre-scan before a speculated generic list passes:
        those a list holds at its own depth, removed productions included, as
        the parser's generated table has them (syntax.rule.generic-or-less)."""
        if self._list_scan is None:
            self._list_scan = frozenset(Grammar(self.model, "all").depth_terms(LIST_START))
        return self._list_scan

    def _fresh(self, base, owner):
        self.counter += 1
        nt = "__%s%d" % (base, self.counter)
        self.owner[nt] = owner
        return nt

    def _sequence(self, items, disabled, owner):
        alts, pos = self._choice(items, 0, disabled, owner)
        assert pos == len(items), items
        if len(alts) != 1:
            nt = self._fresh("alt", owner)
            self.prods[nt] = [tuple(a) for a in alts]
            return [nt]
        return alts[0]

    def _choice(self, items, pos, disabled, owner):
        alts = []
        cur = []
        while pos < len(items) and items[pos] != ")":
            t = items[pos]
            if t == "|":
                alts.append(cur)
                cur = []
                pos += 1
                continue
            if t == "(":
                inner, pos = self._choice(items, pos + 1, disabled, owner)
                assert items[pos] == ")"
                pos += 1
                sym = self._fresh("grp", owner)
                self.prods[sym] = [tuple(a) for a in inner]
            elif t == "ε":
                pos += 1
                continue
            else:
                pos += 1
                if extract.NONTERMINAL_RE.match(t):
                    sym = NEVER if t in disabled else t
                elif t in ("SHL", "SHR"):
                    # The lexer has no shift token: a shift is a `<` or `>` and
                    # a second one touching it (syntax.lex.shift-adjacent).
                    sym = self._fresh(t.lower(), owner)
                    self.prods[sym] = [(SHIFT_HALF[t], SHIFT_SECOND[t])]
                else:
                    sym = t
            if pos < len(items) and items[pos] in ("?", "*", "+"):
                op = items[pos]
                pos += 1
                nt = self._fresh("rep", owner)
                if op == "?":
                    self.prods[nt] = [(), (sym,)]
                elif op == "*":
                    self.prods[nt] = [(), (nt, sym)]
                else:
                    self.prods[nt] = [(sym,), (nt, sym)]
                sym = nt
            cur.append(sym)
        alts.append(cur)
        return alts, pos

    def _nullable(self):
        nullable = set()
        changed = True
        while changed:
            changed = False
            for nt, alts in self.prods.items():
                if nt in nullable:
                    continue
                for a in alts:
                    if all(s in nullable for s in a):
                        nullable.add(nt)
                        changed = True
                        break
        return nullable

    def _derivable(self):
        """The nonterminals that derive some token sequence, a rule naming a
        removed production never counting."""
        derivable = set()
        changed = True
        while changed:
            changed = False
            for nt, alts in self.prods.items():
                if nt not in derivable and any(
                        all(not is_nonterminal(s) or s in derivable for s in a) for a in alts):
                    derivable.add(nt)
                    changed = True
        return derivable

    def _live(self, nt):
        """The rules of nt that can derive something: none names a removed production."""
        return [a for a in self.prods[nt] if NEVER not in a]

    def _first(self):
        first = {nt: set() for nt in self.prods}
        changed = True
        while changed:
            changed = False
            for nt in self.prods:
                for alt in self._live(nt):
                    add = self.first_of(alt, first)
                    if not add <= first[nt]:
                        first[nt] |= add
                        changed = True
        return first

    def first_of(self, seq, first=None):
        """The terminals a sequence of symbols can start with."""
        first = self.first if first is None else first
        out = set()
        for sym in seq:
            if not is_nonterminal(sym):
                out.add(sym)
                return out
            out |= first[sym]
            if sym not in self.nullable:
                return out
        return out

    def predicted(self, nt, terms):
        """The rules of nt, by index, that a token with the terminals `terms`
        can begin, or that can be empty: every other one predicted before that
        token is an item that neither scans nor completes."""
        key = (nt, terms)
        found = self._predicted.get(key)
        if found is None:
            begins = self._scanned()
            found = self._predicted[key] = tuple(
                ai for ai, alt in enumerate(self.prods[nt])
                if all(s in self.nullable for s in alt) or not terms.isdisjoint(self._begin(alt, begins)))
        return found

    def _scanned(self):
        """{nonterminal: the terminals a chart can scan first under it}. Unlike
        `first`, a rule that names a removed production counts up to that name,
        since the chart scans so far and its furthest token may be there."""
        if self._begins is None:
            begins = {nt: set() for nt in self.prods}
            changed = True
            while changed:
                changed = False
                for nt, alts in self.prods.items():
                    for alt in alts:
                        add = self._begin(alt, begins)
                        if not add <= begins[nt]:
                            begins[nt] |= add
                            changed = True
            self._begins = begins
        return self._begins

    def _begin(self, alt, begins):
        out = set()
        for sym in alt:
            if sym == NEVER:
                return out
            if not is_nonterminal(sym):
                out.add(sym)
                return out
            out |= begins[sym]
            if sym not in self.nullable:
                return out
        return out

    def _ends(self, alt, k):
        """Whether the symbols of alt after k can all be empty."""
        return all(s in self.nullable for s in alt[k + 1:])

    def _follow(self, starts):
        """FOLLOW of every nonterminal reachable from `starts`."""
        region = set()
        pending = list(starts)
        while pending:
            nt = pending.pop()
            if nt not in region:
                region.add(nt)
                for alt in self._live(nt):
                    pending.extend(s for s in alt if is_nonterminal(s))
        return self._follow_over(region, {s: set() for s in starts})

    def _local_follow(self, top, target, top_follow):
        """What can follow a `target` that can end a `top` whose own follow is
        `top_follow`. Only the productions of nonterminals that can end a `top`
        contribute, so a `?` after the target counts and what follows a list
        nested in the target's own list does not."""
        region = set()
        pending = [top]
        while pending:
            nt = pending.pop()
            if nt in region:
                continue
            region.add(nt)
            if nt == target:
                continue
            for alt in self._live(nt):
                for k, sym in enumerate(alt):
                    if is_nonterminal(sym) and self._ends(alt, k):
                        pending.append(sym)
        return self._follow_over(region, {top: set(top_follow)})[target]

    def depth_terms(self, top):
        """The terminals a `top` can hold at its own bracket depth: every
        terminal of its derivations outside a `(` `)` or `[` `]` pair, the
        pair's opener included. Each rule holds its brackets balanced, so the
        pair a symbol sits in is the one its own rule writes; a rule that does
        not fails here rather than giving a set that is wrong."""
        held = set()
        seen = set()
        pending = [top]
        while pending:
            nt = pending.pop()
            if nt in seen:
                continue
            seen.add(nt)
            for alt in self._live(nt):
                depth = 0
                for sym in alt:
                    if sym in DEPTH_OPENERS:
                        if depth == 0:
                            held.add(sym)
                        depth += 1
                    elif sym in DEPTH_CLOSERS:
                        depth -= 1
                        if depth < 0:
                            raise ValueError("%s: %s closes a bracket it did not open"
                                             % (self.real(nt), " ".join(alt)))
                    elif depth == 0:
                        if is_nonterminal(sym):
                            pending.append(sym)
                        else:
                            held.add(sym)
                if depth != 0:
                    raise ValueError("%s: %s leaves a bracket open"
                                     % (self.real(nt), " ".join(alt)))
        return held

    def _follow_over(self, region, seeds):
        follow = collections.defaultdict(set)
        for nt, terms in seeds.items():
            follow[nt] |= terms
        changed = True
        while changed:
            changed = False
            for nt in sorted(region):
                for alt in self._live(nt):
                    for k, sym in enumerate(alt):
                        if sym not in region:
                            continue
                        add = self.first_of(alt[k + 1:])
                        if self._ends(alt, k):
                            add = add | follow[nt]
                        if not add <= follow[sym]:
                            follow[sym] |= add
                            changed = True
        return follow

    def alternative(self, nt, ai):
        """The Alternative a real nonterminal's rule index stands for."""
        return self.info[nt].alternatives[ai]

    def real(self, nt):
        """The real nonterminal an auxiliary one was written in, or nt itself."""
        return self.owner[nt][0] if nt.startswith("__") else nt

    def suffix(self, nt, ai):
        """The Kind suffix of a node nt builds by rule ai: the alternative's last
        name segment when the production has more than one alternative."""
        p = self.info[nt]
        if len(p.alternatives) < 2:
            return ""
        return p.alternatives[ai].effective_name.rsplit(".", 1)[1]

    def chain_alternative(self, nt, ai):
        """Whether rule ai of nt is written `operand ( op operand )*` or with `?`,
        or `operand suffix*`: an operand, then one repetition."""
        rule = self.prods[nt][ai]
        return len(rule) == 2 and is_nonterminal(rule[0]) and rule[1].startswith("__rep")

    def shown(self, nt, sym):
        """Whether a token that terminal `sym` matched in a rule of nt is a leaf
        of the tree (compiler/tests/parse/README.md, Leaves)."""
        if sym in LAYOUT:
            return False
        if not (sym.startswith('"') or sym.startswith("'")):
            return True
        owner = self.real(nt)
        if sym[1:-1] in PUNCTUATION:
            return owner in self.flagged and sym[1:-1] not in SEPARATORS
        return nt.startswith("__") or self.info[owner].node == "-"

    def _flagged(self):
        """The `node=-` productions whose punctuation is a leaf: one that can
        derive punctuation and print nothing else, one with two alternatives the
        rest of the tree cannot tell apart, and what their single-nonterminal
        alternatives name (compiler/tests/parse/README.md, Leaves)."""
        quiet, marked = self._quiet()
        flagged = set()
        for nt, p in self.info.items():
            if p.node != "-" or p.status == "removed" or self._layout_only(nt):
                continue
            rules = self._live(nt)
            if marked.get(nt):
                flagged.add(nt)
            skeletons = [self._skeleton(rule, quiet) for rule in rules]
            if len(set(skeletons)) < len(skeletons):
                flagged.add(nt)
        pending = sorted(flagged)
        while pending:
            nt = pending.pop()
            for rule in self._live(nt):
                if len(rule) == 1 and rule[0] in self.info and rule[0] not in flagged \
                        and self.info[rule[0]].node == "-":
                    flagged.add(rule[0])
                    pending.append(rule[0])
        return flagged

    def _layout_only(self, nt):
        """Whether nt, a separator, writes only line breaks and separators."""
        pending, seen = [nt], set()
        while pending:
            cur = pending.pop()
            if cur in seen:
                continue
            seen.add(cur)
            for rule in self._live(cur):
                for sym in rule:
                    if is_nonterminal(sym):
                        if not sym.startswith("__"):
                            return False
                        pending.append(sym)
                    elif sym not in LAYOUT and sym[1:-1] not in SEPARATORS:
                        return False
        return True

    def _quiet(self):
        """(quiet, marked): whether each symbol can derive tokens that print
        nothing, and whether it can do so holding punctuation other than a
        separator."""
        def terminal(sym):
            if sym in LAYOUT or (sym[:1] in "\"'" and sym[1:-1] in SEPARATORS):
                return True, False
            if sym[:1] in "\"'" and sym[1:-1] in PUNCTUATION:
                return True, True
            return False, False

        quiet, marked = {}, {}
        changed = True
        while changed:
            changed = False
            for nt, rules in self.prods.items():
                real = self.real(nt)
                if real in self.info and self.info[real].node != "-" and not nt.startswith("__"):
                    continue
                q, m = quiet.get(nt, False), marked.get(nt, False)
                for rule in rules:
                    if NEVER in rule:
                        continue
                    parts = [terminal(s) if not is_nonterminal(s)
                             else (quiet.get(s, False), marked.get(s, False)) for s in rule]
                    if all(x for x, _ in parts):
                        q = True
                        m = m or any(y for _, y in parts)
                if (q, m) != (quiet.get(nt, False), marked.get(nt, False)):
                    quiet[nt], marked[nt] = q, m
                    changed = True
        return quiet, marked

    def _skeleton(self, rule, quiet):
        """What a rule always prints: its items that cannot be absent or quiet."""
        out = []
        for sym in rule:
            if is_nonterminal(sym):
                if sym.startswith("__rep") and () in self.prods[sym]:
                    continue
                if not quiet.get(sym, False) or sym in self.info:
                    out.append(sym)
            elif sym not in LAYOUT and sym[1:-1] not in PUNCTUATION:
                out.append(sym)
        return tuple(out)


# Tokens ---------------------------------------------------------------------

# The token kinds a grammar terminal of the same name matches; every other
# token matches its quoted spelling.
KIND_TERMINALS = ("IDENT", "INT", "FLOAT", "STRING", "INTERP_STRING", "DOLLAR_PARAM",
                  "REFUSAL_TEXT", "NEWLINE", "EOF")


SHIFT_HALF = {"SHL": '"<"', "SHR": '">"'}
# Pseudo-terminals, never written in the grammar: a `<` or `>` directly after
# one of its own kind, with nothing between them.
SHIFT_SECOND = {"SHL": "SHL_SECOND", "SHR": "SHR_SECOND"}
SECOND_OF = {"LT": "SHL_SECOND", "GT": "SHR_SECOND"}


def adjacent(a, b):
    return a.line == b.line and b.column == a.column + len(a.value)


def chart_terms(tokens):
    """Each token's terminals, the shift halves included."""
    terms = [token_terms(t) for t in tokens]
    for k in range(1, len(tokens)):
        a, b = tokens[k - 1], tokens[k]
        if b.kind in SECOND_OF and a.kind == b.kind and (
                adjacent(a, b) or not applies("syntax.lex.shift-adjacent")):
            terms[k].add(SECOND_OF[b.kind])
    return terms


def token_terms(tok):
    """The set of grammar terminals this token satisfies."""
    terms = set()
    if tok.kind in KIND_TERMINALS:
        terms.add(tok.kind)
    if tok.kind == "IDENT":
        terms.add("'" + tok.value + "'")
    elif tok.kind == "HASH_DIRECTIVE":
        terms.add('"#' + tok.value + '"')
    elif tok.kind not in KIND_TERMINALS:
        terms.add('"' + tok.value + '"')
    return terms


OPENERS = ("LPAREN", "LBRACKET", "LBRACE")
CLOSERS = ("RPAREN", "RBRACKET", "RBRACE")


# What a generic list reads as: arguments after a type's path, a layout query's
# word or an expression's name, and parameters after a declaration's name.
LIST_STARTS = ("generic-args", "generic-params")


# What a `<` after a prefix opens, by `list_kind`.
COMMITTED = "committed"
CAST_LIST = "cast"


def list_kind(g, start, prefix):
    """What a `<` after `prefix` opens: CAST_LIST when some reading ends a cast
    target at the `<`, so that it may compare the cast instead; COMMITTED when
    every reading takes it in a type, a declaration head or a layout query,
    never after an expression's name; otherwise None
    (syntax.rule.generic-or-less).

    The chart decides where a `:` or `->` leads a type, so a label's `:` in an
    argument, a field initializer, a payload, a map entry or a named tuple does
    not (syntax.rule.generic-close-split).
    """
    chart = Chart(g, start, prefix)
    hosts = set()
    for nt, ai, dot, _ in chart.frontier:
        alt = g.prods[nt][ai]
        if dot < len(alt) and alt[dot] in LIST_STARTS:
            hosts.add(g.owner[nt][0] if nt.startswith("__") else nt)
    if not hosts:
        return None
    if applies("syntax.rule.generic-or-less") and any(
            nt == CAST_TARGET and len(prefix) in ends for (nt, _), ends in chart.ends.items()):
        return CAST_LIST
    return COMMITTED if hosts.isdisjoint(GENERIC_HOSTS) else None


def cast_follows(g, terms):
    """Whether a token with these terminals can come after a cast target's
    generic list: it continues the target or follows the cast expression, by
    the FOLLOW set the productions give (syntax.rule.generic-or-less). The end
    of a text that stops short of EOF, `terms` None, qualifies too."""
    return terms is None or not terms.isdisjoint(g.cast_list_follow)


def generic_close(tokens, i):
    """(j, closes, newlines) for the `<` at i: the token j holding the `>` that
    closes it, how many lists the leading `>`s of a `>=` or `>>=` at j close (0
    for a plain `>`), and the NEWLINEs between; (None, 0, []) when nothing can
    close it. Every derivation of a list holds its brackets balanced, so a `<`
    or `>` inside a bracket is never one of the list's, and a closer the list
    did not open ends the search. Which tokens a list may hold is the chart's
    to decide (`keeps`)."""
    depth = 0
    inside = []
    j = i
    while j < len(tokens):
        t = tokens[j].kind
        if t == "LT":
            depth += 1
        elif t == "GT":
            depth -= 1
            if depth == 0:
                return j, 0, inside
        elif t in ("GTE", "SHR_ASSIGN"):
            closes = 1 if t == "GTE" else 2
            return (j, closes, inside) if depth == closes else (None, 0, [])
        elif t == "NEWLINE":
            inside.append(j)
        elif t in OPENERS:
            close = matching_close(tokens, j)
            if close is None:
                break
            inside.extend(k for k in range(j, close) if tokens[k].kind == "NEWLINE")
            j = close
        elif t in CLOSERS:
            break
        j += 1
    return None, 0, []


def matching_close(tokens, i):
    """The index of the bracket closing the `(`, `[` or `{` at i, or None."""
    opener = tokens[i].kind
    closer = CLOSERS[OPENERS.index(opener)]
    depth = 0
    for j in range(i, len(tokens)):
        if tokens[j].kind == opener:
            depth += 1
        elif tokens[j].kind == closer:
            depth -= 1
            if depth == 0:
                return j
    return None


def binding_target_end(tokens, i):
    """The index after the binding target at i, a name or a parenthesized
    pattern, or None when none starts there (syntax.rule.borrow-form)."""
    if i >= len(tokens):
        return None
    if tokens[i].kind == "IDENT":
        return i + 1
    if tokens[i].kind == "LPAREN":
        close = matching_close(tokens, i)
        return None if close is None else close + 1
    return None


def generic_lists(g, start, tokens):
    """The tokens with each generic list the parser keeps read whole.

    A list after a name is kept when, read without its line breaks, it parses
    and is followed by `(`, `.` or `{`, or when the parser has committed to it
    (`list_kind`); a cast target's list is kept when it parses as generic
    arguments and the token after it passes `cast_follows`. A kept list drops
    its line breaks (section 2.4 rule 2, syntax.rule.generic-or-less). A list
    whose close is the leading `>` of a `>=` or `>>=` is kept only by those
    last two, and then the token is split (syntax.rule.generic-close-split); so
    `let v: Vector<Int>= w` splits and `f(a: a < b, b: b >= a)` does not.
    Lists are taken left to right, so each `list_kind` chart reads a prefix
    already prepared.
    """
    out = list(tokens)
    i = 1
    while i < len(out):
        if out[i].kind != "LT" or out[i - 1].kind != "IDENT":
            i += 1
            continue
        close, closes, inside = generic_close(out, i)
        if close is None or not (inside or closes) \
                or (closes and not applies("syntax.rule.generic-close-split")):
            i += 1
            continue
        tc = out[close]
        parts = [Token("GT", ">", tc.line, tc.column + k) for k in range(closes)]
        parts.append(Token("ASSIGN", "=", tc.line, tc.column + closes))
        span = [t for t in out[i:close] if t.kind != "NEWLINE"]
        span += parts[:closes] if closes else [tc]
        follow = parts[closes] if closes else (out[close + 1] if close + 1 < len(out) else None)
        if keeps(g, start, out[:i], span, follow):
            if closes:
                out[close:close + 1] = parts
            for k in reversed(inside):
                del out[k]
        i += 1
    return out


def keeps(g, start, prefix, span, follow):
    """Whether the list `span`, a `<` after `prefix` followed by the token
    `follow` (None at the end), is kept; see `generic_lists`."""
    parses = [s for s in LIST_STARTS if Chart(g, s, span).accepted]
    if not parses:
        return False
    after = follow.value if follow is not None else None
    kind = list_kind(g, start, prefix)
    if kind == CAST_LIST:
        return "generic-args" in parses \
            and cast_follows(g, None if follow is None else token_terms(follow))
    return after in GENERIC_FOLLOW or kind == COMMITTED


def bracket_newlines(tokens):
    """The tokens without the NEWLINEs inside `(` `)` and `[` `]` (section 2.4
    rule 1)."""
    out = []
    stack = []
    for tok in tokens:
        if tok.kind == "NEWLINE":
            if stack and stack[-1] in ("LPAREN", "LBRACKET"):
                continue
        elif tok.kind in ("LPAREN", "LBRACKET", "LBRACE"):
            stack.append(tok.kind)
        elif tok.kind in ("RPAREN", "RBRACKET", "RBRACE"):
            if stack:
                stack.pop()
        out.append(tok)
    return out


def prepare(g, tokens, start="source-file"):
    """The token stream the grammar reads from `start`: the NEWLINEs section 2.4
    makes insignificant removed, and generic closes split. Rule 1 comes first,
    so the chart behind a committed list reads a prefix it can parse."""
    return generic_lists(g, start, bracket_newlines(tokens))


# Earley ---------------------------------------------------------------------

class Chart:
    """One Earley pass: whether `start` spans the input, how far it got,
    `ends[(nt, i)]`, the positions where a completed `nt` from `i` ends, and
    `frontier`, the items at the end of the input, which say what a prefix's
    readings take next.

    A `restrict`ed chart applies the two rules that decide by the token after
    a construct as the chart runs, not as filters: an open range completes
    only before a token that lets it end, and a place form never before a
    binding's `=`. Such a chart stops where those rules refuse, and `Stops`
    reads the rule that decides there."""

    def __init__(self, g, start, tokens, keep=False, restrict=False):
        self.g = g
        self.start = start
        self.tokens = tokens
        self.terms = chart_terms(tokens)
        # With `keep`, the items, the waiting items and the completions of every
        # position stay, for `prefix_depths` and `Stops`, and every rule is
        # predicted; without, only those the next token can begin.
        self.keep = keep
        self.restrict = restrict
        self.accepted, self.furthest, self.ends, self.frontier = self._run()

    def _blocked(self, nt, ai, origin, i):
        """Whether a restricted chart withholds the completion of rule ai of nt
        over [origin, i) (syntax.rule.range-open-end, syntax.rule.borrow-form)."""
        toks = self.tokens
        t = toks[i] if i < len(toks) else None
        if (nt, ai) in self.g.open_ends:
            return t is not None and t.kind not in ("NEWLINE", "EOF") \
                and t.value not in OPEN_END_FOLLOW and applies("syntax.rule.range-open-end")
        if (nt, ai) in self.g.place_forms:
            return t is not None and t.value == "=" and toks[origin + 1].kind in ("LET", "VAR") \
                and binding_target_end(toks, origin + 2) == i and applies("syntax.rule.borrow-form")
        return False

    def _run(self):
        g, n = self.g, len(self.tokens)
        items = [set() for _ in range(n + 1)]
        agenda = [[] for _ in range(n + 1)]
        waiting = [dict() for _ in range(n + 1)]
        done = [dict() for _ in range(n + 1)]
        prods, nullable = g.prods, g.nullable

        def add(i, item):
            if item not in items[i]:
                items[i].add(item)
                agenda[i].append(item)

        for ai in range(len(prods[self.start])):
            add(0, (self.start, ai, 0, 0))
        furthest = 0
        for i in range(n + 1):
            here, held, work, waits, ended = self.terms[i] if i < n else (), items[i], agenda[i], waiting[i], done[i]
            # None at the end of the input, where the frontier holds every rule.
            begin = g.terminals.intersection(here) if i < n and not self.keep else None
            for item in work:
                nt, ai, dot, origin = item
                alt = prods[nt][ai]
                if dot < len(alt):
                    sym = alt[dot]
                    if is_nonterminal(sym):
                        if sym == NEVER:
                            continue
                        wait = waits.get(sym)
                        if wait is None:
                            # The first item to wait for sym predicts it.
                            waits[sym] = [item]
                            for bj in range(len(prods[sym])) if begin is None else g.predicted(sym, begin):
                                new = (sym, bj, 0, i)
                                if new not in held:
                                    held.add(new)
                                    work.append(new)
                        else:
                            wait.append(item)
                        # Nullable symbols, and completions made before this wait.
                        if sym in nullable or i in ended.get(sym, ()):
                            add(i, (nt, ai, dot + 1, origin))
                    elif sym in here:
                        add(i + 1, (nt, ai, dot + 1, origin))
                        furthest = i + 1
                else:
                    if self.restrict and self._blocked(nt, ai, origin, i):
                        continue
                    ended.setdefault(nt, set()).add(origin)
                    for (pnt, pai, pdot, porigin) in tuple(waiting[origin].get(nt, ())):
                        new = (pnt, pai, pdot + 1, porigin)
                        if new not in held:
                            held.add(new)
                            work.append(new)
        ends = {}
        for j in range(n + 1):
            for nt, origins in done[j].items():
                for o in origins:
                    ends.setdefault((nt, o), set()).add(j)
        accepted = n in ends.get((self.start, 0), ())
        if self.keep:
            self.items, self.waiting, self.done = items, waiting, done
        return accepted, furthest, ends, items[n]


# Trees ----------------------------------------------------------------------

class Derivation:
    """One derivation of nonterminal `nt` by rule `ai` over tokens [i, j).

    `kids` holds a Derivation per nonterminal and a token index per terminal;
    `tree` is the node it builds (tuples: ("node", kind, kids), ("tok", text),
    ("splice", kids) for a production that builds no node of its own).
    """
    __slots__ = ("nt", "ai", "i", "j", "kids", "tree")

    def __init__(self, nt, ai, i, j, kids, tree):
        self.nt, self.ai, self.i, self.j, self.kids, self.tree = nt, ai, i, j, kids, tree


def is_tok(c):
    return isinstance(c, tuple) and c[0] == "tok"


class Forest:
    """Every distinct tree the chart holds for a span, up to TREE_CAP per span.

    Building a span records the rules that refused a derivation of it, and the
    spans inside it that turned out to have no tree, so `refusal` can name the
    rule behind a text no tree survives.
    """

    def __init__(self, chart, skip=()):
        self.c = chart
        self.memo = {}
        self.ordered = {}
        self.active = set()
        self.building = []
        self.refused = collections.defaultdict(set)
        self.dead = collections.defaultdict(set)
        self.filters = collections.defaultdict(list)
        for nt, method, rule in FILTERS:
            if applies(rule) and rule not in skip:
                self.filters[nt].append((getattr(self, method), rule))

    def derivations(self, nt, i, j):
        key = (nt, i, j)
        if key in self.memo:
            return self.memo[key]
        if key in self.active:
            return []
        self.active.add(key)
        self.building.append(key)
        out = []
        for ai, alt in enumerate(self.c.g.prods[nt]):
            for kids in self._seq(alt, 0, i, j):
                tree = self._build(nt, ai, [k[0] for k in kids])
                d = Derivation(nt, ai, i, j, tuple(k[1] for k in kids), tree)
                # A refused derivation is dropped before it counts against the cap.
                why = self._refusal(d)
                if why is not None:
                    self.refused[key].add(why)
                    continue
                out.append(d)
                if len(out) >= TREE_CAP:
                    break
        self.building.pop()
        self.active.discard(key)
        if nt in PREFERENCES and any(applies(r) for r in PREFERENCES[nt][1]):
            preferred = PREFERENCES[nt][0]
            kept = [d for d in out
                    if self.c.g.alternative(nt, d.ai).effective_name == preferred]
            out = kept or out
        uniq = []
        seen = set()
        for d in out:
            if d.tree not in seen:
                seen.add(d.tree)
                uniq.append(d)
        self.memo[key] = uniq
        return uniq

    def _real_kids(self, d):
        out = []
        for k in d.kids:
            if isinstance(k, int):
                out.append(k)
            elif k.nt.startswith("__"):
                out.extend(self._real_kids(k))
            else:
                out.append(k)
        return out

    def refusal(self, key):
        """(token index, rule) behind a span with no tree, or None when no rule
        refused anything on the way to it. Every reading of the span failed, so
        each refusal under it explains one; like the chart's own error, the
        report is the reading that got furthest."""
        found = self.refusals(key)
        return max(found) if found else None

    def refusals(self, key):
        """Every (token index, rule) that refused a reading under a span with
        no tree."""
        found = set()
        seen = {key}
        pending = [key]
        while pending:
            cur = pending.pop()
            if self.memo.get(cur):
                continue
            found |= self.refused.get(cur, set())
            for child in self.dead.get(cur, ()):
                if child not in seen:
                    seen.add(child)
                    pending.append(child)
        return found

    def _refusal(self, d):
        for stands, rule in self.filters.get(d.nt, ()):
            at = stands(d)
            if at is not None:
                return at, rule
        return None

    # Helpers over one derivation --------------------------------------------

    def _alt(self, d):
        return self.c.g.alternative(d.nt, d.ai).effective_name

    def _token(self, k):
        """The token at index k, or None past the end of the input."""
        return self.c.tokens[k] if k < len(self.c.tokens) else None

    def _after(self, d):
        """The spelling of the token after d, or None at the end of the input."""
        t = self._token(d.j)
        return None if t is None else t.value

    def _kids_named(self, d, nt):
        return [k for k in self._real_kids(d) if not isinstance(k, int) and k.nt == nt]

    def _descendants(self, d, nt):
        """Every derivation of nt under d, in source order."""
        out = []
        for k in self._real_kids(d):
            if isinstance(k, int):
                continue
            if k.nt == nt:
                out.append(k)
            else:
                out.extend(self._descendants(k, nt))
        return out

    def _word(self, d, word):
        """The index of the token spelled `word` among d's own tokens, or None."""
        for k in self._real_kids(d):
            if isinstance(k, int) and self.c.tokens[k].value == word:
                return k
        return None

    def _params(self, d):
        """The params of a declaration, in order."""
        lists = self._kids_named(d, "param-list")
        return self._kids_named(lists[0], "param") if lists else []

    def _hop(self, hop):
        """(kind, leaf derivation) of one hop: `member` for a member or optional
        member, `call`, `call-trailing` for a call with a trailing closure,
        `trailing`, or `other`."""
        while hop.nt not in LEAF_HOPS and len(hop.kids) == 1 \
                and isinstance(hop.kids[0], Derivation):
            hop = hop.kids[0]
        kind = LEAF_HOPS.get(hop.nt, "other")
        if kind == "call" and self._alt(hop) == "syntax.expr.call.paren-trailing":
            kind = "call-trailing"
        return kind, hop

    def _closure_start(self, hop):
        """The `{` of the trailing closure a trailing or call-trailing hop holds,
        or None in a partial hop (`Stops._survives`) whose closure is not yet
        read: a closure not begun refuses nothing."""
        closures = self._kids_named(hop, "closure-literal")
        return closures[-1].i if closures else None

    def _has_generic_args(self, d):
        return bool(self._kids_named(d, "generic-args"))

    # Filters: None when the derivation stands, else the token it is refused at.

    def _generic_or_less(self, d):
        """A `<` after a name compares only when no generic list from it parses
        and is followed by `(`, `.` or `{`, or after a cast target by a token
        `_cast_list_follows` takes (syntax.rule.generic-or-less)."""
        toks = self.c.tokens
        kids = self._real_kids(d)
        for n, k in enumerate(kids):
            if isinstance(k, int) or k.nt != "compare-op":
                continue
            p = k.kids[0]
            if toks[p].value != "<" or p == 0 or toks[p - 1].kind != "IDENT":
                continue
            cast = any(t.j == p for t in self._descendants(kids[n - 1], CAST_TARGET))
            follows = self._cast_list_follows if cast else self._name_list_follows
            if any(follows(e) for e in self.c.ends.get(("generic-args", p), ())):
                return p
        return None

    def _name_list_follows(self, e):
        return e < len(self.c.tokens) and self.c.tokens[e].value in GENERIC_FOLLOW

    def _cast_list_follows(self, e):
        return cast_follows(self.c.g, self.c.terms[e] if e < len(self.c.tokens) else None)

    def _cast_list(self, d):
        """A generic list after a complete cast target stands only when the
        token after it can follow there (syntax.rule.generic-or-less)."""
        complete = self.c.ends.get((CAST_TARGET, d.i), ())
        for k in self._descendants(d, "generic-args"):
            if k.i in complete and not self._cast_list_follows(k.j):
                return k.i
        return None

    def _generic_kept(self, d):
        """In an expression, a generic list after a name or member stands only
        when `(`, `.` or `{` follows it (syntax.rule.generic-or-less)."""
        if self._has_generic_args(d) and self._after(d) not in GENERIC_FOLLOW:
            return self._kids_named(d, "generic-args")[0].i
        return None

    def _trailing_closure(self, d):
        """A trailing closure attaches only to a name, member or implicit-member
        callee, and at most once (syntax.rule.trailing-closure)."""
        kids = [k for k in self._real_kids(d) if not isinstance(k, int)]
        callee = self._alt(kids[0]) in TRAILING_CALLEES
        for hop in kids[1:]:
            kind, leaf = self._hop(hop)
            if kind in ("trailing", "call-trailing") and not callee:
                at = self._closure_start(leaf)
                if at is not None:
                    return at
            callee = kind == "member"
        return None

    def _head_restriction(self, d):
        """No trailing closure at a head's outer level, and no generic list kept
        by the `{` that begins the body (syntax.rule.head-restriction)."""
        pending = [d]
        while pending:
            cur = pending.pop()
            for k in cur.kids:
                if isinstance(k, int):
                    continue
                if k.nt in HEAD_RESETS and applies("syntax.rule.head-reset"):
                    continue
                if k.nt in LEAF_HOPS:
                    kind, _ = self._hop(k)
                    at = self._closure_start(k) if kind in ("trailing", "call-trailing") else None
                    if at is not None:
                        return at
                if k.nt in GENERIC_HOSTS and self._has_generic_args(k) \
                        and self._after(k) == "{":
                    return k.j
                pending.append(k)
        return None

    def _borrow_form(self, d):
        """`borrow let` or `borrow var` and a name or a parenthesized pattern
        followed by `=` is a binding, never the place form; a bare `borrow`
        binds nothing (syntax.rule.borrow-form)."""
        toks = self.c.tokens
        if self._after(d) != "=" or toks[d.i + 1].kind not in ("LET", "VAR"):
            return None
        return d.i if binding_target_end(toks, d.i + 2) == d.j else None

    def _head_binding(self, d):
        """At an `if` or `while` head, `borrow let` or `borrow var`, a binding
        target and `=` is the optional-place unwrap, and at a `guard` head the
        refused binding, so the condition that reads them as a `borrow` block
        is refused (syntax.rule.borrow-form)."""
        head = self._condition_head(d)
        if head is None:
            return None
        toks = self.c.tokens
        if toks[head.i].kind != "BORROW" or toks[head.i + 1].kind not in ("LET", "VAR"):
            return None
        end = binding_target_end(toks, head.i + 2)
        if end is not None and end < head.j and toks[end].value == "=":
            return head.i
        return None

    def _condition_head(self, d):
        """The condition an `if` head, a conditional `while` or a boolean
        `guard` holds, or None for another alternative of theirs. A chain
        begins with its first condition."""
        if d.nt in ("condition-chain", "guard-chain"):
            return d
        alt = self._alt(d)
        if alt == "syntax.expr.if-head.condition":
            return d
        if alt not in ("syntax.expr.while.conditional", "syntax.stmt.guard-condition"):
            return None
        for k in d.kids:
            if not isinstance(k, int) and k.nt == "head-expr":
                return k
        return None

    def _chain_assignment(self, d):
        """A chained assignment is a chain's last condition, so a `&&` after its
        value is refused at the `&&` (syntax.rule.chain-assignment)."""
        for binding, _ in self._assignments(d):
            if binding.j < d.j:
                return binding.j
        return None

    def _loop_assignment(self, d):
        """A `while` chain takes no chained assignment, so one is refused at its
        `=` (syntax.rule.chain-assignment)."""
        for chain in self._kids_named(d, "condition-chain"):
            for _, subject in self._assignments(chain):
                return self._word(subject, "=")
        return None

    def _assignments(self, chain):
        """(binding, subject) of each chained assignment a chain tests itself, a
        construct nested in one of its conditions left out."""
        out = []
        for k in self._real_kids(chain):
            if isinstance(k, int) or k.nt == "chain-condition":
                continue
            if k.nt != "optional-binding":
                out.extend(self._assignments(k))
                continue
            out.extend((k, subject) for subject in self._kids_named(k, "binding-subject")
                       if self._alt(subject) != "syntax.stmt.binding-subject.value")
        return out

    def _try_block(self, d):
        """`try` directly followed by `{` is a try block (syntax.rule.try-block)."""
        k = d.i + 1
        while k < d.j and self.c.tokens[k].kind == "NEWLINE":
            k += 1
        return k if self.c.tokens[k].value == "{" else None

    def _infinite_loop(self, d):
        """A `{` right after `while` begins the infinite loop's body, never a
        condition; and a token on the line after that body is refused there
        when a conditional reading from the same `while` goes on through it to
        a body, whatever else could read it (syntax.rule.infinite-loop)."""
        toks = self.c.tokens
        alt = self._alt(d)
        if alt == "syntax.expr.while.conditional":
            head = self._kids_named(d, "head-expr")[0]
            return head.i if toks[head.i].value == "{" else None
        if alt != "syntax.expr.while.infinite":
            return None
        t = self._token(d.j)
        if t is None or t.kind in ("NEWLINE", "EOF"):
            return None
        if any(e > d.j for e in self.c.ends.get(("while-expr", d.i), ())):
            return d.j
        return None

    def _brace_condition(self, d):
        """The refused form's condition starts with a brace, so the form reads
        only what the conditional loop may not (syntax.rule.infinite-loop)."""
        head = self._kids_named(d, "head-expr")[0]
        return head.i if self.c.tokens[head.i].value != "{" else None

    def _lends_word(self, d):
        """`lends` is the operator only before `self` or a name
        (syntax.rule.contextual-words)."""
        t = self.c.tokens[d.i + 1]
        return None if t.kind == "IDENT" or t.value == "self" else d.i

    def _static_assert_word(self, d):
        """A statement that starts `static_assert (` is the assertion, never a
        call, an assignment or any other statement, and so is an arm body,
        which means what the same statement in braces means: one token of
        lookahead decides (syntax.rule.contextual-words, syntax.rule.arm-body)."""
        toks = self.c.tokens
        if toks[d.i].value != "static_assert" or toks[d.i].kind != "IDENT" \
                or toks[d.i + 1].value != "(":
            return None
        if any(k.i == d.i for k in self._descendants(d, "static-assert")):
            return None
        return d.i

    def _block_tail(self, d):
        """A loop that starts a statement, or an arm body, is the whole of it,
        never an operand that continues on its line (syntax.rule.block-tail).
        Only the leftmost chain of derivations can hold a loop starting there."""
        cur = d
        while True:
            first = next((k for k in cur.kids if isinstance(k, int) or k.i < k.j), None)
            if first is None or isinstance(first, int):
                return None
            if first.nt in LOOPS:
                return first.j if first.j < d.j else None
            cur = first

    def _arm_body(self, d):
        """An arm body that starts with `{` is a block (syntax.rule.arm-body)."""
        if self._alt(d) != "syntax.expr.arm-body.block" and self.c.tokens[d.i].value == "{":
            return d.i
        return None

    def _cast_question(self, d):
        """No `??` after a cast target, and no second `?` after its own
        (syntax.rule.cast-target-question)."""
        if self._alt(d) != "syntax.expr.cast-suffix.cast":
            return None
        after = self._after(d)
        target = self._kids_named(d, "cast-target")[0]
        if after == "??" or (after == "?"
                             and self._alt(target) == "syntax.type.cast-target.optional"):
            return d.j
        return None

    def _range_open_end(self, d):
        """A range omits its upper bound only before a closing token, a
        separator, a line break or the end of input (syntax.rule.range-open-end)."""
        if d.nt == "range-upto" and self._alt(d) != "syntax.expr.range-upto.full":
            return None
        t = self._token(d.j)
        if t is None or t.kind in ("NEWLINE", "EOF") \
                or t.value in OPEN_END_FOLLOW:
            return None
        return d.j

    def _discard_binding(self, d):
        """No `var` binding is named `_`, which binds nothing to mutate
        (syntax.rule.discard-binding); `var _ = e` is the refused statement."""
        offset = VAR_BINDINGS.get(self._alt(d))
        if offset is None:
            return None
        name = self._token(d.i + offset)
        if name is None or name.kind != "IDENT" or name.value != "_":
            return None
        return d.i + offset

    def _extern_abi(self, d):
        """The ABI string is "C" (syntax.rule.extern-abi)."""
        return None if self.c.tokens[d.i + 1].value == "C" else d.i + 1

    def _attribute_position(self, d):
        """Each attribute on a declaration it may stand on, once
        (syntax.rule.attribute-position)."""
        allowed = ATTRIBUTE_HOSTS.get(self._alt(d))
        lists = self._kids_named(d, "attribute-list")
        if allowed is None or not lists:
            return None
        needs = ATTRIBUTE_NEEDS_BODY.get(self._alt(d))
        bodiless = needs is not None and not self._descendants(d, needs)
        seen = set()
        for attr in self._kids_named(lists[0], "attribute"):
            name = ATTRIBUTE_NAMES[self._alt(attr)]
            if bodiless and name not in ATTRIBUTE_REPEATS:
                return lists[0].i
            if name not in allowed or (name in seen and name not in ATTRIBUTE_REPEATS):
                return attr.i
            seen.add(name)
        return None

    def _name_touch(self, d):
        """The words and separators of a name touch (syntax.rule.lint-name)."""
        toks = self.c.tokens
        for k in range(d.i + 1, d.j):
            if not adjacent(toks[k - 1], toks[k]):
                return k
        return None

    def _warns_none(self, d):
        """After `warns:`, `none` alone is the none form, never a category's
        name (syntax.rule.test-form)."""
        if self._alt(d) == "syntax.test.warns.key" and d.j == d.i + 3 \
                and self.c.tokens[d.i + 2].value == "none":
            return d.i + 2
        return None

    def _receiver_and_static(self, d):
        """A receiver only as a method's first parameter; a method or
        requirement has one exactly when it is not `static`
        (syntax.rule.receiver-and-static)."""
        params = self._params(d)
        receivers = [params[n].i for n, p in enumerate(params) if self._alt(p) in RECEIVERS]
        lists = self._kids_named(d, "attribute-list")
        head = lists[0].j if lists else d.i
        if d.nt in ("func-decl", "init-decl", "init-requirement") or self.c.tokens[head].value == "static":
            return receivers[0] if receivers else None
        if not receivers:
            return d.i
        misplaced = [at for at in receivers if at != params[0].i]
        return misplaced[0] if misplaced else None

    def _effect_placement(self, d):
        """`consumes` only on a method with a `&var self` receiver, and no
        `borrows` on `init` (syntax.rule.effect-slot)."""
        slot = self._kids_named(d, "effect-slot")[0]
        consumes = self._word(slot, "consumes")
        if d.nt in ("init-decl", "init-requirement") and self._kids_named(slot, "borrows-effect"):
            return self._kids_named(slot, "borrows-effect")[0].i
        if consumes is None:
            return None
        params = self._params(d)
        if d.nt == "method-decl" and params and self._exclusive_receiver(params[0]):
            return None
        return consumes

    def _exclusive_receiver(self, param):
        receivers = self._kids_named(param, "receiver")
        return bool(receivers) and self._alt(receivers[0]) == "syntax.decl.receiver.exclusive"

    def _requirement_consumes(self, d):
        """A trait requirement is never `consumes` (syntax.rule.requirement-borrows)."""
        return self._word(self._kids_named(d, "effect-slot")[0], "consumes")

    def _try_route_case(self, d):
        """A routing clause names an enum and a case (syntax.rule.try-route-case)."""
        path = self._kids_named(d, "path")[0]
        names = [k for k in self._real_kids(path)
                 if isinstance(k, int) and self.c.tokens[k].kind == "IDENT"]
        return path.i if len(names) < 2 else None

    def _import_effect_only(self, d):
        """`as _` stands on a whole-module import that is not `public`
        (syntax.rule.import-effect-only): an alias `_` in a selective import and
        a re-export of an effect-only import are refused at the `_`."""
        if self._alt(d) == "syntax.decl.import-symbol.alias":
            name = self._real_kids(d)[-1]
            if self.c.tokens[name].value == "_":
                return name
            return None
        if self._alt(d) != "syntax.decl.import.reexport":
            return None
        for target in self._descendants(d, "import-target"):
            if self._alt(target) == "syntax.decl.import-target.effect-only":
                return self._real_kids(target)[-1]
        return None

    def _import_names(self, d):
        """A selective import binds each local name once (syntax.rule.import-names)."""
        seen = set()
        for symbol in self._descendants(d, "import-symbol"):
            names = [k for k in self._real_kids(symbol)
                     if isinstance(k, int) and self.c.tokens[k].kind == "IDENT"]
            local = self.c.tokens[names[-1]].value
            if local in seen:
                return symbol.i
            seen.add(local)
        return None

    def _sorted_ends(self, sym, pos):
        """The positions a completed `sym` from `pos` ends at, in order."""
        found = self.ordered.get((sym, pos))
        if found is None:
            found = self.ordered[(sym, pos)] = sorted(self.c.ends.get((sym, pos), ()))
        return found

    def _continues(self, alt, k, pos, j):
        """Whether the symbols of alt from k can take the next token at pos,
        looking past those that can only be empty there."""
        while k < len(alt):
            sym = alt[k]
            if not is_nonterminal(sym):
                return pos < j and sym in self.c.terms[pos]
            ends = self._sorted_ends(sym, pos)
            if not ends or ends[0] > j:
                return False
            # No end comes before pos, so the first two say whether one past it
            # is within j.
            if ends[0] > pos or (len(ends) > 1 and ends[1] <= j):
                return True
            k += 1
        return pos == j

    def _seq(self, alt, k, pos, j):
        if k == len(alt):
            if pos == j:
                yield []
            return
        sym = alt[k]
        if not is_nonterminal(sym):
            if pos < j and sym in self.c.terms[pos]:
                for rest in self._seq(alt, k + 1, pos + 1, j):
                    yield [(("rawtok", self.c.tokens[pos].value, pos), pos)] + rest
            return
        for e in self._sorted_ends(sym, pos):
            if e > j:
                break
            # A span the rest of the sequence cannot follow is in no tree, and
            # explains no refusal: it fails at the chart's level.
            if not self._continues(alt, k + 1, e, j):
                continue
            subs = self.memo.get((sym, pos, e))
            if subs is None:
                subs = self.derivations(sym, pos, e)
            if not subs:
                self.dead[self.building[-1]].add((sym, pos, e))
                continue
            for rest in self._seq(alt, k + 1, e, j):
                for s in subs:
                    yield [(s.tree, s)] + rest

    def _build(self, nt, ai, kids):
        """The node a derivation builds from its kids' (section 1, Nodes).

        A `node=-` production passes its kids on; a production that names a
        node builds it, except that a chain alternative with one operand passes
        the operand on. Hop chains nest one node per hop
        (syntax.rule.postfix-per-hop): the postfix chains, the assignment
        targets, a `move` operand's place path and a run of casts; each run of
        an optional chain in them is an OptionalChain node (`nest`).
        """
        g = self.c.g
        alt = g.prods[nt][ai]
        flat = []
        for k, kid in enumerate(kids):
            if kid[0] == "rawtok":
                flat.append(("tok", kid[1], kid[2], g.shown(nt, alt[k])))
            elif kid[0] == "splice":
                flat.extend(kid[1])
            else:
                flat.append(kid)
        if nt.startswith("__"):
            if nt.startswith(SHIFT_AUX):
                # The two halves of a shift are one operator.
                first = flat[0]
                return ("splice", (("tok", first[1] * 2, first[2], True),))
            return ("splice", tuple(flat))
        p = g.info[nt]
        name, node = p.name, p.node
        if name in JOINED_NAMES:
            first = flat[0]
            return ("splice", (("tok", "".join(t[1] for t in flat), first[2], True),))
        if name in SUFFIXED and flat and not is_tok(flat[0]):
            # Each `?` wraps the type once and a `??` twice (section 5), so a
            # layer is an OptionalType node whatever token wrote it.
            base = flat[0]
            for c in flat[1:]:
                mark = c[1] if is_tok(c) else c[2][0][1]
                for _ in range(len(mark)):
                    base = ("node", OPTIONAL_TYPE, (base,), "")
            return base
        if nt in HOP_CHAINS and flat:
            return nest(flat, g.run_opens, g.run_closes)
        nodes = [c for c in flat if not is_tok(c)]
        toks = [c for c in flat if is_tok(c)]
        if node == "-":
            # A group's parentheses, and the end of input after a segment's
            # expression, hold nothing the node lacks; parentheses a flagged
            # production shows are leaves, and stay.
            if len(nodes) == 1 and all(t[1] in ("(", ")", "") and not t[3] for t in toks):
                return nodes[0]
            return ("splice", tuple(flat))
        if node in CHAINS and g.chain_alternative(nt, ai) and len(nodes) == 1 and not toks:
            return nodes[0]
        suffix = g.suffix(nt, ai)
        if nt == "cast-expr":
            return cast_chain(flat)
        if nt == "move-expr":
            chain = nest(nodes)
            return ("node", node, tuple([toks[0], chain] + toks[1:]), suffix)
        return ("node", node, tuple(flat), suffix)


# Hop chains written as a base and its hops, whose nodes nest one per hop.
HOP_CHAINS = ("postfix-expr", "projection-target", "call-target", "optional-chain-target")
SHIFT_AUX = ("__shl", "__shr")
# The hops that open a run of an optional chain, and those that close an open
# one; the end of the chain closes it too (syntax.rule.optional-chain-run).
RUN_OPENS = ("syntax.expr.optional-member",)
RUN_CLOSES = ("syntax.expr.tuple-index", "syntax.expr.subscript", "syntax.expr.force")
OPTIONAL_CHAIN = "OptionalChain"


def nest(items, opens=(), closes=()):
    """The base node, wrapped by each hop node after it in turn, and each run
    of an optional chain, from the base to the hop before the one that closes
    it, wrapped in one OptionalChain node. `opens` and `closes` are the Kinds of
    the hops that open and close a run."""
    base = items[0]
    running = False
    for hop in items[1:]:
        if is_tok(hop):
            continue
        if running and hop[1] in closes:
            base = ("node", OPTIONAL_CHAIN, (base,), "")
            running = False
        base = ("node", hop[1], (base,) + hop[2], hop[3])
        running = running or hop[1] in opens
    if running:
        base = ("node", OPTIONAL_CHAIN, (base,), "")
    return base


def cast_chain(flat):
    """A cast chain nested one `Cast` per `as`: the operand, then each hop's `as`
    and target."""
    base = flat[0]
    hop = []
    for c in flat[1:] + [None]:
        if c is None or (is_tok(c) and c[1] == "as" and hop):
            base = ("node", "Cast", (base,) + tuple(hop), "")
            hop = []
        if c is not None:
            hop.append(c)
    return base


class Record:
    """The coverage data of one tree (see the module docstring)."""

    def __init__(self):
        self.alternatives = collections.Counter()
        self.cells = []

    def to_json(self):
        return {"alternatives": dict(sorted(self.alternatives.items())),
                "cells": [list(c) for c in self.cells]}

    def lines(self):
        """The record as text: each cell in tree order, then each alternative."""
        out = ["cell %s %s%s %s" % (c, ctx, " paren" if paren else "", pos)
               for c, ctx, paren, pos in self.cells]
        out += ["alternative %s %d" % (name, n) for name, n in sorted(self.alternatives.items())]
        return out


class Parse:
    """The result of parsing one token stream from one start symbol."""

    def __init__(self, g, start, tokens):
        self.g = g
        self.start = start
        self.tokens = tokens
        self.chart = Chart(g, start, tokens)
        self._derivations = None
        self._forest = None
        self._precedence = False

    @property
    def accepted(self):
        return self.chart.accepted

    def derivations(self):
        """One derivation per distinct tree, in a fixed order."""
        if self._derivations is None:
            if not self.accepted:
                self._derivations = []
            else:
                self._forest = Forest(self.chart)
                self._derivations = self._forest.derivations(self.start, 0, len(self.tokens))
        return self._derivations

    def refusal(self):
        """"L:C refused by RULE" for a text the chart accepts and the rules
        leave no tree, or None when no rule refused anything on the way."""
        if self.derivations() or self._forest is None:
            return None
        why = self._forest.refusal((self.start, 0, len(self.tokens)))
        if why is None:
            return None
        first = self.precedence()
        at, rule = first[:2] if first else why
        t = self.tokens[min(at, len(self.tokens) - 1)]
        return "%d:%d refused by %s" % (t.line, t.column, rule)

    def refusal_rules(self):
        """The rules that refused some reading of a text the chart accepts and
        the rules leave no tree, sorted; `refusal` reports one of them."""
        if self.derivations() or self._forest is None:
            return []
        rules = {rule for _, rule in self._forest.refusals((self.start, 0, len(self.tokens)))}
        first = self.precedence()
        return sorted(rules | {first[1]} if first else rules)

    def precedence(self):
        """(token index, rule, end of the refused derivation) for the first
        PRECEDENCE rule that alone refuses some reading of a refused text, the
        reading that got furthest, or None. A reading that rule alone refuses
        is a tree of the text with the rule switched off; the refusals that
        name it can lie inside a span another reading gives a tree, where
        `Forest.refusals` does not look."""
        if self._precedence is not False:
            return self._precedence
        self._precedence = None
        if not self.derivations() and self._forest is not None:
            for rule in PRECEDENCE:
                forest = Forest(self.chart, skip={rule})
                found = []
                for d in forest.derivations(self.start, 0, len(self.tokens)):
                    for x in walk_real(self.g, d):
                        for nt, method, r in FILTERS:
                            if r == rule and x.nt == nt:
                                at = getattr(forest, method)(x)
                                if at is not None:
                                    found.append((at, x.j))
                if found:
                    at, end = max(found)
                    self._precedence = (at, rule, end)
                    break
        return self._precedence

    def documented(self, derivation):
        """{token index: the declaration a `///` run before it documents} for
        each token where a documentable declaration may be reached, the
        declaration named by the index it starts at. `@test` before a
        declaration stands where its attributes do, so a run may come before
        it or after it, and both reach the one declaration
        (syntax.rule.test-form)."""
        out = {}
        for d in walk_real(self.g, derivation):
            name = self.g.alternative(d.nt, d.ai).effective_name
            if name in DOCUMENTED:
                out[d.i] = d.i
            elif name == TEST_ONLY_DECLARATION:
                item = [k for k in d.kids if isinstance(k, Derivation)
                        and k.nt == "declaration-item"]
                if item and self.g.alternative(item[0].nt, item[0].ai).effective_name \
                        in DOCUMENTED:
                    out[d.i] = item[0].i
        return out

    def after_attributes(self, derivation):
        """The token indexes among or right after a documentable declaration's
        attributes: a `///` run reaching one of them stands after an attribute
        of its declaration, and documents nothing (GRAMMAR.md section 2.6)."""
        out = set()
        for d in walk_real(self.g, derivation):
            if self.g.alternative(d.nt, d.ai).effective_name not in DOCUMENTED:
                continue
            kids = list(d.kids)
            while kids:
                k = kids.pop()
                if not isinstance(k, Derivation):
                    continue
                if k.nt.startswith("__"):
                    kids.extend(k.kids)
                elif k.nt in ATTRIBUTE_LISTS:
                    out.update(range(k.i + 1, k.j + 1))
        return out

    def trees(self):
        return [d.tree for d in self.derivations()]

    def record(self, derivation, root_context=None):
        rec = Record()
        for d in walk_real(self.g, derivation):
            rec.alternatives[self.g.alternative(d.nt, d.ai).effective_name] += 1
        rec.cells = contexts.cells(self, derivation, root_context)
        return rec


# Stops ------------------------------------------------------------------------

# Rules decided at the token where the chart stops: (method of Stops, rule).
# The productions encode each, so no tree exists for a filter to refuse, and
# the rule is read from the chart's state at that token instead: what the
# readings of the text before it had built, and the token itself. A name
# decided there holds whatever follows the token.
STOPS = [
    ("_statement_separator", "syntax.rule.statement-separator"),
    ("_juxtaposition", "syntax.rule.juxtaposition"),
    ("_declaration_separator", "syntax.rule.declaration-separator"),
    ("_assignment_target", "syntax.rule.assignment-target"),
    ("_try_extent", "syntax.rule.try-extent"),
    ("_move_place", "syntax.rule.move-place"),
    ("_test_form", "syntax.rule.test-form"),
    ("_effect_slot", "syntax.rule.effect-slot"),
    ("_static_head", "syntax.rule.static-head"),
    ("_attribute_position", "syntax.rule.attribute-position"),
    ("_borrow_form", "syntax.rule.borrow-form"),
    ("_arm_body", "syntax.rule.arm-body"),
    ("_brace", "syntax.rule.brace"),
    ("_range_open_end", "syntax.rule.range-open-end"),
    ("_prefix_type_suffix", "syntax.rule.prefix-type-suffix"),
    ("_shift_adjacent", "syntax.lex.shift-adjacent"),
    ("_float_point", "syntax.lex.float-point"),
    ("_interpolation_whole", "syntax.rule.interpolation-whole"),
]
STOP_RULES = tuple(sorted({rule for _, rule in STOPS}))
# The lists a statement stands in, whose separator is `stmt-sep`
# (syntax.rule.statement-separator, syntax.rule.juxtaposition).
STATEMENT_LISTS = (("statement", "block-body"), ("refusal-unit-item", "refusal-unit"))
# Each declaration list: its item and the production holding it, one item a
# line (syntax.rule.declaration-separator).
DECLARATION_LISTS = (("top-level-item", "top-level-list"), ("trait-member", "trait-member-list"),
                     ("extension-member", "extension-member-list"),
                     ("extern-func", "extern-func-list"))
ASSIGNMENT_OPS = ("=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>=")
# The tokens that would go on with a postfix chain, none of which a `move`
# operand's place path takes after its end (syntax.rule.move-place). A `{`
# after one is no trailing closure either, but in a head it begins the body.
POSTFIX_OPENERS = ("(", "[", ".", "?.", "!")
EFFECT_WORDS = ("consumes", "unsafe", "sync", "constexpr", "escaping", "sendable", "borrows")
# Each effect slot, and the word a removed production refuses there wherever
# it stands (syntax.decl.refused-escaping, syntax.type.refused-func-consumes).
EFFECT_SLOTS = {"effect-slot": "escaping", "func-type-effects": "consumes"}
# The names an attribute may have; `test` is the test form's.
ATTRIBUTE_WORDS = ("export", "section", "synthesize", "align", "lint", "test")
# The attributes that always take a parenthesized argument.
ARGUMENT_ATTRIBUTES = ("section", "align")
ATTRIBUTE_PRODUCTIONS = ("attribute", "synthesize-shared-attr")
BORROW_BINDINGS = ("borrow-binding", "borrow-unwrap")
# The keywords a condition follows, where a binding is the unwrap or the
# refused guard binding and never a `borrow` block (`Forest._head_binding`).
CONDITION_HEADS = ("if", "while", "guard")
DECIMAL_DIGITS = re.compile(r"^[0-9_]+$")
# The filters that refuse a construct the chart holds only in part. Both decide
# a trailing closure at its `{`, by its callee or by the head it stands in, and
# no later token changes that. So the reading of `match x {` as a trailing
# closure on `x` holds no stop.
PREFIX_FILTERS = ("_trailing_closure", "_head_restriction")
# The end of a partial derivation, which is not yet read.
UNREAD = sys.maxsize


class Stops:
    """The rules that decide a refusal at the token where a restricted chart
    stops (STOPS). `refusals` gives (token index, rule) for each rule whose
    reading of the chart there says that it refuses the token.

    A stop reads only the readings the rules leave (`_survives`): where every
    reading that reaches the token is one the rules refuse, as the trailing
    closure `match x {` offers an arm list, no stop decides there."""

    def __init__(self, g, start, tokens):
        self.g = g
        self.start = start
        self.toks = tokens
        self.chart = Chart(g, start, tokens, keep=True, restrict=True)
        self._forest_built = None
        self._live = {}
        self._survived = {}
        self._walking = set()
        self._prefix_filters = None

    def refusals(self):
        if self.chart.accepted:
            return []
        k = self.chart.furthest
        if k >= len(self.toks) or not self._live_items(k):
            return []
        out = []
        for method, rule in STOPS:
            if applies(rule):
                at = getattr(self, method)(k)
                if at is not None:
                    out.append((at, rule))
        return out

    # Helpers over the chart at one position ------------------------------------

    def _forest(self):
        if self._forest_built is None:
            self._forest_built = Forest(self.chart)
            self._prefix_filters = collections.defaultdict(list)
            for nt, method, rule in FILTERS:
                if method in PREFIX_FILTERS and applies(rule):
                    self._prefix_filters[nt].append(getattr(self._forest_built, method))
        return self._forest_built

    def _live_items(self, k):
        """The items at k that lie in a reading the rules leave."""
        if k not in self._live:
            self._live[k] = [item for item in sorted(self.chart.items[k])
                             if self._survives(item, k)]
        return self._live[k]

    def _items(self, k):
        for item in self._live_items(k):
            nt, ai, dot, origin = item
            yield nt, self.g.prods[nt][ai], dot, origin

    def _survives(self, item, h, child=None):
        """Whether `item`, an Earley item at h holding `child` (a derivation
        from h, whole or partial) or nothing yet, lies in a reading of the text
        before h that the rules leave: each construct of it that is complete
        has a tree, and no PREFIX_FILTERS rule refuses one read in part."""
        nt, ai, dot, origin = item
        key = (item, h)
        # Above a head reset no filter looks into what the reset holds, so the
        # answer is the same for every child that is one.
        resets = applies("syntax.rule.head-reset")
        memo = None
        if child is None or (resets and child.nt in HEAD_RESETS):
            memo = key + (None if child is None else child.ai,)
            if memo in self._survived:
                return self._survived[memo]
        # A left-recursive list waits for itself where it starts; going round
        # that loop again reads nothing new.
        if key in self._walking:
            return False
        self._walking.add(key)
        try:
            found = self._walk(item, h, child)
        finally:
            self._walking.discard(key)
        if memo is not None:
            self._survived[memo] = found
        return found

    def _walk(self, item, h, child):
        nt, ai, dot, origin = item
        forest = self._forest()
        prefix = self.g.prods[nt][ai][:dot]
        forest.building.append(("__partial", origin, h))
        try:
            sequences = list(itertools.islice(forest._seq(prefix, 0, origin, h), TREE_CAP))
        finally:
            forest.building.pop()
        for kids in sequences:
            held = tuple(k[1] for k in kids) + (() if child is None else (child,))
            partial = Derivation(nt, ai, origin, UNREAD, held, None)
            if held and any(refuses(partial) is not None
                            for refuses in self._prefix_filters.get(nt, ())):
                continue
            if nt == self.start and origin == 0:
                return True
            if any(self._survives(up, origin, partial)
                   for up in self.chart.waiting[origin].get(nt, ())):
                return True
        return False

    def _awaits(self, k, sym, owners=None):
        """Whether an item at k takes `sym` next, in a rule of one of `owners`
        when given."""
        return any(dot < len(alt) and alt[dot] == sym
                   and (owners is None or self.g.real(nt) in owners)
                   for nt, alt, dot, _ in self._items(k))

    def _terms(self, k):
        return self.chart.terms[k]

    def _begins(self, k, nt):
        return not self._terms(k).isdisjoint(self.g.first[nt])

    def _held(self, origin, nt, owners=None, child=None):
        """Whether an `nt` starting at origin, as `child` when given, is one
        that a rule of `owners` (any rule when None) waits for there, in a
        reading the rules leave."""
        return any((owners is None or self.g.real(p[0]) in owners)
                   and self._survives(p, origin, child)
                   for p in self.chart.waiting[origin].get(nt, ()))

    def _ended(self, k, nt, owners=None):
        """Whether an `nt` held by one of `owners` (any holder when None) ends
        at k with a tree, in a reading the rules leave."""
        forest = self._forest()
        return any(self._held(o, nt, owners, d)
                   for o in sorted(self.chart.done[k].get(nt, ()))
                   for d in forest.derivations(nt, o, k))

    def _prev(self, k, back=1):
        return self.toks[k - back] if k >= back else None

    # The rules -------------------------------------------------------------

    def _statement_separator(self, k):
        """A `;` where a statement would begin, or a `;` separator that no
        statement follows on its line (syntax.rule.statement-separator)."""
        t, prev = self.toks[k], self._prev(k)
        owners = [holder for _, holder in STATEMENT_LISTS]
        if t.value == ";" and any(self._awaits(k, nt, owners) for nt, _ in STATEMENT_LISTS):
            return k
        if prev is not None and prev.value == ";" and self._ended(k, "stmt-sep", owners) \
                and (t.kind in ("NEWLINE", "EOF") or t.value == "}"):
            return k
        return None

    def _juxtaposition(self, k):
        """A statement that begins on the line of the statement before it,
        with nothing between them (syntax.rule.juxtaposition)."""
        for nt, holder in STATEMENT_LISTS:
            if self._begins(k, nt) and self._ended(k, nt, (holder,)):
                return k
        return None

    def _declaration_separator(self, k):
        """A `;` after a declaration, or a declaration on the line of the one
        before it (syntax.rule.declaration-separator)."""
        t = self.toks[k]
        for nt, holder in DECLARATION_LISTS:
            if (t.value == ";" or self._begins(k, nt)) and self._ended(k, nt, (holder,)):
                return k
        return None

    def _assignment_target(self, k):
        """An assignment operator after a complete statement, whose target is
        then no place (syntax.rule.assignment-target)."""
        if self.toks[k].value not in ASSIGNMENT_OPS:
            return None
        held = STATEMENT_LISTS + (("arm-body", "match-arm"),)
        if any(self._ended(k, nt, (holder,)) for nt, holder in held):
            return k
        return None

    def _try_extent(self, k):
        """A `catch` after a statement whose expression began with a `try`
        whose prefix expression ended before the expression did
        (syntax.rule.try-extent)."""
        if self.toks[k].value != "catch" or not any(
                self._ended(k, nt, (holder,)) for nt, holder in STATEMENT_LISTS):
            return None
        ends = self.chart.ends
        for p in range(k):
            for nt, alt, dot, origin in self._items(p):
                if nt == "try-expr" and dot < len(alt) and alt[dot] == "catch-clause" \
                        and k in ends.get(("expr", origin), ()):
                    return k
        return None

    def _move_place(self, k):
        """A hop after a `move` operand's place path, which ends before any
        hop but a field, a tuple index or a subscript (syntax.rule.move-place)."""
        if self.toks[k].value not in POSTFIX_OPENERS:
            return None
        if self._ended(k, "move-expr"):
            return k
        return None

    def _test_form(self, k):
        """`@test` where no test item stands, a clause on a declaration, or a
        statement in a group (syntax.rule.test-form)."""
        t, prev = self.toks[k], self._prev(k)
        if t.kind == "IDENT" and t.value == "test" and prev is not None and prev.value == "@":
            return k
        if self._begins(k, "top-level-item"):
            for nt, alt, dot, _ in self._items(k):
                if nt == "test-case" and 0 < dot < len(alt) and alt[dot] == "STRING" \
                        and alt[dot - 1] == '")"':
                    return k
        if self._begins(k, "statement") and not self._begins(k, "top-level-item") \
                and self._awaits(k, "top-level-item") and self._in_group(k):
            return k
        return None

    def _in_group(self, k):
        """Whether the innermost brace open at k is a test group's."""
        opener = innermost_opener(self.toks, k)
        if opener is None or self.toks[opener].value != "{":
            return False
        j = opener - 1
        while j >= 0 and self.toks[j].kind == "NEWLINE":
            j -= 1
        return j >= 1 and self.toks[j].value == "test" and self.toks[j - 1].value == "@"

    def _effect_slot(self, k):
        """An effect word after an effect slot has ended: out of order,
        repeated, or not one the slot takes (syntax.rule.effect-slot)."""
        word = self.toks[k].value
        if word not in EFFECT_WORDS:
            return None
        if any(dot > 0 and alt[dot - 1] in EFFECT_SLOTS and word != EFFECT_SLOTS[alt[dot - 1]]
               for _, alt, dot, _ in self._items(k)):
            return k
        return None

    def _static_head(self, k):
        """In an extension or trait body, `static` followed by anything but
        `func` (syntax.rule.static-head)."""
        prev = self._prev(k)
        if prev is None or prev.value != "static" or self.toks[k].value == "func":
            return None
        if self._awaits(k, '"func"', ("method-decl", "requirement")):
            return k
        return None

    def _attribute_position(self, k):
        """An unknown attribute name, an argument of the wrong shape, or an
        attribute on a statement that is no local binding one name
        (syntax.rule.attribute-position)."""
        t, prev = self.toks[k], self._prev(k)
        if prev is not None and prev.value == "@" and t.kind == "IDENT" \
                and t.value not in ATTRIBUTE_WORDS:
            return k
        for nt, alt, dot, origin in self._items(k):
            real = self.g.real(nt)
            if real in ATTRIBUTE_PRODUCTIONS and nt == real and dot < len(alt):
                # The attribute's own tokens; an expression argument's are the
                # expression's, whose errors are its own.
                if '"("' in alt[:dot] and '")"' in alt[dot:] \
                        and not any(is_nonterminal(s) for s in alt[:-1]):
                    return k
                if dot < len(alt) and alt[dot] == '"("' \
                        and self.toks[origin + 1].value in ARGUMENT_ATTRIBUTES:
                    return k
            if nt == "attributed-local" and dot == 1:
                return k
            if nt == "let-stmt" and dot == 1 and self._held(origin, "let-stmt",
                                                            ("attributed-local",)):
                return k
        return None

    def _borrow_form(self, k):
        """A line break right after `borrow` or `borrow var`; a binding with
        no value; or a `borrow` block's bindings with no brace after them at
        all, which a block would open (syntax.rule.borrow-form). A brace a
        binding's value took is left to the rules that refuse that reading."""
        t, prev = self.toks[k], self._prev(k)
        if t.kind == "NEWLINE" and prev is not None and (
                prev.kind == "BORROW" or (prev.kind == "VAR" and k >= 2
                                          and self.toks[k - 2].kind == "BORROW")):
            return k
        for nt, alt, dot, origin in self._items(k):
            if nt == "borrow-block" and 2 <= dot < len(alt) and not any(
                    self.toks[j].kind == "LBRACE" for j in range(origin, k)) \
                    and self.toks[origin - 1].value not in CONDITION_HEADS:
                return k
            if nt in BORROW_BINDINGS and dot > 0 and alt[dot - 1] == '"="':
                return k
        return None

    def _arm_body(self, k):
        """An arm body on the line after its `->` (syntax.rule.arm-body)."""
        prev = self._prev(k)
        if self.toks[k].kind == "NEWLINE" and prev is not None and prev.value == "->" \
                and self._awaits(k, "arm-body"):
            return k
        return None

    def _brace(self, k):
        """A closure's first element followed by a `:` that begins the next
        line: a map key's `:` stands on its line (syntax.rule.brace)."""
        prev = self._prev(k)
        if self.toks[k].value != ":" or prev is None or prev.kind != "NEWLINE" \
                or not self._awaits(k, "statement", ("block-body",)):
            return None
        opener = innermost_opener(self.toks, k)
        if opener is None or self.toks[opener].value != "{" or not any(
                nt == "closure-literal" and dot == 1 and origin == opener
                for nt, _, dot, origin in self._items(opener + 1)):
            return None
        j = opener + 1
        while self.toks[j].kind == "NEWLINE":
            j += 1
        first = j
        depth = 0
        while j < k:
            tok = self.toks[j]
            if tok.kind in OPENERS:
                depth += 1
            elif tok.kind in CLOSERS:
                depth -= 1
            elif depth == 0 and (tok.value in (";", "in") or (
                    tok.kind == "NEWLINE" and any(x.kind != "NEWLINE" for x in self.toks[j:k]))):
                return None
            j += 1
        return k if first < k and self.toks[first].kind != "NEWLINE" else None

    def _range_open_end(self, k):
        """After `..`, a token that neither ends an open range nor begins an
        upper bound; after `..=`, any token that begins none
        (syntax.rule.range-open-end)."""
        t, prev = self.toks[k], self._prev(k)
        if prev is None or prev.value not in ("..", "..="):
            return None
        if prev.value == ".." and (t.kind in ("NEWLINE", "EOF") or t.value in OPEN_END_FOLLOW):
            return None
        if any(dot < len(alt) and alt[dot] == "shift-expr"
               and alt[dot - 1] in ("range-op", '".."', '"..="')
               for _, alt, dot, _ in self._items(k) if dot > 0):
            return k
        return None

    def _prefix_type_suffix(self, k):
        """A bracketed type closed with no length: `[T]` alone is no type, a
        slice being one atom after `&` (syntax.rule.prefix-type-suffix)."""
        if self.toks[k].value == "]" and self._awaits(k, '";"', ("array-type",)):
            return k
        return None

    def _shift_adjacent(self, k):
        """Two `<` or two `>` with a space between them, which are no shift and
        no comparison (syntax.lex.shift-adjacent)."""
        t, prev = self.toks[k], self._prev(k)
        if t.kind in SECOND_OF and prev is not None and prev.kind == t.kind \
                and not adjacent(prev, t):
            return k
        return None

    def _float_point(self, k):
        """A decimal integer and a `.` against it that no name, digit or
        second `.` follows: a float with no digit after its point
        (syntax.lex.float-point)."""
        t, dot, digits = self.toks[k], self._prev(k), self._prev(k, 2)
        if digits is None or dot.value != "." or digits.kind != "INT" \
                or not adjacent(digits, dot) or not DECIMAL_DIGITS.match(digits.value):
            return None
        if t.kind in ("IDENT", "INT") or t.value == ".":
            return None
        return k - 2

    def _interpolation_whole(self, k):
        """A segment's expression followed by more than its end
        (syntax.rule.interpolation-whole)."""
        if self.start == "interp-segment" and any(
                nt == "interp-segment" and dot == 1 for nt, _, dot, _ in self._items(k)):
            return k
        return None


def innermost_opener(tokens, k):
    """The index of the innermost bracket open before token k, or None."""
    stack = []
    for j in range(k):
        if tokens[j].kind in OPENERS:
            stack.append(j)
        elif tokens[j].kind in CLOSERS and stack:
            stack.pop()
    return stack[-1] if stack else None


def walk_real(g, d):
    """Every derivation of a real (non-auxiliary) nonterminal under d, preorder."""
    stack = [d]
    while stack:
        cur = stack.pop()
        if not cur.nt.startswith("__"):
            yield cur
        stack.extend(k for k in reversed(cur.kids) if isinstance(k, Derivation))


# Nesting depth ----------------------------------------------------------------

# How each row of section 11's table is charged: the constructs that take its
# level, each a production by name, the alternatives of it that charge where
# only some do, and the token the level is taken at where that is not the
# construct's first token but the bracket that decides the construct. An empty
# entry is the row's own production, every alternative, at its first token.
# When the level is given back is the row's "held until" cell (CHAIN_RELEASES).
DEPTH_CHARGES = {
    "syntax.expr.paren": (),
    "syntax.expr.tuple": (),
    "syntax.expr.array": (),
    "syntax.expr.repeat": (),
    "syntax.expr.map": (),
    "syntax.expr.set": (),
    "syntax.expr.closure": (),
    "syntax.expr.interpolation": (),
    "syntax.expr.call": (),
    "syntax.expr.trailing-call": (),
    "syntax.expr.member": (),
    "syntax.expr.tuple-index": (),
    "syntax.expr.optional-member": (),
    "syntax.expr.subscript": (),
    "syntax.expr.force": (),
    "syntax.expr.cast": (("syntax.expr.cast-suffix", None, None),),
    "syntax.expr.unary": (),
    "syntax.expr.deref": (),
    "syntax.expr.ref": (),
    "syntax.expr.move": (("syntax.expr.move", None, None),
                         ("syntax.expr.move-deref", None, None)),
    "syntax.expr.try": (),
    "syntax.expr.lends": (),
    "syntax.borrow.place": (),
    "syntax.expr.if": (),
    "syntax.expr.match": (),
    "syntax.expr.while": (),
    "syntax.expr.while-let": (),
    # A `for borrow` loop is its own row, so the `for` alternative that holds
    # it takes nothing more.
    "syntax.expr.for": (("syntax.expr.for", ("syntax.expr.for.plain",
                                             "syntax.expr.for.refused-names"), None),),
    "syntax.borrow.for": (),
    "syntax.expr.try-block": (),
    "syntax.borrow.block": (),
    "syntax.stmt.guard": (),
    "syntax.decl.module": (("syntax.decl.module", ("syntax.decl.module.inline",), "{"),),
    "syntax.decl.payload": (),
    "syntax.test.group": (("syntax.test.group", None, "{"),),
    "syntax.type.ref": (),
    "syntax.type.slice": (),
    "syntax.type.array": (),
    "syntax.type.tuple": (),
    "syntax.type.single-tuple": (),
    "syntax.type.paren": (),
    "syntax.type.func": (),
    "syntax.generic.args": (),
    "syntax.generic.params": (),
    "syntax.pat.tuple": (),
    "syntax.pat.variant": (("syntax.pat.variant", None, "("),),
    "syntax.const.negate": (),
    "syntax.const.atom": (("syntax.const.atom", ("syntax.const.atom.group",), None),),
}
# The "held until" cells that keep a level past its construct's end, to the end
# of the chain the construct is a link of; every other cell names the
# construct's own end (OWN_END).
CHAIN_RELEASES = ("the end of the postfix chain", "the end of the cast chain",
                  "the end of its place path")
OWN_END = re.compile(r"^(its .+|the [a-z]+'s end)$")
# The chains: a level kept to a chain's end is given back at the end of the
# innermost of these at or around the construct that took it.
CHAIN_HOLDERS = ("postfix-expr", "projection-target", "call-target", "optional-chain-target",
                 "move-expr", "cast-expr")
DEPTH_LIMIT = re.compile(r"A parser may hold at most (\d+) levels of nesting")


def depth_charges(model):
    """(the depth limit, {(nonterminal, rule index): (the spelling of its opener,
    or None for its first token; whether the level is kept to its chain's end;
    the section-11 row)}) from section 11 (DEPTH_CHARGES). A row the table lacks, or a limit the prose
    does not state, is `depth_charge_problems`' to report."""
    m = DEPTH_LIMIT.search(model.text)
    by_name = model.by_name()
    out = {}
    for _, cells in model.rows_of("depth"):
        chained = cells[2] in CHAIN_RELEASES
        for prod, alts, opener in DEPTH_CHARGES.get(cells[0]) or ((cells[0], None, None),):
            p = by_name.get(prod)
            if p is None or p.nonterminal is None:
                continue
            for ai, a in enumerate(p.alternatives):
                if alts is None or a.effective_name in alts:
                    out[(p.nonterminal, ai)] = (opener, chained, cells[0])
    return (int(m.group(1)) if m else None), out


def depth_charge_problems(model):
    """How DEPTH_CHARGES and CHAIN_HOLDERS disagree with section 11: a row with
    no charge or a charge for no row, a construct or alternative the grammar
    lacks, an opener its alternative does not write, a release the recognizer
    does not know, and a link that stands in no chain."""
    out = []
    if DEPTH_LIMIT.search(model.text) is None:
        out.append("depth: section 11 states no limit the recognizer can read")
    rows = {cells[0]: cells[2] for _, cells in model.rows_of("depth")}
    by_name = model.by_name()
    by_nt = model.by_nonterminal()
    out += ["depth: the section-11 row %s has no charge in DEPTH_CHARGES" % r
            for r in sorted(set(rows) - set(DEPTH_CHARGES))]
    out += ["depth: DEPTH_CHARGES charges %s, which section 11 does not list" % r
            for r in sorted(set(DEPTH_CHARGES) - set(rows))]
    links = set()
    for row, units in sorted(DEPTH_CHARGES.items()):
        held = rows.get(row)
        if held is not None and held not in CHAIN_RELEASES and not OWN_END.match(held):
            out.append("depth: %s is held until %r, which the recognizer does not know"
                       % (row, held))
        for prod, alts, opener in units or ((row, None, None),):
            p = by_name.get(prod)
            if p is None or p.nonterminal is None:
                out.append("depth: %s charges %s, which is no production" % (row, prod))
                continue
            names = [a.effective_name for a in p.alternatives]
            for a in sorted(set(alts or ()) - set(names)):
                out.append("depth: %s charges %s, which is no alternative of %s" % (row, a, prod))
            for a in p.alternatives:
                if opener is not None and (alts is None or a.effective_name in alts) \
                        and '"%s"' % opener not in a.items:
                    out.append("depth: %s takes its level at `%s`, which %s does not write"
                               % (row, opener, a.effective_name))
            if held in CHAIN_RELEASES and p.nonterminal not in CHAIN_HOLDERS:
                links.add(p.nonterminal)
    out += ["depth: CHAIN_HOLDERS names %s, which is no nonterminal" % nt
            for nt in CHAIN_HOLDERS if nt not in by_nt]
    users = collections.defaultdict(set)
    for p in model.productions:
        for a in p.alternatives:
            for nt in a.nonterminals():
                users[nt].add(p.nonterminal)
    # A link's level lasts to its chain's end, so every production it stands in
    # must be a chain, or pass it on (`node=-`) to productions that are.
    pending, seen = sorted(links), set(links)
    while pending:
        nt = pending.pop()
        for user in sorted(users[nt]):
            if user in CHAIN_HOLDERS or user in seen:
                continue
            if by_nt[user].node == "-" and by_nt[user].name not in rows:
                seen.add(user)
                pending.append(user)
            else:
                out.append("depth: %s keeps its level to its chain's end, but stands in %s, "
                           "which is no chain" % (nt, user))
    return out


def charge_spans(g, tokens, root):
    """([(the token a level is taken at, the token before which it is given
    back, the section-11 row)], the `<` tokens the tree reads as comparisons)
    for one tree."""
    spans, compares = [], []
    pending = [(root, None)]
    while pending:
        d, chain_end = pending.pop()
        if d.nt in CHAIN_HOLDERS:
            chain_end = d.j
        if d.nt == COMPARE_OP and tokens[d.i].kind == "LT":
            compares.append(d.i)
        charge = g.charges.get((d.nt, d.ai))
        if charge is not None:
            opener, chained, row = charge
            at = d.i if opener is None else next(
                k for k in d.kids if isinstance(k, int) and tokens[k].value == opener)
            spans.append((at, chain_end if chained and chain_end is not None else d.j, row))
        pending.extend((k, chain_end) for k in d.kids if isinstance(k, Derivation))
    return spans, sorted(compares)


def depth_profile(n, spans):
    """The number of levels held at each of n tokens."""
    step = [0] * (n + 1)
    for at, end, _ in spans:
        step[at] += 1
        step[end] -= 1
    out = []
    held = 0
    for k in range(n):
        held += step[k]
        out.append(held)
    return out


def depth_refusal(g, tokens, trees, base=0):
    """((the index of the first token whose level passes the limit, the
    section-11 rows charged there) or None, the levels held at each token in
    the first tree) for trees of `tokens`, which start `base` levels deep
    (syntax.rule.depth-limit).

    A tree charges each section-11 construct it holds from its opener to the
    token it is given back before. A `<` the tree reads as a comparison is
    also a generic list the parser speculates, and the levels that speculation
    takes count as well (`list_refusal`): the limit decides no reading.
    """
    found, first = None, None
    for tree in trees:
        spans, compares = charge_spans(g, tokens, tree)
        depth = depth_profile(len(tokens), spans)
        if first is None:
            first = depth
        over = [at for at, _, _ in spans if base + depth[at] > g.depth_limit]
        cands = [speculation_refusal(g, tokens, compares, depth, base)]
        if over:
            at = min(over)
            cands.append((at, frozenset(row for k, _, row in spans if k == at)))
        found = earliest([found] + cands)
    return found, first


def earliest(refusals):
    """The refusal at the earliest token among (token, rows) pairs and Nones."""
    return min((r for r in refusals if r is not None), key=lambda r: r[0], default=None)


def speculation_refusal(g, tokens, compares, depth, base):
    """(the first token past the limit, its rows) in a generic list the parser
    speculates at a comparison's `<` after a name, member or cast target, one
    the pre-scan finds a closer for (`closer_ahead`), or None."""
    found = None
    scan = None
    for i in compares:
        if i == 0 or tokens[i - 1].kind != "IDENT":
            continue
        scan = scan or g.list_scan()
        if closer_ahead(tokens, i, scan):
            found = earliest([found, list_refusal(g, tokens, i, base + depth[i - 1], scan)])
    return found


def scan_passes(tok, scan):
    return tok.kind == "NEWLINE" or not token_terms(tok).isdisjoint(scan)


def closer_ahead(tokens, i, scan):
    """Whether a `>`, `>=` or `>>=` stands at the bracket depth of the `<` at i
    before that depth ends or a token no list holds there: the parser's
    pre-scan, without which no list is speculated. It passes `( )` and `[ ]`
    groups whole."""
    nested = 0
    for k in range(i + 1, len(tokens)):
        kind = tokens[k].kind
        if kind in ("LPAREN", "LBRACKET"):
            nested += 1
        elif kind in ("RPAREN", "RBRACKET"):
            if nested == 0:
                return False
            nested -= 1
        elif nested == 0:
            if kind in ("GT", "GTE", "SHR_ASSIGN"):
                return True
            if not scan_passes(tokens[k], scan):
                return False
    return False


def list_extent(tokens, i, scan):
    """(the index after the last token a list speculated at i can hold, how
    many `>` the token there closes lists with: 1 for `>=`, 2 for `>>=`)."""
    nested = 0
    for k in range(i + 1, len(tokens)):
        kind = tokens[k].kind
        if kind in ("LPAREN", "LBRACKET"):
            nested += 1
        elif kind in ("RPAREN", "RBRACKET"):
            if nested == 0:
                return k, 0
            nested -= 1
        elif nested == 0:
            if kind in ("GTE", "SHR_ASSIGN"):
                return k, 1 if kind == "GTE" else 2
            if not scan_passes(tokens[k], scan):
                return k, 0
    return len(tokens), 0


def list_refusal(g, tokens, i, base, scan):
    """(the first token past the limit while the parser speculates a generic
    list at the `<` at i, `base` levels deep, its rows) or None. A list that
    parses is counted by its tree, the lists it speculates in turn included;
    one that does not, over the tokens the chart reads before it fails
    (`prefix_depths`), which names no rows, since it weighs readings that may
    not be the parser's. A list ignores line breaks."""
    end, closes = list_extent(tokens, i, scan)
    where = [k for k in range(i, end) if tokens[k].kind != "NEWLINE"]
    span = [tokens[k] for k in where]
    if closes:
        tc = tokens[end]
        span += [Token("GT", ">", tc.line, tc.column + c) for c in range(closes)]
        where += [end] * closes
    chart = Chart(g, LIST_START, span, keep=True)
    ends = sorted(chart.ends.get((LIST_START, 0), ()))
    if ends:
        trees = Forest(chart).derivations(LIST_START, 0, ends[0])
        if trees:
            found, _ = depth_refusal(g, span[:ends[0]], trees[:1], base)
            return None if found is None else (where[found[0]], found[1])
    depths = prefix_depths(g, chart, ends[0] if ends else chart.furthest)
    over = [t for t, d in sorted(depths.items()) if base + d > g.depth_limit]
    return (where[over[0]], frozenset()) if over else None


def prefix_depths(g, chart, stop):
    """{token index: the most levels held when it is read} over the first
    `stop` tokens of a chart kept with `keep`, taking each token's deepest
    reading. A reading's levels at a token are those of the constructs its
    Earley items have open there, each item's own and those carried from the
    links of a chain it holds, plus those of the items waiting on it
    (syntax.rule.depth-limit).

    It serves a speculated list that fails. The parser reads one prefix, so
    where the prefix's readings nest differently this is an upper bound.
    """
    prods, items, waiting, done = g.prods, chart.items, chart.waiting, chart.done
    last = min(stop, chart.furthest)
    carried = [dict() for _ in range(last + 1)]
    above = [dict() for _ in range(last + 1)]
    opener_at = {}

    def held(item):
        charge = g.charges.get(item[:2])
        if charge is None:
            return 0
        if charge[0] is None:
            return 1
        if item[:2] not in opener_at:
            opener_at[item[:2]] = prods[item[0]][item[1]].index('"%s"' % charge[0])
        return 1 if item[2] > opener_at[item[:2]] else 0

    def up(item):
        return max((above[item[3]].get(z, 0) for z in waiting[item[3]].get(item[0], ())),
                   default=0)

    out = {}
    for p in range(last + 1):
        here = list(items[p])
        complete = collections.defaultdict(list)
        for x in here:
            if x[2] == len(prods[x[0]][x[1]]):
                complete[(x[0], x[3])].append(x)
        car = carried[p]

        def carry(c):
            if c[0] in CHAIN_HOLDERS:
                return 0
            charge = g.charges.get(c[:2])
            return (1 if charge is not None and charge[1] else 0) + car.get(c, 0)

        changed = True
        while changed:
            changed = False
            for x in here:
                nt, ai, dot, origin = x
                if dot == 0:
                    continue
                sym = prods[nt][ai][dot - 1]
                prev = (nt, ai, dot - 1, origin)
                if not is_nonterminal(sym):
                    v = carried[p - 1].get(prev, 0)
                else:
                    v = 0
                    for m in done[p].get(sym, ()):
                        if m >= origin and prev in items[m]:
                            for c in complete.get((sym, m), ()):
                                v = max(v, carried[m].get(prev, 0) + carry(c))
                if v > car.get(x, 0):
                    car[x] = v
                    changed = True
        changed = True
        while changed:
            changed = False
            for y in here:
                rule = prods[y[0]][y[1]]
                if y[2] < len(rule) and is_nonterminal(rule[y[2]]):
                    v = held(y) + car.get(y, 0) + up(y)
                    if v > above[p].get(y, 0):
                        above[p][y] = v
                        changed = True
        if p == 0:
            continue
        for x in here:
            rule = prods[x[0]][x[1]]
            if x[2] > 0 and not is_nonterminal(rule[x[2] - 1]):
                v = held(x) + car.get(x, 0) + up(x)
                out[p - 1] = max(out.get(p - 1, 0), v)
    return out


def interp_segments(tokens, prefix, depth, base, origin):
    """[(origin label, segment, the levels it starts at, where its text starts)]
    for each expression segment of the interpolated strings in `tokens`, in
    order, labelled as `expression_segments` labels them. A segment goes on at
    its string's depth, the string's own level included, and `origin` places
    the tokens, None when their positions are the file's."""
    out = []
    for k, tok in enumerate(tokens):
        if tok.kind != "INTERP_STRING" or not tok.segments:
            continue
        for seg in tok.segments:
            if seg.kind == "expr":
                out.append(("%s%d:%d" % (prefix, seg.line, seg.column), seg,
                            base + (depth[k] if depth else 0),
                            absolute(seg.line, seg.column, origin)))
    return out


def absolute(line, column, origin):
    """The file position of a segment's token at (line, column): a segment's
    origin is the file position of its string's `{`, and its first line's
    columns count from there."""
    if origin is None:
        return line, column
    return (origin[0], origin[1] + column) if line == 1 else (origin[0] + line - 1, column)


def depth_refused(tokens, found, origin):
    """The Checked result of a depth refusal, `found` from `depth_refusal`, at
    its file position; `charged` holds the section-11 rows charged there."""
    tok = tokens[found[0]]
    line, column = absolute(tok.line, tok.column, origin)
    return Checked("FAIL", "%d:%d refused by %s" % (line, column, DEPTH_RULE), rules=[DEPTH_RULE],
                   charged=sorted(found[1]))


# Files ----------------------------------------------------------------------

def lex(text):
    """(tokens, None) or (None, the lex error)."""
    tokens, _, err = lex_with_docs(text)
    return tokens, err


def lex_with_docs(text=None, path=None):
    """(tokens, doc comments, None) or (None, None, the lex error) for a text, or
    for the file at `path`."""
    try:
        tokens, docs = lexdump.lex_file(path) if path is not None else lexdump.lex_text(text)
    except lexdump.LexError as e:
        return None, None, e
    return tokens, docs, None


def lex_error_detail(err):
    return "Lexer error at %d:%d: %s" % (err.line, err.column, err.message)


def lex_refusal_detail(err):
    """A file's lex error as check() reports it: "L:C refused by RULE: ..." when
    the lexer names the §2.7 rule it applies, so the refusal carries that name
    and the lexer's position as a rule's refusal does; else lex_error_detail."""
    if err.rule.startswith("syntax.lex."):
        return "%d:%d refused by %s: %s" % (err.line, err.column, err.rule, err.message)
    return lex_error_detail(err)


def doc_runs(docs):
    """[(first line, first column, last line)] for each run of `///` lines."""
    runs = []
    for dc in docs:
        if dc.kind != "doc":
            continue
        if runs and dc.line == runs[-1][2] + 1:
            runs[-1] = (runs[-1][0], runs[-1][1], dc.line)
        else:
            runs.append((dc.line, dc.column, dc.line))
    return runs


def module_doc_error(tokens, docs):
    """"L:C ..." for a `//!` line after the first token (syntax.lex.module-doc)."""
    first = next((t for t in tokens if t.kind not in ("NEWLINE", "EOF")), None)
    for dc in docs:
        if dc.kind == "module" and first is not None and dc.line > first.line \
                and applies("syntax.lex.module-doc"):
            return "%d:%d refused by syntax.lex.module-doc" % (dc.line, dc.column)
    return None


def doc_attach_error(parse, derivation, docs):
    """"L:C ..." for a `///` run that documents nothing (syntax.lex.doc-attach).
    A declaration takes one run, so a run that reaches a declaration an
    earlier run already documents is refused, and neither is dropped; so is
    one after an attribute of its declaration, which the detail says."""
    if not applies("syntax.lex.doc-attach"):
        return None
    starts = None
    claimed = {}
    for line, column, last in doc_runs(docs):
        after = next((k for k, t in enumerate(parse.tokens)
                      if t.line > last and t.kind != "NEWLINE"), None)
        if starts is None:
            starts = parse.documented(derivation)
        if after is not None and after not in starts \
                and after in parse.after_attributes(derivation):
            return ("%d:%d refused by syntax.lex.doc-attach: this doc comment documents no "
                    "declaration: it stands after the declaration's attributes" % (line, column))
        if after is None or after not in starts:
            return "%d:%d refused by syntax.lex.doc-attach" % (line, column)
        if starts[after] in claimed:
            return ("%d:%d refused by syntax.lex.doc-attach: this declaration already has a doc "
                    "comment, at %d:%d; a declaration takes one"
                    % ((line, column) + claimed[starts[after]]))
        claimed[starts[after]] = (line, column)
    return None


def check_source(g, src, trees=False, path=None, start="source-file"):
    """(verdict, detail) for one source text, read from `path` when it is given,
    parsed from `start`.

    OK; LEXERR, a lex error or a misplaced `//!`; FAIL, the chart refuses the
    tokens (detail: the furthest token reached, or the rule a stop names and
    where), the rules leave no tree (detail: the rule and where it refused), or the text,
    or a segment of it, nests deeper than section 11 allows (detail: the file
    position of the opener that would take the level past it); SEGLEX or
    SEGFAIL, an interpolation segment fails to lex or to parse. NOTREE is a
    finding: no tree, and no rule refused anything. With `trees`, a text whose
    tree, or a segment's, is not unique after the rules is AMBIGUOUS.
    """
    checked = check(g, src, trees, path, start)
    return checked.verdict, checked.detail


class Checked:
    """One text's verdict and detail (check_source), its doc comments, the
    parses behind an OK verdict: (origin, Parse) for the file, origin "", and
    each interpolation segment, origin its "line:col" as expression_segments
    gives it; for a text the rules leave no tree, every rule that refused one
    of its readings (Parse.refusal_rules); and, for a depth refusal, the
    section-11 rows charged at its token. `decided` says that the rule named
    decided at its own token, whatever follows it: a stop's rule (STOPS)."""

    def __init__(self, verdict, detail, parses=(), docs=(), rules=(), charged=(), decided=False):
        self.verdict = verdict
        self.detail = detail
        self.parses = list(parses)
        self.docs = list(docs)
        self.rules = list(rules)
        self.charged = list(charged)
        self.decided = decided


def stop_refusal(g, start, tokens, parse, origin=None):
    """(detail, rules, decided) for a text the recognizer refuses, parsed as
    `parse`, when a stop's rule names the refusal (STOPS); else None.

    The rules that refused a reading of the text join the stops' in `rules`.
    A section-13 PRECEDENCE rule outranks a stop; otherwise the report is the
    refusal at the furthest token, a stop's on a tie. Positions are placed by
    `origin` as a segment's are (`absolute`)."""
    found = Stops(g, start, tokens).refusals()
    if not found:
        return None
    filtered = parse.refusal_rules() if parse.accepted else []
    rules = sorted({rule for _, rule in found} | set(filtered))
    first = parse.precedence() if parse.accepted else None
    at, rule = max(found, key=lambda f: f[0])
    decided = True
    if first is not None:
        at, rule, decided = first[0], first[1], False
    elif parse.accepted:
        why = parse._forest.refusal((start, 0, len(tokens)))
        if why is not None and why[0] > at:
            at, rule, decided = why[0], why[1], False
    t = tokens[min(at, len(tokens) - 1)]
    line, column = absolute(t.line, t.column, origin)
    return "%d:%d refused by %s" % (line, column, rule), rules, decided


def check(g, src, trees=False, path=None, start="source-file"):
    """The Checked result of check_source for one text: every refusal it makes,
    the lexical ones included, is decided here once."""
    toks, docs, err = lex_with_docs(src, path)
    if err is not None:
        return Checked("LEXERR", lex_refusal_detail(err))
    misplaced = module_doc_error(toks, docs)
    if misplaced is not None:
        return Checked("LEXERR", misplaced)
    toks = prepare(g, toks, start)
    file_parse = Parse(g, start, toks)
    ds = file_parse.derivations()
    if not ds:
        stopped = stop_refusal(g, start, toks, file_parse)
        if stopped is not None:
            detail, rules, decided = stopped
            return Checked("FAIL", detail, rules=rules, decided=decided)
    if not file_parse.accepted:
        t = toks[min(file_parse.chart.furthest, len(toks) - 1)]
        return Checked("FAIL", "%d:%d near %s %r" % (t.line, t.column, t.kind, t.value))
    if not ds:
        refused = file_parse.refusal()
        if refused is None:
            return Checked("NOTREE", "no tree, and no rule refused one")
        return Checked("FAIL", refused, rules=file_parse.refusal_rules())
    depth = None
    measured = applies(DEPTH_RULE) and g.depth_limit is not None
    if measured:
        found, depth = depth_refusal(g, toks, ds)
        if found is not None:
            return depth_refused(toks, found, None)
    parses = [("", file_parse)]
    pending = interp_segments(toks, "", depth, 0, None)
    while pending:
        where, seg, base, origin = pending.pop(0)
        stoks, err = lex(seg.text)
        if err is not None:
            return Checked("SEGLEX", "%s %s" % (where, lex_error_detail(err)))
        segment = Parse(g, "interp-segment", prepare(g, stoks, "interp-segment"))
        if not segment.derivations():
            stopped = stop_refusal(g, "interp-segment", segment.tokens, segment, origin)
            if stopped is not None:
                detail, rules, decided = stopped
                return Checked("SEGFAIL", "%s {%s} %s" % (where, seg.text, detail), rules=rules,
                               decided=decided)
        if not segment.accepted:
            return Checked("SEGFAIL", "%s {%s}" % (where, seg.text))
        if not segment.derivations():
            refused = segment.refusal()
            if refused is None:
                return Checked("NOTREE", "segment %s: no tree, and no rule refused one" % where)
            return Checked("SEGFAIL", "%s {%s} %s" % (where, seg.text, refused),
                           rules=segment.refusal_rules())
        parses.append((where, segment))
        depth = None
        if measured:
            found, depth = depth_refusal(g, segment.tokens, segment.derivations(), base)
            if found is not None:
                return depth_refused(segment.tokens, found, origin)
        pending[0:0] = interp_segments(segment.tokens, where + "/", depth, base, origin)
    if trees:
        for where, parse in parses:
            ds = parse.derivations()
            if len(ds) > 1:
                label = "segment %s: " % where if where else ""
                return Checked("AMBIGUOUS", label + ambiguity_site(parse, ds[0], ds[1]))
    undocumented = doc_attach_error(file_parse, file_parse.derivations()[0], docs)
    if undocumented is not None:
        return Checked("FAIL", undocumented)
    return Checked("OK", "", parses, docs)


def ambiguity_site(parse, a, b):
    """Where two derivations first part: the position, the nonterminal and the
    two alternatives."""
    g = parse.g
    while True:
        diverge = (a.ai != b.ai or (a.i, a.j) != (b.i, b.j) or len(a.kids) != len(b.kids))
        if not diverge:
            pair = None
            for ka, kb in zip(a.kids, b.kids):
                if isinstance(ka, int) or isinstance(kb, int):
                    if ka != kb:
                        diverge = True
                        break
                elif ka.tree != kb.tree or (ka.i, ka.j) != (kb.i, kb.j):
                    if ka.nt == kb.nt:
                        pair = (ka, kb)
                    else:
                        diverge = True
                    break
            if pair is not None and not diverge:
                a, b = pair
                continue
        break

    def label(d):
        nt, ai = (d.nt, d.ai) if not d.nt.startswith("__") else g.owner[d.nt]
        return nt, g.alternative(nt, ai).effective_name

    t = parse.tokens[a.i] if a.i < len(parse.tokens) else parse.tokens[-1]
    (nt, first), (_, second) = label(a), label(b)
    return "%d:%d %s: %s | %s" % (t.line, t.column, nt, first, second)


def source_parses(g, src):
    """(origin, Parse) for a file's text and each interpolation segment in it,
    the segment's origin being its "line:col"; the text must lex."""
    toks, err = lex(src)
    if err is not None:
        raise err
    return segment_parses(g, Parse(g, "source-file", prepare(g, toks)))


def segment_parses(g, file_parse):
    """(origin, Parse) for a parsed file and each interpolation segment in it."""
    toks = file_parse.tokens
    out = [("", file_parse)]
    pending = expression_segments(toks, "")
    while pending:
        where, seg = pending.pop(0)
        stoks = text_tokens(g, seg.text, "interp-segment")
        out.append((where, Parse(g, "interp-segment", stoks)))
        pending[0:0] = expression_segments(stoks, where + "/")
    return out


def expression_segments(tokens, prefix):
    """[("line:col", segment)] for each expression segment of the interpolated
    strings in `tokens`, in order. A nested segment's position is relative to the
    segment around it, so its origin is that segment's, then "/", then its own."""
    return [("%s%d:%d" % (prefix, seg.line, seg.column), seg)
            for tok in tokens if tok.kind == "INTERP_STRING" and tok.segments
            for seg in tok.segments if seg.kind == "expr"]


def check_file(g, path, trees=False):
    return check_source(g, None, trees, path)


def text_tokens(g, text, start):
    """The prepared tokens of TEXT; a start other than source-file drops the
    trailing NEWLINE and EOF, which only source-file and interp-segment take."""
    toks, err = lex(text)
    if err is not None:
        raise err
    toks = prepare(g, toks, start)
    if start not in ("source-file", "interp-segment", "refusal-unit"):
        while toks and toks[-1].kind in ("EOF", "NEWLINE"):
            toks.pop()
    return toks


def check_paths(paths, grammar_path=extract.GRAMMAR, enable=(), jobs=None):
    """[(verdict, detail)] per path, in order, over `jobs` worker processes."""
    if min(jobs or 1, len(paths)) <= 1:
        g = Grammar(extract.extract(grammar_path), enable)
        return [check_file(g, p) for p in paths]
    cmd = [os.path.abspath(__file__), "--worker", "--grammar", grammar_path]
    if enable == "all":
        cmd.append("--removed")
    else:
        for nt in sorted(enable):
            cmd += ["--enable", nt]
    return [tuple(r) for r in run_workers(cmd, paths, jobs)]


# The paths are split into this many worker processes at any worker count. A
# worker caches the texts it lexes, so the split decides which `sawc lex`
# calls are made, and the fixpoint lane counts and compares those calls.
WORKER_SHARES = 24


def run_workers(script_args, paths, jobs, candidates=False):
    """Each path's JSON result line from `python SCRIPT_ARGS`, which reads paths
    on stdin, at most `jobs` of the `WORKER_SHARES` workers running at once.
    Plain subprocesses, since a sandbox may refuse the semaphores
    multiprocessing needs; results come back in the order of `paths`.
    `candidates` marks workers that lex candidate texts as they make them (the
    generator's, the mutator's), which lex with `lexdump.candidate_sawc`."""
    shares = max(1, min(WORKER_SHARES, len(paths)))
    # Chosen and built here, and handed to every worker, which then never
    # builds it (`build.handed_down`) and lexes with what this process lexes with.
    binary = lexdump.ensure_sawc()
    if candidates:
        binary = lexdump.candidate_sawc() or binary
    env = dict(os.environ, SAWC_BINARY=binary)
    cmd = [sys.executable] + list(script_args)

    def work(share):
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)
        out, _ = proc.communicate("".join(p + "\n" for p in share))
        lines = out.splitlines()
        if proc.returncode != 0 or len(lines) != len(share):
            raise RuntimeError("a grammar worker failed (exit %d, %d of %d results)"
                               % (proc.returncode, len(lines), len(share)))
        return [json.loads(line) for line in lines]

    answers = gate_jobs.map_ordered(work, [paths[k::shares] for k in range(shares)], most=max(1, jobs))
    results = [None] * len(paths)
    for k, share in enumerate(answers):
        for n, result in enumerate(share):
            results[k + n * shares] = result
    return results


def run_worker(grammar_path, enable):
    g = Grammar(extract.extract(grammar_path), enable)
    paths = [line.rstrip("\n") for line in sys.stdin]
    # Every file in one sawc process, before any is checked.
    lexdump.lex_files(paths)
    for path in paths:
        sys.stdout.write(json.dumps(check_file(g, path)) + "\n")
    return 0


def default_jobs():
    return gate_jobs.jobs()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*")
    ap.add_argument("--list", metavar="LISTFILE", help="check every path the file lists")
    ap.add_argument("--root", default=".", help="the directory list paths are relative to")
    ap.add_argument("--grammar", default=extract.GRAMMAR)
    ap.add_argument("--removed", action="store_true", help="enable every removed production")
    ap.add_argument("--jobs", type=int, default=default_jobs())
    ap.add_argument("--trees", action="store_true", help="print every tree of each input")
    ap.add_argument("--record", action="store_true", help="with --trees, print each coverage record")
    ap.add_argument("--start", default="source-file", help="with --trees, the start symbol")
    ap.add_argument("--text", help="with --trees, parse this text instead of files")
    ap.add_argument("--enable", action="append", default=[], metavar="NONTERMINAL",
                    help="enable one removed production")
    ap.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    sys.setrecursionlimit(RECURSION_LIMIT)
    enable = "all" if args.removed else set(args.enable)
    if args.worker:
        return run_worker(args.grammar, enable)
    if args.trees:
        return print_trees(args, enable)
    if args.list:
        with open(args.list, encoding="utf-8") as fh:
            files = [ln.strip() for ln in fh if ln.strip()]
    else:
        files = args.files
    results = check_paths([os.path.join(args.root, f) for f in files], args.grammar,
                          enable, args.jobs)
    counts = {}
    for f, (verdict, info) in zip(files, results):
        counts[verdict] = counts.get(verdict, 0) + 1
        if verdict != "OK":
            print("%s\t%s\t%s" % (verdict, f, info))
    print("summary:", counts, "files:", len(files))
    return 0 if counts.get("OK", 0) == len(files) else 1


def print_trees(args, enable):
    g = Grammar(extract.extract(args.grammar), enable)
    jobs = [("<text>", args.text)] if args.text is not None else []
    for path in args.files:
        with open(path, encoding="utf-8") as fh:
            jobs.append((path, fh.read()))
    status = 0
    for label, text in jobs:
        lines, unique = tree_report(g, label, text, args.start, args.record)
        print("\n".join(lines))
        status = status or (0 if unique else 1)
    return status


def tree_report(g, label, text, start="source-file", record=False):
    """(lines, whether every parse has exactly one tree): each parse's tree
    count and the canonical dump of its trees, a source file's interpolation
    segments included (dump.report)."""
    import dump
    return dump.report(g, label, text, start, record)


if __name__ == "__main__":
    sys.exit(main())
