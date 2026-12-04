"""The panel count studykit.figures.save() records in a PDF. Apart from matplotlib so that reading it
at collection time loads nothing heavy (importing matplotlib before some native libraries breaks them)."""
import re
from pathlib import Path


def pdf_panels(path):
    """The panel count save() recorded in a PDF (its Keywords), or None."""
    m = re.search(rb"/Keywords\s*\(panels=(\d+)\)", Path(path).read_bytes())
    return int(m.group(1)) if m else None
