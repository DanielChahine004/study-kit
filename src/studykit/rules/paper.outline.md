---
process: a paper from study to Overleaf
owner: the paper repository's session
rules: writing-rules.md
---
1. Write the brief: what the study is for and what would make it wrong | paper session, user confirms | agent-rules.md (Writing); report/brief.md | in: the project objective | out: report/brief.md, to step 2
2. Declare every command and design point in study.py | paper session | agent-rules.md (study.py and results/); testing.py (test_nothing_is_missing_or_blocked) | in: the brief | out: FAMILIES and DESIGNS, to step 3
3. Run the study | paper session | testing.py (test_snapshot_matches_its_stamp, test_nothing_is_imported) | in: study.py | out: stored runs and results/, to step 4
4. Check each headline claim before it goes into the paper, one kind of check per reviewer, then one verifier; one run per version of the claim | fresh agents, by default | workflows/paper-claim-check.js; plan/workflow_runs.md (one line per run) | in: the claim and results/ | out: verified findings, to step 5
5. Plan the paper: claim, each section's job, each paragraph's point | paper session | writing-rules.md (Purpose plan); testing.py (test_purpose_plan_covers_the_paper) | in: the brief and results/ | out: report/purpose-<paper>.md, to step 8
6. Generate tables, figures and facts | paper session | agent-rules.md (Never typed, never hand-edited); testing.py (test_generated_table_is_current, test_figures_are_vector_pdf_in_the_papers_faces_at_print_size) | in: results/ | out: paper/tables, paper/figures, facts, to step 8
7. Add references by key and DOI, then fetch | paper session | testing.py (test_bibliography_is_current, test_every_key_matches_its_record, test_every_entry_links) | in: report/references.txt | out: paper/references.bib, to step 8
8. Write the prose from the plan, numbers as \fact, sourced claims as \claim | paper session | writing-rules.md; report/writing-terms.md; testing.py (test_every_fact_and_claim_holds, test_sources_are_current) | in: the plan, tables, figures, facts, references | out: paper/sections, to step 9
9. Build the manuscript | paper session | testing.py (test_build_is_clean, test_within_venue_limits, test_floats_stay_before_the_references, test_every_table_and_figure_is_referred_to) | in: paper/ | out: the PDF, to step 10
10. Run all tests | paper session | pixi run test; testing.py (test_no_machine_paths, test_fresh_clone, test_writing_rules_copy_is_the_kits) | in: the repository | out: a passing tree, to step 11
11. Review the writing, one rules group per reviewer | fresh agents | writing-rules.md (one group each; Reviewer output) | in: the manuscript and one group | out: violations by file and line, to step 12
12. Recheck each headline claim whose wording or numbers changed since its run | fresh agents, by default | workflows/paper-claim-check.js; plan/workflow_runs.md | in: the changed claims and results/ | out: verified findings, to step 13
13. Verify each finding and revise plan, generators or prose | paper session | none | in: findings of steps 11 and 12 | out: a revised tree, back to step 10
14. Pull from Overleaf and test what the pull brought | paper session | agent-rules.md (paper/ and Overleaf); pixi run overleaf-pull; testing.py (test_every_paper_survives_the_trip) | in: collaborators' edits | out: a merged tree, to step 15
15. Push to Overleaf | user's yes for each push, then paper session | pixi run overleaf-push | in: the tested tree | out: the Overleaf project, to the user and co-authors for submission
