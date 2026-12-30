"""
The image of a point source made by a single channel at O V, with diffraction:
its point-spread function and its modulation transfer function (MTF), as
designed and as built.

Both come from the Huygens point-spread function of
:meth:`optika.systems.SequentialSystem.psf`, which traces a regular grid of
rays through the channel, keeping track of the optical path of each ray, and
propagates the wavefield on the last surface before the detector to the
detector with the Rayleigh-Sommerfeld diffraction integral, then spreads the
image into the diffraction orders of the mesh which supports the filter. The
channel as built carries the measured figures of its primary mirror and
grating in the optical path of its rays.

The four channels share one design, so the channel as designed is any of them,
and the channel as built is :data:`channel`, the least favorable of the four.
"""

import functools
import inspect
from collections.abc import Callable
from typing import ParamSpec, TypeVar

import astropy.units as u
import esis
import named_arrays as na
import numpy as np
import optika

from esis_instrument_paper import _error_budget

_P = ParamSpec("_P")
_T = TypeVar("_T")

__all__ = [
    "angle_corner",
    "axis",
    "axis_field",
    "axis_sector",
    "channel",
    "field",
    "fraction_field",
    "frequency_nyquist",
    "frequency_sky",
    "mtf",
    "mtf_mesh",
    "mtf_nyquist",
    "mtf_requirement",
    "num_image",
    "num_mtf",
    "num_pupil",
    "position_field_stop",
    "psf",
    "sector",
    "slope_error_sector",
    "system",
    "wavelength",
    "width_image",
    "width_mtf",
]

wavelength = esis.flights.f1.spectrum.O_V.wavelength
"""The wavelength of the line the instrument was designed around."""

channel = 4
"""
The channel whose optics as built are modeled.

Which way the primary mirror was turned about its axis in flight is not
known, so this is the least favorable of the four channels with the map of
the primary mirror placed as it was stored: its grating has the largest slope
error of the four, and its beam falls on :func:`sector`, the sector of the
primary mirror with the largest slope error, :func:`slope_error_sector`.

The four channels share one design, which
:func:`esis.flights.f1.optics.design_single` models, turned about the optic
axis so that the channel disperses along :math:`x`.
"""

axis_sector = "sector"
"""The logical axis of the eight sectors of the primary mirror."""

axis_field = "field_psf"
"""The logical axis of the field angles of the point-spread functions."""

fraction_field = 0.9
"""
How far the point off axis is from the center of the field stop to one of its
corners, as a fraction of the way.

The Huygens point-spread function leaves out diffraction by the field stop,
which is accurate away from its edges.
"""

angle_corner = -112.5 * u.deg
"""
The direction of the corner of the octagonal field stop toward which the
point off axis lies, in the frame of the field stop, measured from the
azimuth of the grating of the channel, so that it is the same corner of the
field of view of the channel as designed and as built.

Of the points :data:`fraction_field` of the way out around the field of view,
the MTF of the channel as built at the spatial frequency of the resolution
requirement is lowest toward this corner.
"""

axis = ("psf_x", "psf_y")
"""The two logical axes of the grid of positions on the detector."""

num_pupil = 151
"""
The number of rays along each axis of the grid of rays across the beam.

The grid of rays aliases the image at several hundred microns from it, far
outside either grid of positions on the detector.
"""

width_image = 100 * u.um
"""
The width of the grid of positions on which the image is drawn.

The grid is centered on where the rays land, and the measured figures move
the image of the channel as built about a pixel from there.
"""

num_image = 201
"""The number of positions along each axis of the grid the image is drawn on."""

width_mtf = 600 * u.um
"""
The width of the grid of positions from which the MTF is computed.

The MTF is normalized to the power of the whole beam, so the light which the
mesh of the filter diffracts, and the measured figures of the channel as built
scatter, beyond this grid lowers it.
"""

num_mtf = 301
"""
The number of positions along each axis of the grid the MTF is computed from,
which samples the MTF out past its cutoff.
"""


def _cache(function: "Callable[_P, _T]") -> "Callable[_P, _T]":
    """
    Like :func:`functools.cache`, but keyed on the arguments bound to the
    signature of the function, with its defaults filled in.

    :func:`functools.cache` keys on the arguments as they were passed, so
    ``mtf(False)``, ``mtf(as_built=False)`` and ``mtf(False, mesh=True)``
    would each compute the MTF again.

    Parameters
    ----------
    function
        The function whose results are remembered.
    """
    signature = inspect.signature(function)
    cached = functools.cache(function)

    @functools.wraps(function)
    def wrapper(*args: "_P.args", **kwargs: "_P.kwargs") -> "_T":
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        return cached(*bound.args, **bound.kwargs)

    return wrapper


