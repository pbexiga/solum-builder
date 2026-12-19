# Solum Builder guide

Solum Builder is a circuit simulator for guitar-pedal builders. You draw a circuit, probe any point in it, turn its knobs and watch the curves follow, check it against plain-English rules, and hear it through an amp model. It runs on your own computer; nothing is sent anywhere, unless you let it check GitHub for a newer version ([Updating](updating.md)).

This guide opens in the app from **Help → Documentation**. Type in the search box to find a section on any page.

## Start here

- [Your first pedal](first-pedal.md): the screen, and a one-knob boost from an empty sheet to a working circuit.
- [What comes with the app](whats-included.md): the starter circuits, core blocks and models, a line or two on each.

## Designing

- [Drawing](drawing.md): parts, wires, labels, selecting and copying, and each part's form.
- [Probing](probing.md): what Probe, Scope, Harmonics and DC show, and the View menu's overlays.
- [Frequency and knobs](frequency.md): the live curve, Knobs & switches, layers, Edit curve and comparing values.
- [Bias & headroom](bias-and-headroom.md): the stage chain, what clips first, and Try changes.
- [Problems](problems.md): the rules, reading a problem, and dismissing one.
- [Blocks](blocks.md): dropping in ready-made stages, and saving your own.
- [Power](power.md): the Power menu, the DC jack, the battery, jacks and their cables, no power, the DC source, charge pumps and high voltage for tubes.
- [Tubes in pedals](tubes.md): what a tube's parts are, the parts around a triode, leakage, the heater, starved plate against high voltage, and how the app simulates a tube.
- [Models](models.md): where each part's model comes from, your own units' figures, adding a model and deleting one, and a circuit naming a model you don't have.

## Hearing it

- [Audio](audio.md): the Audio pane, its takes, the amp's squash and the spectrum.
- [Getting audio](getting-audio.md): recording a DI clip, and downloading an amp capture and a cab IR.

## Keeping and building

- [Files and versions](files-and-versions.md): saving, opening, renaming, versions and History.
- [Stripboard](stripboard.md): laying the circuit out on stripboard by hand or by the app, what the board checks, Lay it out for me, Box view, and the board in the build package.
- [Export and build](export.md): the parts list, bias sheet, build notes and the build package.
- [Notes](notes.md): general notes, notes on parts and nets, and notes from blocks.

## Reference

- [Settings](settings.md): the folders, the cache's largest size, the theme, and checking for updates.
- [Updating](updating.md): knowing when a new version is out, and updating with Docker, Podman or from source.
- [The Mac app](mac-app.md): installing it, how it differs from the Docker version, why macOS asks before opening it, where it keeps your files, updating and removing it.
- [Tools and help sheets](tools.md): the unit converter, the resistor colour code and the Help menu's sheets.
- [Formulas](formulas.md): the sums a pedal builder needs, each with a worked example.
- [Troubleshooting](troubleshooting.md): what to do when something doesn't work.

## Advanced

- [Shaping a tube gain stage](tube-stage.md): reading a triode's plate curves and Bias & headroom, then what the plate and cathode resistors, the bypass cap, the supply, the load, the grid stopper and the tube itself do to a stage, with the app's numbers.
- [Germanium transistors](germanium.md): swapping a transistor's model, entering your own unit's gain and leakage, and what the swap changes.
- [Germanium study](germanium-study.md): the simulations behind that page, with every figure per card and per starter.
- [Study: how the supplies are modelled](power-supply-study.md): the boost converters (the MC34063A and the 555), the high-voltage module and the charge pumps as averages, the equations, what they were checked against, the MC34063A's bursts, and the limits.
- [Tube model study](tube-model-study.md): how a triode is simulated, from starved plate to high voltage: the equations and the hand-over between them, every fitted number, the data, the errors and the checks.
