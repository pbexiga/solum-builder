#pragma once
#include <juce_audio_basics/juce_audio_basics.h>

#include <array>
#include <atomic>
#include <memory>
#include <vector>

#include "block.h"
#include "doubler.h"
#include "eq.h"
#include "levels.h"
#include "loudness.h"
#include "tape.h"
#include "team.h"

namespace player {

// The sound where a block takes it and leaves it.
struct Lead {
  double *x;
  int times;  // samples for each one at the player's rate: 1, or 2 where the chain is doubled
  int way;  // which of the chain's two ways this is
  bool prompt;  // its filters
  const double *guitar;  // as it came into the chain, at the player's rate
};

// A place in the chain: a block, how much of it is heard, and the one it takes over from.
class Slot {
 public:
  Slot(std::shared_ptr<Block> what, bool heard, std::shared_ptr<Slot> before = nullptr)
      : block(std::move(what)),
        heard_(heard),
        from_(std::move(before)),
        steps_(block->turnsOnly() || (block->doubled() && !block->plugged()) ? 0 : 2) {}

  const std::shared_ptr<Block> block;

  // Not for the audio thread.
  void hear(bool on) { heard_ = on; }
  bool heard() const { return heard_; }
  // Whether that's a block it's still taking over from.
  bool leaving(const Block *what) const {
    for (const Slot *each = this; !each->across_ && each->from_ != nullptr;
         each = each->from_.get())
      if (each->from_->block.get() == what) return true;
    return false;
  }
  void tidy() {
    if (across_) from_.reset();
  }  // lets go of the one it has taken over from
  double share() const { return share_; }  // of the time there is, that it takes; any thread
  double took() const { return took_; }  // seconds, the last time; for whoever plays it

 private:
  friend class Chain;
  // For the audio thread, all that follows; `process` for one of its helpers too.
  void inherit();  // before anything's asked of it: as loud as the one it takes over from
  // before each run: may it take over? `crossing`: another one is at it. `ready`: the chain is
  // doubled here, or needn't be for it.
  void begin(bool &crossing, bool ready);
  // `leads`: the sound, or the same by the old way and the new, with the new one's share in `news`.
  void process(const Lead *leads, int count, const double *news, int n);
  void fade(const Lead *leads, int count, const double *news, int n);
  void play(const Lead &lead, int n, bool may);
  void feed(const Lead &lead, int n);  // its block
  // What its block takes from there, at the block's own rate. `guitar`: what it `hear`s, if
  // plugged.
  void take(const Lead &lead, const double *guitar, double *out, int n);
  void give(const Lead &lead, const double *x, int n);
  void add(const Lead &lead, const double *x, int n);  // by a block that `adds`
  bool rests();  // that block is idle; when it no longer is, what the steps held is from long ago
  void playBoth(const Lead *leads, const double *news, int n);
  bool doubled() const;  // whether what it plays, or is to, needs the chain to be
  void clearSteps(int way) {
    if (!steps_.empty()) steps_[static_cast<size_t>(way)].clear();
  }
  void settle();  // to how it'll be once every fade is over
  bool silent() const { return mix_ <= 0; }
  bool replaces(const Slot *other) const;
  bool midway() const;  // it, or one it's to take over from, has begun to

  std::atomic<bool> heard_;
  std::shared_ptr<Slot> from_;
  std::atomic<bool> across_{from_ == nullptr};  // nothing left of `from_`
  // Down to its block and up again where only the chain is doubled, or the guitar up to one that's
  // plugged in; one for each way.
  std::vector<Doubler> steps_;
  bool leaving_ = false, begun_ = false, may_ = false;
  // What a run does is settled as it begins, so it's the same in however many pieces it's worked
  // out.
  bool quiet_ = false;  // nobody hears it
  bool rested_ = false;
  bool comes_ = false;  // its share grows, or stays whole; else it falls
  int mix_ = 0;  // its share, against what goes past it: of kFadeSamples, so that it's exact
  double cross_ = 0;  // of the block, against the one it takes over from
  int silence_ = 0;  // samples of it still to be played after it went quiet
  double took_ = 0;
  std::atomic<double> share_{0};
};

// Where a chain is doubled: from the first block that needs it to the last, so pedals in a row
// share one way up and one down. A block that isn't doubled there steps down and up by itself.
struct Stretch {
  int first = 0, last = -1;  // slots
  bool prompt = true;
  bool any() const { return last >= first; }
  bool holds(int slot) const { return slot >= first && slot <= last; }
  bool operator==(const Stretch &other) const {
    return any() ? first == other.first && last == other.last && prompt == other.prompt
                 : !other.any();
  }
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
  // so a slot may be in both. `seamless`: they play together for kWarm + kFade, at the cost of
  // both, with no gap; no slot may be in both. A preset asked for while one is coming takes its
  // place.
  enum class How { dip, seamless };
  void setAll(Slots slots, double guitar, double volumeDb, How how);
  void tidy();  // frees what's no longer played; call it now and then

