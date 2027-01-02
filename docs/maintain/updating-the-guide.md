# Updating the guide

The users' guide is `docs/guide/`, in Markdown. The app shows it in Help → Documentation (`solum/manual.py` renders it, D-290), and GitHub shows the same files. It describes the app as it is. After a major UI change (a menu, pane, dialog or workflow added, renamed or reworked), the agent asks the person whether to update the guide now or leave it for a full docs pass; a change left for later is noted in `notes/PHASES.md` (local, git-ignored) with the pages and screenshots it affects (D-298). A full pass reads every page against the app, makes all the pictures again and goes through those notes.

## Pages

- `docs/guide/README.md` is the first page and the index. The app lists the pages in the order this page links them, so a new page needs a line here.
- Write from the app, not from memory: open it, check what the menu or pane actually says, and use those words in **bold**.
- `whats-included.md` lists every starter and core block. A new one needs a row, under the name the app shows.
- `formulas.md` is also Help → Formulas.

## Links between pages

Link to a page as `[text](page.md)`, or to a heading as `[text](page.md#anchor)`. Link only to headings with no punctuation: the app turns a run of punctuation into one hyphen, GitHub doesn't, so the same link would miss in one of them.

## Pictures

Pictures are `docs/guide/img/<name>.png`, made by `scripts/guide_shots.py`, which drives the real app in a browser, one function per picture:

    make run CMD="python scripts/guide_shots.py"          # all of them
    make run CMD="python scripts/guide_shots.py sweep"    # only the ones named

After a screen changes, make its picture again and look at it before committing. The top README's pictures are made the same way: `readme-logo.png` (the logo as a PNG, since GitHub's app shows no SVG in a README), `readme.png` (the `readme` function) and `readme-frequency.png`, `readme-bias-headroom.png` and `readme-audio.png`, the large views alone, made with the guide's `frequency-large`, `bias-headroom` and `audio-large`. A new picture is a new function in the script, added to its `SHOTS` list.

## Solum Player's guide

`docs/solum-player/` is a guide of its own, for people who play (D-1082). It's read on GitHub: *About* → *Guide* in the player opens it on `main`, and the builder doesn't show it. The same rules hold, with these differences:

- Its pictures, in Classic, are made by `scripts/player_shots.py`, which has the real window draw itself with no screen. Run `make player` first, then `make run CMD="python scripts/player_shots.py [names]"`. A new one is a line in `SHOTS`, with the part of the window it shows.
- Its links go by GitHub's anchors, so a heading may have punctuation.
- The list of keys is in `settings-and-keys.md` too: change it with `player/src/keys.cpp`.

## Checks

`make test` runs `tests/unit/test_manual.py`, which fails when:

- a link names a page or heading that doesn't exist;
- a page names a picture that isn't in `img/`;
- a starter or core block has no row in `whats-included.md`;
- the player's guide has a broken link, a page its first one doesn't link, or a picture that's missing or that no page shows.

The server reads the guide when it starts, so restart it to see an edit in the app. The image copies `docs/guide/` in (the Dockerfile).
