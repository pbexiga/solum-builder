"""The generic wiring diagrams (9d1, D-209): a 3PDT true-bypass footswitch with its status
LED, the jacks, and the DC jack with the battery, as drawings in `library/wiring/` and a
printable page with the steps. The same for every circuit, but for a tube's socket: its
pinout from the wiring side, drawn from its model's pin numbers (V5, D-430).
"""

import html
import math
from dataclasses import dataclass
from pathlib import Path

from solum.circuit.connectivity import connect
from solum.circuit.parts import pin_offsets
from solum.circuit.schema import Circuit, Heater, Triode
from solum.export import PRINT_COLOURS, page
from solum.models import ModelLibrary
from solum.stripboard.offboard import socket_angle, tube_pin_word
from solum.view import pin_number


@dataclass(frozen=True)
class Diagram:
    file: str  # in library/wiring/
    title: str
    steps: tuple[str, ...]


DIAGRAMS = (
    Diagram(
        "footswitch-3pdt.svg",
        "Footswitch: 3PDT true bypass with the status LED",
        (
            "Seen from the lugs. The middle row are the commons; each pole is a column.",
            "Which outer row is the effect's depends on the switch: with a meter on continuity, "
            "find the row that joins the middle row with the switch on. Lug numbers differ "
            "between makers, so go by what you measure.",
            "Input pole: its common from the input jack's tip, its effect throw to the board's "
            "input. Output pole: its common to the output jack's tip, its effect throw from the "
            "board's output.",
            "A jumper joins the input and output poles' bypass throws: with the effect off, the "
            "guitar goes straight to the amp.",
            "LED pole: its common to ground, its effect throw to the LED's cathode "
            "(\u2212, the short "
            "leg, the flat side). The LED's anode goes to the 9 V through its resistor: the "
            "circuit's, if it draws one.",
        ),
    ),
    Diagram(
        "jacks.svg",
        "Jacks",
        (
            "Tip to the signal (the footswitch's commons), sleeve to ground.",
            "With a battery, use a TRS jack for the input and wire the battery's "
            "\u2212 (black) to "
            "its ring: a guitar's TS plug joins ring and sleeve, so the battery is on only "
            "while a cable is in. Unplug the input when you're done.",
            "Find tip, ring and sleeve with a meter: the lugs sit differently on each jack.",
        ),
    ),
    Diagram(
        "dc-jack.svg",
        "DC jack and battery",
        (
            "2.1 mm, centre negative, as pedal supplies are: the centre pin to ground, the sleeve "
            "to the circuit's 9 V.",
            "The battery's + (red) goes to the battery lug, which touches the sleeve until a plug "
            "goes in: an adapter switches the battery out.",
            "Use a plastic-bodied DC jack, or one that insulates its sleeve from the box: the box "
            "is ground, the sleeve is 9 V.",
        ),
    ),
)

POSITIVE_GROUND = (
    "This circuit runs from \u22129 V (positive ground): this DC jack wiring isn't for it. "
    "Its 9 V and ground swap places, so it can't share a daisy-chain supply with other "
    "pedals. Use a battery, or its own isolated supply, and check the wiring against the "
    "circuit before you power it."
)


def positive_ground(circuit: Circuit) -> bool:
    """True when the circuit has a negative rail and no positive one (a germanium PNP fuzz)."""
    rails = circuit.power.rails
    return any(v < 0 for v in rails.values()) and not any(v > 0 for v in rails.values())


# inside each drawing: WeasyPrint doesn't style an inline SVG from the page's CSS
SVG_STYLE = (
    ".w-wire {{ fill: none; stroke: {ink}; stroke-width: 2; }}"
    " .w-jumper {{ fill: none; stroke: {brass}; stroke-width: 3; }}"
    " .w-lug circle {{ fill: #fff; stroke: {ink}; stroke-width: 2; }}"
    " .w-body {{ fill: {bone}; stroke: {slate}; stroke-width: 1.5; }}"
    " .w-dot {{ fill: {ink}; }}"
    " .w-text {{ fill: {ink}; font-family: Lora, Georgia, serif; font-size: 13px; }}"
    " .w-head {{ font-weight: 600; }}"
    " .w-note {{ fill: {brass}; font-family: Lora, Georgia, serif; font-size: 12px;"
    " font-style: italic; }}"
).format(**PRINT_COLOURS)
PAGE_STYLE = (
    "svg.wiring { width: 100%; max-height: 95mm; display: block; margin: 4pt 0 6pt; }"
    " section.diagram { break-inside: avoid; }"
)


def _styled(text: str) -> str:
    """A drawing from its `<svg` on, with its styles written into it."""
    svg = text[text.index("<svg") :]
    head = svg.index(">") + 1
    return f"{svg[:head]}<style>{SVG_STYLE}</style>{svg[head:]}"


def _svg(wiring_dir: Path, name: str) -> str:
    """A library drawing, styled."""
    return _styled((wiring_dir / name).read_text(encoding="utf-8"))


def _tube_pins(
    circuit: Circuit, chip: str, models: ModelLibrary
) -> dict[int, tuple[Triode | Heater, str]]:
    """A tube's socket pins by number: each its unit and pin (6: V1A, P)."""
    units = [p for p in circuit.parts if isinstance(p, Triode | Heater) and p.chip == chip]
    return {n: (u, pin) for u in units for pin in pin_offsets(u)
            if (n := pin_number(u, pin, models)) is not None}  # fmt: skip