  // any thread
  void setInterfaceLevel(double dbu) { volts_.set(fullScaleVolts(dbu)); }
  void setMute(bool on) { mute_.set(on ? 0 : 1); }
  // any thread but the audio's
  void setGuitarLevel(double gain) { levels_->guitar.set(gain); }  // its volume, loading nothing
  void setVolume(double db) { levels_->volume.set(fromDb(db) / fullScaleVolts(kDefaultDbu)); }

  // The filters where it's doubled: `prompt`, or every frequency in step. Any thread; it fades
  // over.
  void setPrompt(bool on) { prompt_ = on; }
  int latency() const { return wirings_[0].latency(prompt_); }  // samples, once up and back

  // The global EQ, after every preset and its volume (D-1054). Any thread turns it by its `set`; as
  // it is here it changes nothing.
  Eq output{Eq::controls()};

  // How loud it has been, for the window: the guitar as the sound card gives it and what the card
  // is to be given, both of its full scale (`out` can pass 1, where it's cut); and what goes into
  // each block that's watched and comes out of it, in volts.
  struct Side {
    Peak peak;
    Loudness loudness;
    Tape tape;  // the sound itself, while `taped`
  };
  struct Watched {
    std::atomic<const Block *> block{nullptr};  // null: none. Any thread; it's never looked into
    std::atomic<bool> taped{false};
    Side in, after;
  };
  static constexpr size_t kWatched = 3;
  struct Heard {
    Peak guitar, out;
    Tape guitarTape, outTape;  // in volts; of the card's full scale
    std::atomic<bool> guitarTaped{false}, outTaped{false};
    std::array<Watched, kWatched> blocks;
  };
  Heard heard;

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

  static constexpr int kRun = 256;  // samples between two looks at what's to change, at most

  // A line's way through its slots. When the stretch has to change where it'd be heard, the new way
  // plays beside the old one for a moment, the blocks hearing a mix of both that goes from one to
  // the other: each is still worked out once.
  class Wiring {
   public:
    void settle(const Slots &slots, bool prompt);
    void look(const Slots &slots, bool prompt);  // before each run: is another way wanted?
    bool changing() const { return changed_ >= 0; }
    bool ends(int slot) const {
      const Stretch &its = ways_[now_].stretch;
      return its.any() && (slot == its.first || slot == its.last);
    }
    bool readyFor(int slot) const { return !changing() && ways_[now_].stretch.holds(slot); }
    void follow(const Slots &from, const Slots &to);  // the same way through another list
    void begin(const double *x, int n);
    // `watched`: null when it isn't
    void stage(const Slots &slots, int slot, int at, int n, Watched *watched);
    void end(double *x, int n);
    int latency(bool prompt) const { return ways_[0].ends.latency(prompt); }

   private:
    struct Way {
      Stretch stretch;
      Doubler ends;
      double x[kRun], doubled[2 * kRun];
    };
    double guitar_[kRun];
    std::array<Way, 2> ways_;
    size_t now_ = 0;
    int changed_ = -1;  // samples since it began to
    double news_[kRun];
  };

  void takeSlots();
  bool takeLine();  // whether another line is taking over
  void process(double *x, int n);
  void play(const Slots &slots, Levels &levels, Wiring &wiring, double *x, int n);
  void cross(double *x, int n);
  void arrive();  // `line_` is what plays now

  // what a new line hears before it's heard
  static constexpr int kWarm = static_cast<int>(kRate * .04);

  std::atomic<bool> prompt_{true};
  Gain volts_{fullScaleVolts(kDefaultDbu)}, mute_{1};
  std::shared_ptr<Levels> levels_ = std::make_shared<Levels>();  // the last line's
  // the audio thread's
  std::shared_ptr<Levels> heard_ = levels_;
  std::array<Wiring, 2> wirings_;
  size_t wired_ = 0;  // the one of what plays; the other is for what takes over
  Line line_;  // taking over; once it has, what it took over from, to give back
  bool crossing_ = false;
  int crossed_ = 0;  // samples since it began
  Slots playing_, coming_;  // `coming_`: once taken over, what was played, to give back
  bool waiting_ = false;  // `coming_` waits for a slot of `playing_` to fade out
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
