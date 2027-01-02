#include "keys.h"

#include "rig.h"

namespace player {
namespace {

using Press = juce::KeyPress;
using Does = Key::Does;
constexpr int kDigits = 8;  // those that choose a block, and with Ctrl the same number again

// A digit, from the row of them or the number pad. `plain`: with nothing held down, which goes by
// what it types, as on some keyboards the row needs Shift.
std::optional<int> digit(const Press &press, bool plain) {
  for (int k = 0; k <= kDigits; k++)
    if (press.isKeyCode('0' + k) || press.isKeyCode(Press::numberPad0 + k) ||
        (plain && press.getTextCharacter() == static_cast<juce::juce_wchar>('0' + k)))
      return k;
  return {};
}

}  // namespace

static_assert(kMostBlocks <= 2 * kDigits);

std::optional<Key> keyOf(const juce::KeyPress &press) {
  const juce::ModifierKeys held = press.getModifiers();
  const bool command = held.isCommandDown();
  if (held.isAltDown() || (held.isCtrlDown() && !command)) return {};  // a Mac has both
  if (command && held.isShiftDown())
    return press == Press('s', held, 0) ? std::optional(Key{Does::saveAs}) : std::nullopt;
  if (const std::optional<int> number = digit(press, !command); number && (!command || *number > 0))
    return Key{Does::block, *number + (command ? kDigits : 0)};
  if (held.isShiftDown()) return {};
  const struct {
    int code;
    bool command;
    Does does;
  } all[] = {{Press::leftKey, false, Does::before},
             {Press::rightKey, false, Does::next},
             {Press::spaceKey, false, Does::bypass},
             {'m', false, Does::mute},
             {'t', false, Does::tuner},
             {'g', false, Does::globalEq},
             {'a', false, Does::add},
             {'l', false, Does::library},
             {Press::pageUpKey, false, Does::presetBefore},
             {Press::pageDownKey, false, Does::presetNext},
             {'o', true, Does::presets},
             {'n', true, Does::newPreset},
             {'s', true, Does::save}};
  for (const auto &[code, with, does] : all)
    if (with == command && press == Press(code, held, 0)) return Key{does};
  return {};
}

std::vector<Listed> listedKeys() {
#if JUCE_MAC
  const juce::String command = "Cmd+";
#else
  const juce::String command = "Ctrl+";
#endif
  const auto arrow = [](int code) {
    return juce::String::charToString(static_cast<juce::juce_wchar>(code));
  };
  return {{arrow(0x2190) + "  " + arrow(0x2192), "The block before or after"},
          {"1 to 8", "Blocks 1 to 8"},
          {command + "1 to 8", "Blocks 9 to 16"},
          {"0", "The guitar"},
          {"Space", "Bypass the block, or switch it on"},
          {"A", "Add a block"},
          {"M", "Mute"},
          {"Esc", "Close what's open, then let go of the block"},
          {"Page Up, Page Down", "The preset before or after"},
          {command + "O", "Your presets"},
          {command + "N", "New preset"},
          {command + "S", "Save"},
          {command + "Shift+S", "Save as"},
          {"L", "Library"},
          {"T", "Tuner"},
          {"G", "Global EQ"}};
}

}  // namespace player
