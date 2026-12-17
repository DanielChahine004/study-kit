"""Sentence-flow checks (L2, L6, L9, L10, L12 in the register): each flags the sentence its rule names as
the violation, adapted from papers 1 and 2 for the user's A/B picks of 17 Dec 2026, and passes the fix."""
import pytest

from studykit import register

CASES = {
    "L2": ("The cost is 16, 15, 21, 26 and 24\\% at the five indices.",
           "The cost grows with the refractive index, from 16\\% at n = 1.6 to 24\\% at n = 2.15 (Table 6)."),
    "L6": ("The depth error is minimised at approximately 20\\% of the total scintillator thickness.",
           "The depth bound is lowest at a scattering length of about a fifth of the thickness."),
    "L9": ("The introduction of scattering results in a reduction of the interior depth bound by a factor of two.",
           "Scattering halves the interior depth bound."),
    "L10": ("The grid-ML estimator lies 1.05 to 1.36 times above the bound.",
            "The grid-ML estimator's error lies 5 to 36\\% above the bound."),
    "L12": ("Figure~\\ref{fig:depth} shows that the depth bound falls as the scattering length shortens.",
            "The depth bound falls as the scattering length shortens (Fig.~\\ref{fig:depth})."),
}


@pytest.mark.parametrize("rule", sorted(CASES))
def test_flow_check_flags_the_violation_and_passes_the_fix(rule):
    bad, good = CASES[rule]
    assert register.flow_hits({"a.tex": bad + "\n"})[rule], f"{rule} missed: {bad}"
    assert not register.flow_hits({"a.tex": good + "\n"})[rule], f"{rule} flagged the fix: {good}"


def test_r1_no_longer_flags_we():
    hits = register.register_hits({"a.tex": "We quantify how bulk scattering changes the position information.\n"})
    assert not hits["R1"]
    assert register.register_hits({"a.tex": "The present work quantifies the bound.\n"})["R1"]
