#pragma once
#include <juce_audio_basics/juce_audio_basics.h>

#include <atomic>
#include <memory>
#include <vector>

#include "block.h"
#include "levels.h"
#include "team.h"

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
  // Whether that's a block it's still taking over from.
  bool leaving(const Block *what) const {
    for (const Slot *each = this; !each->across_ && each->from_ != nullptr; each = each->from_.get())
      if (each->from_->block.get() == what) return true;
    return false;
  }
  void tidy() { if (across_) from_.reset(); }  // lets go of the one it has taken over from
  double share() const { return share_; }  // of the time there is, that it takes; any thread
  double took() const { return took_; }    // seconds, the last time; for whoever plays it

 private:
  friend class Chain;
  // For the audio thread, all that follows; `process` for one of its helpers too.
  void begin(bool &crossing);  // before each run: may it take over? `crossing`: another one is at it
  void process(double *x, int n);
  void fade(double *x, int n);
  void play(double *x, int n, bool may);
  void settle();  // to how it'll be once every fade is over
  bool silent() const { return mix_ <= 0; }
  bool replaces(const Slot *other) const;
  bool midway() const;  // it, or one it's to take over from, has begun to

  std::atomic<bool> heard_;
  std::shared_ptr<Slot> from_;
  std::atomic<bool> across_{from_ == nullptr};  // nothing left of `from_`
  bool leaving_ = false, begun_ = false, may_ = false;
  double mix_ = 0;    // of the block, against what goes past it
  double cross_ = 0;  // of the block, against the one it takes over from
  int silence_ = 0;   // samples of it still to be played after it went quiet
  double took_ = 0;
  std::atomic<double> share_{0};
};

// The sound card's input to its output: volts, the blocks in order, the volume. A block that comes,
// goes, moves or is switched fades where it stands, in kFade, and the others play on: so there's
// never a gap nor a jump. All of it can also give way to another at once (`setAll`). Knows nothing
// of windows, sound cards or files.
class Chain {
 public:
  using Slots = std::vector<std::shared_ptr<Slot>>;

  // Not for the audio thread, both. A slot that's in the last list and not in this one fades out,
  // then one that's only in this one fades in; to move a block, give it a new slot.
  void setSlots(Slots slots);
  // Everything at once, for another preset. `dip`: the old one fades out and then the new one in,
  // so a slot may be in both. `seamless`: they play together for kWarm + kFade, at the cost of both,
  // with no gap; no slot may be in both. A preset asked for while one is coming takes its place.
  enum class How { dip, seamless };
  void setAll(Slots slots, double guitar, double volumeDb, How how);
  void tidy();  // frees what's no longer played; call it now and then

  // any thread
  void setInterfaceLevel(double dbu) { volts_.set(fullScaleVolts(dbu)); }
  void setMute(bool on) { mute_.set(on ? 0 : 1); }
  // any thread but the audio's
  void setGuitarLevel(double gain) { levels_->guitar.set(gain); }  // its volume, loading nothing
  void setVolume(double db) { levels_->volume.set(fromDb(db) / fullScaleVolts(kDefaultDbu)); }

  // For the audio thread. Never louder than full scale. With a team, so many threads of it work
  // out the blocks: the same sound, but for the amp's rounding in smaller pieces.
  void process(const float *in, float *out, int n, Team *team = nullptr, int threads = 1);

 private:
  // What belongs to a preset beside its slots.
  struct Levels {
    Gain guitar{1}, volume{1 / fullScaleVolts(kDefaultDbu)};
  };
  struct Line {
    Slots slots;
    std::shared_ptr<Levels> levels;
    How how = How::dip;
    void settle() const;
  };

  void takeSlots();
  bool takeLine();  // whether another line is taking over
  void process(double *x, int n);
  void play(const Slots &slots, Levels &levels, double *x, int n);
  void cross(double *x, int n);
  void arrive();  // `line_` is what plays now

  static constexpr int kRun = 256;  // samples between two looks at what's to change, at most
  static constexpr int kWarm = static_cast<int>(kRate * .04);  // what a new line hears before it's heard

  Gain volts_{fullScaleVolts(kDefaultDbu)}, mute_{1};
  std::shared_ptr<Levels> levels_ = std::make_shared<Levels>();  // the last line's
  // the audio thread's
  std::shared_ptr<Levels> heard_ = levels_;
  Line line_;      // taking over; once it has, what it took over from, to give back
  bool crossing_ = false;
  int crossed_ = 0;  // samples since it began
  Slots playing_, coming_;  // `coming_`: once taken over, what was played, to give back
  bool waiting_ = false;    // `coming_` waits for a slot of `playing_` to fade out
  bool started_ = false;
  Team *team_ = nullptr;
  int threads_ = 1, piece_ = kBlock;
  juce::SpinLock handover_;  // guards what follows
  Slots next_;  // what to play; when it isn't fresh, what was played, for tidy to free
  bool fresh_ = false;
  Line nextLine_;  // the same for a whole line
  bool freshLine_ = false;
};

}  // namespace player
