"""FastAPI app: `/api/*` routes plus the static web UI.

Every error the user can cause comes back as `{"message": "<plain English>"}` with a 4xx
status; anything unexpected is logged here and answered with a plain 500 message, never
a traceback (AGENTS.md).
"""

import asyncio
import json
import logging
import os
import queue
import threading
from collections.abc import AsyncIterator, Callable
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any, Literal, get_args

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pydantic import Field as Limit
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import Scope

from solum import __version__, community_models
from solum.analysis.compare import CurveError, curves_from_db, influence
from solum.analysis.measures import features, readings
from solum.audio.assets import KINDS, AssetError, AssetLayer, AudioLibrary, Kind
from solum.audio.bundle import safe_file_name, zip_takes
from solum.audio.jobs import RenderJobs, spectra_key
from solum.audio.nam import NamError
from solum.audio.render import Inputs, RenderError, refuse_unplugged, render_key
from solum.audio.wav import WavError
from solum.bias import BiasError
from solum.bias_sheet import bias_page, bias_sheet
from solum.build_notes import notes_page
from solum.cache import cache_from_settings, run_key
from solum.calculators import KINDS as FILTER_KINDS
from solum.calculators import (
    SERIES_CHOICES,
    FilterError,
    battery_capacity,
    combine_view,
    db_view,
    divider_view,
    filter_view,
    led_chart,
    miller_parts,
    miller_view,
    ohms_view,
    pot_swap_view,
    pot_taper_chart,
)
from solum.circuit.connectivity import ConnectivityError, connect
from solum.circuit.enclosures import SIZES as ENCLOSURE_SIZES
from solum.circuit.enclosures import fit as enclosure_fit
from solum.circuit.io import (
    CircuitError,
    circuit_to_dict,
    circuit_to_json,
    load_circuit,
    parse_circuit,
)
from solum.circuit.pickup import PickupError, pickup_form
from solum.circuit.ratings import RATING_RULES, rating_fill
from solum.circuit.schema import (
    BOARD_NAME_MAX,
    BOARDS_MAX,
    TYPES_MAX,
    Circuit,
    PedalType,
    Trimmer,
    turns,
)
from solum.circuit.supply import powered_off
from solum.circuit.switches import catalogue
from solum.community_models import CommunityError, same_part
from solum.config import Settings, load_settings
from solum.export import (
    OutFile,
    bom,
    bom_csv,
    bom_page,
    export_netlists,
    model_files,
    models_list,
    movable_where,
    pdf,
    ready_to_build,
    schematic_page,
    zip_files,
)
from solum.fixes import (
    FIXES_VERSION,
    Arranged,
    FixError,
    bias_options,
    bias_reach,
    clipper_options,
    gain_options,
)
from solum.guides import (
    GuideError,
    battery_guide,
    capacitor_guide,
    footprint_table,
    inductor_guide,
    pickup_guide,
)
from solum.library import BlockLibrary, Layer
from solum.linear import LinearError
from solum.live import NUDGE, Field, LiveError, live_view
from solum.loading import loading_guide
from solum.manual import ManualError, load_manual, page_html
from solum.markings import (
    MarkingError,
    bands_value,
    read_cap_code,
    resistor_view,
    tables,
    value_view,
)
from solum.model_characteristics import (
    NoCharacteristics,
    characteristics,
    compare_choices,
    figures_json,
    has_characteristics,
    stock_twin,
)
from solum.model_compare import compare_apart
from solum.model_import import (
    IMPORT_KINDS,
    NOT_YET,
    TRIODE_CAVEAT,
    TRIODE_RATINGS,
    TRIODE_SOCKETS,
    TubeSpec,
    added_readings,
    added_socket,
    cards_in,
    check_apart,
    delete_model,
    save_model,
    suggested_id,
    with_datasheet,
)
from solum.model_origin import collection_file
from solum.models import CHIP_TYPES, Model, ModelError, ModelType, Quantity, Source
from solum.netlist import NetlistError
from solum.package import BoardPage, ReadyRow, Simulated, build_package
from solum.pedal_type import detect_type
from solum.probe import (
    SWEEP_MAX,
    Progress,
    SweepError,
    impedance_view,
    knob_ranges,
    part_view,
    run_view,
    stage_levels,
    stage_waves,
    stages_view,
    sweep_view,
)
from solum.realtime.native import RealtimeUnavailable, load_library
from solum.rules.run import RUN_ERRORS, CantSimulate, Checker, rule_book
from solum.settings_file import SettingsError, SettingsFile, cache_max_gb, with_preferences
from solum.sim.engine import EngineUnavailable, SimEngine, SimError, engine_from_settings
from solum.simulate import (
    MAX_AMPLITUDE,
    SETTLE_LIMITS,
    TONE_HZ,
    TONES,
    Simulator,
    model_library,
    simulator_from_settings,
)
from solum.store import CircuitStore, StoreError, blank_circuit, part_models, split_id
from solum.stripboard import compact_job
from solum.stripboard.board import (
    PITCH,
    STAND_UP,
    BoardError,
    Layout,
    StandUp,
    layout_data,
    layout_from_data,
    note_from_data,
)
from solum.stripboard.check import gone_parts, kept_dismissals, move_problem, progress, shorts
from solum.stripboard.compact import board_of, finish, finish_layout
from solum.stripboard.compact import problem as compact_reading
from solum.stripboard.edit import BoardEdit, EditError, EditKind, edit_layout
from solum.stripboard.footprints import board_parts, board_refs, drawing_data, surface_mount
from solum.stripboard.guidance import guidance
from solum.stripboard.offboard import off_board_items, without_spare_wires
from solum.stripboard.sheet import (
    Drawings,
    board_label,
    lists_for,
    packaged_board,
    stripboard_page,
)
from solum.stripboard.size import Axis, SizeError, insert_line, remove_line, start_size, trim
from solum.stripboard.start import StartError
from solum.stripboard.wiring import WiringError, wire_for_me
from solum.units import parse_value
from solum.updates import UpdateError, Updates
from solum.updates import repository as updates_repository
from solum.view import circuit_view
from solum.wiring import wiring_page

log = logging.getLogger("solum.api")
SCHEMATIC_MAX = 8_000_000  # bytes: a drawn schematic is well under this (D-205)

USER_ERRORS = (
    CircuitError, ConnectivityError, NetlistError, BiasError, ModelError, StoreError, SweepError,
    CantSimulate, LiveError, LinearError, AssetError, NamError, RenderError, WavError,
    MarkingError, CurveError, FixError, SettingsError, FilterError, PickupError, CommunityError,
    UpdateError,
)  # fmt: skip
# what makes a render request fail; a lookup (`cached_only`) answers "not rendered" instead
LOOKUP_MISSES = (*USER_ERRORS, SimError, HTTPException)
Level = Literal["soft", "med", "hard"]


class SettingsChange(BaseModel):
    """What Settings (or the page, for its preferences) changes; what is left out stays."""

    cache_max_gb: float | None = None
    preferences: dict[str, Any] | None = None  # a null forgets one


class UpdatesChange(BaseModel):
    """The answer to *Check for updates*, and/or a version whose line was closed (D-517)."""

    check: bool | None = None
    dismissed: str | None = None


class PickupRequest(BaseModel):
    """The guitar form's pickup boxes typed, oldest first: [name, text] (D-363)."""

    typed: list[tuple[str, str]] = Limit(max_length=20)


class RunRequest(BaseModel):
    circuit: dict[str, Any]
    nodes: list[str] = []
    curves: list[str] = []  # AC only: the Frequency pane's pinned net (D-366)
    level: Level = "med"


class PartRequest(BaseModel):
    circuit: dict[str, Any]
    ref: str
    level: Level = "med"


class CircuitRequest(BaseModel):
    circuit: dict[str, Any]


class BoardRequest(CircuitRequest):
    """A request about one of the circuit's boards: `showing`, the one in the Board view,
    by name (left out, or one it hasn't: the production board, D-477)."""

    showing: str | None = Limit(None, max_length=BOARD_NAME_MAX)


class BoardCompactRequest(BoardRequest):
    """*Lay it out for me* (D-399, P8 R3): `attempt` 1, 2…: *Try another*'s seed set;
    `progress`: stream the base, the progress and the best so far."""

    attempt: int = Limit(1, ge=1, le=10_000)
    progress: bool = False
    stand_up: StandUp | None = None  # standing resistors and diodes (None: When needed, D-478)


class BoardFinishRequest(BoardRequest):
    """*Stop and keep the best*: the best board so far, as its streamed `best` line gave it
    (its plain form), to wire and check."""

    board: dict[str, Any]
    stand_up: StandUp | None = None  # the run's choice for standing parts (D-403, D-478)


class BoardSizeRequest(BoardRequest):
    """A change to the open circuit's board size (D-372): `insert` a line before `at`,
    `remove` line `at`, or `trim` the empty edges."""

    change: Literal["insert", "remove", "trim"]
    axis: Axis = "column"
    at: int = 0


class BoardEditRequest(BoardRequest):
    """A hand edit of the open circuit's board (D-374): `edit` one of `edit.BoardEdit`'s
    kinds, holes as [column, strip] from 0 (the margin's negative); `grow` auto-grow,
    `shorts` whether an edit may make a short (the editor's settings)."""

    kind: EditKind | Literal["suggested"]  # suggested: every suggested cut and link (D-377)
    ref: str = ""
    legs: dict[str, tuple[int, int]] = {}
    standing: bool = False
    body: float | None = None  # `place`: where its body is slid to (D-419)
    holes: list[tuple[int, int]] = []
    to: str | None = None  # a wire's other lug (D-375); `where`: board or off-board (D-385)
    index: int = -1  # the wire `unwire`, `rewire` and `route` act on
    runs: list[tuple[int, float]] = []  # `route`: the wire's moved runs (D-380)
    note: dict[str, Any] | None = None  # `note-add` / `note-set`: {parts, text, overlap?}
    reason: str = ""  # `dismiss` (D-398)
    grow: bool = True
    shorts: bool = True


def check_tone(tone: float) -> None:
    """A tone the pane measures at, or a plain 422 (D-122)."""
    if tone not in TONES:
        listed = ", ".join(f"{t:g}" for t in TONES)
        raise HTTPException(422, f"Pick one of the test tones: {listed} Hz.")


class StagesRequest(BaseModel):
    circuit: dict[str, Any]
    tone: float = TONE_HZ  # Hz, one of TONES (D-122)
    progress: bool = False  # answer step by step, for a progress bar (`progressing`, D-127)


class SettleLimitRequest(BaseModel):
    seconds: float  # one of SETTLE_LIMITS (D-122)


class LevelRequest(BaseModel):
    circuit: dict[str, Any]
    amplitude: float  # the guitar's peak, in volts
    tone: float = TONE_HZ


class WavesRequest(BaseModel):
    circuit: dict[str, Any]
    net: str  # a row's net
    tone: float = TONE_HZ


class ReachRequest(BaseModel):
    circuit: dict[str, Any]
    ref: str  # a trimmer with a bias target


class FixRequest(BaseModel):
    circuit: dict[str, Any]
    ref: str  # the stage or clipper to change
    progress: bool = False  # answer step by step, for a progress bar (`progressing`, D-123)


class BiasRequest(FixRequest):
    target: float | None = None  # where to put it, 0 (bottom of its room) to 1 (top); None centres


