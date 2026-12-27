"""A formula source (ngspice's B) as the straight line it is where the circuit rests (D-1011).

The app's supply chips are averaged into formulas (`solum.netlist`, the one owner of what each
does); this reads one with its slopes, which every operation carries along exactly. It knows only
what those formulas use."""

import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from solum.realtime.cards import Unreadable

_TOKEN = re.compile(r"\s*(\d+\.?\d*(?:e[+-]?\d+)?|\w+|[-+*/^(),?:<])", re.IGNORECASE)


@dataclass(frozen=True)
class Line:
    """A value where the circuit rests, and how much it moves for a volt at each node."""

    value: float
    slopes: Mapping[str, float] = field(default_factory=dict)

    def through(self, value: float, slope: float) -> "Line":
        """A function of this: its `value` here and its `slope`."""
        return Line(value, {n: slope * s for n, s in self.slopes.items()})

    def __add__(self, other: "Line") -> "Line":
        nodes = [*self.slopes, *(n for n in other.slopes if n not in self.slopes)]
        slopes = {n: self.slopes.get(n, 0.0) + other.slopes.get(n, 0.0) for n in nodes}
        return Line(self.value + other.value, slopes)

    def __neg__(self) -> "Line":
        return self.through(-self.value, -1.0)

    def __sub__(self, other: "Line") -> "Line":
        return self + -other

    def __mul__(self, other: "Line") -> "Line":
        product = self.value * other.value
        both = self.through(product, other.value) + other.through(product, self.value)
        return Line(product, both.slopes)

    def __truediv__(self, other: "Line") -> "Line":
        x = other.value
        return self * other.through(1 / x, -1 / x**2)

    def constant(self, volts: Mapping[str, float]) -> float:
        """The line with every node at 0 V, `volts` being where it rests."""
        return self.value - sum(s * volts[n] for n, s in self.slopes.items())


def _tanh(x: Line) -> Line:
    y = math.tanh(x.value)
    return x.through(y, 1 - y * y)


def _exp(x: Line) -> Line:
    return x.through(y := math.exp(x.value), y)


_ONE: dict[str, Callable[[Line], Line]] = {
    "abs": lambda x: x.through(abs(x.value), math.copysign(1.0, x.value)),
    "exp": _exp,
    "ln": lambda x: x.through(math.log(x.value), 1 / x.value),
    "sin": lambda x: x.through(math.sin(x.value), math.cos(x.value)),
    "tanh": _tanh,
}
_TWO: dict[str, Callable[[Line, Line], Line]] = {
    "max": lambda a, b: a if a.value >= b.value else b,
    "min": lambda a, b: a if a.value <= b.value else b,
}


def straight_line(formula: str, node: Callable[[str], Line]) -> Line:
    """`formula` where the circuit rests; `node`: the volts of a node as a line (its own, or
    what they are made of). Time is 0, where a pump's pulses sit at their average."""
    reader = _Reader(formula, node)
    line = reader.choice()
    if reader.next:
        raise Unreadable(f"a formula with {reader.next!r} in it")
    return line


class _Reader:
    """Reads a formula from left to right, weakest operation first."""

    def __init__(self, formula: str, node: Callable[[str], Line]) -> None:
        self.words: list[str] = []
        at = 0
        while at < len(formula.rstrip()):
            if (found := _TOKEN.match(formula, at)) is None:
                raise Unreadable(f"a formula with {formula[at]!r} in it")
            self.words.append(found[1].lower())
            at = found.end()
        self.node = node

    @property
    def next(self) -> str:
        return self.words[0] if self.words else ""

    def take(self, *expected: str) -> str:
        if not self.words or (expected and self.next not in expected):
            raise Unreadable("a formula that can't be read")
        return self.words.pop(0)

    def choice(self) -> Line:
        """a < b ? this : that. A lone comparison is 1 or 0."""
        left = self.sum()
        if self.next != "<":
            return left
        self.take("<")
        yes = left.value < self.sum().value
        if self.next != "?":
            return Line(float(yes))
        self.take("?")
        this = self.choice()
        self.take(":")
        that = self.choice()
        return this if yes else that

    def sum(self) -> Line:
        total = self.product()
        while self.next in ("+", "-"):
            total = total + self.product() if self.take() == "+" else total - self.product()
        return total

    def product(self) -> Line:
        total = self.signed()
        while self.next in ("*", "/"):
            total = total * self.signed() if self.take() == "*" else total / self.signed()
        return total

    def signed(self) -> Line:
        if self.next == "-":
            self.take()
            return -self.signed()
        return self.power()

    def power(self) -> Line:
        base = self.single()
        if self.next != "^":
            return base
        self.take()
        n = self.single().value
        return base.through(base.value**n, n * base.value ** (n - 1))

    def single(self) -> Line:
        word = self.take()
        if word == "(":
            inside = self.choice()
            self.take(")")
            return inside
        if word[0].isdigit():
            return Line(float(word))
        if word == "time":
            return Line(0.0)
        self.take("(")
        if word == "v":
            volts = self.node(self.take())
            if self.take(",", ")") == ",":
                volts = volts - self.node(self.take())
                self.take(")")
            return volts
        first = self.choice()
        if (two := _TWO.get(word)) is not None:
            self.take(",")
            line = two(first, self.choice())
        elif (one := _ONE.get(word)) is not None:
            line = one(first)
        else:
            raise Unreadable(f"a formula with {word} in it")
        self.take(")")
        return line
