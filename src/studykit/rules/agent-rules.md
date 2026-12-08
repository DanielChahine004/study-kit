These rules are shared by every repository made from study-template. `(TEMPLATE: X)` names section X of the template guide: `docs/TEMPLATE.md` here, or in https://github.com/DanielChahine004/study-template.

## Never typed, never hand-edited
- A number in the manuscript is never typed: a table comes from `step3_outputs/tables.py`, a number in prose is `\fact{name}` from `step3_outputs/facts.py`, a figure comes from `step3_outputs/figures.py` through `studykit.figures`. Fix the generator, never the output. Add a fact in the same change as its number. (TEMPLATE: Sources)
- A sentence resting on a passage of another paper carries `\claim{Key/id}`; never claim a passage that has no annotation in the paperstore. (TEMPLATE: Sources)
- A reference is never typed: add key and DOI to `report/references.txt`, then `pixi run references --fetch`. Never edit the `.bib`. (TEMPLATE: References)
- Generated files: `paper/tables/*.tex`, `paper/sources.tex`, `paper/references.bib`, `paper/figures/*.pdf`, `report/figures/*.pdf`, `report/provenance.md`, `report/sources-paper.md`. Regenerate each with its `pixi run` task (`outputs`, `sources`, `references`, `provenance`); a hand-edit fails the tests.

## study.py and results/
- `study.py` is declarative: every command belongs in `FAMILIES`, however long the command runs. Name a family after the result the family establishes, not after the tool. `PAPER` names a section by its `\label{sec:...}` only. (TEMPLATE: The contract)
- Declare a new output by following an existing convention, not by adding a second list of names. Design points are data in `DESIGNS`; what a point lacks goes in its `"needs"`, never in a comment.
- Step folders hold thin drivers; larger code goes in `code/`. Nothing that makes a published result may live only in another checkout: copy it into `code/` with its commit.
- `results/` holds computed results only, read through `tables.load()`; hand-written records go in `results/records/` and hold no numbers.

## paper/ and Overleaf
- `paper/` is a standalone tree: nothing in it reads a file outside the folder. It compiles with XeLaTeX on Overleaf and tectonic here.
- Sync with Overleaf only through `overleaf-pull` and `overleaf-push`; never `git push overleaf` by hand and never hand-merge Overleaf's history. Pull before editing `paper/`, and run the tests on what the pull brought. Do not push a change that rewrites many lines while collaborators have suggestions open. (TEMPLATE: Overleaf)
- Prose is one line per paragraph (`pixi run reflow`). Floats stay in their section: a float that does not fit needs a page break or a smaller float, not a looser rule.

## Writing
- `report/writing-rules.md` is the rubric, copied from study-kit, and it is not advisory. Read it before adding prose. Edit rules in the kit, never here; `pixi run kit-update` refreshes the copy. (TEMPLATE: Writing rules)
- `report/writing-terms.md` is this paper's annex (terms, symbols, venue, rule overrides by id); add to it whenever the manuscript coins a term.
- Plan before drafting: `report/purpose-paper.md` holds the claim, each section's job and each paragraph's point. When the content stops fitting, change the plan first, then the text.
- `report/brief.md` says what the study is for and what would make it wrong; write it before the first result.
- Before a headline claim goes into a paper, run the kit's claim-check workflow (`workflows/paper-claim-check.js` in study-kit) on the claim: one run per version of the claim, with no hand-started substitute; a rerun needs a changed claim or the user's word. Check each finding yourself, then add one line to `plan/workflow_runs.md`: date, workflow, claim, tokens, findings raised, findings confirmed, what changed.

## Tests and changes
- `pixi run test` before any push. Study-specific checks belong in `tests/test_study.py`.
- Changes go straight to `main` after the tests pass; there are no pull requests. CI runs the same checks and builds the paper on every push; fix a failure on `main`.
