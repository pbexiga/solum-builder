"""Write player/data/guitar.json, the guitars solum-player offers (D-1024): run it after changing
library/guides/pickups.yaml or how a pickup is simulated (a test fails until you do).

`make run CMD="python scripts/player_guitar.py"`
"""

import json
from pathlib import Path

from solum.circuit.io import load_circuit
from solum.guides import pickup_guide
from solum.models import load_models
from solum.realtime.pedal import player_guitar
from solum.sim.native import native_engine
from solum.simulate import Simulator

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "player" / "data" / "guitar.json"
LIBRARY = ROOT / "library"


def main() -> None:
    sim = Simulator(native_engine(), load_models([LIBRARY / "models"]))
    # any starter does: only the guitar's own elements are taken from it
    plain = load_circuit(LIBRARY / "starters" / "fuzz-face.json")
    data = player_guitar(sim, plain, pickup_guide(LIBRARY))
    FILE.parent.mkdir(exist_ok=True)
    FILE.write_text(json.dumps(data, ensure_ascii=False) + "\n")
    print(f"Wrote {FILE.relative_to(ROOT)}, {len(data['pickups'])} pickups.")


if __name__ == "__main__":
    main()
