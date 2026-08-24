"""
2D structure depiction.

Rendered server-side with RDKit rather than in the browser. RDKit is already a
project dependency and is the same toolkit that generated, canonicalized, and
validated every molecule here, so the picture matches the pipeline's own reading
of the SMILES. The alternative, a WASM build of RDKit in the browser, would add
several megabytes to first load for no gain.

Depictions are pure functions of the SMILES and molecules never change, so
responses are safe to cache for a long time.
"""

from __future__ import annotations

from functools import lru_cache

from rdkit import Chem, RDLogger
from rdkit.Chem.Draw import rdMolDraw2D

# RDKit logs parse failures to stderr; we surface them as a 422 instead.
RDLogger.DisableLog("rdApp.*")

DEFAULT_WIDTH = 320
DEFAULT_HEIGHT = 240


class DepictionError(ValueError):
    """The SMILES could not be parsed into a molecule."""


@lru_cache(maxsize=2048)
def smiles_to_svg(smiles: str, width: int = DEFAULT_WIDTH, height: int = DEFAULT_HEIGHT) -> str:
    molecule = Chem.MolFromSmiles(smiles)
    if molecule is None:
        raise DepictionError(f"could not parse SMILES: {smiles!r}")
    drawer = rdMolDraw2D.MolDraw2DSVG(width, height)
    options = drawer.drawOptions()
    options.clearBackground = False  # let the page's surface colour show through
    options.addStereoAnnotation = True
    rdMolDraw2D.PrepareAndDrawMolecule(drawer, molecule)
    drawer.FinishDrawing()
    return drawer.GetDrawingText()
