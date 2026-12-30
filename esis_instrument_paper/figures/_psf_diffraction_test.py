import aastex
import astropy.units as u
import matplotlib
import numpy as np
import pytest

matplotlib.use("agg")

import esis_instrument_paper
from esis_instrument_paper import _diffraction
from esis_instrument_paper.figures import _psf_diffraction


def test_psf_diffraction() -> None:
    """The prose refers to this figure by its label."""
    result = esis_instrument_paper.figures.psf_diffraction()
    assert isinstance(result, aastex.Figure)
    assert "fig:psfDiffraction}" in result.dumps()


@pytest.mark.parametrize("as_built", [False, True])
def test_panels(as_built: bool) -> None:
    """
    Each panel of the figure, which is centered on the centroid of its image,
    lies within the grid on which the image was computed.
    """
    axis = _diffraction.axis
    psf = _diffraction.psf(as_built=as_built)
    position = psf.inputs.position
    centroid = (position * psf.outputs).sum(axis) / psf.outputs.sum(axis)
    half_width = _psf_diffraction._half_width
    for component, a in zip(("x", "y"), axis):
        grid = getattr(position, component).to(u.um)
        center = getattr(centroid, component).to(u.um)
        assert np.all((grid.min(a) < center - half_width).ndarray)
        assert np.all((center + half_width < grid.max(a)).ndarray)
