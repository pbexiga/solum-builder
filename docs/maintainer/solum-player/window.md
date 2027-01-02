# The window

`Main` (`window`) says what's where, runs the timer and is the `Desk`. Parts show the rig and ask the Desk to change it ([why](architecture.md#what-happens-when-you)).

Three things are kept apart (D-1026): **`layout`** says where any number of controls stand, **`theme`** holds every colour, letter and shape, and the **parts** (`chain_bar`, `panel`, `boxes`, `views`...) put them together.

- **It's drawn at 1280 by 780 and scaled** by the smaller of the two ratios. Width left over goes to the chain and the views, height to the pedal's row. Write sizes in those units.
- **The long chain never scrolls,** as that would hide part of the signal's way: tiles close up, then lose their names.
- **Only the chain chooses** (D-1052). A click on a card only points at its tile, so Drive can be turned while the scope shows the amp.
- **One way of doing each thing** (D-1061): on or off is a lever with its name; one of a few is a pill of segments, one of many a list; something done once is a button. Follow it in anything new.

## Adding a window

Windows are drawn inside the player's, not by the system, so they can be tested without a screen and can move as the theme does. Only menus and the choice of a file are the system's, through `Desk::pop` and `Desk::chooseFiles`.

- **A question or a message:** `Sheets` has them ready: `tell`, `ask` and `name`. A question always has *Cancel*, and its buttons say what they do.
- **Anything else is a `Sheet`.** `row`, `tick`, `label` and `answer` put it together and it finds its own height. One with a layout of its own gives a fixed size and overrides `resized`, as `About` does.

      auto sheet = std::make_unique<Thing>();
      sheet->cancelled = [this] { presets_.sheets.closeLast(); };
      presets_.sheets.show(std::move(sheet));

- **One that hangs from a top bar button** also calls `hang(corner)` before it's shown, and `Main` lights the button while it's open (`light`).
- **`overs()` in `window.h` lists what can lie over the player.** Sheets are in it already. A window that isn't one has to be added, or nothing behind it is blurred and it isn't given the theme.
- **A sheet can outlive what it shows.** Keep a `SafePointer` to it, and don't keep an `Entry`.
- **A `.cpp` goes in `CMakeLists.txt`'s window list.**
- **A key** is a row in `keys.cpp`, which both does it and lists it in *About*; then `Main::does`, and the guide's page on settings and keys. Keys are for getting about, not for performing, which will be MIDI's. So none removes a block: there's no undo (D-1081).

**What's behind is a still picture, blurred** (`glass`), taken when a window opens or the rig changes, so what moves there costs nothing.

## Choosing by ear

`pick_block` plays what's clicked at once, in the chain (`Rig::tryOut`), until it's kept or given up (D-1034). A *Listen* button would be one more click for each, and playing both to compare would cost double.
- **Each is set as if it were the first,** whatever was tried in between.
- **What comes back after *Cancel* is made again,** as the old one may still be fading out.
- **Until it's kept it's nowhere else:** the global pair isn't written, and closing the player gives it up first.
- `shelf_list` has the rows and groups that this window and the Library share.

## What drawing costs

The window shares the computer with a sound that can't be late, so a picture has to be cheap. The budget so far is 2 to 4 % of a core (D-1053, D-1077).

- **What moves with the sound is a `Moving`:** on an opaque surface of its own, so nothing round it is drawn again. It's drawn 15 times a second and only when it has changed.
- **What stands still behind it is a picture** (`Still`), taken again whenever the box itself is drawn. So nothing has to say what changed.
- **What travels is a picture too** (`passing`): a step draws two images, not two pedals.
- **Closed, a view works nothing out,** and the sound's thread copies nothing for it.
- **Measure in the real window,** with a guitar playing, at twice the size too. Backline once took 8 % where Classic took 2, and nothing looked wrong.

## Motion

- **The sound changes at the click,** never when something arrives.
- **Chosen again on the way, it goes on from where it is.**
- **`calm()` is asked before anything moves:** with motion off in the system nothing does. There's no switch of our own, as that's where somebody who needs it sets it for every program (D-1066).

## Themes

A theme changes shapes, colours and motion, **never places or words** (D-1063). So neither the parts nor the guide need to know which one is on.

- **A part names a colour by what it's for** (`Theme::kLine`) and keeps the name, never the colour, as the theme can change while the window is open. The compiler refuses a name used as a colour.
- **The theme is asked of the part** (`themeOf`), not kept in one place. That's how Backline gives a painted box dark writing: the box is given a theme of its own.
- **`Manner`** holds what differs without drawing: colours, corners, how long things take.
- **Never test for which theme it is in a part.** Add to `Theme` something that does nothing in Classic. The three places a theme may add to are a box (`worn`, `beam`, `shadow`, `sides`), the ground under them (`ground`, `outline`, `hanging`) and the chain's lines (`wires`).

**Adding one:** a class from `Theme` with its own `Manner` (`backline.h` is the one to read), a row in `themes.cpp`, its picture in `data/themes/` and in `CMakeLists.txt` (how to take it: `player/README.md`). `test_theme.py` holds Backline and River to Classic's places: put the new one beside them.

**Why three, and why these:** Classic is quiet; Backline is the face of an old amp, painted steel worn by the road; in River the signal runs through the window. Each was chosen by the user from drawings, and every one that was turned down is in D-1065 to D-1076. There's no light theme (the user).
