# The routes

MTT proves a module terminating by proving that a rewrite system it builds
from it terminates. A **route** is a way of building it: a chain of module
transformers, each of which preserves termination downwards (if the module
it gives terminates, so does the module it takes), and then a problem in the
format of the Termination Problems Database (TPDB). MTT 1.5 asked the user
which chain to follow; MTT 2.0 builds every route that applies to the module
and gives each problem to the installed tools (AProVE, MU-TERM, NaTT), all at once, and the first
`YES` is the answer. `--routes` still chooses some.

## What is checked

By default, the equations of the module (with those of the modules it
imports, `BOOL`'s included when it is). With `--all`, for a system module,
its equations and its rules together: every rule becomes an equation
(`RL2EQ`), and the whole is proved terminating.

That is enough, not necessary. Maude rewrites a term with the rules one
step at a time, each step on a term the equations have simplified to its
normal form: its strategy is `(→E! →R)!`. Each of its steps is a step of the
equations and rules together, so if they terminate, so does Maude. The
converse fails: with `eq a = b .` and `rl a => a .`, the rule never applies
(the term `a` is simplified to `b` first), and Maude terminates; the
equations and rules together do not (`a -> a`). Proving the equations first,
and then the rules on the terms the equations leave in normal form, would be
closer to Maude; it needs rewriting restricted to normal forms (normalized
rewriting), which the tools do not take, and it is not implemented. Proving
the two apart would gain nothing by itself: when the equations terminate,
the equations and rules together terminate if and only if the rules
terminate relative to the equations.

## The steps

`ID-REMOVE`
: the identity attributes (`id:`, `left id:`, `right id:`) become
  equations, together with the variants that rewriting modulo identity
  needs for the other axioms of the operator. First on every route, when
  there are some.

Then one way of removing the sorts:

`nosorts` (`NOSORTS`, then `RL2EQ` with `--all`)
: `NOSORTS` forgets the sorts: one sort, every variable matches every term,
  every operator takes any arguments (the declarations of a name and arity
  become one). That only adds rewrites, so it is sound. Memberships are
  dropped, and a membership condition `t : s` becomes `Z := t`, with `Z` a
  fresh variable (it keeps the evaluation of `t`). `BOOL`'s
  `if_then_else_fi`, `_==_` and `_=/=_` get equations (below). Not with
  conditional memberships, whose conditions Maude evaluates.
  With `--all`, `RL2EQ` then makes the rules equations, ignoring their
  `frozen` attributes ([below](#frozen)).

`os2u` (`RL2EQ` with `--all`, `MB2OS`, `OS2U`)
: `MB2OS` makes memberships and membership conditions into equations of a
  predicate (when there are some); `OS2U` then puts the sorts into the
  names of the operators, so that the result has a single sort
  (the transformation of Ölveczky and Lysne, as used by Lucas and
  Meseguer). Only when it gives something other than `nosorts`: when there
  are subsorts, memberships or ad-hoc overloading. Not with the
  polymorphic built-ins of `BOOL`.

And, when there are conditions, one way of handling them:

(none)
: the conditions are kept: the problem is an oriented conditional rewrite
  system. Not when there are associativity or commutativity axioms: no tool
  takes both.

`+unravel` (`UNRAVEL(all)`)
: every conditional equation becomes unconditional ones, by Marchiori's
  unraveling ([below](#equality-conditions)).

## Maude's strategy

Maude does not rewrite anywhere. It evaluates the arguments of an operator
that its `strat` attribute lists before a `0`, in that order, then tries
the equations at the top, then the arguments listed after that `0`, and so
on; an argument not listed is never evaluated. An operator without `strat`
has the strategy `(1 ... n 0)`: every argument, then the top. A module can
terminate with these strategies and not with rewriting at large (as
{src}`examples/lazy.maude` does). On the `nosorts` routes, when it is sound,
MTT also builds the problem with Maude's strategy:

`+innermost`
: `(STRATEGY INNERMOST)`, when every operator the statements use evaluates
  all its arguments before the top (no `strat`, or a strategy such as
  `(2 1 0)`): each of Maude's steps is then an innermost step.

`+innermost+cs`
: `(STRATEGY INNERMOST)` and `(STRATEGY CONTEXTSENSITIVE ...)`, when some
  strategy leaves arguments out, and each is a list of arguments followed by
  one `0` (as `if_then_else_fi`'s, `(1 0)`): each of Maude's steps rewrites
  an argument of the strategies, with the arguments of the strategy below
  it in normal form, which is an innermost context-sensitive step.

`+cs`
: `(STRATEGY CONTEXTSENSITIVE ...)`, for any strategy (`(1 0 2 0)`
  included): each of Maude's steps rewrites an argument of the strategies.
  A conditional module is unraveled first: `nosorts+unravel+cs`.

The replacement map of the problem (the arguments that may be rewritten)
comes from the `strat` attributes of the module that the route has built,
where `NOSORTS` and `RL2EQ` have made Maude's strategies explicit.

Innermost termination does not imply termination under a lazy strategy:
with `eq f(a) = f(a) .`, `eq a = b .` and `f` with `strat (0)`, every
innermost rewriting of `f(a)` evaluates `a` first, and stops at `f(b)`;
Maude rewrites `f(a)` at the top, forever. That is why `+innermost` is only
built when every strategy is eager.

The innermost routes need every step of Maude to be a step of the problem
with its arguments in normal form, so the problem must not rewrite where
Maude does not: they are not built with rules (Maude rewrites with them
anywhere), conditions (no tool takes them with a strategy), subsorts or
memberships, identities, ad-hoc overloading (the problem would have
redexes below Maude's), nor with associativity or commutativity axioms (no
tool takes them with a strategy). `BOOL`'s operators are an exception: see
[below](#bool).

A `YES` on one of these routes proves that Maude's evaluation terminates,
and the answer says so. When a route for full rewriting answers `YES` up to
three seconds after one of them, its answer is preferred.

(frozen)=
### Frozen arguments

`frozen` only concerns rules: Maude does not rewrite with them inside a
frozen argument. With `--all`, the `frozen` attributes are ignored: the
rules, as equations, may rewrite in every argument. That only adds
rewrites, so a proof without them holds with them. Since a replacement map
is one per operator, and the rules may then rewrite anywhere, no strategy
route is built with `--all`: the problems are for full rewriting.

This loses little in practice: Maude applies a rule to a term whose
equations are already evaluated (its strategy is (→E! →R)!), and in a
sufficiently complete module, coherent with that strategy, the left sides
of the rules are mostly constructor terms, where the strategies of the
defined operators do not matter.

(bool)=
### BOOL

When `BOOL` is included, as it is by default, its equations are part of
the module, with the associativity and commutativity of `_and_`, `_or_` and
`_xor_`. On the `+innermost` route, the equations of `BOOL`'s operators
that nothing else uses (the statements of the module, and the equations of
the `BOOL` operators they use) are left out, and their axioms with them.
That is sound for innermost termination: when the rest is innermost
terminating, a non-terminating innermost rewriting would have to rewrite
with those equations forever; they only apply to terms whose root is one of
those operators, and once their arguments are in normal form they lead, by
`BOOL`'s equations alone (which terminate modulo their axioms: AProVE
proves it), to a normal form, which no
other equation can rewrite again, since no other equation creates those
operators. Not when the module adds equations to `BOOL`'s operators.

## Built-ins, owise

`BOOL`'s polymorphic built-ins are given equations by `NOSORTS` that rewrite
at least as much as Maude does:

    if true then X else Y fi = X    if false then X else Y fi = Y
    X == Y = true    X == Y = false    X =/= Y = true    X =/= Y = false

with `if_then_else_fi` keeping Maude's strategy, `strat (1 0)`. Maude
computes `u == v` by comparing the normal forms of `u` and `v`: the result
is one of `true` and `false`, and the two equations allow both. A
termination proof of the problem covers whichever Maude chooses; but a
loop of the problem may not be one of Maude's (with
`eq f(true, false, X) = f(X, X, X) .`, `f(true, false, a == a)` loops in the
problem and not in Maude). A deterministic model would compare the
arguments constructor by constructor; it would only help on constructor
terms, since a normal form with a defined symbol at the top (or a variable)
can be equal or not to anything, and it is not implemented.

The other built-in operators with arguments (those of `NAT`, `INT`,
`FLOAT`, `STRING`, `QID`, ...) are evaluated by C++ code; a module that
has one, declared or imported, used or not (its flattened form is
checked), is `UNSUPPORTED`; so is one with an operator with the `iter`
attribute (mainly `NAT`'s `s_`, where 2 is `s_^2(0)`), and one with a
statement whose left side is a variable.

Equations with the `owise` attribute are taken as ordinary equations. Maude
uses an `owise` equation on a term only when no other equation applies to it
at the top, its arguments being in normal form; the equation without the
attribute applies in those cases and in more. So every rewriting of Maude
is one of the problem, and the termination of the problem implies Maude's
(the same holds on the innermost routes, since Maude's `owise` steps are
innermost). The converse fails, and proofs are lost: with
`eq f(0) = 0 .` and `eq f(N) = f(p(N)) [owise] .`, the problem rewrites
`f(0)` with the second equation too, and loops. Equations with `nonexec`
are left out, since Maude does not use them.

(equality-conditions)=
## Equality conditions

`UNRAVEL` turns `ceq l = r if u = v` into `l = U(u, X1, ..., Xn)` and
`U(v, X1, ..., Xn) = r`, with `X1, ..., Xn` the variables of `l`, when `v` has
no defined symbol (no operator at the top of a left side, no built-in):
the condition is then tested by matching `u`'s normal form against `v`,
as if it were the matching condition `v := u`. It is sound: Maude
evaluates both sides to normal form and compares them; the normal form of
any instance of `v` by normal forms is that instance itself, so the
condition holds exactly when `u`'s normal form is that instance, that is,
when it matches `v` with the variables of `v` bound as they are. When those
variables also occur in `l`, the pattern `U(v, X1, ..., Xn)` is not linear
(`v`'s variables appear among the `Xi`): matching it checks that `u`'s
normal form is `v` with those very values. Any other equality, and any
membership condition, is not tested: the unraveled equations rewrite in
more cases, which is sound.

On the routes that keep the conditions, an equality `u = v` is written for
the tools as `u -> v` when `v` has no defined symbol (reachability, as
above), `v -> u` when `u` has none, and `u -> Z, v -> Z` (`Z` fresh)
otherwise; a matching condition `p := t` is `t -> p`.

## The names of the routes

| Route | Steps (after ID-REMOVE) | Problem |
|---|---|---|
| `nosorts` | `NOSORTS`, `RL2EQ` | conditional if the module is |
| `nosorts+unravel` | `NOSORTS`, `RL2EQ`, `UNRAVEL(all)` | unconditional |
| `os2u` | `RL2EQ`, `MB2OS` (if memberships), `OS2U` | conditional if the module is, or has memberships |
| `os2u+unravel` | `RL2EQ`, `MB2OS`, `OS2U`, `UNRAVEL(all)` | unconditional |
| `nosorts+innermost` | `NOSORTS` | `STRATEGY INNERMOST`, without `BOOL`'s unused equations |
| `nosorts+innermost+cs` | `NOSORTS` | `STRATEGY INNERMOST` and `CONTEXTSENSITIVE` |
| `nosorts+cs` | `NOSORTS`, `RL2EQ` | `STRATEGY CONTEXTSENSITIVE` |
| `nosorts+unravel+cs` | `NOSORTS`, `RL2EQ`, `UNRAVEL(all)` | `STRATEGY CONTEXTSENSITIVE` |

`RL2EQ` only with `--all` (and on a system module). With `-v`, the routes
left out are listed, with the reason.

## The TPDB problem

The problem has the operators and variables, renamed to names the tools
read (`_+_` is `plus`, `0` is `n0`, ...), the equations as rules, and:

- `(THEORY (AC f) (A g) (C h))` for the associativity and commutativity
  attributes;
- `(CONDITIONTYPE ORIENTED)` and the conditions, when there are some
  ([above](#equality-conditions));
- `(STRATEGY ...)` on the strategy routes.

## The tools

AProVE takes at most one of conditions, a theory (axioms), and a strategy
(innermost context-sensitive rewriting counts as one); MU-TERM does not take
a theory together with conditions or a strategy. Each problem goes to the
tools that take it; a route whose problem no tool takes is not run.

The runs go in parallel, at most `--jobs` at a time (default 6). The first
`YES` stops all the others (unless `--keep-going`). A `NO` on a problem stops the other
tool on the same problem, but not the other routes: a `NO` is about the
transformed system, which rewrites more than the module, so in general it
says nothing about the module (but see below). Two routes that give the
same problem are run once.

(no-answer)=
## When a NO is the module's

A `NO` on the route `nosorts` is the answer when that route changes nothing
and its problem rewrites exactly as the module does:

- `NOSORTS` is the identity: the module has one sort, no memberships, no
  operator declared at the kind (with one, `X:S` becomes a variable that
  also matches the terms that only have the kind: `op f : S ~> S` and
  `eq g(X) = g(f(X))` stop in Maude, and loop without sorts), and no
  special operator with arguments (`BOOL`'s `_==_` and `_=/=_` get
  equations that give both results); no identities (no `ID-REMOVE`);
- the TPDB problem adds no rewrites: no `owise` equations (written as
  ordinary ones), no matching condition whose pattern has a defined
  operator (`t -> p` reaches instances of `p` that are not normal forms);
  an equality `u = v` written as a join `u -> Z, v -> Z` differs from
  Maude's (a common normal form) only when `Z` has no normal form, and then
  evaluating the condition does not end either;
- with `--all`, no frozen arguments (`RL2EQ` ignores them).

These are checked on the declarations, not on their use: a module that
includes `BOOL` has two sorts and `_==_`, used or not. For conditional
statements, the `NO` is operational non-termination (MU-TERM's `NO` on a
conditional problem), as a `YES` through `UNRAVEL` is operational
termination. A `YES` on a strategy route (`+innermost`, `+cs`) is about
Maude's strategy, another relation, and stays the answer when `nosorts`
gets a `NO`. With
`set include BOOL off .`, Lucas's two modules that differ only in the order
of their last two equations (one loops in Maude, the other does not) both
get `NO`: neither is operationally terminating, which does not mean that
they have infinite rewrite sequences (the answer and the proof say
*operationally*).

## Limitations

- When `BOOL`'s operators `_and_`, `_or_`, `_xor_` are used, or `BOOL` is
  included and the routes are not innermost, their associativity and
  commutativity rule out the routes that keep the conditions and the
  context-sensitive ones. `set include BOOL off .` before the module, when
  the module does not need `BOOL`, removes them.
- A `NO` is the answer only on `nosorts`, under the conditions above;
  otherwise a module whose routes all say `NO` is `UNKNOWN`, and usually
  does not terminate.
- The built-in operators with arguments other than those of `BOOL` are out
  of scope.
