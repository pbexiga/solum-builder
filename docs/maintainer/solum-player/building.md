# Building and releasing

    make player

On Linux it builds in a container (`player/Containerfile`), on a Mac straight on it. `player/build.sh` does both: it fetches what's pinned, builds solum-engine by its own script, then the player by `CMakeLists.txt`. The programs go to `build/player/`, everything else to `build/player-work/`. Delete both to begin again.

| What | Where its version is | Licence |
|---|---|---|
| JUCE | `player/build.sh`, with its checksum | AGPL-3.0, as we are |
| NeuralAmpModelerCore | `player/build.sh`, with its checksum | MIT |
| Eigen | `engine/build.sh`: both use the one copy | MPL-2.0 |
| The fonts and the logo | `web/`, the builder's own | [TRADEMARKS.md](../../../TRADEMARKS.md) |

**Why JUCE:** one source for the window, Core Audio, ALSA, JACK, and later a plugin and ASIO. Its plugin wrapper isn't used for the app, as that window can't open files or show the interface's level (D-1019).

**Why there's no browser, and no HTTPS on Linux:** both are switched off in `CMakeLists.txt` (`JUCE_WEB_BROWSER`, `JUCE_USE_CURL`), as nothing uses them. An updater will have to settle that.

## Adding a file

It goes in `CMakeLists.txt`, in one of two lists: **the window's** (the app and `look`), or **the last one**, which `render` shares and which may not use anything of a window. A `.mm` for the Mac has a `.cpp` that does the same elsewhere, chosen there by platform.

Then its row in `player/README.md`'s table.

## How the code is laid out

`make player-format` lays it all out, by `player/.clang-format` (D-1084); `make player-lint` only says what isn't, and the commit hook runs it. The tool is in the build's container, where its version is pinned: run `make player` once first. On a Mac both need podman or docker.

- **A long comment goes above its line.** Beside it, past 100 columns, the tool breaks the code instead.
- **A table laid out by hand** goes between `// clang-format off` and `// clang-format on`.
- **Includes stay in the order they're written.**
- **To see past the commit that laid it all out:** `git config blame.ignoreRevsFile .git-blame-ignore-revs`. GitHub does so by itself.

## Moving a library to a newer version

1. Its version and checksum in `build.sh`, one library at a time.
2. `make player` and `make player-test`. The sound has to stay within 80 dB of Python's.
3. **JUCE:** look again at what we do because of how 9.0.7 behaves. `workgroup.mm` compares groups because JUCE doesn't show its own; `cards` keeps it from taking another card and lists ALSA's again; `jack` finds PipeWire's library.
4. **NAM:** a capture of each kind, on the slowest computer there is. `NAM_ENABLE_A2_FAST` is set as its own build has it.
5. On a Mac too: that's where JUCE changes most.

## Made from other things

| File | By | When |
|---|---|---|
| `data/guitar.json` | `scripts/player_guitar.py` | the pickup guide changes; a test fails until then |
| `data/icon/` | `scripts/player_icon.py` | the logo or its colours change; a test fails until then |
| `data/themes/*.png` | by hand, `player/README.md` | the window changes much |

## Releasing

**Nothing has been released.** What's agreed (the user, 2027-01-02), to be built after the builder's part of 2.0:
- **One release, 2.0, with both apps,** as the player has no easy way to get pedals without the builder.
- **One run of numbers.** An app keeps the number of the release it last changed in, and its file is carried over unchanged. Each app looks for its own file in the latest release.
- **The player gets an updater** like the builder's.

Not done yet, and needed first:
- **The engine is picked when it's built,** for the computer it's built on. One that's given out has to choose at the start, as the builder does (D-1002), and NAM's code needs the same. Without AVX2 a circuit takes about three times as long.
- **The Mac app is signed only for the computer it's made on** (`codesign --sign -`). Given out, it needs a Developer ID, notarising, and leave to use the microphone.
- **On Linux** a package with a `.desktop` file and the icon at each size.
- **Which pedals come with it,** if any. No amps or cabs do (D-272).

When that's built its steps belong in `docs/maintain/release.md`, with the builder's.
