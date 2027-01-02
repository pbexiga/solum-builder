#pragma once
#include <juce_core/juce_core.h>

#include <array>
#include <map>
#include <memory>
#include <optional>
#include <vector>

#include "chain.h"
#include "eq.h"
#include "guitar.h"
#include "pedal.h"
#include "pedal_file.h"
#include "shelf.h"
#include "source.h"

namespace player {

enum class Kind { pedal, amp, cab, eq, gate, delay, reverb };
// one of each at most
inline bool paired(Kind kind) { return kind == Kind::amp || kind == Kind::cab; }
// the player's own: from no file
inline bool builtIn(Kind kind) {
  return kind == Kind::eq || kind == Kind::gate || kind == Kind::delay || kind == Kind::reverb;
}
// not a built-in one
inline Shelf shelfOf(Kind kind) {
  return kind == Kind::amp ? Shelf::amps : kind == Kind::cab ? Shelf::cabs : Shelf::pedals;
}
// not the presets'
inline Kind kindOn(Shelf shelf) {
  return shelf == Shelf::amps ? Kind::amp : shelf == Shelf::cabs ? Kind::cab : Kind::pedal;
}
inline constexpr size_t kMostBlocks = 16;  // the amp, the cab and the built-in ones counted
inline constexpr double kLeastVolume = -60, kMostVolume = 12, kNewVolume = -12;  // dB

enum class Quality { usual, high, saver };  // `usual`: the rig's own, which is one of the other two

// A block as the person has it. Its address is its `id`, which nothing else in the rig ever has,
// and a control's is the block's id and the control's `ref`: for presets, and one day MIDI.
struct Entry {
  int id = 0;
  Kind kind = Kind::pedal;
  Source source;  // a pedal's, an amp's or a cab's file; a built-in one has none
  juce::String name;
  juce::StringArray types;  // a pedal's
  std::vector<Control> controls;  // where they are now
  bool on = true;  // its footswitch, or its On switch
  bool buffered = false;  // a pedal bypassed: with a buffer, or true bypass
  Quality quality = Quality::usual;  // a pedal's
  EqView view;  // an EQ's
  int bypass = -1;  // the control that is the circuit's own bypass, or -1
  int bypassed = 1;  // that one's position where the pedal is bypassed
  int placeFor(bool isOn) const { return isOn ? 1 - bypassed : bypassed; }

  // Why it can't be played, when a saved rig named a file that's gone or damaged: the sound goes
  // past it until it's replaced, and how it was set is kept.
  juce::String problem;
  bool missing = false;  // `problem` is that its file isn't there
  // What's said of a missing one: by its name, as where it was may be on somebody else's computer.
  juce::String needs() const {
    return (source.called.isEmpty() ? juce::String() : "It needs " + source.called + ". ") +
           "The sound goes past it.";
  }

  // A pedal that cuts out in CPU saver: it always plays in high fidelity, whatever `quality` says.
  bool onlyHigh() const { return file != nullptr && !file->saver; }

  // To the pickup or the pedal plugged into it, as a fuzz does.
  bool reacts() const { return file != nullptr && file->reacts; }

  // The circuit's own bypass is in it.
  bool heard() const { return problem.isEmpty() && (on || bypass >= 0); }

  // The sound still goes through it: bypassed, a delay whose Tails are on rings out.
  bool played() const {
    return heard() || (problem.isEmpty() && block != nullptr && block->ringsOn());
  }

  // The global amp or cab, in the place of the preset's own; and that one's name, if it has one.
  bool global = false;
  juce::String instead;

 private:
  friend class Rig;
  bool bare = false;  // an amp's or a cab's place, with nothing in it
  std::shared_ptr<PedalFile> file;
  juce::var saved;  // its controls as they were saved, when it has a problem
  std::array<std::shared_ptr<Pedal>, 2> pedals;  // after a buffer, and with the pickup plugged in
  std::shared_ptr<Block> block;  // any but a pedal
  std::shared_ptr<Slot> slot;
};

// The guitar, the blocks and how they're set, and the chain that plays them. Everything but
// `chain.process` is for one thread, never the audio's. What adds or replaces a block takes up to a
// tenth of a second, while the old sound plays on, and throws std::runtime_error with a message to
// show, having changed nothing. Knows nothing of windows or sound cards.
class Rig {
 public:
  Chain chain;

  Rig();

