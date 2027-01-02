// A pedal's own quality, as Advanced has it for each; its menu has the same three (`Main::menu`).
#pragma once
#include <memory>

#include "desk.h"
#include "widgets.h"

namespace player {

// as `Quality` has them
inline juce::StringArray qualityNames() { return {"Default", "High fidelity", "CPU saver"}; }
inline Quality shown(const Entry &pedal) {
  return pedal.onlyHigh() ? Quality::high : pedal.quality;
}

inline std::unique_ptr<OneOf> qualityOf(Desk &desk, const Entry &pedal) {
  const juce::StringArray names = qualityNames();
  auto out = std::make_unique<OneOf>(names, false, [&desk, id = pedal.id](int which) {
    desk.change([id, which](Rig &rig) { rig.setQuality(id, static_cast<Quality>(which)); });
  });
  out->button(0).setTooltip("As the whole chain is set");
  out->button(1).setTooltip("Worked out at twice the rate: the cleanest treble");
  out->button(2).setTooltip(
      "A bit over half the work, and no added delay. Loud high notes may sound harsher");
  for (int which = 0; which < names.size(); which++)
    out->button(which).setTitle(desk.rig().nameOf(pedal) + ": " + names[which]);
  if (pedal.onlyHigh())
    for (const int which : {0, 2}) {
      out->button(which).setEnabled(false);
      out->button(which).setTooltip(
          "This pedal cuts out in CPU saver, so it always plays in High fidelity");
    }
  return out;
}

inline void showQuality(OneOf &its, const Entry &pedal) {
  its.show(static_cast<int>(shown(pedal)));
}

}  // namespace player
