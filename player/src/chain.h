#pragma once
#include <juce_audio_basics/juce_audio_basics.h>

#include <memory>
#include <vector>

#include "block.h"
#include "levels.h"

namespace player {

// The sound card's input to its output: volts, the blocks in order, the volume.
class Chain {
 public:
  using Blocks = std::vector<std::shared_ptr<Block>>;

  // Not for the audio thread, which goes on with the old blocks until its next buffer.
  void setBlocks(Blocks blocks);
  // any thread
  void setInterfaceLevel(double dbu) { volts_.set(fullScaleVolts(dbu)); }
  void setVolume(double db) { volume_.set(fromDb(db)); }

  // For the audio thread. Never louder than full scale.
  void process(const float *in, float *out, int n);

 private:
  void takeNewBlocks();

  Gain volts_{fullScaleVolts(kDefaultDbu)}, volume_{0};
  Blocks playing_;  // the audio thread's
  juce::SpinLock handover_;  // guards the two below
  Blocks next_;  // what to play; once taken, what was played, for setBlocks to free
  bool fresh_ = false;
};

}  // namespace player
