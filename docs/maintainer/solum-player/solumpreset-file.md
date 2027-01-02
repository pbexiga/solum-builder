# The `.solumpreset` file

A whole chain, as solum-player plays it: its blocks and how they're set, the guitar, Volume, and the files it's played from (D-1028). It opens on another computer as it is, unless it was exported without its amp and cab.

| Bytes | What |
|---|---|
| 12 | the mark: `solumpreset` and a zero |
| 4 | the format's number, now **1**. Like every number here outside `preset.json`, it's an unsigned 32-bit one, lowest byte first |
| 32 | the SHA-256 of everything after it |
| the rest | one zlib stream |

Unpacked, the stream is: 4 bytes, the length of `preset.json`; it, UTF-8, 1 MB at most; then the files that are inside, one straight after the other in `files`' order. All the files together are 128 MB at most.

A preset whose checksum doesn't match, or that isn't exactly so inside, is refused as damaged. One with a higher format number, a kind of block the player doesn't know or a pedal that's too new for it is refused whole, as made with a newer version (D-1087). The checksum isn't a lock: it finds a file that broke on its way.

## `preset.json`

| Field | What |
|---|---|
| `name` | the preset's, 40 letters at most |
| `guitar` | `pickup` (its name, or empty: buffered), `pot` with a pickup, `volume` 0 to 1 |
| `quality` | `high fidelity` or `cpu saver`, for the pedals that have none of their own |
| `volume` | in dB, -60 to 12 |
| `blocks` | in order, 16 at most: below |
| `files` | below |

**A block** has its `kind` (`pedal`, `amp`, `cab`, `eq`, `gate`, `delay` or `reverb`), `on`, `controls` (each knob's and switch's place by its `ref`) and `file`: its place in `files`, 0 the first. The same file used twice is there once. A pedal also has `bypass` (`true` or `buffered`) and `quality` (`default`, `high fidelity` or `cpu saver`). An EQ, a gate, a delay and a reverb have no file. **An amp or a cab without `file`** is only a place: where the global one stands with this preset (D-1030, D-1085). It counts as one of the 16.

**An amp's `controls`:** `input` and `output` in dB, `eq` (its switch: 0 on, 1 off) and its sliders in dB, `eq 80`, `eq 240`, `eq 750`, `eq 2200` and `eq 6600`. **A cab's:** `level` in dB, `low cut` and `high cut` in hertz, off at 20 and 20000. One that isn't there is as it starts: flat, off (D-1032).

**An EQ's:** `low cut` and `high cut` in hertz, off at 20 and 20000; `low hz`, `low db` and so for `mid` and `high`; `level` in dB, without it 0 (D-1049); `flat` (0 off, 1 on). Beside `controls` an EQ has a `view`, what its picture shows: `spectrum`, `peaks` and `full range`, each true or false (D-1054). **A gate's:** `classic` (its switch: 0 off, 1 on), `threshold` in dB under full scale at 12 dBu and `decay` in seconds, and for its other way `classic threshold` and `classic decay` (D-1048). **A delay's:** `time` in seconds (a beat), `note` (0 to 3: 1/4, dotted 1/8, 1/8, 1/8 triplet), `repeats`, `tone` in hertz (20000: none), `mix` in percent and `tails` (0 off, 1 on) (D-1050).

**A reverb's** (D-1051): `type` (0 room, 1 hall, 2 church, 3 plate, 4 spring, 5 Serein), `mix` in %, `tails` (0 off, 1 on), Serein's `swell` in seconds and `motion` in %, the spring's `springs` (0 to 2: two, three, five) and `dwell` in %, and each type's own, whichever is chosen: `plate decay` in seconds, `plate tone` in Hz, `plate pre-delay` in seconds, and so for `room`, `hall`, `church`, `spring` and `wash` (Serein), whose `wash tone` is in dB, -9 to 9. A preset's second reverb is passed over.

**A file** has:

| Field | What |
|---|---|
| `name` | its name, with its ending and no folders |
| `sha256`, `size` | what it's known by, whatever it's called |
| `place` | where it was, from the home folder (`~/Amps/Plexi.nam`); a full path when it was elsewhere; empty when a folder in it has the user's name |
| `inside` | whether its bytes are in the preset |
| `left out` | only when true: the person has said it can stay missing, so they aren't asked again |

**A file that isn't inside** is looked for at its `place`, then in the preset's own folder, then in the library's (`Pedals`, `Amps`, `Cabs`), by its size and checksum. One with its name and other contents isn't taken for it: the person chooses.

Any change to this format takes a new number ([presets.md](presets.md#changing-the-format)).
