import astropy.units as u
import esis
import named_arrays as na
import numpy as np
import pytest

from esis_instrument_paper import _diffraction, _error_budget


def test_channel() -> None:
    """
    The channel as built is the least favorable of the four: its grating has
    the largest slope error, and its beam falls on the sector of the primary
    mirror with the largest slope error.
    """
    instrument = esis.flights.f1.optics.as_built(num_distribution=0)
    slope_grating = instrument.grating.slope_error
    worst = np.argmax(slope_grating, axis=instrument.axis_channel)
    assert instrument.camera.channel[worst].ndarray == _diffraction.channel

    axis_sector = _diffraction.axis_sector
    slope_sector = _diffraction.slope_error_sector()
    worst = np.argmax(slope_sector, axis=axis_sector)
    assert _diffraction.sector()[axis_sector].ndarray == worst[axis_sector].ndarray


def test_slope_error_sector() -> None:
    """
    The slope errors of the eight sectors of the primary mirror lie on either
    side of the slope error of its whole clear aperture.
    """
    instrument = esis.flights.f1.optics.as_built(num_distribution=0)
    whole = instrument.primary_mirror.slope_error
    result = _diffraction.slope_error_sector()
    assert result.shape == {_diffraction.axis_sector: 8}
    assert result.min().ndarray < whole.ndarray < result.max().ndarray


def test_sector() -> None:
    """
    The beam of the channel as built falls on the sector of the primary
    mirror across the optic axis from its grating.
    """
    instrument = _diffraction._instrument(as_built=True)
    radius = instrument.primary_mirror.surface.aperture.radius / 2
    azimuth = instrument.grating.azimuth + 180 * u.deg
    position = na.Cartesian3dVectorArray(
        x=radius * np.cos(azimuth),
        y=radius * np.sin(azimuth),
        z=0 * radius,
    )
    axis_sector = _diffraction.axis_sector
    expected = np.argmax(_diffraction._sectors()(position), axis=axis_sector)
    result = _diffraction.sector()
    assert result[axis_sector].ndarray == expected[axis_sector].ndarray


def test_position_field_stop() -> None:
    """
    The point off axis is at the same radius on the field stop in either
    model, toward a corner of the octagon, and the two corners are as far
    apart about the optic axis as the gratings of the two models are.
    """
    angle = {}
    radius = {}
    for as_built in (False, True):
        position = _diffraction.position_field_stop(as_built)
        position = position[{_diffraction.axis_field: 1}]
        angle[as_built] = np.arctan2(position.y, position.x).to(u.deg).ndarray
        radius[as_built] = position.length.to(u.mm).ndarray
        # the corners of the octagon are every eighth of a turn from -90 degrees
        eighths = ((angle[as_built] + 90 * u.deg) / (45 * u.deg)).to_value(u.one)
        assert np.isclose(eighths, np.round(eighths))
    assert np.isclose(radius[True], radius[False])

    azimuth = {
        as_built: _diffraction._instrument(as_built).grating.azimuth.ndarray
        for as_built in (False, True)
    }
    turn = (angle[True] - angle[False]) - (azimuth[True] - azimuth[False])
    assert np.isclose(np.cos(turn), 1)


@pytest.mark.parametrize("as_built", [False, True])
def test_field(as_built: bool) -> None:
    """
    The chief ray of each field angle lands on the field stop where it should,
    in either model, and the point off axis is the one toward the corner.
    """
    angle = _diffraction.field(as_built=as_built)
    position = _diffraction._position(as_built, angle).to(u.mm)
    expected = _diffraction.position_field_stop(as_built).to(u.mm)
    assert np.allclose(position.x.ndarray.value, expected.x.ndarray.value, atol=1e-5)
    assert np.allclose(position.y.ndarray.value, expected.y.ndarray.value, atol=1e-5)


def test_psf() -> None:
    """
    The integral of each point-spread function over its grid is the fraction
    of the power of the beam which lands on the grid: most of it as designed,
    where the mesh of the filter diffracts the rest beyond the grid, and less
    as built, whose measured figures scatter more light beyond it.
    """
    area = np.square(_diffraction.width_image / (_diffraction.num_image - 1))
    total = {}
    for as_built in (False, True):
        psf = _diffraction.psf(as_built=as_built)
        integral = psf.outputs.sum(_diffraction.axis) * area
        total[as_built] = integral.to(u.dimensionless_unscaled).ndarray
    assert np.all((0.75 < total[False]) & (total[False] < 0.9))
    assert np.all((0.65 < total[True]) & (total[True] < total[False]))


