# Writing rules for the manuscript

Each rule has an id, the rule, how a reviewer decides whether a sentence
breaks it, and an example of a violation with its fix. The rules are grouped
by kind of check, one `## ` heading per kind, and each group names the
material its check needs. A reviewing agent is handed one group, printed by
`python -m studykit rules --group NAME`, and the annex entries for that
group's ids, not the whole file. It reports each violation as "Reviewer
output" sets out.

This file is the shared core. It comes from study-kit
(https://github.com/DanielChahine004/study-kit) and every repository holds a
copy that `pixi run kit-update` refreshes; a test fails if the copy drifts
from the kit, so edit the rules there, never here.

Everything specific to one writeup lives in its own annex, `writing-terms.md`
beside this file, keyed by rule id: its coined terms, its symbols, its venue,
its own examples. The annex may also
- override a rule: it names the rule id and says how the rule reads for this
  writeup (a thesis allows a chapter outline under R2, say); where the annex
  and this file differ, the annex wins;
- add a rule of its own, numbered L1, L2, ... so it never collides with a
  core id.
A reviewer reads its group, the annex entries for that group's ids and, for
prose, the "Reviewer questions" below.

The S rules are drawn from a supervisor's edits to a first manuscript
(abstract and introduction). Where they pull against brevity, define, name
and give the reason, then stop; the explicitness is wanted, a restatement is
not. In a paper, one meaning outranks fewest words: keep the link words, the
full noun and the reason.

## Purpose plan

Decides whether the writeup was planned by purpose and whether each
sentence does its stated job. Material: the plan file
`report/purpose-<paper>.md` and the manuscript.

W1. Before a writeup is drafted, the purpose of each unit is named from the
top down: the paper's claim, each section's job, each paragraph's point,
each sentence's purpose. Each sentence is then written to do only its
stated purpose. A sentence purpose reads like "abstract sentence 1 states
the problem and why the problem matters, in 1 sentence, 2 at most".

W2. The plan names purposes, not wording and not fixed sentence counts. A
sentence count in the plan is a budget, not a quota.

W3. Delete test. A sentence whose purpose cannot be named, or whose purpose
repeats another sentence's purpose, is cut or merged.

W4. The plan is a draft. When the content does not fit the plan, the plan
changes first, then the text.

W5. Every section and every paragraph has a purpose. Sentence-level
purposes are required for the abstract, the introduction, the conclusion,
figure captions and the first sentence of each paragraph.

W6. The plan lives in a file beside the paper, `report/purpose-<paper>.md`,
never in the paper itself.

W7. A fresh-context reviewer is given the purpose plan and the text, and
flags each sentence that does not do its stated job.

The plan file is Markdown, one per paper (`python -m studykit purpose
<paper>` prints a skeleton):

    # Purpose plan: <paper name>

    Claim: <the paper's claim in one sentence>

    ## Abstract
    Job: <what the abstract must do>
    1. <purpose of sentence 1>
    2. <purpose of sentence 2>

    ## <section title as in \section{...}, or its label such as sec:method>
    Job: <the section's job>
    1. <point of paragraph 1>
       - <optional sentence-level purposes, indented bullets; not counted>
    2. <point of paragraph 2>

Caption purposes go under a heading `## Captions`. A subsection has no entry of its own: its paragraphs count toward its
section, in order. A paragraph is a block of prose between blank lines; a
float, a display or a block of commands alone is not one.

## Evidence and numbers

Decides whether each number, comparison, claim about other work and
description of the method rests on its source. Material: the manuscript, its
facts and sources files, the stored results, the scripts the method sentences
describe, and the cited passages.

E1. Every number in the prose points at a table or figure printed in the
manuscript. A result that carries an argument of the paper is printed in a
table. A statistic of the method or a secondary check that has no table
(event counts, gate tallies, a convergence or grid-step check) may stand in
the prose alone if it is a \fact.
Test: a sentence containing a numeral or a percentage either cites a
table or figure, repeats a number from a table or figure cited earlier
in the same paragraph, is arithmetic on numbers stated in the same
sentence, or is a \fact for a method statistic or secondary check. "In
the study record" and "in the repository" are not sources.
Violation: "The estimator sits 1.3--3x above the bound."
Fix: "The estimator sits 1.3--1.5x above the bound over the whole range
(Table 1)."

E2. A comparison between conditions states the quantity, its direction and
its source, and does not characterise the conditions.
Test: a sentence that compares two or more designs, settings or materials
contains the values or percentages from the table it cites, and none of
the words win, lose, beat, gain most, gain nothing, pay off, outperform,
dominate.
See `writing-terms.md` E2 for this paper's worked example.

E3. A claim about the field, about other work or about practice carries a
citation or is removed, and a claim about what a paper reports names the
passage, with \claim{Key/id}.
Test: a sentence stating what is common, usual, standard, or what most
or many practitioners do, has a \cite or \claim in it; a sentence that
reports another paper's number has a \claim.
Violation: "a reflective coating, which most such devices use"
Fix: "a reflective coating"
This is the one rule whose evidence is outside the repository, so it is
the rule a literature-aware reviewer checks and the test suite cannot.

E4. A number from the study is printed with \fact, never typed, so that it
moves when the result moves.
Test: every number in the abstract, results, discussion and conclusion
that is not a design's name is a \fact, a \claim's or in a table.

S10. A percentage is typeset with no space before the sign.
Test: no `\,\%` or `~\%` in the source; `12\%`, `\fact{x}\%`.

I4. A description of a method, gate or algorithm states what the code
does.
Test: the sentence can be matched to a line of the script it describes.
A paraphrase that the code does not implement is a violation.

## Figures and captions

Decides whether each figure and table shows its comparison honestly and
whether each caption identifies what is shown. Material: the rendered figures
and tables, the scripts that draw them, their captions and the sentences that
cite them.

A figure is paper quality when a reader can see its one comparison at
print size, in greyscale, from the figure and its caption alone. F1-F8 hold for every kind of figure:
a line graph, a bar chart, a distribution, an image map, a schematic, a
photograph.

F1. One figure, one point. Name the comparison the reader must make, then
build the figure so that comparison is the easiest thing to see: the things
compared sit next to each other, on one axis and one scale. A series, panel
or annotation that does not serve the point is cut.
Violation: two curves to be compared drawn in separate panels with
different y ranges.
Fix: both curves in one panel, or the panels given one shared axis.

F2. The form follows the data.
- A quantity along an ordered variable: a line, with a marker at each
  point where the points are few.
- Separate measurements: points with their uncertainty.
- Amounts or counts of unordered categories: bars.
- A spread of values: a histogram, a box or the points themselves, never a
  bar of the mean alone.
- A quantity over two coordinates: an image map with a colour bar.
- A geometry, a method or a pipeline: a schematic, drawn to scale or
  labelled "not to scale".
No three-dimensional effects and no pie chart. A second y axis with its
own scale is a last resort: two panels sharing the x axis read better.

F3. Scales are honest and labelled. Every axis and colour bar names its
quantity and unit. A bar on a linear axis starts at zero. A logarithmic axis looks
logarithmic (decade ticks) or says so. Panels that the reader compares
share their axis and its range. A map of space has equal aspect. An
uncertainty is drawn where one exists, and the caption says what the bar
is (a standard error, a standard deviation, a range).

F4. The ink belongs to the data. Axes, ticks and lettering are black and
thin; the data are the heaviest marks. No background grid, unless the
reader must read values off the figure, and then a faint one. No title
that repeats the caption, no shading, no decoration, no boxed legend.

F5. Colour carries meaning, and never carries it alone.
- An ordered quantity (a length, an index, a time) takes one ordered ramp
  from light to dark, so the order shows without the legend
  (`figures.ramp`).
- Unordered categories take a few distinct, restrained colours, and differ
  by marker or line style too (`figures.series`), so the figure reads
  in greyscale and for a colour-blind reader.
- A baseline or reference is black or grey.
- An image map of a magnitude takes a perceptually uniform sequential
  colour map; a signed quantity takes a diverging map centred on zero.
  Never a rainbow map.
- One thing keeps one colour, marker and name in every figure of the
  paper.

F6. Labels sit where the eye already is. A curve is labelled beside it
where there is room; otherwise by a legend in the order of the curves,
clear of the data. A panel carries at most four series (E6).
Words are the ones the text uses, symbols are set as in the text, and no
label is a variable name from the code.

F7. The figure is drawn for the page. It is made at the width it prints
at, in the paper's faces, with no lettering under the minimum size, and
every figure of a paper shares one style (`studykit.figures` supplies it).
Lines and lettering are vector; a photograph or an image map is embedded
at 300 dpi or more at print size.

F8. The caption identifies what is shown, as R13 and E7 set out: the
quantity and its units, whether it was simulated or measured, and any
mark or panel the text does not define. The finding stays in the text
that cites the figure.

Before a figure is called done it is rendered and looked at, at print
size and once in greyscale: no overlap, nothing cropped, every series told
apart.

E6. A trend carried by the argument is drawn as a figure in the body,
and the numbers behind it are printed as a table in an appendix.
Test: a body table whose rows sample an ordered parameter (a length, an
index, a thickness, a time window) and whose argument is how a quantity
changes along it is replaced in the body by a figure and moved to an
appendix. A table stays in the body only when its rows are a few unordered
configurations that a plot would not make clearer. A figure that would
need more than four series in one panel is split into panels or replaced
by the ratio the argument is about. The appendix table keeps every number
the prose quotes, and the body cites both, as in "(Fig. 3, Table B2)". E1
holds with an appendix table counting as printed.
Violation: a seven-row table of a bound against a design parameter,
carrying the claim that the bound is non-monotonic.
Fix: the bound plotted against the parameter in the body, with the table
in an appendix.

E7. A figure with several panels letters them (a), (b), (c) through
`figures.label_panels`, and its caption refers to every panel by its
letter.
Panels that share no axis, scale or legend are saved as separate files
and set as subfigures; panels that share one stay in one file.
Test: the figure's panels carry their letters and the caption mentions
each one, singly or as a range, "(a to c)". An image made outside the kit
(a photo, a diagram) follows the same rule by hand, since no check can see
inside it.
Violation: a three-panel figure whose caption says "Left, middle and
right".
Fix: "(a) Bound against length. (b) ... (c) ..."

E8. A figure is preferred to text wherever a figure is easier for a reader
to interpret: a chart for a result, a schematic for a method or a pipeline,
a diagram for a geometry. Figures are welcome, and not every result or
method needs one. Before a paragraph that describes a result, a comparison
or a procedure is written, ask whether a figure would be easier to
interpret there. Stop adding figures when another figure would crowd the
paper or dilute the main figures. The text states the point of a figure and
tells the reader what to look at, and does not repeat in words what the
figure already shows. Exact values that a reader looks up stay in a table,
in an appendix beside the figure (with E6).

R13. A caption identifies what is shown, in at most 60 words, or 80 for a
figure of three or more panels or a table of more than six columns.
Test: the caption names the quantity and its units, the design points or
region, and the meaning of any mark, line style, bold or symbol not
defined in the text. It holds no finding, no interpretation and no
definition the method already gives. A finding belongs in the text that
cites the figure, with its number. An appendix opens with one paragraph
naming the sections its tables support, and a table has no separate
lead-in that restates its caption.
Violation: "(b) In the interior there is no minimum, and the bound falls
monotonically to the shortest length tested."
Fix: "(b) The 10 mm-inset interior."

## Inference and claim strength

Decides whether each conclusion, claim of capability and quoted
resolution is worded no stronger than its evidence and states the conditions
it needs, no earlier than the section that establishes it. Material: the
manuscript and the results it cites.

I1. A conclusion carries the strength of its evidence.
Test: a sentence that draws a conclusion from the results uses
"consistent with", "suggests", "appears", "likely", or states the
condition under which it holds. It does not read as an announcement or a
rule.
Violation: "The gain is therefore not an artefact of the wrap."
Fix: "The gain therefore appears not to be an artefact of the wrap."

I2. A result is not presupposed before the section that establishes it.
Test: a sentence in the introduction or method that states a result
points forward with a section reference.

I3. A concern is stated as a possibility and its check as the test.
Test: "could reflect", "to test this", not "it is clear that".

S5. A capability or applicability claim states its extent (with I1).
Test: "can be engineered", "is a design parameter", "applies to" carries
its limit or qualifier.
Violation: "so it can be set by design"
Fix: "so the scattering can be engineered, at least to a certain extent"

S7. A resolution states its statistic and coordinate each time it is
quoted.
Test: every quoted resolution carries FWHM, standard deviation or RMS,
and transverse or depth.
Violation: "has reached 0.60 mm FWHM transverse and a depth resolution
of 1.66 mm"
Fix: "has achieved a transverse spatial resolution of 0.60 mm FWHM and a
depth resolution of 1.66 mm FWHM"

## Register and wording

Decides voice, sentence form and word choice, sentence by sentence.
Material: the manuscript text, and the annex entry for the venue (R8).

R1. The authors act as "we"; otherwise impersonal voice.
Test: no "I", "the present work" or "the authors" as an agent; "we" and
"our" are allowed where the authors act ("We quantify how ..."). "This
paper" may still be the subject of the sentence that states what the
paper does. (Changed in 1.21.0: "we" allowed, the user's pick, 17 Dec 2026.)

R2. A section with three or more subsections opens with one short paragraph
saying what it does and in what order. Elsewhere, no roadmap sentences.
Test: outside that paragraph, a lead-in, roadmap or summary sentence, one
whose only content is what follows or what went before, is removed.
Violation: "The claims are bounded by five limitations. Each is taken in
turn."

R3. No enumerated framing in prose.
Test: no "First, ... Second, ...", "(1) ... (2) ...", "Three
observations follow". Each point is introduced by its subject.

R4. No colons in prose or captions.
Test: a colon is allowed only inside mathematics or a URL. A
claim-then-elaboration becomes two sentences or is joined with "since",
"so", "namely", "in that". A list of rows or columns is a sentence
("The rows give ..., ..., and ...").

R5. One claim per sentence, in a full sentence.
Test: a sentence joined by a semicolon, or carrying two independent
findings, is split.

R6. No informal or contest lexis.
Test: none of in hand, payoff, builder, fragile, destroys, go dark,
buys, handful, audited, verdict, wins, loses, beats, gains nothing,
gains most, pays off, kills, blows up, cheap, expensive (of computation
without a number), the clearest case, the obvious example, sit in, sits
in, carries, swept, for good, run across, runs across, runs through.
Prefer tested, gain, sensitive, invalidates, validated, rises, falls,
reverses.

R11. No connective monotony. Three consecutive sentences do not share
the same joint ("X, so Y", "X, which is consistent with Y", "X rather
than Y", "X, in that Y", "therefore"), and a paragraph does not close by
restating the significance of what it just showed.
Test: count "consistent with", "so the", "therefore", "rather than" and
"in that" per paragraph; more than two of one kind in a paragraph is a
violation. A sentence whose only content is the meaning of the previous
sentence is cut. Prefer a plain statement of the number and the table
over an inference joined to it.
Violation: "It is a property of the local bound and is therefore
independent of any estimator, and the estimator reproduces it."
Fix: "The optimum is a property of the local bound. The estimator
reproduces it."

R7. No residue of the drafting conversation.
Test: none of "the obvious objection", "the natural objection", "both
true and both necessary", "kept for scrutiny", "falsified", "stub",
"working note", "a final cross-check", "honestly", bold "not".

R8. No tutorial on what a reader of the target venue knows.
Test: a sentence explaining a standard concept of the field in general
terms is removed. The method is stated, not taught. The venue and the
concepts that count as standard for it are in `writing-terms.md` R8.

R9. Descriptive headings, not claim headings.
Test: a heading names its subject ("Surface scattering"), not its
conclusion ("Surface scattering recovers none of the gain").

R10. No em-dashes and no parentheses carrying a clause.
Test: a parenthesis holds a reference, a unit, a value or a short
qualifier, not a sentence.

R12. Name the physical or statistical object, not the computation that
produced it.
Test: a word the study's workflow uses for its own units of work (run,
rerun, job, batch, family, pipeline, script, snapshot, output, record, a
run-directory name) is replaced by what it stands for, namely a
simulation, a configuration or design point, a fit, a bound, the estimator
or the method. A sentence whose subject is a computation ("the l = 2 run
gives") is rewritten with the configuration as subject ("at l = 2 mm the
bound is"). The data and code availability statement, which describes the
repository, is exempt.
Violation: "Four runs of the T = 10 mm design keep an unscattered bulk".
Fix: "Four simulations of the T = 10 mm design keep an unscattered bulk".

S6. A trade-off is stated as a cost, with its number, in a full sentence
(with R4).
Test: a penalty reads "comes at the cost of" or "at the expense of"
with the quantity, not a colon or a bare "It costs X".
Violation: "It costs energy resolution: the median energy bound rises
from 3.2 to 4.1 %."
Fix: "Increased scattering comes at the cost of poorer energy
resolution, the median energy bound rising from 3.2 to 4.1 %."

R14. No sentence opens with a bare pronoun.
Test: no sentence starts with "It" or "They", and none starts with "This",
"These", "That" or "Those" followed by a verb; the sentence names the
thing. A fixed phrase is exempt only if kit.toml lists it.
Violation: "It costs energy resolution, so the gain holds only where each
event's light yield is known."
Fix: "Scattering costs energy resolution, so the gain holds only where each
event's light yield is known."

S9. Plain, conventional connectives over compressed ones.
Test: prefer "via several methods, including" to a bare "with ...,
with ...", "determines" to "sets", "where" to "in which", "detected" to
"delivered", "From these, X is estimated" to "X are the only
information about Y".
Violation: "has since been pursued with subsurface laser engraving, with
laser-induced optical barriers and with nanocomposite scintillators, in
which the particle loading sets how strongly the bulk scatters"
Fix: "has since been pursued via several methods, including subsurface
laser engraving, laser-induced optical barriers and nanocomposite
scintillators, where the particle loading determines how strongly the
bulk scatters"

## Sentence flow

Decides how each sentence carries its content so that it reads in one pass.
Drawn from the user's blind A/B picks of 17 Dec 2026 (16 pairs). Material: the
manuscript text, sentence by sentence. R4 (no colons) and R5 (no semicolons)
still hold, so each example below obeys them.

L1. Each finding has its own sentence, and the finding is named in words
before its numbers.
Test: a sentence that strings the numbers of three or more findings together
is split.
Violation: "Without Cherenkov light the bound rises from 160 to 176 ps, the
gain at 16 mm grows from 6.0 to 9.4%, and the cost at 2 mm falls from 21.3 to
13.1%."
Fix: "Without Cherenkov light the bound rises from 160 to 176 ps. Weak
scattering then helps more and strong scattering costs less, the gain at 16 mm
growing from 6.0 to 9.4% and the cost at 2 mm falling from 21.3 to 13.1%."

L2. A trend across many values is stated in words with its two ends and the
table, not as the full list.
Test: no list of four or more numbers in one sentence.
Violation: "The cost is 16, 15, 21, 26 and 24% at n = 1.6, 1.7, 1.82, 2.0 and
2.15."
Fix: "The cost grows with the refractive index, from 16% at n = 1.6 to 24% at
n = 2.15 (Table 6)."

L3. Verbs and link words stay; no clause drops its verb.
Test: a clause after "and" or a comma that omits the verb of the clause
before it is written out.
Violation: "close to the bound and their depth resolution more than twice it"
Fix: "close to the bound, while their depth resolution was more than twice
the bound"

L4. Subject and verb come early.
Test: a subject longer than about ten words before its verb is rewritten with
an actor as subject.
Violation: "The photon counts on individual pixels, together with the total
count of each event, are the only information the detector has about ..."
Fix: "The detector records the photon count on each pixel and the total count
of each event, and these counts are all it knows about ..."

L5. Familiar information first, the new point last.
Test: the sentence opens with what the reader already has and ends on what
it adds.
Violation: "A depth-dependent total light, which carries the depth
information, is produced when scattering returns light ..."
Fix: "Scattering returns light that the absorbing faces would otherwise
remove, so the total light depends on depth, and that dependence carries the
depth information."

L6. Plain words over formal ones.
Test: none of "minimised", "maximised" (of a result), "approximately",
"utilise", "in order to", "a reduction of".
Violation: "The depth error is minimised at approximately 20% of the total
scintillator thickness."
Fix: "The depth bound is lowest at a scattering length of about a fifth of
the thickness."

L7. A condition that limits a claim comes before the claim.
Test: a claim followed by "provided", "as long as" or "if" is reordered.
Violation: "Bulk scattering is a useful design parameter, provided each
event's light yield is known to within a few per cent."
Fix: "With each event's light yield known to within a few per cent, bulk
scattering is a useful design parameter."

L8. A long comparison opens with its short point, then gives the detail in
the next sentence.
Test: no sentence chains "because ..., where ..., while ...".
Violation: "The optima differ, because the depth bound is lowest at 2 mm,
where ..., while the timing bound is lowest at 8 to 16 mm, where ..."
Fix: "The depth and timing optima differ. Depth is best at 2 mm, where ...,
and timing is best at 8 to 16 mm, where ..."

L9. A verb, not a noun doing the verb's work.
Test: none of "results in a", "the introduction of", "a reduction in",
"leads to an increase", "an increase in ... is observed".
Violation: "The introduction of scattering results in a reduction of the
interior depth bound by a factor of two."
Fix: "Scattering halves the interior depth bound."

L10. A difference is given as a percentage, not as a ratio.
Test: no "N times above", "N times below", "N times higher" for a
difference under a factor of two.
Violation: "The estimator lies 1.05 to 1.36 times above the bound."
Fix: "The estimator's error lies 5 to 36% above the bound."

L11. Two statements linked by cause are joined with the link word.
Test: a sentence whose content follows from the sentence before it carries
"so", "since" or "because" instead of standing alone.
Violation: "Scattering returns light to the sensors. The total light depends
on depth."
Fix: "Scattering returns light to the sensors, so the total light depends on
depth."

L12. The finding first, the figure in parentheses.
Test: no "Figure N shows", "Table N shows" or "As shown in Fig. N".
Violation: "Figure 3 shows that the depth bound falls as the scattering
length shortens."
Fix: "The depth bound falls as the scattering length shortens (Fig. 3)."

L13. A noun carries at most two modifiers in front of it; more are unpacked
with prepositions.
Test: a noun preceded by three or more modifiers is rewritten.
Violation: "The whole-crystal 80 ps-jitter CTR bound falls by 6%."
Fix: "The CTR bound over the whole crystal with the 80 ps jitter falls by
6%."

## Definitions and naming

Decides whether every term, symbol, abbreviation, object, material and
piece of prior work is introduced where a reader first meets it, and whether
every subject has a referent. Material: the abstract, the introduction and the
method, read in order, and the annex lists (D1, D2).

D1. Every term is defined at first use.
Test: every term coined for this study, and every term listed in
`writing-terms.md` D1, is defined in words the first time it appears in
the abstract, again in the introduction, and again in the method.

D2. Every symbol is defined in words at first use in each of the
abstract, the introduction and the method, and keeps one meaning and one
typography everywhere after.
Test: grep every math symbol in prose -- the list is in
`writing-terms.md` D2 -- and find its definition earlier in the same part.

D3. Every subject and every pronoun has a referent the reader can name.
Test: a sentence does not open with "the numbers", "the results", "the
values", "the figures", "this", "it", "these" or "either" unless the
noun they stand for appears in the previous sentence. Otherwise the
sentence names the thing.
Violation: "The numbers are comparisons between designs rather than
predicted resolutions."
Fix: "The bounds of Section 3 are comparisons between designs rather
than predicted resolutions."

D4. A cross-reference names what it points at.
Test: "Table 5" is accompanied by what the table shows, so the sentence
reads without turning the page.

S1. Every abbreviation is expanded at first use in the abstract and again
in the introduction, devices included.
Test: an acronym (SiPM, PSPMT, CTR, LSO, ESR, HG, ML) appears first
inside its expansion.
Violation: "photon counts on individual detector pixels (typically SiPMs
or PSPMTs)"
Fix: "photon counts on individual detector pixels, typically silicon
photomultipliers (SiPMs) or position-sensitive photomultiplier tubes
(PSPMTs)"

S2. The physical object is named, not the study's shorthand for it.
Test: "the slab", "the wrap", "the light", "the design", "delivered" and
similar shorthand is replaced, at least at first use in each part, by
the object it stands for: the crystal and its faces, the detected light,
the optical properties.
Violation: "the wrap would absorb", "for an absorbing-wrapped slab",
"how much position information the delivered light contains"
Fix: "the absorbing faces would otherwise remove", "for a monolithic LSO
crystal with five absorbing faces", "how much position information the
detected light contains"

S3. A material or class of detector is introduced with what it is and
what sets the property the paper varies.
Test: the first mention of a material class says what it is made of and
names the physical parameters behind the varied property.
Violation: "in a loaded nanocomposite the scattering grows with the
particle loading"
Fix: "in a nanocomposite scintillator, scintillating nanoparticles bound
in a polymer matrix, the scattering grows with the particle loading, the
particle size and the index mismatch between particle and matrix"

S4. An assumption of prior work is stated with its physical reason.
Test: "takes X as given" or "X is fixed" is followed by why that was
reasonable.
Violation: "That body of work takes the optics of the crystal as given."
Fix: "The optical properties of the scintillator are assumed fixed, and
optical scattering in LYSO is negligible at the scale of the crystal."

S8. Prior work is placed in time.
Test: a historical sequence carries its era ("in the 1970s", "in the
1990s", "more recently").
Violation: "and entered practice in modular gamma cameras (Milster 1990)"
Fix: "and entered practice in modular gamma cameras in the 1990s
(Milster 1990)"

## Paragraphs

Decides whether each paragraph carries one topic in the set order, and
whether each limitation is stated once. Material: the manuscript, read
paragraph by paragraph and across sections.

P1. A paragraph carries one topic.
Test: the paragraph can be summarised in one sentence and every sentence
in it serves that sentence.

P2. A limitation paragraph runs in the order scope, what was tested, the
finding, the consequence.
Test: the caveat on a model is stated once, before the finding it
qualifies, not interleaved with it.

P3. A results paragraph runs in the order what is shown (with the table
or figure), the observation, the reading of it.

E5. A limitation is stated once, in the place it applies.
Test: the same caveat does not appear in more than one section.

## Machine-writing tics

Habits of generated prose. An agent that drafts or revises the manuscript
checks each sentence it writes against T1-T10 and rewrites any that has
one. No test fails on them, because a pattern cannot tell a tic from a
plain sentence that shares its words; `python -m studykit register` lists
the hits a pattern can find, for a reader to judge.
Material: the manuscript text.

T1. No negation-first reveal. A sentence states what a thing is; it does
not first deny a reading nobody proposed.
Test: no "It is not X. It is Y.", "not X but Y" or "X is not A, it is B"
where A is not a reading the literature holds.
Violation: "The gain is not a collection effect. It is a pattern effect."
Fix: "The gain comes from the light pattern at equal collected light."

T2. No significance designation. A sentence states the content of a
quantity, not its importance.
Test: none of "the X that answers", "the one that matters", "the key
result", "the crucial point", "what decides".
Violation: "The interior bound is the quantity that answers the design
question."
Fix: "The designs are compared by the interior bound."

T3. No abstraction as agent. A statistic, table or figure does not hide,
reveal, tell, mask or admit.
Test: none of those verbs with a median, mean, bound, table, figure or
the data as its subject.
Violation: "The median hides the rim."
Fix: "The median over the whole crystal is set by the interior, so the
rim, where the bound is largest, does not move it."

T4. No deferred noun. The thing a sentence is about is named in that
sentence, not set up in one sentence and resolved in the next.
Test: no sentence that ends "is not." or "does not." and refers to an
item introduced by the sentence before.
Violation: "Five of the six designs agree within 2 %. The sixth does not."
Fix: "Five of the six designs agree within 2 %, and the 20 mm slab lies
9 % above them."

T5. No coy or thesis-shaped heading (with R9). A heading names its
subject.
Test: no heading in quotation marks, phrased as a question, or opening
with "What", "Why", "How", "The one" or "When".
Violation: "What the interior means". Fix: "The interior region".

T6. No aphoristic closer (with R11). A paragraph ends on a result, a
condition or a pointer, never a quotable remark about the kind of thing
it showed.
Test: the last sentence of a paragraph holds none of "the kind of",
"is what", "looks like ... and is not", "and that is".
Violation: "It is the kind of number that looks like evidence and is not."
Fix: delete it, or state the number's uncertainty.

T7. No straw-man knockdown (with R7). No reading is raised in order to
reject it.
Test: none of "the obvious reading", "the natural interpretation", "one
might think", "it is tempting to", "and it is wrong".
Violation: "'It doubles the depth error' is the obvious reading, and it
is wrong."
Fix: "The depth error rises by 12 %."

T8. No fragment cadence (with R5). Every sentence has a finite verb, and
short sentences are not stacked for rhythm.
Test: a sentence of fewer than five words, or without a verb, is joined
to its neighbour.
Violation: "Six designs. One sensor. One readout."
Fix: "The six designs share the sensor and the readout."

T9. No dressed metaphor. A technical statement is made directly, not in
costume.
Test: none of "wearing", "costume", "in disguise", "masquerading",
"dressed as", "in the guise of", "under the hood".
Violation: "That is a fitting error wearing the costume of a bias."
Fix: "The offset comes from the fit, not from the estimator."

T10. No label-first framing (with R4). A sentence opens with its subject,
not a label for what follows.
Test: no sentence opening with "The short answer", "The answer", "The
point", "The catch", "The upshot", "The takeaway", "In short", or a noun
phrase and a colon.
Violation: "The catch: the yield must be known."
Fix: "The gain requires the light yield known to within 3.5 %."

## Reviewer output

For each violation, one line:

    file:line  rule  "the sentence"  ->  "the rewrite"

Then a count per rule. The reviewer does not edit the manuscript.

## Reviewer questions

Every prose reviewer asks these beside its group's rules.

- Q1. Rewrite each sentence as you would say it to a physicist outside this
project. If yours needs a word the text lacks, report the sentence.

- Q2. For each named quantity, say from its words alone what it is, of what,
averaged over what. Does that match its formula?

- Q3. If this sentence were deleted, what would a reader get wrong? If
nothing, or if it makes the reader suspect something false, cut it.

## Which rules are checked where

The kit's tests (`studykit.testing`, collected by each repository's
`tests/test_kit.py`) decide what a pattern can:
- E1, E3 (the \claim half) and E4: every \fact and \claim holds and
  `sources.tex` is current; `report/sources-<paper>.md` lists the sentences
  that state a number with no source, for E1;
- S1: an abbreviation's first use in the abstract and the introduction sits
  inside its expansion;
- units: a number is joined to its unit by a thin space (S10, the
  percentage sign, is not checked);
- figures: vector PDF in the papers' faces, drawn at the width it prints at,
  no legend over the data, no lettering under the minimum size; E7: panels
  lettered and each named by its letter in the caption; of F3-F5, at save
  time: axes and lettering dark, series told apart in greyscale, no rainbow
  colour map, bars from zero, every axis labelled;
- W5 (sections and paragraphs) and W6, for every paper: the plan file exists, states the claim, and has a
  job for every section and a numbered, non-empty point for every paragraph of
  the manuscript;
- the build: no undefined reference, no line into the margin, the venue's
  page and abstract limits;
- R10, the em-dash half: no em-dash in prose;
- R14: no sentence opens with It, They, or This/These/That/Those and a verb (a list of verbs, in
  `studykit.wording`);
- others' Overleaf edits: no intact sentence of `report/edits-<paper>.json` holds two words joined
  ("whiledepth") or a three-digit decade ("199s");
- one line per paragraph: `reflow` would change no section file;
- R2, the opening half: a section of three or more subsections has a paragraph
  before the first;
- LaTeX house style: a `\ref` tied to its noun by `~`, a `\caption` below a
  tabularx, a `\label{sec:...}` on the line under each `\section`, no figure
  or table placed with h or H.

`python -m studykit register [paper]` writes `report/register-<paper>.md`, a
report for a reader to judge and never a failure: the lines a pattern finds
for R1, R4, R5, R6, L2, L6, L9, L10, L12 and the words of T1-T10 (not T8's verbless sentences, nor
T1's general "not X but Y"), with a count per rule; wording that tells the
study's history; sentences over 60 words; citations of only the authors' own
papers (`[checks] own_authors` in `kit.toml`); Method points of the purpose plan
that give a justification; input files without a `% !TeX root`
line, and a brief still the template's once results exist. A line
`Register off: R4, T8` in `writing-terms.md` takes those rules out of it.

Every other rule, and every part of the rules above that no check names, is
decided by reading, by the agent that writes the prose and by the reviewer
handed the rule's group. E8, F1, F2, F6 and F8 are matters of judgement, with
no check. E3, the outward half of E2, and the part of I1 that depends on what
else has been published can only be checked against the literature, which the
repository does not contain.
