#include "workgroup.h"

namespace player {

std::shared_ptr<void> workgroupOf(const juce::AudioIODevice &) { return nullptr; }  // Linux has none

}  // namespace player
