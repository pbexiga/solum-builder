#pragma once
#include <juce_core/juce_core.h>
#include <juce_cryptography/juce_cryptography.h>

#include <memory>
#include <stdexcept>
#include <vector>

namespace player {

// A file as it was when it was opened: what plays and what's saved is this copy, whatever becomes
// of the one on disk.
struct Source {
  juce::File file;  // where it was; none when that isn't known
  std::shared_ptr<const juce::MemoryBlock> data;  // null: only known of, as it couldn't be found
  juce::String called;    // its name, extension and all
  juce::String checksum;  // the SHA-256 of what's in it, which it's known by
  juce::int64 size = 0;
  bool leftOut = false;  // without data, and the person has said it can stay so

  juce::String name() const { return called.upToLastOccurrenceOf(".", false, false); }
};

// What a preset holds: `state`, as Rig::state has it, whose blocks name their file by its place in
// `files`.
struct Package {
  juce::var state;
  std::vector<Source> files;
};

inline juce::String checksumOf(const void *data, size_t size) { return juce::SHA256(data, size).toHexString(); }

// Throws std::runtime_error with a message to show.
inline Source readSource(const juce::File &file) {
  juce::MemoryBlock data;
  if (!file.existsAsFile() || !file.loadFileAsData(data))
    throw std::runtime_error("The file isn't there, or can't be read: " +
                             file.getFullPathName().toStdString());
  Source out;
  out.file = file;
  out.called = file.getFileName();
  out.checksum = checksumOf(data.getData(), data.getSize());
  out.size = static_cast<juce::int64>(data.getSize());
  out.data = std::make_shared<const juce::MemoryBlock>(std::move(data));
  return out;
}

}  // namespace player