def test_mtf() -> None:
    """
    The MTF at zero frequency is the fraction of the power of the beam which
    lands on its grid: nearly all of it as designed, where the mesh of the
    filter diffracts the rest beyond the grid, and less as built, whose
    measured figures scatter more light beyond it.
    """
    zero = {}
    for as_built in (False, True):
        mtf = _diffraction.mtf(as_built=as_built)
        center = {a: mtf.shape[a] // 2 for a in _diffraction.axis}
        frequency = mtf.inputs[center]
        assert np.all(frequency.x.ndarray == 0)
        assert np.all(frequency.y.ndarray == 0)
        zero[as_built] = mtf.outputs[center].ndarray
    assert np.all((0.95 < zero[False]) & (zero[False] < 1))
    assert np.all((0.9 < zero[True]) & (zero[True] < zero[False]))


def test_mtf_figure_error() -> None:
    """
    The measured figures lower the MTF of the channel at the spatial frequency
    of the resolution requirement, along the dispersion, at every field angle.
    """
    axis_x, axis_y = _diffraction.axis
    frequency = _error_budget.frequency().to_value(u.cycle / u.arcsec)
    result = {}
    for as_built in (False, True):
        mtf = _diffraction.mtf(as_built=as_built)
        cut = mtf[{axis_y: mtf.shape[axis_y] // 2}]
        sky = _diffraction.frequency_sky(cut.inputs).x.to(1 / u.arcsec).value
        index = np.argmin(np.abs(sky - frequency), axis=axis_x)
        result[as_built] = cut.outputs[index]
    assert np.all((result[True] < result[False]).ndarray)


def test_cache() -> None:
    """
    A function remembered by :func:`_diffraction._cache` is called once for
    the same arguments, however they are passed.
    """
    calls = []

    @_diffraction._cache
    def add(a: int, b: int = 2) -> int:
        calls.append((a, b))
        return a + b

    results = [add(1), add(a=1), add(1, 2), add(1, b=2), add(b=2, a=1), add(2)]
    assert results == [3, 3, 3, 3, 3, 4]
    assert calls == [(1, 2), (2, 2)]


def test_mtf_requirement_mesh() -> None:
    """
    The mesh of the filter lowers the MTF of the channel as designed at the
    resolution requirement by about the same factor along and across the
    dispersion, at every field angle, since the factor depends only on the
    mesh and the spatial frequency on the detector.
    """
    with_mesh = _diffraction.mtf_requirement(as_built=False)
    without_mesh = _diffraction.mtf_requirement(as_built=False, mesh=False)
    ratio = with_mesh / without_mesh
    ratio = np.stack([ratio.x.ndarray, ratio.y.ndarray])
    assert np.all((0.75 < ratio) & (ratio < 0.85))
    assert np.ptp(ratio) < 0.01


def test_mtf_requirement_figure_error() -> None:
    """
    The interpolated MTF at the resolution requirement is lower as built than
    as designed, along and across the dispersion, at every field angle.
    """
    design = _diffraction.mtf_requirement(as_built=False)
    as_built = _diffraction.mtf_requirement(as_built=True)
    assert np.all((as_built.x < design.x).ndarray)
    assert np.all((as_built.y < design.y).ndarray)


@pytest.mark.parametrize("as_built", [False, True])
def test_mtf_nyquist(as_built: bool) -> None:
    """
    The MTF at the Nyquist frequency of the pixels, which is above the
    resolution requirement, is lower than at the requirement but well above
    zero, along and across the dispersion, at every field angle.
    """
    nyquist = _diffraction.mtf_nyquist(as_built)
    requirement = _diffraction.mtf_requirement(as_built)
    for component in ("x", "y"):
        n = getattr(nyquist, component)
        r = getattr(requirement, component)
        assert np.all(((0.15 < n) & (n < r)).ndarray)


def test_frequency_sky() -> None:
    """
    The spatial frequency of one cycle per pixel on the detector is one cycle
    per plate scale on the sky.
    """
    design = esis.flights.f1.optics.design_single(num_distribution=0)
    plate_scale = design.system.plate_scale(_diffraction.wavelength)
    pixel = design.camera.sensor.width_pixel
    result = _diffraction.frequency_sky(na.Cartesian2dVectorArray(1 / pixel, 1 / pixel))
    expected_x = (1 / (plate_scale.x * u.pix)).to(1 / u.arcsec)
    expected_y = (1 / (plate_scale.y * u.pix)).to(1 / u.arcsec)
    assert np.allclose(result.x.to(1 / u.arcsec).ndarray, expected_x.ndarray)
    assert np.allclose(result.y.to(1 / u.arcsec).ndarray, expected_y.ndarray)


def test_frequency_nyquist() -> None:
    """The Nyquist frequency is half a cycle per plate scale on the sky."""
    design = esis.flights.f1.optics.design_single(num_distribution=0)
    plate_scale = design.system.plate_scale(_diffraction.wavelength)
    result = _diffraction.frequency_nyquist()
    expected_x = (1 / (2 * plate_scale.x * u.pix)).to(1 / u.arcsec)
    expected_y = (1 / (2 * plate_scale.y * u.pix)).to(1 / u.arcsec)
    assert np.allclose(result.x.to(1 / u.arcsec).ndarray, expected_x.ndarray)
    assert np.allclose(result.y.to(1 / u.arcsec).ndarray, expected_y.ndarray)
