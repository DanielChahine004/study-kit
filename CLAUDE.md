# CLAUDE.md

## Objective
Objective: make every paper repo produce a paper whose numbers, figures, citations and text are checked by code that runs, so quality does not depend on an agent remembering rules; and give every project one shared figure style for status pictures.
Constraints: public repo (no machine paths, no private names); generic to any study; version-tagged and pulled by sync, never hand-copied; a check replaces the instruction it enforces; rules stay short; the paper style and the paper checks do not change when the screen style changes.
Measures: a recurring defect class is caught by a check before the author sees it, with false alarms and misses counted on the repos that use the kit; time to set up a new paper repo; the number of status-picture scripts that set their own style (counted by a search over the projects).
Done: an ongoing tool; a release is finished when the kit's tests and every repo that uses the kit pass on it.
Non-goals: a writing assistant that drafts papers; project-specific analysis code; chart types or plotting helpers beyond the style; checks on status pictures.