@_cache
def _instrument(as_built: bool) -> esis.optics.Instrument:
    """
    A single channel of the instrument: the design which the four channels
    share, or :data:`channel` as built.

    Parameters
    ----------
    as_built
        Whether to model the channel as built, with the measured figures of
        its optics, instead of as designed.
    """
    if not as_built:
        return esis.flights.f1.optics.design_single(num_distribution=0)
    instrument = esis.flights.f1.optics.as_built(num_distribution=0)
    channels = na.as_named_array(instrument.camera.channel).ndarray
    index = list(channels).index(channel)
    return instrument[{instrument.axis_channel: index}]


@_cache
def system(as_built: bool) -> optika.systems.SequentialSystem:
    """
    The optical system of a channel as designed, or of :data:`channel` as
    built.

    Parameters
    ----------
    as_built
        Whether to model the channel as built, with the measured figures of
        its optics, instead of as designed.
    """
    return _instrument(as_built).system


@_cache
def psf(as_built: bool) -> na.FunctionArray:
    """
    The point-spread function of :data:`channel` at each of the field angles
    :func:`field`, on a grid of positions on the detector :data:`width_image`
    wide, centered on the image of each field angle.

    It includes the diffraction by the mesh which supports the filter, which
    adds copies of the image along the wires of the mesh. The intensity is
    per unit area, normalized to the power of the beam, so its integral over
    the grid is the fraction of the light which lands on it.

    Parameters
    ----------
    as_built
        Whether to model the channel as built, with the measured figures of
        its optics, instead of as designed.
    """
    return system(as_built).psf(
        wavelength=wavelength,
        field=field(as_built),
        normalized_field=False,
        width_sensor=width_image,
        num_sensor=num_image,
        num_pupil=num_pupil,
        axis=axis,
    )


@_cache
def mtf(as_built: bool, mesh: bool = True) -> na.FunctionArray:
    """
    The MTF of :data:`channel` at each of the field angles :func:`field`,
    from its point-spread function on a grid of positions on the detector
    :data:`width_mtf` wide.

    The inputs are the spatial frequencies on the detector along its two
    axes. The MTF is normalized to the power of the whole beam, so at zero
    frequency it is the fraction of the light which lands on the grid.

    Parameters
    ----------
    as_built
        Whether to model the channel as built, with the measured figures of
        its optics, instead of as designed.
    mesh
        Whether to include the diffraction by the mesh which supports the
        filter.
    """
    psf = system(as_built).psf(
        wavelength=wavelength,
        field=field(as_built),
        normalized_field=False,
        width_sensor=width_mtf,
        num_sensor=num_mtf,
        num_pupil=num_pupil,
        axis=axis,
        mesh=mesh,
    )
    return optika.wavefields.mtf(
        intensity=psf.outputs,
        position=psf.inputs.position,
        axis=axis,
        normalize=False,
    )


