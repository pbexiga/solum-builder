# Presets and the library

A preset is the whole chain: its pedals, amp and cab, how every knob is set, the guitar's pickup and volume, and Volume. The pedals, the capture and the impulse response are inside the file, so moving or deleting the ones you made it from doesn't break it.

## Saving and opening

![The list under the preset's name: Find a preset, the presets, New, Save as..., Open file... and Library...](img/presets.png)

- **Save**, or Ctrl+S (Cmd+S on a Mac), keeps it. The first time it asks for a name.
- **Click the preset's name** for the list of them all, and type to find one.
- **Page Up** and **Page Down** go from one to the next.
- **The last preset opens** when you start the player.

Beside the name:

- **changed**: something isn't saved yet.
- **never saved**: it isn't in any file.
- **not in your library**: you opened it from somewhere else. *Save* puts a copy in the library.

The player asks before you lose a change: **Save**, **Don't save** or **Cancel**.

Going from one preset to another there's a dip of about 20 ms. **Seamless preset changes**, in [*Advanced*](settings-and-keys.md#advanced), crosses them over instead. A compressor or a fuzz may still take a moment to find its level.

## The library

![The Library on its Pedals tab: groups at the left, the pedals, and Rename, Move to group, Export, Delete and Add](img/library.png)

**Library...**, at the foot of the list, or **L**. It has your **Presets**, **Pedals**, **Amps** and **Cabs**, each under its tab, and the player's own blocks under **Built in**.

- **Import...** brings files in, several at once.
- **Add to library**, in a block's three dots in the chain, keeps the one that's playing. Nothing is put in the library without your asking.
- **The star** makes a favourite. **New group...** and **Move to group...** keep things together.
- **Delete** moves to the trash. Presets have their own copies, so deleting a pedal or an amp changes none of them.

## Where the files are, and backing up

Everything is in `Solum Player`, in your `Documents` folder: `Presets`, `Pedals`, `Amps` and `Cabs`, with a folder for each group. **Show folder** opens it. **Copy that folder to back everything up.** You can also move files there by hand, and the player finds them.

The sound card, the global amp and cab, the Global EQ, the tuner and the theme are this computer's, and aren't in that folder.

## Sharing

**Use Export...**, in the Library, and send the file it makes.

- **The pedals always go with it.**
- **The amp's capture and the cab's impulse response go only if you tick the box.** Without them, their names go, so that the other person knows what to look for.

**Sharing and terms.** Captures and impulse responses often have terms of their own, and some don't let you pass them on. Checking them is up to you. The player mentions it when you add an amp or a cab, and again when you export a preset.

**Don't send the file from the `Presets` folder:** it has the capture and the impulse response inside. Neither has the names of your computer's folders, if they'd show who you are.

## When files are missing

A preset exported without its amp or cab looks for them on your computer: where they were, beside the preset, and in your library. It knows them by their contents, whatever they're called. For each one it can't find, it asks:

- **Find it...**: the same file, somewhere else on your computer.
- **Replace...**: another in its place, with the knobs as they are.
- **Use it anyway**: when one with the same name is found, but isn't the same file.
- **Leave out**: the sound goes past it.
- Or keep the amp and cab you have now.

What you were playing goes on until you choose.
