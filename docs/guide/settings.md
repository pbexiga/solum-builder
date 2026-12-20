# Settings

File → **Settings…** has the few things that are about the app and not about one circuit: where it keeps your files, how large its cache may grow, how it looks, and whether it checks for updates. A change holds at once; there is nothing to save. Esc or **Close** shuts it.

![The Settings window](img/settings.png)

## Folders

Where the app keeps things, shown so you can find and back them up:

- **Circuits, blocks, models and audio**: everything you make or add. Back this folder up.
- **Cache**: saved results and the search index. It is always safe to delete; the app rebuilds it.

**In the Mac app** (Solum Builder → **Settings…**, or Cmd-,) they start in `~/Library/Application Support/Solum Builder/` and `~/Library/Caches/Solum Builder/`. Each has **Show in Finder** and **Change…**, which opens a folder picker. For the circuits folder, if it holds files, the app asks whether to move them to the new folder or leave them and start from what's there; then it reloads (unsaved work is asked about first). The cache can't go in a folder that iCloud Drive, Dropbox, OneDrive, Google Drive or Box keeps in sync, or on a network drive: the app says so and keeps the old one. More in [The Mac app](mac-app.md).

With Docker, or running from source, the folders are chosen outside the app, so each says how: **To change it, set `DATA_DIR` (in `.env` or the environment), then restart** (`CACHE_DIR` for the cache). Without a `.env` they are `data/` and `cache/` in the app's own folder.

With Docker each folder is shown twice: the path inside the container (`/data`, `/cache`), then the **host path**, which is the folder on your machine and the one to back up. A host path like `./data` is beside `compose.yaml`.

## Cache

Results are kept so the same run is instant the next time. **Largest size** is how much disk they may take, in GB; when the cache is full the oldest results go first. Type a new size and press Enter: it holds straight away, with no restart, and if the cache is already larger the oldest results are dropped then. The line below says how much is in use now.

A size set here is kept with your files and wins over `CACHE_MAX_GB` in `.env` from then on.

## Appearance

Three themes: **Solum** (the app's own colours: warm dark, brass highlights), **Dark** (neutral greys, a blue highlight) and **Light** (dark text on white, a blue highlight). Click one and the whole app changes, this guide included. Exports and printed schematics keep their own paper colours.

## Updates

**Check once a day for a newer Solum Builder** is the answer you gave the first time the app opened; change it here. When it's on, the app asks GitHub once a day, and a line at the bottom right says when a newer version is out. Only the app's name and version are sent. A build you made yourself doesn't have this setting. More in [Updating](updating.md).

## What the app remembers

The theme, **Auto-run**, the order of the panes, which panes are open, which are out as large views and which side panes you hid are kept with your files, not in the browser. So they are the same in any browser you open the app from, and they survive clearing the browser's data. View → **Reset pane order** puts the panes back.

Smaller things stay with the browser you set them in (in the Mac app, until you quit it): how far the pane list is scrolled, list or grid in the Open and Blocks windows, the Frequency pane's layers, the Audio pane's picks, View's **Capacitor types**, **Problem marks** and **Grid**, and the stripboard's own switches and the Layout window's last choices ([Stripboard](stripboard.md#board-settings)).
