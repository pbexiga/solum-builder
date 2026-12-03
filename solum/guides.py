"""Reference guides shipped in `library/guides/` (D-095): read, checked and served as data,
so the Help pages, the inspector's hints and the rules' advice share one text."""

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from solum.yamlio import load_yaml


class GuideError(ValueError):
    """A guide file is missing or invalid (plain-English message)."""


class CapacitorKind(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    name: str
    hint: str = Field(max_length=48)  # fits beside the kind in the dropdown
    values: str
    use: str
    watch: str


class CapacitorGuide(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    intro: str
    kinds: list[CapacitorKind] = Field(min_length=1)

    def kind(self, kind: str) -> CapacitorKind:
        return next(k for k in self.kinds if k.kind == kind)


class Pickup(BaseModel):
    """One measured pickup: its coil (R, L at 120 Hz, C from its unloaded resonance) and
    the volume pot it's usually wired with. Values are SI strings, as in circuit files."""

    model_config = ConfigDict(extra="forbid")

    kind: str
    name: str
    measured: str  # which pickup was measured
    r: str
    l: str  # noqa: E741  (inductance; the domain's own letter)
    c: str
    resonance: str
    volume: str


class PickupGuide(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    intro: str
    source: str
    pot_source: str
    cable_source: str
    pickups: list[Pickup] = Field(min_length=1)


class InductorPreset(BaseModel):
    """One inductor the form fills from: a measured wah inductor (D-173: L at 1 kHz and its
    wire's DC resistance, as SI strings, as in circuit files), or a maker's power inductor
    (D-448: its sheet's L, most DC resistance, rated current `rating_a` and working voltage
    `rating_v` when the sheet gives one; its board size is the footprint table's by `kind`,
    `note` what a builder should know). One of `measured` and `sheet` says where from."""

    model_config = ConfigDict(extra="forbid")

    kind: str
    name: str
    measured: str | None = None  # which inductor was measured
    sheet: str | None = None  # the maker's data sheet the figures come from
    l: str  # noqa: E741  (inductance; the domain's own letter)
    r: str
    rating_a: float | None = None
    rating_v: float | None = None
    note: str | None = None

    @model_validator(mode="after")
    def _one_source(self) -> "InductorPreset":
        if (self.measured is None) == (self.sheet is None):
            raise ValueError(f"{self.kind}: give where its figures come from, measured or sheet")
        return self


class InductorGuide(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    intro: str
    source: str
    inductors: list[InductorPreset] = Field(min_length=1)


def _load[G: BaseModel](library_dir: Path, name: str, model: type[G]) -> G:
    """`library/guides/<name>.yaml`, checked against `model`, its folded text tidied."""
    path = library_dir / "guides" / f"{name}.yaml"
    try:
        guide = model.model_validate(load_yaml(path))
    except ValidationError as err:
        raise GuideError(f"{path.name} isn't a valid guide: {err.errors()[0]['msg']}.") from None
    for field, value in guide:
        if isinstance(value, str):
            setattr(guide, field, " ".join(value.split()))
    return guide


def pickup_guide(library_dir: Path) -> PickupGuide:
    """`library/guides/pickups.yaml`, checked (D-096)."""
    return _load(library_dir, "pickups", PickupGuide)


def inductor_guide(library_dir: Path) -> InductorGuide:
    """`library/guides/inductors.yaml`, checked (D-173)."""
    return _load(library_dir, "inductors", InductorGuide)


def capacitor_guide(library_dir: Path) -> CapacitorGuide:
    """`library/guides/capacitors.yaml`, checked."""
    guide = _load(library_dir, "capacitors", CapacitorGuide)
    for k in guide.kinds:
        k.use, k.watch = " ".join(k.use.split()), " ".join(k.watch.split())
    return guide


class BatteryState(BaseModel):
    """One state of a draining 9 V battery: its voltage on a pedal's load (D-143)."""

    model_config = ConfigDict(extra="forbid")

    state: str
    name: str
    volts: float = Field(gt=0)
    hours: float = Field(ge=0)  # into the datasheet's test, where it was read


class BatteryGuide(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    intro: str
    source: str
    load_ohms: float = Field(gt=0)  # the datasheet test's load, into which `hours` were read
    states: list[BatteryState] = Field(min_length=1)


def battery_guide(library_dir: Path) -> BatteryGuide:
    """`library/guides/batteries.yaml`, checked (D-143)."""
    return _load(library_dir, "batteries", BatteryGuide)


class AxialSize(BaseModel):
    """A two-leg part lying flat (legs at least `flat` holes apart) or standing (`stand`
    holes apart): a resistor by rating, a diode by package (D-367), an axial electrolytic by
    value (D-411)."""

    model_config = ConfigDict(extra="forbid")

    max_watts: float | None = None
    package: str | None = None
    max_value: str | None = None
    length: float  # mm
    diameter: float
    flat: int = Field(ge=1)
    stand: int = Field(ge=1)
    source: str


class RadialSize(BaseModel):
    """A two-leg part standing, its legs `holes` apart; body round or a box (mm). A
    capacitor's by its rated-voltage column `max_v` (none: any rating) and value."""

    model_config = ConfigDict(extra="forbid")

    max_v: float | None = None
    max_value: str | None = None
    package: str | None = None
    diameter: float = 0.0
    length: float = 0.0
    width: float = 0.0
    pitch: float  # the maker's lead spacing, mm
    holes: list[int] = Field(min_length=1)
    source: str


class InlineSize(BaseModel):
    """Three legs in a line, each `holes` from the next; body round or a box (mm), or none
    (flying leads)."""

    model_config = ConfigDict(extra="forbid")

    package: str = ""
    diameter: float = 0.0
    length: float = 0.0
    width: float = 0.0
    holes: list[int] = Field(min_length=1)
    source: str


class PatternSize(BaseModel):
    """A part whose legs sit at fixed holes (D-448): `offsets` (leg, column, strip) its own
    way, `pins` the legs the part's pins 1 and 2 are on (any other leg connects to
    nothing), `arrangement` how they go, in words; body round or a box (mm). By the
    part's `kind` in `package`."""

    model_config = ConfigDict(extra="forbid")

    package: str
    offsets: list[tuple[str, int, int]] = Field(min_length=2)
    pins: list[str] = Field(min_length=2, max_length=2)
    arrangement: str
    diameter: float = 0.0
    length: float = 0.0
    width: float = 0.0
    source: str


class DipSize(BaseModel):
    """Pins down two rows `row_holes` apart (a SIL: one row), 0.1" apart along them; the
    body `width` across and, along, a pitch per pin pair plus `extra` (mm)."""

    model_config = ConfigDict(extra="forbid")

    row_holes: int = 0  # a SIL has one row
    width: float
    extra: float = 0.0
    source: str


class FootprintTable(BaseModel):
    """`library/guides/footprints.yaml` (D-367): stripboard sizes by part type."""

    model_config = ConfigDict(extra="forbid")

    axial: dict[str, list[AxialSize]]
    radial: dict[str, list[RadialSize]]
    inline: list[InlineSize]
    trimmer: InlineSize
    trimmer_triangle: InlineSize
    pattern: list[PatternSize] = []
    dip: DipSize
    dip_switch: DipSize
    sil: DipSize


def footprint_table(library_dir: Path) -> FootprintTable:
    """`library/guides/footprints.yaml`, checked (D-367)."""
    return _load(library_dir, "footprints", FootprintTable)
