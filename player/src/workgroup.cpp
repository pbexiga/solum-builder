#include "workgroup.h"

namespace player {

// Linux has none
std::shared_ptr<void> workgroupOf(const juce::AudioIODevice &) { return nullptr; }

}  // namespace player
