# Testing

    make player        # build it: the tests run what's in build/player/
    make player-test   # all of them, on Linux, in the dev image

`make check` never builds or tests the player, as it would fetch JUCE for everybody who touches Python (D-1019). So run these by hand after a change to `player/`, `engine/`, `solum/realtime/pedal.py` or a render's levels. While working, run the file that covers it: `make run CMD="python -m pytest -q -n 8 tests/player/test_gate.py"`.

**The tests run what was last built.** Forgetting `make player` tests the old program.

| File in `tests/player/` | What |
|---|---|
| `test_render`, `test_chain` | the sound against Python's; every change under a held chord |
| `test_gate`, `test_delay`, `test_reverb`, `test_eq`, `test_tuner` | each built-in thing |
| `test_load`, `test_card` | cores, too much; rates, a card pulled out |
| `test_preset` | the file, missing files, one preset giving way to another |
| `test_window`, `test_preset_window`, `test_pick`, `test_sound_card`, `test_levels`, `test_views`, `test_glass`, `test_keys` | the window |
| `test_theme` | no theme moves anything; how each one moves |

## The sound: `solum-player-render`

Runs a WAV through the same rig the app plays. With `--rig` it's given a JSON file, and *events* to do on the way:

    {"blocks": [{"kind": "pedal", "file": "ts808.solum"}, {"kind": "gate"}],
     "events": [{"at": 0.1, "do": "on", "block": 1, "to": false},
                {"at": 0.3, "do": "turn", "block": 1, "control": 0, "to": 0.9}]}

`happen` in `render.cpp` has all it can do: add one line there for each new thing a rig can be asked. `--cores`, `--buffer` and `--live` are the ways a card could ask for it.

**What every change to the sound has to show:**
- **80 dB under:** the difference from Python, for what Python can work out (`assert_same`).
- **Before the change nothing differs, after it it's the chain it should be,** with no step larger than the chord's own and no gap between.
- **The same on one core and on three,** and at any buffer.

`playing.py` has the clip, the made-up cab and Python's side of it. The interface's level there isn't the default, so a player that ignored it would fail.

## The window: `solum-player-look`

The app's own window, drawn to a PNG, with what's written and pressed in it as JSON. No pixels are looked for to press things: they're found by name.

    solum-player-look rig.json out.png "--press=Sound card" "--turn=Tone:0.8" "--key=ctrl + S"

Options are done in the order given; `look.cpp` has them all. The ones you'll want: `--size=1100x670`, `--theme=River`, `--home=FOLDER` (what's remembered, for a second start), `--card` or `--use-card=NAME:BUFFER` with `--play=SECONDS` (a made-up sound card, `made_up_card.h`), `--sharp`.

- **`assert_in_place`** checks that everything is inside the window and nothing overlaps. Use it at 1280 by 780, 1100 by 670 and 1920 by 1080 for anything that adds controls.
- **Give what can be pressed a name,** by its text or `setTitle`. A screen reader needs it as much as the tests.
- **A busy computer mutes the player,** as it should, and a test or a picture then shows that. Don't take pictures while tests run.

## By hand

What the above can't tell:
- **Real keys, dragging and the keyboard's focus:** the app under `Xvfb` with `xdotool`, in the `solum-player-build` image, which has both.
- **Races between threads:** build `solum-player-render` with `-fsanitize=thread` and run a rig with events on three cores. Do it after touching `team`, `chain` or anything both threads read. The container needs `--security-opt seccomp=unconfined`.
- **A Mac.** `make player` builds there, but the tests don't run there. `calm.mm`, `howls.mm` and `workgroup.mm` are only compiled and tried on one.
- **Ears and hands:** the gate's constants, how a footswitch feels, a cable pulled out.
