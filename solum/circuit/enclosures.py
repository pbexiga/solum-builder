"""Enclosure sizes builders name (9d1, D-204), the one owner, from the makers' own drawings
(D-440): outside, and inside at the floor (the walls slope out to the rim) with the body's
inside depth under the lid. No circuit names a box (D-439): the Board view's *Box view*
shows the kept board on each one's floor (`fit`)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class EnclosureSize:
    name: str
    outside: tuple[float, float, float]  # length, width, height with the lid on, mm
    inside: tuple[float, float, float]  # length and width at the floor, the body's depth, mm
    source: str  # the drawing the figures are read from

    @property
    def text(self) -> str:
        return _mm(self.outside)

    @property
    def inside_text(self) -> str:
        return _mm(self.inside)


@dataclass(frozen=True)
class Fit:
    """A board on a box's floor, the way round that leaves the most room: `along` and
    `across` are the mm spare along the box's length and across it (negative: short by)."""

    turned: bool  # the board's strips across the box rather than along it
    along: float
    across: float

    @property
    def fits(self) -> bool:
        return self.along >= 0 and self.across >= 0


SIZES: tuple[EnclosureSize, ...] = (  # smallest first
    EnclosureSize("1590A", (92.6, 38.5, 31.0), (87.8, 33.7, 27.4), "Hammond 1590A drawing"),
    EnclosureSize("1590B", (112.4, 60.5, 31.0), (107.05, 55.45, 27.0), "Hammond 1590B drawing"),
    EnclosureSize(
        "125B",
        (122.1, 67.0, 39.3),
        (115.4, 60.3, 33.0),
        "Tayda Electronics drawing, part 5165 (SKU A-5165), 10/7/2024",
    ),
    EnclosureSize("1590N1", (121.2, 65.5, 39.8), (115.91, 60.21, 35.3), "Hammond 1590N1 drawing"),
    EnclosureSize("1590BB", (119.5, 94.0, 34.0), (112.66, 87.16, 29.75), "Hammond 1590BB drawing"),
    EnclosureSize("1590XX", (145.2, 121.2, 39.3), (139.0, 115.0, 35.05), "Hammond 1590XX drawing"),
)


def fit(box: EnclosureSize, length: float, width: float) -> Fit:
    """A `length` x `width` mm board on `box`'s floor, as it is or turned: the way that
    leaves more room on its tighter side (as it is, when that's the same)."""
    floor_l, floor_w, _ = box.inside
    straight = Fit(False, floor_l - length, floor_w - width)
    turned = Fit(True, floor_l - width, floor_w - length)
    return (
        turned
        if min(turned.along, turned.across) > min(straight.along, straight.across)
        else straight
    )


def _mm(dims: tuple[float, ...]) -> str:
    return " × ".join(f"{d:g}" for d in dims) + " mm"
