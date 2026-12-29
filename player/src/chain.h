#pragma once
#include <juce_audio_basics/juce_audio_basics.h>

#include <atomic>
#include <memory>
#include <vector>

#include "block.h"
#include "levels.h"

namespace player {

// A place in the chain: a block, how much of it is heard, and the one it takes over from.
class Slot {
 public:
  Slot(std::shared_ptr<Block> what, bool heard, std::shared_ptr<Slot> before = nullptr)
      : block(std::move(what)), heard_(heard), from_(std::move(before)) {}

  const std::shared_ptr<Block> block;

  // Not for the audio thread.
  void hear(bool on) { heard_ = on; }
  bool heard() const { return heard_; }
  void tidy() { if (across_) from_.reset(); }  // lets go of the one it has taken over from

 private:
  friend class Chain;
  // For the audio thread, all that follows.
  void process(double *x, int n, bool &crossing);
  void play(double *x, int n, bool &crossing);
  void settle();  // to how it'll be once every fade is over
  bool silent() const { return mix_ <= 0; }
  bool replaces(const Slot *other) const;

  std::atomic<bool> heard_;
  std::shared_ptr<Slot> from_;
  std::atomic<bool> across_{from_ == nullptr};  // nothing left of `from_`
  bool leaving_ = false, begun_ = false;
  double mix_ = 0;    // of the block, against what goes past it
  double cross_ = 0;  // of the block, against the one it takes over from
  int silence_ = 0;   // samples of it still to be played after it went quiet
};

// The sound card's input to its output: volts, the blocks in order, the volume. A block that comes,
// goes, moves or is switched fades where it stands, in kFade, and the others play on: so there's
// never a gap nor a jump. Knows nothing of windows, sound cards or files.
class Chain {
 public:
  using Slots = std::vector<std::shared_ptr<Slot>>;

  // Not for the audio thread, both. A slot that's in the last list and not in this one fades out,
  // then one that's only in this one fades in; to move a block, give it a new slot.
  void setSlots(Slots slots);
  void tidy();  // frees what's no longer played; call it now and then

  // any thread
  void setInterfaceLevel(double dbu) { volts_.set(fullScaleVolts(dbu)); }
  void setGuitarLevel(double gain) { guitar_.set(gain); }  // a guitar's volume, loading nothing
  void setVolume(double db) { volume_.set(fromDb(db) / fullScaleVolts(kDefaultDbu)); }

  // For the audio thread. Never louder than full scale.
  void process(const float *in, float *out, int n);

 private:
  void takeSlots();
  void process(double *x, int n);

  Gain volts_{fullScaleVolts(kDefaultDbu)}, guitar_{1}, volume_{1 / fullScaleVolts(kDefaultDbu)};
  // the audio thread's
  Slots playing_, coming_;  // `coming_`: once taken over, what was played, to give back
  bool waiting_ = false;    // `coming_` waits for a slot of `playing_` to fade out
  bool started_ = false;
  juce::SpinLock handover_;  // guards the two below
  Slots next_;  // what to play; when it isn't fresh, what was played, for tidy to free
  bool fresh_ = false;
};

}  // namespace player
