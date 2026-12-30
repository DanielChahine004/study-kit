# Spec: checks from a supervisor's review of a kit-written paper

Purpose: a supervisor's 49 review items on a paper written under the kit showed fault kinds the kit let through. Add the checks that catch each kind (kit measure: a recurring defect class is caught before the author sees it). The analysis, with the evidence per kind, is in the slab repo at `plan/reviews/paper1_supervisor_lessons_2026-12-27.md` (read it first; the pre-review text is slab commits 3afc157 for Introduction/Results/Discussion and 28cadf5 for the Method, readable with `git -C <slab repo> show COMMIT:paper1/sections/FILE`).

Work: worktree on branch `review-lessons` from `next`. No push, no merge, no release. Public repo: no machine paths, no private names, no sentences copied from the private paper in fixtures (write short fixtures of the same shape).

Each check gets a test that fails on a fixture of the real case's shape and passes on the corrected form. Also run each on the slab pre-review text and on the current slab `paper1/` and `paper2/` and report hit counts (false alarms judged by reading up to 10 hits each).

1. Floats: `[H]`/`[h]` placement (`register.float_here`) becomes a failing test in the paper test set, not a report line. Message names file:line and the house style.
2. Joined words (`wording.joined_words`): a bug: a joined word from a pulled edit counts as known because the paper's own text now holds it ("opticalcoupling"). A word counts as known only if the text before the edit held it, or it is in the dictionary/terms the function already uses. Keep the signature typed.
3. Section opening: a `\section` with three or more `\subsection`s and no prose paragraph before the first fails. Change rule R2 in `rules/writing-rules.md` to: "A section with three or more subsections opens with one short paragraph saying what it does and in what order. Elsewhere, no roadmap sentences." If the present R2 check flags such an opening paragraph, exempt it.
4. Sentence length: report (not fail) sentences over 60 words, file:line and count, in the register report.
5. Informal words: add to `R6_WORDS` (report as today): "sit in", "sits in", "carries", "swept", "for good", "run across", "runs across", "runs through".
6. Self-citation: report (not fail) a citation command whose keys are all the authors' own; own keys come from a new optional `kit.toml` list (e.g. `[paper] own_citations = [...]` or surnames matched against the bib `author` field: pick the one that fits the existing config code and document it in the README in two lines). Absent setting: check is silent and says so once.
7. Method plan lint (`purpose.py`): report a point under the plan's Method heading that contains reason, why, justif or understood, with the note "a justification belongs in the Discussion unless the reader needs it to follow the method".
8. Rules text (short): add to the scope paragraph at the top of `writing-rules.md`: "In a paper, one meaning outranks fewest words: keep the link words, the full noun and the reason." Add the three reviewer questions Q1 to Q3 from the analysis to wherever the kit holds its prose-reviewer prompt or checklist (find it; if none exists, add them under a "Reviewer questions" heading in the rules and say so).

Done: `pixi run test` (or the kit's own test command, see README) passes; new tests listed. Not in scope: term table, symbol table.

Evidence to return (at most 15 lines): commit id, test line, per check the hit counts on pre-review text / current paper1 / paper2 with false alarms judged, anything not done and why.