class ArrangedIn(BaseModel):
    key: str
    circuit: dict[str, Any]
    series: list[tuple[str, str, str, str]]  # new ref, its pin on the diode's, diode, its pin
    room: dict[str, Any] | None = None  # the sheet with room made first, if it was


class ClipperRequest(FixRequest):
    arranged: list[ArrangedIn] = []  # placed by the browser (D-124)


class CreateRequest(BaseModel):
    circuit: dict[str, Any] | None = None  # None: a blank circuit
    name: str | None = None


class BlockRequest(BaseModel):
    circuit: dict[str, Any]
    name: str


class InfoRequest(BaseModel):
    """File → Properties: what can change about a saved circuit or block (D-075)."""

    name: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    type: list[PedalType] | None = Limit(default=None, max_length=TYPES_MAX)
    final: bool | None = None


class Control(BaseModel):
    ref: str
    field: Field


class LiveRequest(BaseModel):
    """What a value slider or knob needs to redraw the curves while it moves (D-081)."""

    circuit: dict[str, Any]
    nets: list[str] = []  # the nets whose curves are shown
    controls: list[Control]
    steps: dict[str, list[str | float]] = {}  # value sliders' steps to keep, by "REF.value"
    nudge: bool = False  # also every part nudged, for part influence (Phase 8b)


class CurveRequest(BaseModel):
    """A curve the browser solved (dB per frequency), to be measured (Phase 8b, D-097)."""

    freq: list[float]
    db: list[float]


class InfluenceRequest(BaseModel):
    """The curve and the curve with each part nudged, solved in the browser (D-097)."""

    freq: list[float]
    base: list[float]
    nudged: dict[str, list[float]]
    nudge: float = NUDGE
    at: float | None = None  # sort by the change at this frequency
    avoid: list[str] = []  # parts Edit curve's level moves leave out: knobs, bias parts


class KnobsRequest(BaseModel):
    circuit: dict[str, Any]
    net: str


class SweepRequest(BaseModel):
    circuit: dict[str, Any]
    ref: str
    field: str = "value"
    values: list[str]
    nodes: list[str] = []
    level: Level = "med"


class AssetRef(BaseModel):
    id: str
    layer: AssetLayer = "core"


class RenderRequest(BaseModel):
    """A clip through the circuit (None: dry, the guitar straight into the amp), then an
    amp capture and a cab IR if picked (D-083)."""

    circuit: dict[str, Any] | None = None
    clip: AssetRef
    capture: AssetRef | None = None
    ir: AssetRef | None = None
    level: Level = "med"
    input_db: float = 0.0  # the amp's Input trim (checked by the render, `TRIM_DB`)
    pump_ripple: bool = False  # charge pumps switch: their whine heard, ~10x slower
    cached_only: bool = False  # look it up only: a take already rendered, never a new render


class ZipTake(BaseModel):
    key: str
    file: str


class ZipRequest(BaseModel):
    """Finished takes by cache key, each with its file name in the zip, and text files to
    go beside them (what each take was made from)."""

    name: str
    takes: list[ZipTake]
    files: dict[str, str] = {}


class ReadyRowRequest(BaseModel):
    severity: Literal["error", "warning", "info"]
    text: str = Limit(max_length=2000)


class BoardDrawing(BaseModel):
    """The kept board as the browser drew it of the last save (D-386): the parts side with
    the off-board parts, without them (`bare`, for real size), the copper side mirrored and
    not (`unmirrored`, D-390; empty from a page loaded before it: that page is left out)."""

    parts: str = Limit(max_length=SCHEMATIC_MAX)
    bare: str = Limit(max_length=SCHEMATIC_MAX)
    copper: str = Limit(max_length=SCHEMATIC_MAX)
    unmirrored: str = Limit(default="", max_length=SCHEMATIC_MAX)


class NamedBoardDrawing(BoardDrawing):
    """One of the other boards' drawings for the package (D-480), by its name."""

    name: str = Limit(max_length=BOARD_NAME_MAX)


class PackageRequest(BaseModel):
    """The build package (D-210): the schematic the browser drew of the last save, its kept
    board's drawings when it has one (D-386), and the Ready to build rows it showed;
    `others`, *Include the other boards* (D-480): None when off, else the drawings of the
    other boards laid out."""

    svg: str = Limit(max_length=SCHEMATIC_MAX)
    board: BoardDrawing | None = None
    others: list[NamedBoardDrawing] | None = Limit(None, max_length=BOARDS_MAX)
    ready: list[ReadyRowRequest] = Limit(default_factory=list, max_length=500)
    dismissed: int = Limit(0, ge=0)


class DownloadRequest(BaseModel):
    """The community collection's download (`community_models`): step by step for its
    progress bar (`progressing`)."""

    progress: bool = False


class CommunityCompareRequest(BaseModel):
    """A community card beside our model of the part (D-499): its file under the download,
    its name, and ours."""

    collection: str = Limit(max_length=1000)
    card: str = Limit(max_length=200)
    ours: str = Limit(max_length=40)


class ModelDeleteRequest(BaseModel):
    """Delete an added model (D-506), first saving the ticked circuits and blocks that
    use it with `stand_in` in its place."""

    stand_in: str | None = Limit(None, max_length=200)
    circuits: list[str] = Limit([], max_length=1000)
    blocks: list[str] = Limit([], max_length=1000)


class ModelImportRequest(BaseModel):
    """Tools → Add a model (9c): a file's text and name; with a `card`, the card to add,
    as which part, under what id, checked and (with `save`) saved."""

    text: str = Limit(max_length=2_000_000)  # a SPICE library, not a dump
    filename: str
    card: str = ""
    part_type: ModelType = "bjt"
    id: str = ""
    pins: list[str] | None = None  # a .subckt's: the pin on each of its nodes
    channels: int | None = None  # a chip's: how many to a package (none: its usual, D-501)
    polarity: Literal["n", "p"] | None = None  # a MOSFET or BJT .subckt's (D-441, D-501)
    package: str = ""  # a MOSFET's, one of `MOSFET_PACKAGES` ("" none, D-442)
    datasheet: str = Limit("", max_length=4000)  # its sheet's web address, optional (D-489)
    # a triode's (D-481): its socket, its sheet's ratings, one or two (plate V, grid V) points
    socket: str = ""
    ratings: dict[str, float] | None = None
    points: list[tuple[float, float]] = Limit(default_factory=list, max_length=2)
    save: bool = False
    # a card picked from the community collection (D-498): its file under the download, read
    # by the server in place of `text`
    collection: str = Limit("", max_length=1000)


class RenderSweepRequest(RenderRequest):
    """The same render at several rotations of one pot (rendered in parallel)."""

    ref: str
    rotations: list[float]


class SweepCheckRequest(BaseModel):
    """A sweep's positions, to check for a saturated stage before rendering them."""

    circuit: dict[str, Any]
    ref: str
    rotations: list[float]


def health_report(engine: SimEngine | None, problem: str | None) -> dict[str, Any]:
    """What `/api/health` returns: app version and which simulator is active."""
    if engine is None:
        return {"status": "degraded", "version": __version__, "engine": None, "message": problem}
    return {
        "status": "ok",
        "version": __version__,
        "engine": engine.name,
        "ngspice": engine.version(),
        "live_engine": live_engine_build(),
    }


def live_engine_build() -> str | None:
    """Which build of solum-engine this computer runs (D-1001), or None without one."""
    try:
        return load_library().build_name
    except RealtimeUnavailable:
        return None


def attachment(data: bytes, media: str, name: str, **headers: str) -> Response:
    """A file to save under `name` (made safe for the header)."""
    disposition = f'attachment; filename="{safe_file_name(name)}"'
    return Response(data, media_type=media, headers={**headers, "Content-Disposition": disposition})


CHECK_AGAIN = {"Cache-Control": "no-cache"}  # keep a copy, but ask if it changed before using it


def page(html: str) -> Response:
    """A page made here (opens in a tab, not downloaded); never shown from an old copy."""
    return Response(html, media_type="text/html; charset=utf-8", headers=CHECK_AGAIN)