def _mtf_at(
    frequency: na.Cartesian2dVectorArray,
    as_built: bool,
    mesh: bool,
) -> na.Cartesian2dVectorArray:
    """
    The MTF of :func:`mtf` at a spatial frequency on the sky along
    (:math:`x`) and across (:math:`y`) the dispersion, at each of the field
    angles :func:`field`.

    Each component is interpolated along a cut through zero frequency along
    the other axis of the detector.

    Parameters
    ----------
    frequency
        The spatial frequency on the sky along each axis, in the units of
        :func:`frequency_sky`, which count no cycles.
    as_built
        Whether to model the channel as built, with the measured figures of
        its optics, instead of as designed.
    mesh
        Whether to include the diffraction by the mesh which supports the
        filter.
    """
    result = mtf(as_built, mesh)
    frequency_mtf = frequency_sky(result.inputs)
    components = {}
    for component, a in zip(("x", "y"), axis):
        cut = {b: result.shape[b] // 2 for b in axis if b != a}
        components[component] = na.interp(
            x=getattr(frequency, component),
            xp=getattr(frequency_mtf, component)[cut].to(1 / u.arcsec),
            fp=result.outputs[cut],
            axis=a,
        )
    return na.Cartesian2dVectorArray(**components)


def mtf_requirement(as_built: bool, mesh: bool = True) -> na.Cartesian2dVectorArray:
    """
    The MTF of :func:`mtf` at the spatial frequency of the resolution
    requirement on the sky, along (:math:`x`) and across (:math:`y`) the
    dispersion, at each of the field angles :func:`field`.

    Each component is interpolated along a cut through zero frequency along
    the other axis of the detector.

    Parameters
    ----------
    as_built
        Whether to model the channel as built, with the measured figures of
        its optics, instead of as designed.
    mesh
        Whether to include the diffraction by the mesh which supports the
        filter.
    """
    # in the units of `frequency_sky`, which counts no cycles
    requirement = _error_budget.frequency().to_value(u.cycle / u.arcsec) / u.arcsec
    frequency = na.Cartesian2dVectorArray(requirement, requirement)
    return _mtf_at(frequency, as_built, mesh)


def mtf_nyquist(as_built: bool, mesh: bool = True) -> na.Cartesian2dVectorArray:
    """
    The MTF of :func:`mtf` at the Nyquist frequency of the pixels,
    :func:`frequency_nyquist`, along (:math:`x`) and across (:math:`y`) the
    dispersion, at each of the field angles :func:`field`.

    Each component is interpolated along a cut through zero frequency along
    the other axis of the detector.

    Parameters
    ----------
    as_built
        Whether to model the channel as built, with the measured figures of
        its optics, instead of as designed.
    mesh
        Whether to include the diffraction by the mesh which supports the
        filter.
    """
    frequency = frequency_nyquist()
    frequency = na.Cartesian2dVectorArray(
        x=frequency.x.to(1 / u.arcsec),
        y=frequency.y.to(1 / u.arcsec),
    )
    return _mtf_at(frequency, as_built, mesh)


def mtf_mesh() -> float:
    """
    The factor by which the mesh which supports the filter lowers the MTF of
    the channel as designed at the resolution requirement, along the
    dispersion, averaged over the field angles :func:`field`.

    The mesh adds copies of the image, so its factor depends only on the mesh
    and on the spatial frequency on the detector, and not on the
    point-spread function it multiplies.
    """
    with_mesh = mtf_requirement(as_built=False).x
    without_mesh = mtf_requirement(as_built=False, mesh=False).x
    return float((with_mesh / without_mesh).mean().ndarray)


def position_field_stop(as_built: bool) -> na.Cartesian2dVectorArray:
    """
    The positions on the field stop, in its own frame, of the points whose
    point-spread functions are computed: its center, and the point
    :data:`fraction_field` of the way to its corner :data:`angle_corner`.

    The corner is measured from the azimuth of the grating of the channel,
    which the channel as designed and :data:`channel` as built do not share.

    Parameters
    ----------
    as_built
        Whether to use the channel as built instead of as designed.
    """
    stop = system(as_built).surfaces_all[_index_field_stop(as_built)]
    radius = stop.aperture.radius
    r = na.ScalarArray(np.array([0, fraction_field]), axes=axis_field) * radius
    angle = _instrument(as_built).grating.azimuth + angle_corner
    return na.Cartesian2dVectorArray(
        x=r * np.cos(angle),
        y=r * np.sin(angle),
    )


def _index_field_stop(as_built: bool) -> int:
    """
    The index of the field stop among all the surfaces of :func:`system`,
    the object included.

    Parameters
    ----------
    as_built
        Whether to use the channel as built instead of as designed.
    """
    surfaces = system(as_built).surfaces_all
    return next(i for i, s in enumerate(surfaces) if s.is_field_stop)


def _position(
    as_built: bool,
    angle: na.AbstractCartesian2dVectorArray,
    index: None | int = None,
) -> na.Cartesian2dVectorArray:
    """
    Where the chief ray of each field angle lands on a surface, in the frame
    of the surface.

    Parameters
    ----------
    as_built
        Whether to use the channel as built instead of as designed.
    angle
        The field angles on the sky.
    index
        The index of the surface among all the surfaces of :func:`system`,
        the object included.
        If :obj:`None` (the default), the surface is the field stop.
    """
    if index is None:
        index = _index_field_stop(as_built)
    axis_surface = "_surface"
    raytrace = system(as_built).raytrace(
        wavelength=wavelength,
        field=angle,
        pupil=na.Cartesian2dVectorArray(0, 0),
        axis=axis_surface,
        normalized_field=False,
    )
    rays = raytrace.outputs[{axis_surface: index}]
    surface = system(as_built).surfaces_all[index]
    if surface.transformation is not None:
        rays = surface.transformation.inverse(rays)
    return rays.position.xy


def _sectors() -> optika.apertures.PolygonalAperture:
    """
    The eight sectors of the clear aperture of the primary mirror, along
    :data:`axis_sector`: the triangles between the center of the mirror and
    each side of the octagon, in the frame of the mirror.
    """
    primary = esis.flights.f1.optics.as_built(num_distribution=0).primary_mirror
    vertices = primary.surface.aperture.vertices
    (axis_vertex,) = vertices.shape
    num = vertices.shape[axis_vertex]
    index = na.arange(0, num, axis=axis_sector)
    first = vertices[{axis_vertex: index}]
    second = vertices[{axis_vertex: (index + 1) % num}]
    return optika.apertures.PolygonalAperture(
        vertices=na.stack([0 * first, first, second], axis=axis_vertex),
    )


@_cache
def slope_error_sector() -> na.ScalarArray:
    """
    The slope error of the measured figure of the primary mirror over each of
    the eight sectors of its clear aperture, along :data:`axis_sector`, with
    the step and the kernel of its specification.

    Each sector is the triangle between the center of the mirror and one side
    of the octagon, and the beam of a channel falls within one of them.
    """
    primary = esis.flights.f1.optics.as_built(num_distribution=0).primary_mirror
    return primary.sag.slope_error(_sectors())


def sector() -> dict[str, na.AbstractScalar]:
    """
    The index, along :data:`axis_sector`, of the sector of the primary mirror
    on which the beam of :data:`channel` as built falls: the sector which the
    chief ray of the center of its field of view strikes.
    """
    name = _instrument(as_built=True).primary_mirror.surface.name
    surfaces = system(as_built=True).surfaces_all
    index = next(i for i, s in enumerate(surfaces) if s.name == name)
    position = _position(
        as_built=True,
        angle=field(as_built=True)[{axis_field: 0}],
        index=index,
    )
    position = na.Cartesian3dVectorArray(position.x, position.y, 0 * position.x)
    return np.argmax(_sectors()(position), axis=axis_sector)


@_cache
def field(as_built: bool) -> na.Cartesian2dVectorArray:
    """
    The field angles on the sky whose chief rays land on the field stop at
    :func:`position_field_stop`, for the channel as designed or as built.

    The two models do not share a frame on the sky: the design is turned
    about the optic axis so that the channel disperses along :math:`x`, and
    the channel as built is not, so the same angle on the sky lands at
    different places on the field stop, and the same corner of the field of
    view of a channel is at different places on it too. Each angle is found
    by Newton's method, from where nearby angles land.

    Parameters
    ----------
    as_built
        Whether to use the channel as built instead of as designed.
    """
    target = position_field_stop(as_built)
    step = 0.01 * u.deg
    zero = 0 * u.deg
    angle = na.Cartesian2dVectorArray(zero, zero)
    for _ in range(3):
        position = _position(as_built, angle)
        dx = _position(as_built, angle + na.Cartesian2dVectorArray(step, zero))
        dy = _position(as_built, angle + na.Cartesian2dVectorArray(zero, step))
        dx = (dx - position) / step
        dy = (dy - position) / step
        residual = target - position
        determinant = dx.x * dy.y - dy.x * dx.y
        angle = angle + na.Cartesian2dVectorArray(
            x=(dy.y * residual.x - dy.x * residual.y) / determinant,
            y=(dx.x * residual.y - dx.y * residual.x) / determinant,
        )
    return na.Cartesian2dVectorArray(
        x=angle.x.to(u.arcmin),
        y=angle.y.to(u.arcmin),
    )


def frequency_sky(
    frequency: na.AbstractCartesian2dVectorArray,
) -> na.Cartesian2dVectorArray:
    """
    Turn spatial frequencies on the detector into spatial frequencies on the
    sky, with the plate scale of the channel as designed along each axis of
    the detector.

    Parameters
    ----------
    frequency
        The spatial frequencies on the detector along each of its axes.
    """
    instrument = esis.flights.f1.optics.design_single(num_distribution=0)
    plate_scale = instrument.system.plate_scale(wavelength)
    width_pixel = instrument.camera.sensor.width_pixel / u.pix
    scale = plate_scale / width_pixel
    return na.Cartesian2dVectorArray(
        x=(frequency.x / scale.x).to(1 / u.arcsec),
        y=(frequency.y / scale.y).to(1 / u.arcsec),
    )


def frequency_nyquist() -> na.Cartesian2dVectorArray:
    """
    The Nyquist frequency of the pixels of the detector on the sky, half a
    cycle per pixel, along each axis of the detector.
    """
    instrument = esis.flights.f1.optics.design_single(num_distribution=0)
    frequency = 1 / (2 * instrument.camera.sensor.width_pixel)
    return frequency_sky(na.Cartesian2dVectorArray(frequency, frequency))
