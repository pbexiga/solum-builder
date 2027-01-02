#include "calm.h"

#include <juce_core/juce_core.h>

namespace player {

// GNOME's switch, which KDE keeps in step with its own. Without it: motion.
bool calm() {
  static const bool asked = [] {
    juce::ChildProcess ask;
    return ask.start(juce::StringArray{"gsettings", "get", "org.gnome.desktop.interface",
                                       "enable-animations"},
                     juce::ChildProcess::wantStdOut) &&
           ask.waitForProcessToFinish(500) && ask.readAllProcessOutput().trim() == "false";
  }();
  return asked;
}

}  // namespace player