class _Checked(StaticFiles):
    """The page's own files, each asked for again on every load (answered 304 when it hasn't
    changed). Without this a browser guesses how long to keep each script, so after an
    update new code imports from old and the page stops before drawing (D-291)."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers.update(CHECK_AGAIN)
        return response


def starter_paths(library_dir: Path) -> dict[str, Path]:
    """Starter circuit id → file (`library/starters/<id>.json`)."""
    return {p.stem: p for p in sorted((library_dir / "starters").glob("*.json"))}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    try:
        engine: SimEngine | None = engine_from_settings(settings)
        problem = None
    except EngineUnavailable as err:
        engine, problem = None, str(err)
    renders = cache_from_settings(settings)  # the one cache: simulations, renders, searches
    kept = SettingsFile(settings.data_dir)  # what Settings changed, and the page's preferences
    update_check = Updates(settings, kept, updates_repository(), os.environ)
    sim = simulator_from_settings(settings, engine, renders) if engine else None
    models = sim.models if sim else model_library(settings)
    starters = starter_paths(settings.library_dir)
    store = CircuitStore(settings.data_dir, settings.cache_dir)
    store.sync()  # files edited while the app was off are re-indexed now
    library = BlockLibrary(settings.library_dir / "blocks", settings.data_dir, settings.cache_dir)
    checker = Checker(rule_book(settings.library_dir), models,
                      footprint_table(settings.library_dir))  # fmt: skip
    audio = AudioLibrary(settings.library_dir / "audio", settings.data_dir)
    jobs = RenderJobs(settings, renders)

    # the guitar's text on the schematic names its pickup (D-137)
    try:
        pickup_names = {p.kind: p.name for p in pickup_guide(settings.library_dir).pickups}
    except GuideError:  # a broken guide: the pickup's name stays "pickup"
        pickup_names = {}
    try:  # the Power chip's battery life (D-423)
        battery_ah = battery_capacity(battery_guide(settings.library_dir))
    except GuideError:  # a broken guide: no battery life shown
        battery_ah = 0.0

    def view_of(circuit: Circuit) -> dict[str, Any]:
        return circuit_view(circuit, models, pickup_names)

    def file_view(circuit: Circuit, kind: Literal["circuit", "block"],
                  layer: Literal["user", "core", "starter"]) -> dict[str, Any]:  # fmt: skip
        """A saved circuit's or block's view with `file`: what it is, where its file is
        (`<data>/…` for the user's, `<core>/…` and `<starters>/…` for the app's), when it
        was saved, and whether it can be changed (D-075)."""
        out = view_of(circuit)
        name = f"{circuit.id}.json"
        own = store if kind == "circuit" else library.user
        out["file"] = {
            "kind": kind,
            "layer": layer,
            "path": {
                "user": f"<data>/{own.kind}/{name}",
                "core": f"<core>/blocks/{name}",
                "starter": f"<starters>/{name}",
            }[layer],
            "saved": own.modified(circuit.id) if layer == "user" else None,
            "readonly": layer != "user" or circuit.final,
            "link": {
                "user": own.link(circuit.id),
                "core": library.link(circuit.id, "core"),
                "starter": circuit.id,
            }[layer],
        }
        # the current version links by its short id, which has no version in it
        out["file"]["current"] = split_id(out["file"]["link"])[1] is None
        return out

    app = FastAPI(title="Solum Builder", version=__version__)
    app.state.engine = engine
    app.state.jobs = jobs  # for whoever stops the server to close its render workers (D-321)

    def error_text(err: BaseException) -> str:
        """What the page shows for an error: a user error's own words, a failed run
        explained by the error rules (D-077), or a plain line (the details go to the log)."""
        if isinstance(err, SimError):
            return checker.message(err)
        if isinstance(err, StarletteHTTPException):
            return str(err.detail)
        if isinstance(err, USER_ERRORS):
            return str(err)
        log.exception("Unexpected error", exc_info=err)
        return "Something went wrong inside Solum Builder. The server log has details."

    def error_where(err: BaseException) -> dict[str, Any] | None:
        """Where on the sheet a refused or failed run points, for the page to mark when its
        error is clicked (D-345): the first problem's parts, nets and spots, as the
        Problems panel has them. None when it points nowhere."""
        if isinstance(err, CantSimulate):
            found = err.problems
        elif isinstance(err, RUN_ERRORS) and not isinstance(err, ConnectivityError):
            found = checker.explain(err)  # a clash is marked from the view (D-335)
        else:
            return None
        if not found or not (found[0].refs or found[0].nets or found[0].at):
            return None
        first = found[0]
        return {
            "refs": list(first.refs),
            "nets": list(first.nets),
            "at": [list(p) for p in first.at],
        }

    async def user_error(_request: Request, err: Exception) -> JSONResponse:
        where = error_where(err)
        body = {"message": error_text(err), **({"where": where} if where else {})}
        return JSONResponse(body, status_code=422)

    for error in (*USER_ERRORS, SimError):
        app.add_exception_handler(error, user_error)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, err: StarletteHTTPException) -> JSONResponse:
        return JSONResponse({"message": error_text(err)}, status_code=err.status_code)

    @app.exception_handler(Exception)
    async def unexpected(_request: Request, err: Exception) -> JSONResponse:
        return JSONResponse({"message": error_text(err)}, status_code=500)

    def streamed(work: Callable[[Callable[[dict[str, Any]], None]], dict[str, Any]],
                 stop: threading.Event | None = None) -> Any:  # fmt: skip
        """A long job's answer as JSON lines (D-123): each line `work` puts as it goes, then
        `{"result"}`, or `{"message"}` for an error found on the way; an error before the
        first line is the usual 422. `stop` is set when the page goes away (D-399)."""
        lines: queue.Queue[dict[str, Any] | BaseException] = queue.Queue()

        def run() -> None:
            try:
                lines.put({"result": work(lines.put)})
            except Exception as err:  # told to the page as a message line
                lines.put(err)

        threading.Thread(target=run, daemon=True).start()
        first = lines.get()
        if isinstance(first, BaseException):
            raise first

        async def body() -> AsyncIterator[str]:
            item: dict[str, Any] | BaseException = first
            try:
                while not isinstance(item, BaseException) and "result" not in item:
                    yield json.dumps(item) + "\n"
                    while True:  # waiting here, a page gone away cancels it
                        try:
                            item = lines.get_nowait()
                            break
                        except queue.Empty:
                            await asyncio.sleep(0.05)
                text = {"message": error_text(item)} if isinstance(item, BaseException) else item
                yield json.dumps(text) + "\n"
            finally:
                if stop is not None:
                    stop.set()

        return StreamingResponse(body(), media_type="application/x-ndjson")

    def progressing(asked: bool, work: Callable[[Progress], dict[str, Any]]) -> Any:
        """A search's answer (D-123). Asked for its progress, one JSON line per step
        (`{"done", "of"}`), then `{"result"}`, or `{"message"}` for an error found on the
        way; an error before the first step is the usual 422. Otherwise just the result."""
        if not asked:
            return work(lambda _done, _of, _note="": None)

        def step(put: Callable[[dict[str, Any]], None]) -> Progress:
            return lambda done, of, note="": put(
                {"done": done, "of": of, **({"note": note} if note else {})}
            )

        return streamed(lambda put: work(step(put)))

    def searched(
        kind: str, req: FixRequest, s: Simulator, work: Callable[[Progress], dict[str, Any]]
    ) -> Any:
        """A fix search's answer (`progressing`), kept in the cache by the request (circuit,
        stage, aim or arrangements), the engine and the models, so asking again for the
        same circuit is instant; any change to it is a new key (D-127)."""
        asked = json.dumps(req.model_dump(exclude={"progress"}), sort_keys=True)
        key = run_key(
            s.engine, FIXES_VERSION, kind, asked, s.models.fingerprint, str(s.settle_limit)
        )
        kept = renders.get_bytes(key)
        if kept is not None:
            found: dict[str, Any] = json.loads(kept)
            return progressing(req.progress, lambda _step: found)

        def run(step: Progress) -> dict[str, Any]:
            out = work(step)
            renders.put_bytes(key, json.dumps(out).encode())
            return out

        return progressing(req.progress, run)

    def require_sim() -> Simulator:
        if sim is None:
            raise HTTPException(503, problem or "The simulator isn't available.")
        return sim

    def simulator(circuit: Circuit) -> Simulator:
        """The simulator, once the drawing is fit to simulate (CantSimulate if not)."""
        runner = require_sim()
        checker.require_runnable(circuit)
        return runner

    def ratings_to_fill(circuit: Circuit, checked: bool) -> dict[str, Any]:
        """What *Use suggested ratings* sets (`rating_fill`, D-360): from the supply, and
        from the DC when the check ran the operating point (cached) on a powered pedal;
        `rules`: the problems whose rows offer it."""
        try:
            nets = connect(circuit)
        except ConnectivityError:
            return {"set": {}, "rules": list(RATING_RULES)}
        dc = None
        if checked and sim is not None and not powered_off(circuit):
            dc = sim.op(circuit).voltages
        return {"set": rating_fill(circuit, nets, dc), "rules": list(RATING_RULES)}

    def runnable(data: dict[str, Any]) -> tuple[Simulator, Circuit]:
        """A posted circuit with the simulator for it (`simulator`)."""
        circuit = parse_circuit(data)
        return simulator(circuit), circuit

    def known(cid: str) -> str:
        """A saved circuit's id as asked for, or a plain 404."""
        if not store.has(cid):
            raise HTTPException(404, f"There's no saved circuit called {cid!r}.")
        return cid

    def take(key: str, what: str = "That render") -> bytes:
        """A finished render's bytes from the cache, or a plain 404."""
        data = renders.get_bytes(key) if key.isalnum() else None
        if data is None:
            raise HTTPException(404, f"{what} isn't in the cache any more; render again.")
        return data

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return health_report(engine, problem)

    def settings_view() -> dict[str, Any]:
        saved = kept.load()
        return {
            "data_dir": str(settings.data_dir.resolve()),
            "cache_dir": str(settings.cache_dir.resolve()),
            "host_data_dir": settings.host_data_dir,
            "host_cache_dir": settings.host_cache_dir,
            "cache_max_gb": cache_max_gb(settings, saved),
            "cache_used_bytes": renders.size(),
            "can_move_folders": settings.can_move_folders,
            "preferences": saved.preferences,
        }

    @app.get("/api/settings")
    def read_settings() -> dict[str, Any]:
        """What File → Settings… shows (D-310), and the page's preferences (D-311)."""
        return settings_view()

    @app.put("/api/settings")
    def change_settings(change: SettingsChange) -> dict[str, Any]:
        """Keep a new largest cache size (it holds at once: the oldest results go now if
        the cache is over it) and/or some of the page's preferences."""
        kept.change(change.cache_max_gb, change.preferences)
        if change.cache_max_gb is not None:
            renders.trim()
        return settings_view()

    @app.get("/api/updates")
    def update_state() -> dict[str, Any]:
        """Whether this build checks, the user's answer and a newer release, after the
        day's check if one is due and agreed to (D-517; silent on any failure)."""
        return update_check.when_due()

    @app.post("/api/updates/check")
    def check_for_updates() -> dict[str, Any]:
        """About's *Check for updates*: a check now, with the setting on or off."""
        return update_check.now()

    @app.put("/api/updates")
    def change_updates(change: UpdatesChange) -> dict[str, Any]:
        return update_check.choose(change.check, change.dismissed)

    @app.get("/api/starters")
    def list_starters() -> list[dict[str, Any]]:
        """Each starter's id, name, description, tags and type (its section in New from
        starter: Tube by its tag, else its main type, D-461, D-530)."""
        found = []
        for sid, path in starters.items():
            c = load_circuit(path)
            found.append({"id": sid, "name": c.name, "description": c.description, "tags": c.tags,
                          "type": c.type})  # fmt: skip
        return found

    @app.get("/api/sections")
    def sections() -> dict[str, Any]:
        """The section lists of New from starter and the Blocks dialog (D-461)."""
        text = (settings.library_dir / "sections.json").read_text(encoding="utf-8")
        found: dict[str, Any] = json.loads(text)
        return found

    def saved_view(c: Circuit, own: CircuitStore) -> dict[str, Any]:
        """What a save answers: the file's id, name, version tag as saved, and the id to
        link to (the short one for a current version, D-076)."""
        return {"id": c.id, "name": c.name, "version": str(c.version), "final": c.final,
                "link": own.link(c.id)}  # fmt: skip

    @app.get("/api/starters/{sid}")
    def open_starter(sid: str) -> dict[str, Any]:
        if sid not in starters:
            raise HTTPException(404, f"There's no starter circuit called {sid!r}.")
        return file_view(load_circuit(starters[sid]), "circuit", "starter")

    @app.get("/api/models")
    def list_models() -> dict[str, list[str]]:
        """Model ids by part type, for the inspector's model dropdown, under `yours` the ids
        the user added (the dropdown lists them first, 9c), and under `zeners` the diodes
        that are zeners (a diode set to one is named Z), under `smd` the surface-mount ones
        (a transistor of one is offered a TO-92 adapter, D-392)."""
        by_type = {t: models.ids(t) for t in get_args(ModelType)}
        return by_type | {
            "yours": [i for i in models.ids() if models.get(i).yours],
            "zeners": [i for i in models.ids("diode") if models.get(i).zener],
            "smd": [i for i in models.ids() if surface_mount(models.get(i))],
        }

    @app.get("/api/models/catalogue")
    def model_catalogue() -> list[dict[str, Any]]:
        """Every model the app knows, by type then id, with its datasheet link and caveats
        (Tools → Parts and datasheets, 9c: `Model.catalogue_entry`)."""
        entries = [catalogue_entry(models.get(i)) for i in models.ids()]
        return sorted(entries, key=lambda e: (e["type"], e["id"]))

    def catalogue_entry(model: Model) -> dict[str, Any]:
        """A model's parts-list entry (`Model.catalogue_entry`), with whether it has
        characteristics and, for a model you added, its quick check's readings."""
        return model.catalogue_entry() | {
            "characteristics": has_characteristics(model),
            "readings": added_readings(model) if model.yours else [],
        }

    @app.get("/api/models/{mid}/characteristics")
    def model_characteristics(mid: str, compare: str | None = None) -> dict[str, Any]:
        """A model's characteristics (`solum.model_characteristics`): its figures, simulated
        through the cached engine, with `compare`'s drawn over them; `compare` left out is
        an added model's stock twin (`stock_twin`), and empty is none. `choices`: what it
        can be compared with."""
        runner = require_sim()
        if mid not in models:
            raise HTTPException(404, f"There's no model called {mid!r}.")
        model = models.get(mid)
        if not has_characteristics(model):
            raise HTTPException(422, f"{mid} has no characteristics to draw: a {model.info.type}'s "
                                     "readings are in its part view.")  # fmt: skip
        other = stock_twin(model, models, added_socket(model)) if compare is None else compare
        if other and other not in models:
            raise HTTPException(404, f"There's no model called {other!r} to compare with.")
        try:
            figures = characteristics(runner, model, models.get(other) if other else None)
        except NoCharacteristics as err:
            raise HTTPException(422, str(err)) from err
        return {"model": mid, "compare": other or None, "datasheet": model.info.datasheet,
                "description": model.info.description, "choices": compare_choices(model, models),
                "figures": figures_json(figures)}  # fmt: skip

    def added_model(mid: str) -> Model:
        """An added model by id; a stock one or an unknown id refused."""
        if mid not in models:
            raise HTTPException(404, f"There's no model called {mid!r}.")
        model = models.get(mid)
        if not model.yours:
            raise HTTPException(422, f"{mid} comes with the app, so it can't be deleted.")
        return model

    def stand_ins(model: Model) -> list[str]:
        """What can take an added model's place (`ModelLibrary.stand_ins`), its stock twin
        first."""
        found = models.stand_ins(model.id)
        twin = stock_twin(model, models, added_socket(model))
        return sorted(found, key=lambda i: i != twin)

    @app.get("/api/models/{mid}/uses")
    def model_uses(mid: str) -> dict[str, Any]:
        """Before an added model is deleted (D-506): the saved circuits and blocks naming it
        (each with its version and whether it's final) and what could take its place."""
        model = added_model(mid)
        return {"model": mid, "circuits": [asdict(e) for e in store.using(mid)],
                "blocks": [asdict(e) for e in library.user.using(mid)],
                "stand_ins": stand_ins(model)}  # fmt: skip

    @app.post("/api/models/{mid}/delete")
    def model_delete(mid: str, req: ModelDeleteRequest) -> dict[str, Any]:
        """Delete an added model for good (D-506): the ticked circuits and blocks are first
        saved with `stand_in` in its place (ordinary saves); everything is checked before
        anything is written, so a refusal changes nothing."""
        model = added_model(mid)
        chosen = [(store, cid) for cid in req.circuits] + [(library.user, b) for b in req.blocks]
        if chosen and req.stand_in not in stand_ins(model):
            raise HTTPException(422, f"Choose a model that can take {mid}'s place.")
        for own, cid in chosen:
            c = own.load(cid)
            if mid not in part_models(c):
                raise HTTPException(422, f"{c.name} {c.version} doesn't use {mid}.")
            if c.final:
                raise HTTPException(422, f"{c.name} {c.version} is a final version, so it's "
                                         "read-only: unlock it in Properties first.")  # fmt: skip
        saved = [saved_view(own.replace_model(cid, mid, str(req.stand_in)), own)
                 for own, cid in chosen]  # fmt: skip
        delete_model(model, settings.data_dir)
        models.remove(mid)
        return {"deleted": mid, "saved": saved}

    @app.get("/api/models/same-part")
    def model_same_part(name: str = "") -> dict[str, str | None]:
        """Our own model of the part a missing model `name` is a version of (`same_part`
        over the stock models), or null: where its Use another model starts (D-508)."""
        stock = [i for i in models.ids() if not models.get(i).yours]
        return {"model": same_part(name, stock)}

    @app.get("/api/models/kinds")
    def model_kinds() -> dict[str, Any]:
        """What Add a model takes (D-485, `IMPORT_KINDS`): each kind, what its file must
        hold and what's asked, and what isn't imported yet; the dialog's list."""
        kinds = [{"name": k.name, "holds": k.holds, "asked": k.asked} for k in IMPORT_KINDS]
        return {"kinds": kinds, "not_yet": NOT_YET}

    @app.get("/api/models/community")
    def community_status() -> dict[str, Any]:
        """The KiCad-Spice-Library's section (`community_models`): what it is, its size
        before the download, and what's kept after it."""
        return community_models.status(settings.cache_dir)

    @app.post("/api/models/community/download")
    def community_download(req: DownloadRequest) -> Any:
        """Fetch, unpack and index the collection's newest commit (the app's only fetch
        on the user's behalf, D-497), with its progress."""
        return progressing(req.progress, lambda step: {"downloaded": asdict(
            community_models.download(settings.cache_dir, step))})  # fmt: skip

    @app.get("/api/models/community/newer")
    def community_newer() -> dict[str, Any]:
        """Whether the collection has a newer commit than the one kept (asked, never
        automatic)."""
        return community_models.check_newer(settings.cache_dir)

    @app.delete("/api/models/community")
    def community_remove() -> dict[str, Any]:
        """Delete the download, freeing its space."""
        community_models.remove(settings.cache_dir)
        return community_models.status(settings.cache_dir)

    @app.get("/api/models/community/search")
    def community_search(q: str = "", kind: str = "") -> dict[str, Any]:
        """The kept collection's cards by name, grouped by part and ranked, a part we have
        named (D-498), a card already added named as what (D-507)."""
        stock = [i for i in models.ids() if not models.get(i).yours]
        mine = [m for m in map(models.get, models.ids()) if m.yours]
        added = {(found[1], m.info.source.card): m.id for m in mine
                 if (found := collection_file(m.info.source.url))}  # fmt: skip
        yours = {m.id: m.info.source.card or m.id for m in mine}
        return community_models.search(settings.cache_dir, q, kind, stock, added, yours)

    @app.post("/api/models/community/compare")
    def community_compare(req: CommunityCompareRequest) -> dict[str, Any]:
        """A collection card beside our model of the part, before it's imported: our
        record's datasheet figures measured on it, and the Characteristics with theirs over
        ours (`model_compare`, D-499)."""
        require_sim()
        if req.ours not in models or models.get(req.ours).yours:
            raise HTTPException(404, f"There's no stock model called {req.ours!r}.")
        text, _commit = community_models.card_file(settings.cache_dir, req.collection)
        theirs = suggested_id(req.card, models, community_models.TAIL)
        try:
            found = compare_apart(text, req.card, theirs, req.ours, models,
                                  settings.ngspice_library)  # fmt: skip
        except ModelError as err:
            raise ModelError(f"{err} (In the {community_models.NAME}'s "
                             f"{req.collection}.)") from err  # fmt: skip
        return asdict(found)

    @app.post("/api/models/import")
    def import_model(req: ModelImportRequest) -> dict[str, Any]:
        """The cards in an uploaded file (a `.subckt` with its nodes and guesses, D-441); or,
        for one of them, its quick check, and with `save` it joins the user's models
        (`DATA_DIR/models`) and this library. A card from the community collection
        (`collection`) is read from the download, named `<card>-kicad` and keeps where it
        came from; its failures name its file (D-498). A file's card already added from a file of
        that name names the model it became (`added`, D-507)."""
        if not req.collection:
            return _imported(req, req.text, req.filename)
        text, commit = community_models.card_file(settings.cache_dir, req.collection)
        source = community_models.record_source(req.collection, req.card, commit)
        try:
            return _imported(req, text, community_models.NAME, community_models.TAIL, source)
        except ModelError as err:
            raise ModelError(f"{err} (In the {community_models.NAME}'s "
                             f"{req.collection}.)") from err  # fmt: skip

    def _imported(
        req: ModelImportRequest, text: str, filename: str, tail: str = "",
        source: Source | None = None,
    ) -> dict[str, Any]:  # fmt: skip
        if not req.card:
            found = cards_in(text)
            mine = {(m.info.source.url, m.info.source.card): m.id
                    for m in map(models.get, models.ids()) if m.yours}  # fmt: skip
            return {"cards": [{"name": f.name, "spice_type": f.spice_type,
                               "part_types": list(f.part_types), "nodes": list(f.nodes),
                               "comment": f.comment, "polarity": f.polarity,
                               "package": f.package, "package_said": f.package_said,
                               "guesses": {k: list(v) for k, v in (f.guesses or {}).items()},
                               "point": list(f.point), "socket": f.socket,
                               "suggested": suggested_id(f.name, models, tail),
                               "added": mine.get((filename, f.name))}
                              for f in found],
                    "triode": {"sockets": TRIODE_SOCKETS, "ratings": TRIODE_RATINGS,
                               "caveat": TRIODE_CAVEAT}}  # fmt: skip
        require_sim()
        added = check_apart(text, req.card, req.part_type, req.id or req.card,
                            filename, models, req.pins, req.channels,
                            settings.ngspice_library, polarity=req.polarity,
                            package=req.package,
                            tube=TubeSpec(req.socket, req.ratings, tuple(req.points))
                            if req.part_type == "triode" else None)  # fmt: skip
        added = replace(added, model=with_datasheet(added.model, req.datasheet))
        if source is not None:  # where a community card came from, in place of a file's name
            info = added.model.info.model_copy(update={"source": source})
            added = replace(added, model=replace(added.model, info=info))
        if req.save:
            save_model(added.model, settings.data_dir)
            models.add(added.model)
        return {"model": catalogue_entry(added.model), "checks": added.checks,
                "fixes": added.fixes, "saved": req.save}  # fmt: skip

    @app.get("/api/models/jfets")
    def jfet_specs() -> dict[str, dict[str, Any]]:
        """Each level-1 JFET model's Idss and Vp, where a JFET form's measured values start,
        and the datasheet's range for each (`range`, where the record has one)."""
        return _specs("jfet", lambda m: m.jfet_spec(), ("idss", "vp"))

    @app.get("/api/models/bjts")
    def bjt_specs() -> dict[str, dict[str, Any]]:
        """Each transistor model card's gain and leakage, where a transistor form's measured
        ones start (D-130), and the datasheet's hFE range (`range`, where it has one)."""
        return _specs("bjt", lambda m: m.bjt_spec(), ("hfe",))

    @app.get("/api/models/chips")
    def chip_specs() -> dict[str, dict[str, Any]]:
        """Each chip model's chip (D-140, D-180: op-amps, inverters, OTAs): its type, how
        many units, the pins it simulates and its datasheet pin numbers, for their forms."""
        return {
            i: spec for kind in CHIP_TYPES for i in models.ids(kind)
            if (spec := models.get(i).chip_spec())
        }  # fmt: skip

    def _specs(
        kind: ModelType,
        spec: Callable[[Model], dict[str, float | bool] | None],
        ranged: tuple[Quantity, ...],
    ) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for i in models.ids(kind):
            own = spec(models.get(i))
            if own is not None:
                found = {q: models.get(i).datasheet_range(q) for q in ranged}
                out[i] = {**own, "range": {q: r for q, r in found.items() if r is not None}}
        return out

    @app.get("/api/guides/capacitors")
    def capacitors() -> dict[str, Any]:
        """Help → Choosing capacitors and the inspector's kind hints (D-095)."""
        return capacitor_guide(settings.library_dir).model_dump()

    @app.get("/api/guides/led-resistors")
    def led_resistors() -> dict[str, Any]:
        """Help → LED resistors: the current each resistor gives each LED colour (D-421)."""
        return led_chart(models)

    @app.get("/api/guides/pot-tapers")
    def pot_tapers() -> dict[str, Any]:
        """Help → Pot tapers: the curves of its two charts, from the pot model (D-422)."""
        return pot_taper_chart()

    @app.get("/api/guides/loading")
    def loading() -> dict[str, Any]:
        """Help → Loading: its tables and curves, through the simulator (D-424)."""
        return loading_guide(require_sim(), settings.library_dir)

    @app.get("/api/guides/pickups")
    def pickups() -> dict[str, Any]:
        """The guitar input's pickup choices, measured (D-096)."""
        return pickup_guide(settings.library_dir).model_dump()

    @app.post("/api/pickup")
    def pickup(req: PickupRequest) -> dict[str, Any]:
        """The guitar form's five pickup boxes as typed so far (D-363): which three are
        set, the other two worked out (`shown`), a box that can't complete it (`dimmed`),
        the line under them, and, once complete, R, L and C as the file keeps them."""
        form = pickup_form(req.typed)
        stored = form.stored() if form.values else None
        return {"set": form.set, "shown": form.shown, "dimmed": form.dimmed,
                "line": form.line, "dropped": form.dropped, "stored": stored}  # fmt: skip

    @app.get("/api/guides/inductors")
    def inductors() -> dict[str, Any]:
        """The inductor form's presets: measured wah inductors (D-173)."""
        return inductor_guide(settings.library_dir).model_dump(exclude_none=True)

    @app.get("/api/guides/batteries")
    def batteries() -> dict[str, Any]:
        """The battery's states as it drains, from its datasheet (D-143)."""
        return battery_guide(settings.library_dir).model_dump()

    @app.get("/api/switches")
    def switch_types() -> list[dict[str, object]]:
        """Every switch type: the switch form's picker and each pole's lugs (D-143)."""
        return catalogue()

    @app.get("/api/tools")
    def tool_tables() -> dict[str, Any]:
        """The colour code, the converter's quantities, and the calculators' filter kinds,
        E-series and Miller parts (D-463), for the Tools pages' pickers."""
        return {
            **tables(),
            "filters": FILTER_KINDS,
            "series": SERIES_CHOICES,
            "miller": miller_parts(models),
        }

    @app.get("/api/tools/convert")
    def convert(unit: str, value: str = "", code: str = "") -> dict[str, Any]:
        """Tools → Unit converter: a value (`22n`) or a capacitor code (`223`) in each unit."""
        try:
            if code:
                read = read_cap_code(code)
                return {**value_view(read.farads, "F"), "tolerance": read.tolerance}
            return value_view(parse_value(value), unit)
        except ValueError as err:
            raise MarkingError(str(err)) from None

    @app.get("/api/tools/resistor")
    def resistor(value: str = "", bands: str = "") -> dict[str, Any]:
        """Tools → Resistor colour code, from a value (`4k7`) or bands (`yellow,violet,red`)."""
        if bands:
            ohms, tolerance = bands_value(bands.split(","))
            return resistor_view(ohms, tolerance)
        try:
            ohms = parse_value(value)
        except ValueError as err:
            raise MarkingError(str(err)) from None
        return resistor_view(ohms)

    @app.get("/api/tools/filter")
    def rc_filter(
        kind: str,
        r: str = "",
        c: str = "",
        freq: str = "",
        r2: str = "",
        c2: str = "",
        series: str = "E12",
    ) -> dict[str, Any]:
        """Calculators → Filter (D-319, D-320): an RC high-pass or low-pass from two of `r`,
        `c` and the corner `freq` as typed, the third found; and a second pair to compare."""
        return filter_view(kind, r, c, freq, r2, c2, series)

    @app.get("/api/tools/divider")
    def divider(supply: str, r1: str, r2: str, load: str = "") -> dict[str, Any]:
        """Calculators → Voltage divider (D-320)."""
        return divider_view(supply, r1, r2, load)

    @app.get("/api/tools/combine")
    def combine(
        kind: str, values: str = "", target: str = "", series: str = "E12"
    ) -> dict[str, Any]:
        """Calculators → Parallel and series (D-320)."""
        return combine_view(kind, values, target, series)

    @app.get("/api/tools/db")
    def decibels(db: str = "", times: str = "", volts: str = "") -> dict[str, Any]:
        """Calculators → Decibels (D-320)."""
        return db_view(db, times, volts)

    @app.get("/api/tools/ohms")
    def ohms_law(v: str = "", i: str = "", r: str = "", series: str = "E12") -> dict[str, Any]:
        """Calculators → Ohm's law (D-421)."""
        return ohms_view(v, i, r, series)

    @app.get("/api/tools/miller")
    def miller(
        gain: str = "", across: str = "", common: str = "", source: str = ""
    ) -> dict[str, Any]:
        """Calculators → Miller capacitance (D-463)."""
        return miller_view(gain, across, common, source)

    @app.get("/api/tools/pot-swap")
    def pot_swap_tool(pot: str = "", wanted: str = "") -> dict[str, Any]:
        """Help → Pot tapers: the resistor that makes a pot act as a smaller one (D-422)."""
        return pot_swap_view(pot, wanted)

    @app.post("/api/view")
    def view(req: CircuitRequest) -> dict[str, Any]:
        """The circuit view of an edited circuit (the editor posts after every edit)."""
        return view_of(parse_circuit(req.circuit))

    @app.get("/api/circuits")
    def list_circuits(q: str = "") -> list[dict[str, Any]]:
        return [asdict(e) for e in store.entries(q)]

    @app.get("/api/blank")
    def blank() -> dict[str, Any]:
        """The start page: an unsaved sheet with a guitar input and an amp output."""
        return view_of(blank_circuit("Untitled"))

    @app.get("/api/circuits/{cid}")
    def open_circuit(cid: str) -> dict[str, Any]:
        return file_view(store.load(known(cid)), "circuit", "user")

    @app.post("/api/circuits")
    def create_circuit(req: CreateRequest) -> dict[str, Any]:
        """Save as a new circuit (new id from the name): a copy of `circuit` (also how a
        starter is copied), or a blank one."""
        source = parse_circuit(req.circuit) if req.circuit else blank_circuit(req.name or "")
        created = store.create(source, req.name)
        return file_view(created, "circuit", "user")

    @app.put("/api/circuits/{cid}")
    def save_circuit(cid: str, req: CircuitRequest) -> dict[str, Any]:
        circuit = parse_circuit({**req.circuit, "id": store.resolve(cid) or cid})
        if circuit.starter:
            raise HTTPException(422, "Starters are read-only. Save this as a new circuit.")
        known(cid)
        return saved_view(store.save(circuit), store)

    @app.patch("/api/circuits/{cid}")
    def circuit_info(cid: str, req: InfoRequest) -> dict[str, Any]:
        """Rename (the file follows), describe, tag, lock or unlock a saved circuit."""
        return file_view(store.update_info(cid, **req.model_dump()), "circuit", "user")

    @app.post("/api/circuits/{cid}/major")
    def circuit_major(cid: str) -> dict[str, Any]:
        """Mark the current version final and carry on at the next major (D-076)."""
        current, final = store.new_major(cid)
        return {**file_view(current, "circuit", "user"), "final_copy": saved_view(final, store)}

    @app.delete("/api/circuits/{cid}")
    def delete_circuit(cid: str) -> dict[str, Any]:
        found = store.resolve(known(cid)) or cid
        store.delete(found)
        return {"deleted": found}

    @app.get("/api/blocks")
    def list_blocks(q: str = "") -> list[dict[str, Any]]:
        """Blocks to insert: My Blocks first, then core."""
        return [asdict(e) for e in library.entries(q)]

    @app.get("/api/blocks/{bid}")
    def open_block(bid: str, layer: Layer | None = None) -> dict[str, Any]:
        """A block's view (its circuit is what gets pasted), with its layer and version."""
        block, found = library.get(bid, layer)
        return file_view(block, "block", found)

    @app.post("/api/blocks")
    def create_block(req: BlockRequest) -> dict[str, Any]:
        """Save a circuit (or a selection from one) as a new block in My Blocks."""
        return file_view(library.create(parse_circuit(req.circuit), req.name), "block", "user")

    @app.put("/api/blocks/{bid}")
    def save_block(bid: str, req: CircuitRequest) -> dict[str, Any]:
        saved = library.save(parse_circuit({**req.circuit, "id": library.user.resolve(bid) or bid}))
        return saved_view(saved, library.user)

    @app.patch("/api/blocks/{bid}")
    def block_info(bid: str, req: InfoRequest) -> dict[str, Any]:
        """Rename (the file follows), describe, tag, lock or unlock one of My blocks."""
        library.get(bid, "user")  # core blocks never change
        return file_view(library.user.update_info(bid, **req.model_dump()), "block", "user")

    @app.post("/api/blocks/{bid}/major")
    def block_major(bid: str) -> dict[str, Any]:
        """Freeze the block as "<name> v<major>" (final) and carry on at the next major."""
        library.get(bid, "user")
        current, final = library.user.new_major(bid)
        final_copy = saved_view(final, library.user)
        return {**file_view(current, "block", "user"), "final_copy": final_copy}

    @app.delete("/api/blocks/{bid}")
    def delete_block(bid: str) -> dict[str, Any]:
        library.delete(bid)
        return {"deleted": bid}

    @app.post("/api/live")
    def live(req: LiveRequest) -> dict[str, Any]:
        """The linear system and slider steps for a live curve while a control moves."""
        circuit = parse_circuit(req.circuit)
        controls = [(c.ref, c.field) for c in req.controls]
        try:
            runner = simulator(circuit)
        except CantSimulate:
            # half drawn: no curve yet, but a slider still changes the value (D-164)
            return live_view(require_sim(), circuit, req.nets, controls, req.steps, simulate=False)
        return live_view(runner, circuit, req.nets, controls, req.steps, req.nudge)

    @app.post("/api/curve")
    def curve(req: CurveRequest) -> dict[str, Any]:
        """A live curve's features and readings, so they follow a slider (D-097)."""
        freq, (h,) = curves_from_db(req.freq, req.db)
        return {"features": features(freq, h), "readings": readings(freq, h)}

    @app.post("/api/influence")
    def part_influence(req: InfluenceRequest) -> dict[str, Any]:
        """Which nudged parts move the curve most, and what they move (D-097)."""
        refs = list(req.nudged)
        freq, (base, *nudged) = curves_from_db(req.freq, req.base, *req.nudged.values())
        nudged_by = dict(zip(refs, nudged, strict=True))
        return influence(freq, base, nudged_by, req.nudge, req.at, req.avoid)

    @app.post("/api/knobs")
    def knobs(req: KnobsRequest) -> dict[str, Any]:
        """Where each knob acts on the curve at a net, through ngspice (Phase 8b)."""
        return knob_ranges(*runnable(req.circuit), req.net)

    @app.post("/api/stages")
    def stages(req: StagesRequest) -> Any:
        """The Bias & headroom pane: each stage's bias and, at every pick level, how close
        each stage and clipper is to clipping, at one of the test tones (Phase 8c,
        D-106, D-122)."""
        check_tone(req.tone)
        s, circuit = runnable(req.circuit)
        return progressing(req.progress, lambda step: stages_view(s, circuit, req.tone, step))

    @app.put("/api/settle-limit")
    def settle_limit(req: SettleLimitRequest) -> dict[str, float]:
        """The longest settling wait searched, until the app restarts: Bias & headroom's
        "Wait up to 10 s" for a circuit that didn't resolve in 2 s (D-122)."""
        if req.seconds not in SETTLE_LIMITS:
            raise HTTPException(
                422, f"The wait must be {' or '.join(f'{x:g} s' for x in SETTLE_LIMITS)}."
            )
        require_sim().settle_limit = req.seconds
        return {"seconds": req.seconds}

    @app.post("/api/stages/level")
    def stages_level(req: LevelRequest) -> dict[str, Any]:
        """Each stage's peak with the guitar at one level: a point of the pane's level
        in -> out curve, which the page asks for a dozen times (Phase 8c)."""
        if not 0 < req.amplitude <= MAX_AMPLITUDE:
            raise HTTPException(422, f"Pick an input level above 0 V, up to {MAX_AMPLITUDE:g} V.")
        check_tone(req.tone)
        return stage_levels(*runnable(req.circuit), req.amplitude, req.tone)

    @app.post("/api/trimmer/reach")
    def trimmer_reach(req: ReachRequest) -> dict[str, Any]:
        """The volts a targeted trimmer can hold its node at, turned end to end, and
        whether its target is among them: its form checks a new target so (D-127)."""
        s, circuit = runnable(req.circuit)
        reach = s.target_reach(circuit, req.ref)
        return {"ref": reach.ref, "node": reach.node, "low": reach.low, "high": reach.high,
                "text": reach.text, "holds": reach.reached}  # fmt: skip

    @app.post("/api/stages/waves")
    def stages_waves(req: WavesRequest) -> dict[str, Any]:
        """A block's waveform at the three picks, for its card (D-127): the pane's own
        transients, from the cache once it has measured the tone."""
        check_tone(req.tone)
        return stage_waves(*runnable(req.circuit), req.net, req.tone)

    @app.post("/api/stages/bias")
    def stages_bias(req: BiasRequest) -> Any:
        """What moves one stage's bias to the middle (Centre, D-119) or to a target (Bias
        to…, D-123): a trimmer's turn or target, or a resistor value, each with where it
        then sits and what else changes."""
        if req.target is not None and not 0 <= req.target <= 1:
            raise HTTPException(422, "Pick a place from the bottom (0) to the top (1) of its room.")
        s, circuit = runnable(req.circuit)
        return searched(
            "bias", req, s, lambda step: bias_options(s, circuit, req.ref, req.target, step)
        )

    @app.post("/api/stages/reach")
    def stages_reach(req: FixRequest) -> dict[str, Any]:
        """How far Bias to… can move one stage's bias (D-123): the part of its bias bar
        any one part next to it reaches."""
        return bias_reach(*runnable(req.circuit), req.ref)

    @app.post("/api/stages/gain")
    def stages_gain(req: FixRequest) -> Any:
        """The parts that move one stage's own gain most, a slider of values for each
        resistor and pot, with what clips first at each (D-123, D-125)."""
        s, circuit = runnable(req.circuit)
        return searched(
            "gain", req, s, lambda step: gain_options(s, circuit, req.ref, progress=step)
        )

    @app.post("/api/stages/clipper")
    def stages_clipper(req: ClipperRequest) -> Any:
        """Diodes to swap into one clipper, and the arrangements the browser placed (two
        in series, 2 + 1, a resistor), each measured at a hard pick (D-118, D-123, D-124)."""
        s, circuit = runnable(req.circuit)
        arranged = [
            Arranged(
                a.key,
                parse_circuit(a.circuit),
                tuple(a.series),
                parse_circuit(a.room) if a.room else None,
            )
            for a in req.arranged
        ]
        return searched(
            "clipper",
            req,
            s,
            lambda step: clipper_options(s, circuit, req.ref, progress=step, arranged=arranged),
        )

    @app.post("/api/sweep")
    def sweep(req: SweepRequest) -> dict[str, Any]:
        s, circuit = runnable(req.circuit)
        return sweep_view(s, circuit, req.ref, req.field, req.values, req.nodes, req.level)

    @app.post("/api/run")
    def run(req: RunRequest) -> dict[str, Any]:
        return run_view(*runnable(req.circuit), req.nodes, req.level, req.curves, battery_ah)

    @app.post("/api/impedance")
    def impedance(req: CircuitRequest) -> dict[str, Any]:
        """The View → Impedance overlay (D-127): Zin at the guitar, Zout at the amp."""
        return impedance_view(*runnable(req.circuit))

    @app.post("/api/type")
    def pedal_type(req: CircuitRequest) -> dict[str, Any]:
        """The type the circuit measures as (D-530), null when it can't be told. A guess
        to keep or change: nothing is written, and a circuit that won't run has none."""
        if sim is None:
            return {"type": None}
        try:
            return {"type": detect_type(sim, parse_circuit(req.circuit))}
        except (*USER_ERRORS, SimError):
            return {"type": None}

    @app.post("/api/problems")
    def problems(req: BoardRequest) -> dict[str, Any]:
        """Every problem in the circuit (SPEC §4): the drawing, then the operating point
        (`checked_op` says whether it ran) or the failed run explained; the board's rows
        for the board showing (`showing`, D-478)."""
        circuit = parse_circuit(req.circuit)
        found, checked = checker.check(circuit, sim, req.showing)
        return {"problems": [asdict(p) for p in found], "checked_op": checked,
                "ratings": ratings_to_fill(circuit, checked)}  # fmt: skip

    @app.post("/api/stripboard")
    def stripboard(req: BoardRequest) -> dict[str, Any]:
        """The Board view's progress check (D-368) of the open circuit's board (none yet:
        an empty one): what's left to place, each net, each leg, what's wrong now; with
        each board part's footprint to draw it by (`footprints`), each off-board part's
        drawing (`items[]`: its `shape`, `size` in holes and each lug's `places`, D-375,
        D-384), the size an empty board starts
        at (`start_size`, D-372), and the guidance (`guidance`: marked holes, ratsnest,
        suggested cuts and links, what to place next, D-377)."""
        circuit = parse_circuit(req.circuit)
        board = circuit.board(req.showing)
        layout = board.layout() if board else Layout(0, 0, ())
        table = footprint_table(settings.library_dir)
        found = progress(layout, circuit, models, table)
        parts = board_parts(circuit, models, table)[0]
        shown = circuit.shown_name(req.showing)
        elsewhere = [b.name for b in circuit.boards if b.name != shown and b.layout
                     and gone_parts(b.layout.layout(), circuit, models, table)]  # fmt: skip
        return {**asdict(found), "nets_done": found.nets_done, "gone_elsewhere": elsewhere,
                "footprints": drawing_data(parts, circuit),
                "start_size": list(start_size(parts)),
                "guidance": asdict(guidance(layout, circuit, models, table))}  # fmt: skip

    @app.post("/api/stripboard/size")
    def stripboard_size(req: BoardSizeRequest) -> dict[str, Any]:
        """The open circuit's board with a line inserted or taken out, or trimmed (D-372):
        its new plain form, for the page to apply as an edit; a change that can't be made
        is a 422 saying why."""
        circuit = parse_circuit(req.circuit)
        kept = circuit.board(req.showing)
        if kept is None:
            raise HTTPException(
                422, "Place something on the board first: an empty board has no size yet."
            )
        layout = kept.layout()
        parts = board_parts(circuit, models, footprint_table(settings.library_dir))[0]
        try:
            if req.change == "trim":
                changed = trim(layout, parts)
            elif req.change == "insert":
                changed = insert_line(layout, parts, req.axis, req.at)
            else:
                changed = remove_line(layout, parts, req.axis, req.at)
        except SizeError as err:
            raise HTTPException(422, str(err)) from None
        return {"stripboard": layout_data(kept_dismissals(changed, parts))}

    @app.post("/api/stripboard/edit")
    def stripboard_edit(req: BoardEditRequest) -> dict[str, Any]:
        """The open circuit's board with one hand edit made (D-374): its new plain form and
        `shift` (how far its holes moved as the board grew or shrank at the top or left),
        for the page to apply as an edit. One that can't be made is a 422 saying why; with
        `shorts` off, so is one that joins two nets the circuit keeps apart."""
        circuit = parse_circuit(req.circuit)
        table = footprint_table(settings.library_dir)
        parts = board_parts(circuit, models, table)[0]
        kept = circuit.board(req.showing)
        layout = kept.layout() if kept else Layout(*start_size(parts), ())
        wired = {e for w in layout.wires for e in (w.lug, w.to) if e}
        found_items = off_board_items(circuit, connect(circuit), parts, models, wired)
        layout = without_spare_wires(layout, found_items, circuit)
        items = {i.ref: tuple(lug.end for lug in i.lugs) for i in found_items}
        if req.kind == "suggested":
            found = guidance(layout, circuit, models, table)
            suggested = [BoardEdit("cut", holes=(h,)) for h in found.cuts]
            suggested += [BoardEdit("link", holes=pair) for pair in found.links]
            if kept is None or not suggested:
                raise HTTPException(422, "Nothing to suggest: no strip carries two nets "
                                         "and no link would join a net's pieces.")  # fmt: skip
            try:
                for one in suggested:
                    layout = edit_layout(layout, one, parts, started=True, grow=False,
                                         items=items).layout  # fmt: skip
            except EditError as err:
                raise HTTPException(422, str(err)) from None
            return {"stripboard": layout_data(layout), "shift": [0, 0]}
        try:
            note = note_from_data(req.note) if req.note is not None else None
        except BoardError as err:
            raise HTTPException(422, str(err)) from None
        edit = BoardEdit(req.kind, req.ref, tuple(req.legs.items()), req.standing, req.body,
                         tuple(req.holes), req.to, req.index, tuple(req.runs), note,
                         req.reason)  # fmt: skip
        if req.kind == "where" and req.ref in {p.ref for p in circuit.parts}:
            onto = (req.to or movable_where(circuit).get(req.ref)) == "board"
            why = move_problem(circuit.part(req.ref), onto, models, table)
            if why:
                raise HTTPException(422, why)
        try:
            edited = edit_layout(layout, edit, parts, started=kept is not None, grow=req.grow,
                                 items=items, known=board_refs(circuit),
                                 usual=movable_where(circuit))  # fmt: skip
        except EditError as err:
            raise HTTPException(422, str(err)) from None
        if not req.shorts:
            was = shorts(layout, circuit, models, table)
            new = [words for pair, words in shorts(edited.layout, circuit, models, table).items()
                   if pair not in was]  # fmt: skip
            if new:
                raise HTTPException(422, f"{new[0]} Shorts are off in Settings.")
        return {"stripboard": layout_data(edited.layout), "shift": list(edited.shift)}

    @app.post("/api/stripboard/wire")
    def stripboard_wire(req: BoardRequest) -> dict[str, Any]:
        """*Wire it for me* (D-375): the open circuit's board with its off-board parts put
        beside it and every lug still to wire wired; nothing to do is a 422 saying why."""
        circuit = parse_circuit(req.circuit)
        table = footprint_table(settings.library_dir)
        kept = circuit.board(req.showing)
        if kept is None:
            raise HTTPException(422, "Place the parts on the board first: then their wires.")
        try:
            wired = wire_for_me(kept.layout(), circuit, models, table)
        except WiringError as err:
            raise HTTPException(422, str(err)) from None
        return {"stripboard": layout_data(wired)}

    def board_line(layout: Layout) -> dict[str, Any]:
        """A board as a *Lay it out for me* line: its figures and its plain form."""
        return {"columns": layout.columns, "strips": layout.strips, "cuts": len(layout.cuts),
                "links": len(layout.links), "stripboard": layout_data(layout)}  # fmt: skip

    def compact_problem(circuit: Circuit, showing: str | None, stand_up: StandUp | None = None
                        ) -> tuple[Any, Layout | None]:  # fmt: skip
        """The search's reading of the circuit (its starting board, D-399) and the board
        it keeps the choices of (`stand_up` replacing its own, D-403), with its DC for high
        voltage to be kept apart (D-450); a circuit with nothing for a board is a 422
        saying why."""
        table = footprint_table(settings.library_dir)
        kept = circuit.board(showing)
        layout = kept.layout() if kept else None
        if stand_up in STAND_UP:
            layout = replace(layout or Layout(0, 0, ()), stand_up=stand_up)
        try:
            return compact_reading(layout, circuit, models, table, volts=dc_of(circuit)), layout
        except StartError as err:
            raise HTTPException(422, str(err)) from None

    def built_result(circuit: Circuit, built: Any, stopped: bool) -> dict[str, Any]:
        parts = board_parts(circuit, models, footprint_table(settings.library_dir))[0]
        board = kept_dismissals(built.layout, parts)
        return {**board_line(board), "fell_back": built.fell_back, "stopped": stopped,
                "note": compact_job.FELL_BACK if built.fell_back else ""}  # fmt: skip

    @app.post("/api/stripboard/compact")
    def stripboard_compact(req: BoardCompactRequest) -> Any:
        """*Lay it out for me* (D-399, P8 R3): the whole board laid out afresh and made as
        small as the search can, wired and checked. With `progress`, JSON lines: `{"base"}`
        (the starting board), `{"done", "of", "best"?}` (`best` when it improved: the
        board not yet wired), then `{"result"}` or `{"message"}`; the workers stop when the
        page goes away (Stop, Cancel)."""
        circuit = parse_circuit(req.circuit)
        table = footprint_table(settings.library_dir)
        stop = threading.Event()

        def work(put: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
            pb, layout = compact_problem(circuit, req.showing, req.stand_up)
            put({"base": board_line(pb.base)})

            def report(done: int, of: int, best: Any) -> None:
                line: dict[str, Any] = {"done": done, "of": of}
                if best is not None:
                    line["best"] = board_line(board_of(pb, best))
                put(line)

            got = compact_job.run(pb, layout, circuit, req.attempt,
                                  settings, report, stop)  # fmt: skip
            return built_result(circuit, finish(pb, got.best, models, table), got.stopped)

        if not req.progress:
            return work(lambda _line: None)
        return streamed(work, stop)

    @app.post("/api/stripboard/compact/finish")
    def stripboard_compact_finish(req: BoardFinishRequest) -> dict[str, Any]:
        """*Stop and keep the best* (D-399): the best board so far wired and checked; the
        base when it doesn't pass or is no better."""
        circuit = parse_circuit(req.circuit)
        pb, _ = compact_problem(circuit, req.showing, req.stand_up)
        try:
            board = layout_from_data(req.board)
        except BoardError as err:
            raise HTTPException(422, str(err)) from None
        table = footprint_table(settings.library_dir)
        return built_result(circuit, finish_layout(pb, board, models, table), True)

    @app.post("/api/stripboard/compact/estimate")
    def stripboard_compact_estimate(req: BoardRequest) -> dict[str, Any]:
        """How long *Lay it out for me* takes on this circuit on this machine, in seconds
        (D-399): half a second of real steps timed and scaled; its board parts and how
        many count as large (P8 R3)."""
        circuit = parse_circuit(req.circuit)
        kept = circuit.board(req.showing)
        try:
            found = compact_job.estimate(kept.layout() if kept else None, circuit, models,
                                         footprint_table(settings.library_dir),
                                         dc_of(circuit))  # fmt: skip
        except StartError as err:
            raise HTTPException(422, str(err)) from None
        return asdict(found)

    @app.post("/api/part")
    def part(req: PartRequest) -> dict[str, Any]:
        circuit = parse_circuit(req.circuit)
        if req.ref not in {p.ref for p in circuit.parts}:
            raise HTTPException(404, f"There's no part {req.ref} in this circuit.")
        return part_view(simulator(circuit), circuit, req.ref, req.level, pickup_names)

    @app.get("/api/audio")
    def list_audio() -> dict[str, list[dict[str, Any]]]:
        """Clips, amp captures and cab IRs: the user's uploads, then the built-in ones."""
        return {kind: [asdict(e) for e in audio.entries(kind)] for kind in KINDS}

    @app.post("/api/audio/{kind}")
    async def upload_audio(kind: Kind, name: str, request: Request) -> dict[str, Any]:
        """Upload a clip (WAV), an amp capture (.nam) or a cab IR (WAV): the file is the
        request body, `name` its file name (no multipart, so no extra dependency)."""
        return asdict(audio.add(kind, name, await request.body()))

    @app.delete("/api/audio/{kind}/{asset_id}")
    def delete_audio(kind: Kind, asset_id: str) -> dict[str, Any]:
        audio.delete(kind, asset_id)
        return {"deleted": asset_id}

    def render_inputs(req: RenderRequest) -> Inputs:
        def read(kind: Kind, ref: AssetRef | None) -> bytes | None:
            return audio.read(kind, ref.id, ref.layer) if ref else None

        clip = read("clips", req.clip)
        assert clip is not None
        return Inputs(clip, read("captures", req.capture), read("irs", req.ir), req.level,
                      req.input_db, req.pump_ripple)  # fmt: skip

    def start_render(
        circuit: Circuit | None, inputs: Inputs, label: str, cached_only: bool = False
    ) -> dict[str, Any] | None:
        refuse_unplugged(circuit)
        runner = simulator(circuit) if circuit is not None else require_sim()
        key = render_key(runner, circuit, inputs, settings.cache_dir)
        data = circuit_to_dict(circuit) if circuit else None
        job = jobs.submit(key, label, data, inputs, cached_only)
        return job.view() if job else None

    @app.post("/api/render")
    def start(req: RenderRequest) -> dict[str, Any] | None:
        """Start a render job (or answer at once from the cache): poll `/api/render/{id}`,
        then fetch `/api/render/audio/{key}.wav`. With `cached_only`, null unless it's
        already rendered (or rendering), and null rather than an error."""
        try:
            circuit = parse_circuit(req.circuit) if req.circuit is not None else None
            return start_render(circuit, render_inputs(req), "pedal" if circuit else "dry",
                                req.cached_only)  # fmt: skip
        except LOOKUP_MISSES:
            if req.cached_only:
                return None
            raise

    @app.post("/api/render/sweep")
    def start_sweep(req: RenderSweepRequest) -> list[dict[str, Any] | None]:
        """One render job per rotation of the pot `ref`; they run side by side. With
        `cached_only`, null for each position not already rendered, never an error."""
        try:
            return sweep_jobs(req)
        except LOOKUP_MISSES:
            if req.cached_only:
                return [None] * len(req.rotations)
            raise

    def swept(data: dict[str, Any] | None, ref: str, rotations: list[float]) -> Circuit:
        """The circuit a sweep turns `ref` in, or a plain error: a pot or trimmer, and
        not a trimmer its bias target sets (every position would sound the same)."""
        if data is None:
            raise HTTPException(422, "A render sweep needs a circuit.")
        circuit = parse_circuit(data)
        if not 1 <= len(rotations) <= SWEEP_MAX:
            raise HTTPException(422, f"Pick 1 to {SWEEP_MAX} positions.")
        try:
            knob = circuit.part(ref)
        except KeyError:
            raise HTTPException(404, f"There's no part {ref} in this circuit.") from None
        refuse_unplugged(circuit)
        if not turns(knob):
            raise HTTPException(422, f"{ref} isn't a pot; only pots can be swept.")
        if isinstance(knob, Trimmer) and knob.bias_target is not None:
            raise HTTPException(422, f"{ref} is set by its bias target, so turning it changes "
                                "nothing. Open it and remove the target to sweep it.")  # fmt: skip
        return circuit

    @app.post("/api/render/sweep/check")
    def check_sweep(req: SweepCheckRequest) -> list[list[dict[str, str]]]:
        """Per position, the stages saturated or cut off at DC: a take there is a broken
        bias, not a sound (the trimmer sweep marks them, D-198)."""
        circuit = swept(req.circuit, req.ref, req.rotations)
        sim = simulator(circuit)
        return [
            [asdict(s) for s in sim.saturated(circuit.with_part(req.ref, rotation=r))]
            for r in req.rotations
        ]

    def sweep_jobs(req: RenderSweepRequest) -> list[dict[str, Any] | None]:
        circuit = swept(req.circuit, req.ref, req.rotations)
        inputs = render_inputs(req)
        return [
            start_render(circuit.with_part(req.ref, rotation=r), inputs,
                         f"{req.ref} at {round(r * 100)} %", req.cached_only)
            for r in req.rotations
        ]  # fmt: skip

    @app.get("/api/render/{job_id}")
    def render_job(job_id: str) -> dict[str, Any]:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(404, "That render isn't known (the server may have restarted).")
        return job.view()

    @app.post("/api/render/{job_id}/cancel")
    def cancel_render(job_id: str) -> dict[str, Any]:
        """Stop a render (D-240): a queued one is dropped, a running one stops within a
        moment. A finished one is answered as it is."""
        job = jobs.cancel(job_id)
        if job is None:
            raise HTTPException(404, "That render isn't known (the server may have restarted).")
        return job.view()

    @app.get("/api/render/spectrum/{key}")
    def rendered_spectrum(key: str) -> Any:
        """A finished render's spectra (D-096): band centres, the pedal's output, the take
        as heard, and the guitar's own colour as a DI has it."""
        data = take(spectra_key(key) if key.isalnum() else "")
        return Response(data, media_type="application/json")

    @app.get("/api/render/audio/{key}.wav")
    def rendered(key: str, download: str | None = None) -> Response:
        """A finished render (from the cache). `download=<name>` saves it as a file."""
        keep = {"Cache-Control": "private, max-age=31536000, immutable"}
        if download:
            return attachment(take(key), "audio/wav", f"{safe_file_name(download)}.wav", **keep)
        return Response(take(key), media_type="audio/wav", headers=keep)

    @app.post("/api/render/zip")
    def zipped(req: ZipRequest) -> Response:
        """Finished takes in one zip, with `files` beside them."""
        takes = [(t.file, take(t.key, t.file)) for t in req.takes]
        name = f"{safe_file_name(req.name)}.zip"
        return attachment(zip_takes(takes, req.files), "application/zip", name)

    # ---- File → Export (9d1, D-203): from the circuit's last save ------------------------

    def saved_circuit(kind: str, cid: str) -> Circuit:
        """The file as last saved: a starter, or one of the user's circuits."""
        if kind == "starter" and cid in starters:
            return load_circuit(starters[cid])
        if kind == "circuit" and store.has(cid):
            return store.load(cid)
        raise HTTPException(
            404, "Only a saved circuit or a starter can be exported; save it first."
        )

    @app.get("/api/enclosures")
    def enclosures(columns: int | None = None, strips: int | None = None) -> dict[str, Any]:
        """The standard enclosure sizes (D-204), from the makers' drawings, and with a board
        of `columns` x `strips` holes, how it sits on each one's floor: the Board view's
        Box view (D-440). A board's size is its holes times the pitch."""
        board = None
        if columns is not None and strips is not None:
            if not (0 < columns <= 1000 and 0 < strips <= 1000):
                raise HTTPException(422, "A board is 1 to 1000 holes each way.")
            board = (columns * PITCH, strips * PITCH)
        boxes = []
        for e in ENCLOSURE_SIZES:
            row: dict[str, Any] = {"name": e.name, "outside": e.outside, "inside": e.inside,
                                   "text": e.text, "inside_text": e.inside_text,
                                   "source": e.source}  # fmt: skip
            if board is not None:
                f = enclosure_fit(e, *board)
                row["fit"] = {"fits": f.fits, "turned": f.turned, "along": f.along,
                              "across": f.across}  # fmt: skip
            boxes.append(row)
        return {"board": board, "boxes": boxes}

    @app.get("/api/export/{kind}/{cid}/check")
    def export_check(kind: str, cid: str) -> dict[str, Any]:
        """Ready to build: the build checks' problems on the last save, and whether it
        simulates (the bias sheet needs it)."""
        c = saved_circuit(kind, cid)
        ready = ready_to_build(checker, sim, c)
        return {"name": c.name, "version": str(c.version), "simulates": ready.simulates,
                "problems": [asdict(p) for p in ready.problems]}  # fmt: skip

    @app.get("/api/export/{kind}/{cid}/circuit.json")
    def export_circuit_file(kind: str, cid: str) -> Response:
        """The last save's circuit file, to keep or open elsewhere (D-334)."""
        c = saved_circuit(kind, cid)
        data = circuit_to_json(c).encode("utf-8")
        return attachment(data, "application/json", f"{c.name}.json")

    @app.get("/api/export/{kind}/{cid}/bom.csv")
    def export_bom_csv(kind: str, cid: str) -> Response:
        c = saved_circuit(kind, cid)
        lines = bom(c, models, dc_of(c))
        data = bom_csv(lines).encode("utf-8-sig")  # the mark Excel reads UTF-8 by
        return attachment(data, "text/csv; charset=utf-8", f"{c.name} parts list.csv")

    def pdf_download(page_html: str, name: str) -> Response:
        return attachment(pdf(page_html, settings.web_dir), "application/pdf", name)

    @app.get("/api/export/{kind}/{cid}/bom.pdf")
    def export_bom_pdf(kind: str, cid: str) -> Response:
        c = saved_circuit(kind, cid)
        return pdf_download(bom_page(c, bom(c, models, dc_of(c))), f"{c.name} parts list.pdf")

    @app.post("/api/export/{kind}/{cid}/schematic.pdf")
    async def export_schematic_pdf(kind: str, cid: str, request: Request) -> Response:
        """The schematic as PDF, from the SVG the browser drew of the last save (D-205)."""
        c = saved_circuit(kind, cid)
        svg = (await request.body()).decode("utf-8", "replace")
        try:
            if len(svg) > SCHEMATIC_MAX or "<svg" not in svg:
                raise ValueError("not a drawing")
            drawn = schematic_page(c, svg)
        except ValueError:
            raise HTTPException(422, "That isn't a schematic drawing; export it again.") from None
        return pdf_download(drawn, f"{c.name} schematic.pdf")

    def board_sheet(c: Circuit, drawn: BoardDrawing | None) -> BoardPage:
        """The board to build's page for the package, `stripboard.pdf` (D-386), re-checked
        against the circuit as saved, or why there's none (plain English). Raises
        ValueError for a drawing that isn't one."""
        return board_page(c, drawn, c.build, "stripboard.pdf")

    def board_page(c: Circuit, drawn: BoardDrawing | None, name: str | None, file: str,
                   what: str = "") -> BoardPage:  # fmt: skip
        """Board `name`'s page as `file` (`what`: its row in the index), or why not."""
        table = footprint_table(settings.library_dir)
        kept = packaged_board(c, models, table, name)
        if kept.layout is None:
            return BoardPage(file, None, kept.why)
        if drawn is None:
            return BoardPage(file, None, "The stripboard's drawing didn't come with the "
                                         "export: export again.")  # fmt: skip
        lists = lists_for(kept.layout, c, models, table)
        sides = Drawings(drawn.parts, drawn.bare, drawn.copper, drawn.unmirrored)
        made = stripboard_page(c, sides, lists, kept.nets, board_label(c, name or ""))
        return BoardPage(file, made, what=what)

    def other_boards(c: Circuit, drawn: list[NamedBoardDrawing]) -> list[BoardPage]:
        """*Include the other boards* (D-480): each board but the one to build, in the
        tabs' order, as `stripboard <name>.pdf`, or why it's left out (named)."""
        given = {d.name: d for d in drawn}
        pages, files = [], {"stripboard.pdf"}
        for b in c.boards:
            if b.name == c.build:
                continue
            file = f"stripboard {safe_file_name(b.name, 'board')}.pdf"
            file = file if file not in files else f"stripboard {len(files) + 1}.pdf"
            files.add(file)
            if b.layout is None:
                pages.append(BoardPage(file, None, f"Board {b.name}: nothing laid out on it, "
                                                   "so it's left out."))  # fmt: skip
                continue
            what = f"Board {b.name}, laid out too: build the one in stripboard.pdf."
            made = board_page(c, given.get(b.name), b.name, file, what)
            pages.append(made if made.page else replace(made, why=f"Board {b.name}: {made.why}"))
        return pages

    @app.post("/api/export/{kind}/{cid}/stripboard.pdf")
    def export_stripboard_pdf(kind: str, cid: str, drawn: BoardDrawing) -> Response:
        """The kept board as PDF, from the browser's drawings of the last save (D-386); a
        board that isn't kept or doesn't match the circuit is a 422 saying why."""
        c = saved_circuit(kind, cid)
        try:
            made = board_sheet(c, drawn)
        except ValueError:
            raise HTTPException(422, "That isn't a board drawing; export it again.") from None
        if made.page is None:
            raise HTTPException(422, made.why)
        return pdf_download(made.page, f"{c.name} stripboard.pdf")

    @app.get("/api/export/{kind}/{cid}/netlists.zip")
    def export_netlist_zip(kind: str, cid: str) -> Response:
        """The ngspice netlists (op, ac, tran) with models.txt and each model's .lib (D-206)."""
        c = saved_circuit(kind, cid)
        try:
            files = netlist_files(c, simulator(c))
        except RUN_ERRORS as err:
            raise HTTPException(422, f"The saved circuit {no_run(err)}") from None
        return attachment(zip_files(files), "application/zip", f"{c.name} netlists.zip")

    def netlist_files(c: Circuit, s: Simulator) -> list[OutFile]:
        """The netlists, models.txt and each model's .lib (D-206)."""
        extra = [OutFile("models.txt", models_list(c, models)), *model_files(c, models)]
        return [*export_netlists(c, s), *extra]

    def no_run(err: Exception) -> str:
        return f"doesn't simulate: {checker.message(err)}"

    def dc_of(c: Circuit) -> dict[str, float] | None:
        """The DC by net for the parts list (D-446), or None when it doesn't simulate or
        isn't powered."""
        if sim is None or powered_off(c):
            return None
        try:
            return dict(simulator(c).op(c).voltages)
        except (HTTPException, CantSimulate, *RUN_ERRORS):
            return None

    def bias_of(kind: str, cid: str) -> str:
        """The last save's bias sheet as a page, or a 422 when it doesn't simulate."""
        c = saved_circuit(kind, cid)
        try:
            sheet = bias_sheet(c, simulator(c))
        except RUN_ERRORS as err:
            raise HTTPException(422, f"The saved circuit {no_run(err)}") from None
        return bias_page(c, sheet)

    @app.get("/api/export/{kind}/{cid}/bias.html")
    def export_bias_page(kind: str, cid: str) -> Response:
        """The bias sheet as a page to print (opens in a tab)."""
        return page(bias_of(kind, cid))

    @app.get("/api/export/{kind}/{cid}/bias.pdf")
    def export_bias_pdf(kind: str, cid: str) -> Response:
        c = saved_circuit(kind, cid)
        return pdf_download(bias_of(kind, cid), f"{c.name} bias sheet.pdf")

    @app.get("/api/export/{kind}/{cid}/notes.html")
    def export_notes_page(kind: str, cid: str) -> Response:
        """The build notes as a page to print (opens in a tab)."""
        return page(notes_page(saved_circuit(kind, cid)))

    @app.get("/api/export/{kind}/{cid}/notes.pdf")
    def export_notes_pdf(kind: str, cid: str) -> Response:
        c = saved_circuit(kind, cid)
        return pdf_download(notes_page(c), f"{c.name} notes.pdf")

    @app.get("/api/export/{kind}/{cid}/wiring.html")
    def export_wiring_page(kind: str, cid: str) -> Response:
        """The wiring diagrams (a tube's socket among them) as a page to print (opens in a tab)."""
        return page(wiring_page(saved_circuit(kind, cid), settings.library_dir / "wiring", models))

    @app.get("/api/export/{kind}/{cid}/wiring.pdf")
    def export_wiring_pdf(kind: str, cid: str) -> Response:
        c = saved_circuit(kind, cid)
        page_html = wiring_page(c, settings.library_dir / "wiring", models)
        return pdf_download(page_html, f"{c.name} wiring.pdf")

    @app.post("/api/export/{kind}/{cid}/package.zip")
    def export_package(kind: str, cid: str, req: PackageRequest) -> Response:
        """The build package: every output, the circuit file and an index, in one zip."""
        c = saved_circuit(kind, cid)
        try:
            s = simulator(c)
            simulated = Simulated(bias_sheet(c, s), netlist_files(c, s), voltages=dc_of(c))
        except HTTPException as err:
            simulated = Simulated(None, [], str(err.detail))
        except RUN_ERRORS as err:
            simulated = Simulated(None, [], f"the saved circuit {no_run(err)}")
        ready = [ReadyRow(r.severity, r.text) for r in req.ready]
        dirs = (settings.web_dir, settings.library_dir / "wiring")
        try:
            boards = [board_sheet(c, req.board)]
            if req.others is not None:
                boards += other_boards(c, req.others)
            files = build_package(c, models, req.svg, simulated, ready, req.dismissed, dirs,
                                  boards)  # fmt: skip
        except ValueError:
            raise HTTPException(
                422, "That isn't a drawing of the circuit; export it again."
            ) from None
        name = safe_file_name(f"{c.name} build package")
        return attachment(zip_files(files, folder=name), "application/zip", f"{name}.zip")

    @app.get("/api/export/{kind}/{cid}/bom.html")
    def export_bom_page(kind: str, cid: str) -> Response:
        """The parts list as a page to print (opens in a tab, not downloaded)."""
        c = saved_circuit(kind, cid)
        return page(bom_page(c, bom(c, models, dc_of(c))))

    manual = load_manual(settings.guide_dir)

    @app.get("/manual")
    def manual_root() -> Response:
        return RedirectResponse("/manual/")

    @app.get("/manual/")
    @app.get("/manual/{slug}")
    def manual_page(slug: str = "") -> Response:
        """A page of the user guide (Help → Documentation, D-290); `/manual/` is the first."""
        try:
            return page(with_preferences(page_html(manual, manual.get(slug)), kept.load()))
        except ManualError as err:
            raise HTTPException(404, str(err)) from None

    @app.get("/api/manual/search")
    def manual_search(q: str = "") -> list[dict[str, Any]]:
        """The guide's sections holding every word of `q`, a match in a heading first."""
        return [asdict(r) for r in manual.search(q)]

    @app.get("/")
    @app.get("/index.html")
    def app_page() -> Response:
        """The app's page, with the theme and the preferences kept here put in (D-311)."""
        html = (settings.web_dir / "index.html").read_text(encoding="utf-8")
        return page(with_preferences(html, kept.load()))

    if (settings.guide_dir / "img").is_dir():  # the guide's pictures, linked as `img/…`
        app.mount("/manual/img", StaticFiles(directory=settings.guide_dir / "img"), name="guide")
    app.mount("/", _Checked(directory=settings.web_dir, html=True), name="web")
    return app
