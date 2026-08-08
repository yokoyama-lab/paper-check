# Verification harnesses for AI-assisted research

*A methodology note from the Yokoyama Lab (Nanzan University). Japanese version:
[`methodology.ja.md`](methodology.ja.md).*

This document describes seven concrete practices we use to keep the reliability of
research output from degrading as more of the writing, coding and proving is done
with AI assistance. Each practice is described as a triple: **what it protects**,
**how it is implemented**, and **how its detection power is measured**. Every number
in this document is measured; nothing is estimated. Where we have not measured
something, we say so.

---

## 1. The problem

Generation became cheap. Verification did not.

The consequence is not that AI-assisted work is wrong more often — it is that the
*ratio of unverified claims to verified ones* rises, and the rise is invisible. A
manuscript with a stale number looks exactly like a manuscript with a correct one. A
Lean development that silently acquired `sorryAx` builds exactly like one that did
not. A measurement produced by one buggy tracer looks exactly like a correct
measurement, because there is nothing to compare it against.

Underneath all of these is one failure mode:

> **Silence means two different things — "checked, nothing wrong" and "never checked"
> — and nothing in the system distinguishes them.**

We have hit this concretely and repeatedly:

- A manuscript whose numeric claims were frozen with `claims.lock.json` was **never
  actually checked in production for weeks**. The checker exited with code 2 ("not a
  configured project") and the save hook discarded that silently.
- A numeric extractor written with English typographic conventions dropped every
  number written flush against Japanese text (`1変数`, `ちょうど0回`), because Python's
  `\w` includes CJK characters. Tests were green. Detection on one manuscript was
  **4/10 instead of 10/10**, and nobody could tell, because the miss looked like a pass.
- A space-usage tracer counted the same Janus stack cell once per referencing frame,
  because Janus passes procedure arguments by reference. The reported peak was
  **75,802 when the true value was 310** — a factor of about 245. Two headline claims
  in an internal report ("three orders of magnitude", "1/1263") were retracted; the
  real factors were about 13× and about 9×.

None of these were caught by "being careful". They were caught by building something
that refuses to be silent.

---

## 2. Principles

These six principles generated the seven practices in §3. They are the transferable
part; the tooling is incidental.

**P1. Never be silent about what you did not check.**
A checker that has no configuration for a document must say "I checked nothing"
rather than exiting quietly. Our checker now has two layers: a *precise layer* for
registered manuscripts (venue-specific thresholds: page limits, overfull-box
baselines, proof-source paths) and a *zero-configuration layer* that runs
unconditionally on anything containing `.tex` (claim freezing, forbidden punctuation,
em dashes). The zero-configuration layer also prints *which checks it is not
running*. The reason is coverage, measured: over 30 days we touched 28 manuscripts
while the registered-project table held 3. **Registration cost is a coverage tax.**

**P2. Measure detection and false alarms as a pair.**
A checker that fails on any edit at all achieves 100% detection and is useless. A
detection rate reported without a false-alarm rate is not a measurement. Every
detection-power figure in §4 is reported with its benign-edit counterpart.

**P3. Put the check where it runs every time — bind it to the artifact, not the agent.**
An editor hook only fires when *that particular agent* edits the file. Edits from a
web UI, from a co-author, or arriving via `git pull` pass through untouched. The same
check therefore also lives in `.git/hooks/pre-commit`, where it is bound to the
commit rather than to whoever produced it. Currently installed on **27 of 154**
manuscript projects.

**P4. Soundness requirements are asymmetric between upper and lower bounds.**
For an *upper* bound — a construction, a schedule, a witness — an immature or
untrusted tool is fine, because the output is checkable: run it through a verifier
and lies are eliminated. For a *lower* bound — a claim that no better object exists —
you need a proof log or a proof assistant, because there is no witness to check.
Maturity here means "does not lie" (proof certificates, kernel type-checking), not
"is fast".

**P5. Label the epistemic tier of every claim, and keep the labels in one ledger.**
"Proved" is not one thing. Distinguishing machine-checked from hand-written from
sketched is what stops a conjecture from being written in the indicative mood three
notes later.

**P6. A comparison baseline must not contain the change being evaluated.**
After integrating the new check into the main checker, the baseline arm of our
experiment suddenly scored 10/10. This is arithmetically obvious in hindsight and
would have produced the false conclusion "the existing check catches these too". We
added a `--no-claims` flag to separate them and re-measured. **Suspect baseline
contamination every time you integrate.**

---

## 3. The seven practices

### 3.1 claimlock — freezing numeric claims by paragraph

**What it protects.** Numbers in the prose that have drifted away from their source:
a value updated in the Lean development but not in the text, a value from §4 pasted
into §5, a transcription error from a primary source, two entries in a table swapped.

**How it is implemented.** Represent each paragraph by *the ordered sequence of
numbers occurring in it*, and represent the document as the multiset of those
sequences. Compare against an approved snapshot (`claims.lock.json`). **No wording is
inspected at all.** Consequences:

- Rephrasing, copy-editing and reordering paragraphs trigger nothing.
- Swapping values, permuting them, adding or removing one always trips.
- Numbers inside mathematics and inside tables are covered on equal terms.
- No ledger of value→source is required, so adoption is one command:
  `claimlock.py --project <dir> --accept`.

Two design decisions carry most of the weight, and both were found by measurement:

1. **The sequence must be ordered, not a set.** Mutations that permute values within a
   paragraph leave the multiset unchanged. Ordering catches them (5/5); a multiset
   representation would have missed all of them.
2. **The number regex must not treat CJK characters as word constituents.** Python's
   `\w` does, so `(?<![\w.])` silently deletes every number written flush against
   Japanese text. Using `(?<![0-9A-Za-z_.])` raised paragraph-profile counts from
   6 to 17 and from 24 to 37 on two manuscripts — that much of the text had been
   unchecked. Inside `$...$` only, a trailing letter is allowed, so that the
   coefficient in `$126a$` is captured; outside mathematics the same rule would
   capture typesetting constants such as `\tabcolsep{2pt}`.

**How its detection power is measured.** See §4. Unit tests: 28, pinning both "what
must be extracted" and "what must not be".

**Known limit.** Numbers written as words are out of reach by construction. An
English sentence saying `exactly once` cannot be protected; the Japanese convention
of writing `1回` can. **In a multilingual manuscript the protected surface differs by
language.**

### 3.2 Layer labels — a ledger of proof tiers

**What it protects.** The gradual promotion of a conjecture into an assertion. A
result that is machine-checked, one that is written out on paper, and one that is a
sketch supported by experiments are three different things, and only the first is
settled.

**How it is implemented.** A single `STATUS.md` per project, one row per result, with
a tier label:

| Tier | Meaning |
|---|---|
| 1 | Machine-checked. Zero `sorry`, `lake build` passes. Settled. |
| 2 | Written out on paper and hand-checked. Not asserted unqualified until reviewed or mechanized. |
| 3 | Sketch plus machine experiments. In substance a conjecture. |

Two refinements matter. First, the same label is written on the theorem heading in
the manuscript, not only in the ledger, so a reader of the draft sees the tier. Second
— and this is the one that is easy to get wrong — **bounded machine verification is
not tier 1**. `decide` over n ≤ 20, a DRAT certificate, an exhaustive search: these
are checked instances, not a theorem for all n. They get their own note.

**Status.** Two ledgers exist (19 rows and 13 rows). **The ledger itself is not
machine-checked**: tier 1's justification (`sorry`-freedom) is verifiable by build,
but the correspondence between ledger row and artifact is maintained by hand. This is
the least-automated practice of the seven and the obvious next target.

### 3.3 Double implementation cross-check

**What it protects.** Measurement error that no amount of care inside a single
implementation can reveal, because there is nothing to disagree with.

**How it is implemented.** Write the quantity twice, independently — a naive
implementation and a fast one (recurrence or DP), or two different pruning strategies
— and assert agreement on the overlapping domain. **Numbers from a range where the two
do not agree are neither used nor published.** Where a third-party implementation of
the same quantity exists, cross-check against it too.

The rule was written after the 245× incident described in §1. The instrumentation now
carries an explicit cell-identity deduplication (`id(cell)` keyed, first-seen name
pinned), and the cross-check is a test, not a one-off: it pins agreement with five
previously measured figures, asserts that pass-by-reference arrays are not
double-counted, and compares total step counts against an independent profiler from a
separate implementation.

**How its detection power is measured.** Not measured as a rate — the population of
possible measurement bugs is not enumerable. What is pinned instead is the specific
regression: the incident that motivated the rule is a test case, so the same bug
cannot return silently.

### 3.4 Mutation injection — measuring the detection power of the checker itself

**What it protects.** The checker. A checker with no measured detection power is a
claim, not a control.

**How it is implemented.** Inject single-site faults into a copy of the manuscript
(never the original), one per copy, and record whether the checker fails. In parallel,
apply *legitimate* edits and record whether the checker fails on those. The fault
taxonomy is derived from failures that actually occurred:

| Class | Fault |
|---|---|
| C1 | A number with no source enters the text |
| C2 | Stale number: the computation was updated, the prose was not (the value exists elsewhere in the ledger) |
| C3 | Misreading of a primary source |
| C4 | Rotted citation: a theorem was renamed and the ledger still points at the old name |
| C5 | Reordering: values permuted within a paragraph; the set is unchanged |
| C6 | A number written as a word |

Benign edits are grouped by how hard they are to pass: *unrelated* (editing a sentence
with no numbers — nothing may fail on these), *adjacent* (rephrasing a sentence that
contains numbers, values unchanged — context-sensitive checkers may fail here), and
*addition* (adding a new number together with its source — a request for
re-approval here is correct behaviour, not a false alarm).

Every mutant is applied to a freshly regenerated copy, and the approved snapshot is
always generated **from the correct text before mutation**, so that the fault cannot
be approved into the baseline.

**Making the measurement durable.** The figures in §4 were originally a one-off
measurement, which means a later change to the checker could quietly degrade them.
They are now a regression test that actually runs the three experiments and asserts
thresholds (about 20 seconds). Crucially, **the denominators are pinned too** —
detection rate rises trivially if you quietly delete mutants.

### 3.5 prior_art ledger — a negative filter for novelty

**What it protects.** Effort spent re-deriving something already known, and the more
serious failure of claiming it.

**How it is implemented.** A ledger of known facts, each entry carrying a fixed set of
fields — *kind / claim / source / primary-source confirmation / implication / related
candidates* — where *kind* is one of `known` / `caution` / `to-confirm`. The point is
**not** to automate the novelty decision, which stays with a human; the point is to
automate *early rejection*. Each idea document declares the ledger IDs it depends on.

The ledger is machine-checked: ID existence, uniqueness and contiguity; presence of
all required fields; the vocabulary of *kind*; that `known` entries carry a source;
that unconfirmed entries are marked; that every ID declared by an idea document
exists; and that the cross-references between ledger and idea documents agree in both
directions.

**Status.** Two instances: a Markdown ledger of 28 entries with the checker described
above, and a JSON ledger of 21 entries whose checker additionally *drops entries whose
evidence field is empty* and regenerates the human-readable view from the JSON, so the
prose cannot drift from the data.

### 3.6 Axiom audit — pinning the axiom set so the build fails when it grows

**What it protects.** Silent weakening of a formal development: an added axiom, a
`sorry` that survives, a dependency on classical choice that was not intended.

**How it is implemented.** For each exported result, pair `#print axioms <name>` with
`#guard_msgs`, so the *expected axiom set is a literal in the source*. If the set
grows, the message no longer matches and **the build fails**. In our main development
the transition-system layer is pinned to `[]`, `[propext]` or `[propext, Quot.sound]`,
and exactly four results in the complexity layer are permitted `Classical.choice`.
50 results are pinned this way, the audit module is imported by the root module, and
CI runs `lake build --iofail --wfail`.

This is strictly stronger than grepping for `sorry`: the kernel is doing the checking,
and it also catches axioms introduced through dependencies rather than written locally.
It is also load-bearing for build configuration decisions — the audit is what showed
that dropping a particular instance causes `Classical.choice` to appear in a proof.

For Rocq the analogue is `Print Assumptions` with a whitelist; a script generates the
full audit and exits non-zero on any axiom outside the list, and CI compares a
regenerated manifest with `git diff --exit-code`.

**Generating the audit from what the paper cites.** A hand-written audit only covers
what someone remembered to write down. We therefore generate it in the other
direction: parse the manuscript for cited identifiers, resolve them against the
declarations in the proof sources, and emit a fully-qualified `Print Assumptions` for
every cited theorem, tagged by which manuscript cites it. Identifiers that are cited
but not in the build target are flagged. **Measured on first run: of 83 identifiers
cited by the manuscripts, 33 had no audit at all, 8 of them cited by the letter under
submission.** The generated file now holds 92 audit lines and the output is
deterministic, so regenerating and diffing tells you whether the citations changed.

**Status by site (measured).** 50 pinned results wired into build and CI; 47 in the
public mirror of that development, also wired; 39 Rocq assumptions audited via a
manifest compared in CI; 55 pinned in a third development that is **run by hand and
wired into neither the build nor CI** — that one is a ledger, not a control. Scattered
bare `Print Assumptions` calls elsewhere are records only: they print, they do not fail.

### 3.7 Checks in pre-commit — binding the check to the artifact

**What it protects.** Everything the editor hook cannot see. Edits made in a web UI,
edits by a co-author, changes arriving via `git pull`.

**How it is implemented.** An installer writes `.git/hooks/pre-commit` in each
manuscript repository, running the fast (`.tex`-only, ~0.1 s) subset of the checker
and aborting the commit on failure. Three details determine whether it survives
contact with real use:

1. **Fail closed.** If the checker cannot be found, abort. "Cannot verify" is not "OK".
2. **Do not install onto a manuscript that is currently failing.** A hook that blocks
   from day one gets bypassed with `--no-verify` and then never runs again. The
   installer runs the check first, prints what is failing, and skips.
3. **Exclude frozen snapshots.** Files matching submitted / camera-ready / final are
   not checked. Making them green would mean editing the record of what was actually
   submitted.

The abort message names the exact commands to approve the change or to bypass, so the
hook does not turn into an obstacle whose only known workaround is disabling it.

**Status.** Installed on 27 of 154 manuscript projects — the remainder are ones that
are currently failing or that do not contain `.tex`.

---

## 4. Measured detection power

All figures below are measurements on real manuscripts, regenerated from the
experiment's JSON output rather than transcribed by hand.

**Three arms, one manuscript, 22 mutants and 8 benign edits:**

| Checker | Detection | False alarms |
|---|---|---|
| Value→source ledger (the pre-existing harness) | 13/22 (59%) | 0/8 |
| Context fingerprint, sliding window | 22/22 (100%) | 6/8 (75%) |
| Context fingerprint, paragraph (= claimlock) | 22/22 (100%) | 1/8 |

The ledger's misses are structural, not a matter of incompleteness: it catches C2
(stale numbers) 0/6 and C5 (reordering) 0/2. A ledger is a *set of values*, so it
cannot in principle distinguish two values that are both in it, and adding entries
does not help. It also excluded mathematics and tables from its scope entirely. The
window variant catches everything but fails on edits with no numbers in them at all,
because the window reaches into the neighbouring sentence; at 6/8 it is unusable. The
paragraph variant keeps 22/22 and drops to 1/8, and that one is the "new number added"
case, where requesting approval is the designed behaviour.

**Generalization to three manuscripts, 38 mutants and 17 benign edits:**

| | Mutants | Detected | Benign | False alarms |
|---|---|---|---|---|
| Manuscript A (has a ledger) | 22 | 22/22 | 8 | 1/8 (designed approval request) |
| Manuscript B (no ledger, Japanese, 75 KB) | 10 | 10/10 | 5 | 0/5 |
| Manuscript C (no ledger, Japanese/English pair) | 6 | 5/6 | 4 | 0/4 |
| **Total** | **38** | **37/38 (97%)** | **17** | **1/17 (6%)** |

The single miss is the C6 mutant: `exactly once` → `twice` in the English text.

The pre-existing check without claim freezing scored **0/16** on manuscripts B and C.
This is the expected result and worth stating plainly: that check inspects abstract
length, forbidden punctuation and identifier existence. **Numbers were simply not in
its scope.** The measurement is what made the gap visible.

**LLM review as a baseline** (a frontier model at high reasoning effort, given the
full manuscript). The LLM was given *more* information than claimlock — it was told
that zero or one numeric fault was present and given the five fault classes — so the
comparison is favourable to it. Ledger-side mutants are invisible in the prose and
were excluded, leaving 33 body-side mutants.

| Class | Mutants | claimlock | LLM review |
|---|---|---|---|
| C1 number with no source | 9 | 9/9 | 5/9 |
| C2 value confusion | 13 | 13/13 | 11/13 |
| C3 misreading a source | 5 | 5/5 | 5/5 |
| C5 reordering | 5 | 5/5 | 2/5 |
| C6 number written as a word | 1 | 0/1 | 1/1 |
| **Total** | **33** | **32/33** | **24/33** |

They are not solving the same problem — claim freezing detects *change from an
approved state* (regression detection), while the LLM reads the manuscript cold
(review) — so this is a comparison of coverage, not of quality. Three things follow:

1. **The complementarity runs in both directions.** Reordering is hard to see by
   reading (2/5) and trivial for an ordered representation (5/5). A number written as a
   word is unreachable for a numeric check (0/1) and easy for a reader (1/1).
   **Mutants missed by both: 0.** Used together the coverage is 33/33.

2. **The decisive difference is noise.** On an *unmutated* manuscript the LLM produced
   a finding **9 times out of 9**, and on legitimate edits 12 times out of 17. Its
   output therefore carries no information in the fact that it fired; every run must be
   adjudicated. Claim freezing fired on 1 of 17 benign edits, so **when it is silent,
   nothing has actually changed**. That difference, not the detection rate, is what
   decides whether a check can run on every save.

3. **Cost.** One LLM pass consumed 772,374 input and 154,270 output tokens — roughly
   9 US dollars and 15 minutes of wall clock. Claim freezing takes 0.1 seconds and is
   free. Only one of these can run on every save.

**The noisy arm still paid for itself.** Of the findings the LLM produced against the
*correct* manuscripts, every quotation was real (no fabrication), and checking them
against primary sources showed **two were genuine defects** — one internal
inconsistency about which of two published values a concluding sentence referred to,
and one Θ/Ω confusion where the cited theorem is an identity and therefore yields only
a lower bound. A third finding was confidently stated and **fabricated in its
reasoning**: it asserted a fact about a repository the model had never been shown. A
fourth was arithmetically consistent with the manuscript but revealed that the prose
omitted a term, so an attentive reader would compute a different total.

Both genuine defects are in a layer claim freezing cannot reach by construction. The
Θ→Ω correction changes no numbers, so the numeric check stayed silent — correctly.
The other correction did change a number, so it demanded re-approval — also correctly.
**The two tools are layers, not alternatives.**

**Regression on the measurement itself:** 81 tests, of which 28 pin numeric
extraction, 46 pin the soundness of the mutant definitions, and 7 re-run the three
experiments and assert both the detection thresholds and the denominators
(about 16 seconds total).

---

## 5. Failure modes worth naming

Every one of these was observed, not hypothesized. They share a shape: **the check was
green and was not running.**

| Failure | How it looked | What fixed it |
|---|---|---|
| Unregistered project | Checker exits 2, hook discards it silently. A frozen manuscript went unchecked in production. | Zero-configuration layer runs unconditionally; unrun checks are printed |
| Locale-blind regex | Green tests, 4/10 detection on a Japanese manuscript | ASCII-only lookaround; unit tests pinning extraction on Japanese text |
| Math-mode coefficient dropped | The coefficient in `$126a + 106$` was never extracted; the manuscript's central expression was unchecked | Allow a trailing letter inside `$...$` only |
| Baseline contamination | After integration the baseline arm scored 10/10, which would have supported the opposite conclusion | A flag to disable the new check; re-measure |
| Detection rate as a one-off number | A later refactor could degrade it invisibly | Regression test running the real experiments, with denominators pinned |
| Agent-bound checking | Web UI, co-author and `git pull` edits never checked | The same check in `pre-commit` |
| Unhelpful diagnostics | "Closest paragraph" was chosen by *count* of shared numbers, so long paragraphs always won and the message pointed somewhere unrelated | Size-normalized overlap (Jaccard), preferring equal-length candidates; regression test |
| Single-implementation measurement | A 245× overcount published internally as a three-orders-of-magnitude claim | Two independent implementations; the incident pinned as a test |
| Hand-written audit | 33 of 83 cited theorems had no axiom audit | Generate the audit from the manuscript's citations |

---

## 6. Limits

We would rather state these than have them found for us.

- **The mutants were designed by the author of the checker.** This is a selection
  bias, and the honest fix is a corpus built from retracted papers, errata and
  reviewer comments. Not done.
- **38 mutants over 3 manuscripts is small**, all from one lab, all in one field, and
  two of the three are in Japanese.
- **Non-numeric claims are almost entirely out of scope.** Theorem statements, the
  content of citations, figure captions. Only the rotted-citation class touches
  non-numeric material.
- **The human arm is not measured.** The instrument exists — a 71-item worksheet
  (33 mutants, 17 benign edits, 21 unchanged), shuffled with a fixed seed, answerable
  in about an hour — but it has not been run. Until it is, we cannot say how much of
  the machine's detection a careful reader would have achieved anyway, which is the
  number that would size the contribution.
- **Whether the approval workflow is tolerable in practice is unmeasured.** Adding a
  new number requires re-approval by design; how often that fires during real writing
  has not been counted.
- **The tier-label ledger is maintained by hand.** Nothing checks that a row marked
  tier 1 corresponds to a `sorry`-free artifact.
- **The claim-freezing snapshot is only as good as the approval discipline.** Approving
  without verifying the value converts the tool into a rubber stamp. Nothing in the
  tool prevents this; it is a process obligation.

---

## 7. If you want to adopt one of these

In our experience the order below maximizes benefit per unit of effort.

1. **Axiom audit**, if you have a formal development. It is the cheapest, it fails the
   build rather than printing a warning, and it needs no infrastructure.
2. **Claim freezing**, if you write papers with numbers in them. One command to adopt,
   no ledger required, 0.1 s per run. Fix the number regex for your language before
   trusting the output — and write the extraction tests first.
3. **Checks in pre-commit**, once you have any check at all. This is the difference
   between a check that covers your edits and one that covers the artifact.
4. **Tier labels**, which cost only the discipline of one ledger file, and prevent the
   specific failure of a conjecture hardening into an assertion across successive notes.
5. **Mutation injection**, when you want to know whether your checker is worth
   running. Report detection and false alarms together or do not report.
6. **Double implementation**, for anything you intend to publish a measurement of.
7. **prior_art ledger**, once the project is large enough that early rejection saves
   more than the ledger costs.