  // What's heard, in order: with the global amp and cab on, those instead of the preset's own.
  const std::vector<Entry> &blocks() const { return blocks_; }
  const Entry *find(int id) const;
  const Entry *first(Kind kind) const;  // the amp, say; null when there's none

  // Where a new one nearly always belongs, as if block `but` weren't there. `types`: a pedal's.
  size_t usualPlace(Kind kind, const juce::StringArray &types = {}, int but = 0) const;
  void settle(int id);  // moves it there
  // Puts a new block at `place`, 0 the first. One amp, one cab and one reverb at most. Returns its
  // id.
  int add(Kind kind, const juce::File &file, size_t place) {
    return add(kind, readSource(file), place);
  }
  int add(Kind kind, Source source, size_t place);  // `source`: none for a built-in one
  // Throws when no more of this kind goes in: there are kMostBlocks already, the amp's and the
  // cab's places counted, whether or not they're heard now.
  void needRoom(Kind kind) const;
  int duplicate(int id);  // after it
  void remove(int id);
  void move(int id, size_t place);  // `place`: among the others
  // Another file in its place, of the same kind. A pedal written from the same circuit, by its id,
  // keeps the controls both have where they are; any other starts as its file has it.
  void replace(int id, const juce::File &file) {
    replaceWith(id, entry(id).kind, readSource(file), &entry(id));
  }

  // Choosing by ear (D-1034): a file, or a built-in block, heard in the place of block `id`, or
  // with 0 in a new one at `place`, until it's kept or given up; another takes the place of the one
  // before it. Each is set as if it were the first. When one can't be played, all is as it was
  // before any. Returns the block's id.
  int tryOut(Kind kind, int id, Source source, size_t place);
  void keepTried() { before_.reset(); }
  void giveUp();  // all as it was before any
  bool trying() const { return before_.has_value(); }

  void turn(int id, size_t control, double place);
  void switchOn(int id, bool on);
  void setBuffered(int id, bool buffered);
  void setView(int id, const EqView &view);  // an EQ's
  void setQuality(int id, Quality quality);

  const Guitar &guitar() const { return guitar_; }
  void setGuitar(const Guitar &guitar);
  Quality quality() const { return quality_; }  // high or saver
  bool saver(const Entry &entry) const;  // a pedal plays in CPU saver
  void setQuality(Quality quality);
  void setAll(Quality quality);  // the same, and no pedal has one of its own
  // The computer's own, not the preset's: a tenth of the delay in high fidelity (D-1044).
  bool lowLatency() const { return lowLatency_; }
  void setLowLatency(bool on);
  double volume() const { return volume_; }  // dB
  void setVolume(double db);

  int loadedBy() const { return loaded_; }  // the pedal that loads the pickup chosen; 0: none
  // Whether this pedal, where it stands, loads the pickup chosen, or would once it's on.
  bool loadsFrom(int id) const;
  // Buffered: the pedal that would load a pickup, when its file says it sounds clearly different
  // with one, else null.
  const Entry *feelsGuitar() const;
  // Its name without what's in brackets, unless another block's would then be the same.
  juce::String nameOf(const Entry &entry) const;
  int delay() const;  // samples the whole chain delays the sound by; it changes with it
  // And one block. Pedals in high fidelity with nothing else heard between them share one: it's the
  // first one's, and `shared` says of each of the others that it's in it.
  struct Delay {
    int samples = 0;
    bool shared = false;
  };
  Delay delay(int id) const { return delays().at(id); }
  bool muted(int id) const;  // the engine can't follow this pedal
  // The blocks whose levels the chain tells (`Chain::Heard`), however they're moved or made again;
  // 0: none.
  void watch(size_t which, int id);
  int watched(size_t which) const { return watched_[which]; }
  // The peak, in volts, past which what goes into a block is a lot: what the amp's capture takes as
  // full, and the usual most for any other. That's about as far as a pedal on 9 V can
  // swing, and with Volume at 0 dB the sound card's full scale.
  static inline const double kUsualMost = fullScaleVolts(kDefaultDbu);
  double most(int id) const;
  // how many times what comes to a block goes into it: the amp's Input, while it's on
  double trimmed(int id) const;
  double share(int id) const;  // of the time a buffer lasts, that the block takes
  void restart(int id);  // from rest, a muted pedal
  bool gateOpen(int id) const;  // a noise gate
  // A gate's or a delay's Listen: `tidy` puts what it finds where it's to be. `learning`: how far
  // it is, 0 to 1, or under 0 when it isn't. Switched off it stops.
  void learn(int id, bool on);
  double learning(int id) const;
  int listened(int id) const;  // samples, as Listener has it
  // call it now and then: frees what's no longer played, and keeps what a block learned
  void tidy();