def socket_svg(pins: dict[int, str]) -> str:
    """A noval socket seen from the wiring side: each pin (by number, its words) round the
    ring clockwise from the gap at the top, its number in it and its words beside it."""
    cx, cy, ring, body = 230.0, 120.0, 58.0, 84.0
    out = ['<svg xmlns="http://www.w3.org/2000/svg" class="wiring" viewBox="0 0 460 250">',
           f'<circle class="w-body" cx="{cx}" cy="{cy}" r="{body}"/>',
           f'<circle class="w-body" cx="{cx}" cy="{cy}" r="16"/>',
           f'<text class="w-note" x="{cx}" y="{cy - body - 8}" '
           'text-anchor="middle">gap</text>']  # fmt: skip
    for n, words in sorted(pins.items()):
        a = socket_angle(n)
        x, y = cx + ring * math.cos(a), cy + ring * math.sin(a)
        tx, ty = cx + (body + 14) * math.cos(a), cy + (body + 14) * math.sin(a)
        anchor = "start" if math.cos(a) > 0.2 else "end" if math.cos(a) < -0.2 else "middle"
        out += [f'<g class="w-lug"><circle cx="{x:.1f}" cy="{y:.1f}" r="11"/></g>',
                f'<text class="w-text w-head" x="{x:.1f}" y="{y + 4.5:.1f}" '
                f'text-anchor="middle">{n}</text>',
                f'<text class="w-text" x="{tx:.1f}" y="{ty + 4.5:.1f}" '
                f'text-anchor="{anchor}">{html.escape(words)}</text>']  # fmt: skip
    out.append(
        f'<text class="w-note" x="{cx}" y="{cy + body + 30}" text-anchor="middle">'
        "seen from the wiring side, under the socket</text></svg>"
    )
    return "\n".join(out)


def heater_step(circuit: Circuit, chip: str, numbers: dict[str, int], tap: bool = True) -> str:
    """How this circuit wires the tube's heater, by pin number: 12.6 V across the ends, or
    6.3 V with the ends joined and the centre tap the other side; a heater without a centre
    tap (`tap` False, an ECC88's, D-482) 6.3 V across the ends, its pin 9 the screen."""
    nets = connect(circuit)
    f1, f2, ct = (nets.net_of(f"{chip}C", pin) for pin in ("F1", "F2", "CT"))
    a, b, c = numbers["F1"], numbers["F2"], numbers["CT"]
    if not tap:
        screen = ("left open" if len(nets.members[ct]) == 1
                  else "wired as the circuit draws it (usually to ground)")  # fmt: skip
        if f1 == f2:
            return (f"Heater: pins {a} and {b} are joined, so the heater gets nothing: it takes "
                    f"6.3 V across pins {a} and {b}. Pin {c} is the screen, {screen}.")  # fmt: skip
        return (f"Heater at 6.3 V: the supply across pins {a} and {b}; pin {c}, the screen, "
                f"{screen}.")  # fmt: skip
    if f1 == f2:
        return (f"Heater at 6.3 V: pins {a} and {b} joined to one side of the heater "
                f"supply, pin {c} to the other.")  # fmt: skip
    tap_words = "left open" if len(nets.members[ct]) == 1 else "wired as the circuit draws it"
    return f"Heater at 12.6 V: the supply across pins {a} and {b}; pin {c} {tap_words}."


def socket_section(circuit: Circuit, chip: str, models: ModelLibrary) -> str:
    """A tube's socket pinout from the wiring side, with how to count the pins and how this
    circuit wires its heater; empty when its model has no pin numbers."""
    pins = _tube_pins(circuit, chip, models)
    if not pins or not any(isinstance(u, Heater) for u, _ in pins.values()):
        return ""
    words = {n: f"{u.ref} {tube_pin_word(u, pin, models)}" for n, (u, pin) in pins.items()}
    numbers = {pin: n for n, (u, pin) in pins.items() if isinstance(u, Heater)}
    model = next(u for u, _ in pins.values()).model
    steps = (
        "Turn the socket over: from the wiring side, pin 1 is the first after the gap "
        "going clockwise, and the rest follow round. (On the tube itself, seen from below, "
        "it's the same.)",
        heater_step(circuit, chip, numbers, models.get(model).heater_tap),
        "Wire each pin as the stripboard's wire list says, or as the schematic's pin numbers show.",
    )
    items = "".join(f"<li>{html.escape(s)}</li>" for s in steps)
    title = f"Tube socket: {chip} ({model}), 9-pin noval"
    return (f'<section class="diagram"><h2>{html.escape(title)}</h2>\n'
            f"{_styled(socket_svg(words))}<ul>{items}</ul></section>\n")  # fmt: skip


def wiring_page(circuit: Circuit, wiring_dir: Path, models: ModelLibrary | None = None) -> str:
    """The wiring diagrams as a printable page (`export.page`), each with its steps; with
    `models`, each tube's socket pinout first."""
    body = f"<style>{PAGE_STYLE}</style>\n"
    body += (
        "<p>The footswitch, jacks and DC jack are drawn the same for every pedal for now. "
        "Check every lug with a meter.</p>\n"
    )
    if positive_ground(circuit):
        body += f'<p class="warn"><strong>{html.escape(POSITIVE_GROUND)}</strong></p>\n'
    if models is not None:
        chips = dict.fromkeys(p.chip for p in circuit.parts if isinstance(p, Triode))
        body += "".join(socket_section(circuit, chip, models) for chip in chips)
    for d in DIAGRAMS:
        steps = "".join(f"<li>{html.escape(s)}</li>" for s in d.steps)
        body += (f'<section class="diagram"><h2>{html.escape(d.title)}</h2>\n'
                 f"{_svg(wiring_dir, d.file)}<ul>{steps}</ul></section>\n")  # fmt: skip
    return page(circuit.name, f"Wiring · {circuit.version}", body)
