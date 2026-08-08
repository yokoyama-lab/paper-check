# paper-check

Machine checks for the invariants of a LaTeX manuscript, and a note on the
methodology behind them.

The problem these address is not typos.  It is that **generating text has become
cheap while checking it has not**, so the number of claims in a manuscript that
nobody has verified goes up.  Worse, a checker that stays silent is
indistinguishable from a checker that never ran — so silence has to be made to
mean something.

## `claimlock.py` — freeze the numbers, not the prose

A manuscript's numbers are the part a reader cannot verify and an author cannot
re-derive on every edit.  `claimlock` represents each paragraph by **the ordered
sequence of numbers in it**, and compares the whole document against an approved
snapshot.  It never looks at the wording.  Consequently:

* rewording, polishing and reordering paragraphs change nothing — no false
  positive;
* a transposed value, a reordered pair, an added or dropped number always
  fails — a true positive;
* numbers inside maths and inside tables count the same as numbers in prose.

```
python3 claimlock.py --project <dir> --accept   # approve the current text
python3 claimlock.py --project <dir>            # check; exit 1 on violation
```

Approval is needed only when a paragraph containing numbers changes.  Polishing
needs none.

**Measured detection power** (one manuscript, 22 injected faults, 8 legitimate
edits):

| Method | Detected | False positives |
|---|---:|---:|
| Provenance ledger only | 13 / 22 (59%) | 0 / 8 |
| `claimlock` | **22 / 22 (100%)** | 1 / 8 |

The single false positive is a request to approve a newly introduced number,
which is the intended behaviour rather than a defect.

Detection rate alone would not have been worth reporting: a checker that fails
everything scores 100%.  The two columns have to be measured together, and that
is the point `docs/methodology.md` argues at length.

## `bib_check.py` — verify bibliography entries against primary sources

Checks entries against Crossref so that authors, year, venue and DOI are not
taken on trust. Configuration is by environment variable:

| Variable | Meaning |
|---|---|
| `PAPER_CHECK_MAILTO` | contact address for Crossref's polite pool (unset = none sent) |
| `PAPER_CHECK_BIB_DIRS` | colon-separated directories holding shared `.bib` files |

## `install-precommit.sh` — put the check where it runs every time

A save-time hook only fires when the tool that saves the file runs it.  Edits
made in a web editor, by a co-author, or arriving through `git pull` go
unchecked.  This installs the same check as a `pre-commit` hook in a manuscript
repository, so the commit is what gets checked.

```
PAPER_CHECK_SCRIPT=/path/to/your_check.py \
  ./install-precommit.sh <manuscript-dir>...  # install
./install-precommit.sh --list                 # list installed
./install-precommit.sh --uninstall <dir>...   # remove
```

**`PAPER_CHECK_SCRIPT` is required here**, because the per-venue checker this
was written for (`paper_check.py`) is not shipped — see *What is not here*.
Point it at your own checker: anything that takes a directory, exits 0 on
pass, 1 on violation, and 2 when there is nothing to check.

`--list` scans `$HOME/dev/overleaf` by default; set
`PAPER_CHECK_PROJECT_ROOT` to point it elsewhere.

## The methodology note

`docs/methodology.md` (English) and `docs/methodology.ja.md` (Japanese) set out
the seven practices these tools came from, and — more usefully — the principles
that decide whether a check is worth having:

* **never stay silent about not having checked**: distinguish "no violation"
  from "no checker ran";
* **measure detection rate and false-positive rate together**, by injecting
  faults; a detection rate on its own is not evidence;
* **put checks where they run every time** (CI, `pre-commit`), not where they
  run when someone remembers;
* **lower bounds and upper bounds are not equally sound** under restriction of
  the input set — a distinction that matters whenever a measurement covers only
  part of the domain.

## What is not here

The **mutation-injection corpus** — the experiment that produced the numbers
above — is not in this repository and will not be. A mutation is defined as a
specific edit to a specific sentence, so the corpus quotes manuscripts that are
not yet published. The runners are generic but the corpus is not, and splitting
them without the corpus would leave the runners with nothing to run.

`paper_check.py`, the per-venue invariant checker, is likewise held back: its
configuration table records page limits and measured overfull values for
manuscripts under submission.

Both live in a private development repository. If you want to reproduce the
detection-power measurement on your own manuscripts, `docs/methodology.md` §3.4
describes the procedure; the mutation format is a list of
`(old, new, category)` triples with the requirement that `old` occurs exactly
once in the source.

## License

MIT.  See `LICENSE`.