  // The global amp and cab (D-1030): a pair of the computer's own, which with the switch on is
  // heard in the place of the preset's. What replaces, turns or removes an amp or a cab is then
  // done to the pair; where they stand, and whether they're on, stays the preset's.
  // In a preset that has no amp, or no place for one, the global one isn't heard (D-1085).
  bool global() const { return global_; }
  void setGlobal(bool on, Chain::How how);
  Package pair() const;  // to save: its blocks alone
  void setPair(const Package &pair);  // before it's heard
  // The global one that isn't heard, as the preset has no place for it; null: there's none such.
  const Entry *waiting(Kind kind) const;
  void makePlace(Kind kind);  // in the preset, for the one that waits
  const Entry *globalOne(Kind kind) const;  // heard or not; null: there's none
  void clearGlobal(Kind kind);
  void useInPreset(Kind kind);  // the global one becomes the preset's own too
  bool hasOwn(Kind kind) const;  // the preset does, heard or not

  // All that's the preset's, to save and to put back: as with the global pair off, whether or not
  // it is. `load` takes the place of everything but the pair, faded as `how` has it; a block that
  // can't be played says why in its `problem`.
  Package state() const;
  void load(const Package &preset, Chain::How how = Chain::How::dip);
  // The share of a buffer of so many samples that working `preset` out would take at its busiest,
  // on so many cores, with the global pair if it's on: made apart from what's playing and timed on
  // a hard-picked note. About a tenth of a second, more for a long chain.
  double wouldTake(const Package &preset, int buffer, int cores) const;
  // It with every pedal in CPU saver, whatever they had of their own.
  static Package inSaver(const Package &preset);
  // From a file by hand, for the tests: `file` is a path, taken from `folder` when it isn't a
  // full one.
  void load(const juce::var &state, const juce::File &folder);
  // An empty chain at the usual volume; the guitar's pickup and the quality stay.
  void clear(Chain::How how);
  // Whether a file can be played as this kind: throws what's wrong with it.
  static void check(Kind kind, const Source &source);

 private:
  using Fade = std::optional<Chain::How>;  // of the whole chain; none: each block where it stands

  static Entry made(Kind kind, Source source);
  static void fill(Entry &entry);  // the block of any but a pedal, new
  // `usual`: its rig's
  static Entry read(const juce::var &from, const std::vector<Source> &files, Quality usual);
  static Entry *of(Kind kind, std::vector<Entry> &in);
  // with nothing of this one's but its numbers and pair
  std::unique_ptr<Rig> made(const Package &preset) const;
  std::vector<Entry *> line();
  Entry &entry(int id);  // what's heard
  Entry &place(int id);  // where it stands in the preset: the same, but for the global pair
  void needNoReverb(Kind kind, int id) const;
  // set as `like` was; null: as new
  void replaceWith(int id, Kind kind, Source source, const Entry *like);
  void putIn(Entry entry, size_t place);
  void insert(Entry entry, size_t place);
  void putPlace(Kind kind, size_t place);
  bool hasPlace(Kind kind) const;
  template <class Change>
  void change(Change how, Fade whole = {});
  template <class Set>
  void remakeWhere(Set set);
  std::shared_ptr<Pedal> &pedal(Entry &entry, bool pickup);
  static int loading(const std::vector<const Entry *> &line, const Guitar &guitar);
  void update(Fade whole = {});
  void prepare();
  std::map<int, Delay> delays() const;  // by their ids

  std::vector<Entry> all_;  // the preset's
  std::array<Entry, 2> pair_;  // the global amp and cab; bare: none
  bool global_ = false;
  struct Before {
    std::vector<Entry> all;
    std::array<Entry, 2> pair;
    int id = 0;  // the block that's tried now
    bool added = false;
  };
  std::optional<Before> before_;  // anything was tried
  std::vector<Entry> blocks_;  // what's heard, for whoever asks
  Guitar guitar_;
  Quality quality_ = Quality::high;
  bool lowLatency_ = true;
  double volume_ = 0;
  int nextId_ = 1;
  std::array<int, Chain::kWatched> watched_{};
  int loaded_ = 0;  // the block that loads the pickup; 0: none
  Chain::Slots playing_;  // as the chain was last given
};

}  // namespace player
