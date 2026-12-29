# The `.solum` file

One pedal, as solum-player plays it. Solum Builder writes it: `solum live circuit.json --player pedal.solum` (`solum/realtime/pedal.py`). It holds what's needed to play the circuit and no drawing: the circuit's own file stays the original, and the way to change the pedal (D-1024).

It's JSON, UTF-8, about 10 KB.

| Field | What |
|---|---|
| `format` | always `"solum pedal"` |
| `version` | the file's shape, now **1** |
| `name` | the circuit's |
| `type` | what kind of pedal, the main one first: `["fuzz", "octave"]`. Empty when the circuit has none. For a label only: nothing in the sound goes by it |
| `circuit` | where it came from: `id`, `version` (`[1, 12]` for v1.12) and `schema`, the circuit file's |
| `engine` | the solum-engine version it was checked with, `"1.1"` |
| `elements` | the element list (`engine/README.md`), but for the guitar |
| `input` | the node the guitar plugs into; `null` when the circuit has no guitar |
| `output` | the node the amp is on |
| `knobs` | each knob: below |
| `switches` | each drawn switch: below |

**A knob** has its `ref` (`VR1`; a dual pot is one knob), its `name` as written on the pedal, `at`, where it's drawn (0 to 1), and `resistors`: each one's `name` in the element list and its `ohms`, evenly along the turn from one end to the other. Between two of them the player draws a straight line, which is exact: every taper bends on one.

**A switch** has its `ref` (`SW1`, whatever its poles), its `name`, its `kind` (`toggle`, `selector`, `dip` or `footswitch`), its `positions` by name, `at`, the one it's drawn in (0 the first), and `resistors`: one a contact, with its `ohms` at each position (0.01 shut, 1e12 open). A DIP's positions are every combination of its little switches, the first the lowest bit: with two, *All off*, *1 on*, *2 on*, *1 and 2 on*.

**The guitar isn't in it.** The player adds it: a buffered one is `V V_IN <input> 0 0 1`; a pickup is its coil, its cable and its volume pot. They're the player's own, the same for every pedal (`player/data/guitar.json`, which `scripts/player_guitar.py` writes from Solum Builder's pickup guide). So is the filter that takes the real guitar's pickup out.

**Trimmers aren't in it as controls.** They're set where the builder solved them, with the switches as drawn, and stay there when one is thrown, as on the bench.

**Nothing in it depends on the sample rate.** Anything added later that does must say which rate it's for.

## Changing it

- **A reader passes over what it doesn't know**, so something can be added without breaking the players there are.
- **`version` goes up only when an older player would play the file wrong.** It then refuses it and says to update.
- **`engine`** follows solum-engine's own rule: a player does for the same first number and the same or an earlier second one.
