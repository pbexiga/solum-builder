#pragma once
#include <juce_core/juce_core.h>

#include <memory>
#include <stdexcept>

namespace player {

// A file as it was when it was opened: what plays and what's saved is this copy, whatever becomes
// of the one on disk.
struct Source {
  juce::File file;  // where it was
  std::shared_ptr<const juce::MemoryBlock> data;

  juce::String name() const { return file.getFileNameWithoutExtension(); }
};

// Throws std::runtime_error with a message to show.
inline Source readSource(const juce::File &file) {
  juce::MemoryBlock data;
  if (!file.existsAsFile() || !file.loadFileAsData(data))
    throw std::runtime_error("The file isn't there, or can't be read: " +
                             file.getFullPathName().toStdString());
  return {file, std::make_shared<const juce::MemoryBlock>(std::move(data))};
}

}  // namespace player
