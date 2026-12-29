#pragma once
#include <juce_core/juce_core.h>

#include <array>
#include <memory>
#include <vector>

#include "chain.h"
#include "guitar.h"
#include "pedal.h"
#include "pedal_file.h"
#include "source.h"

namespace player {

enum class Kind { pedal, amp, cab, eq };
enum class Quality { usual, high, saver };  // `usual`: the rig's own, which is one of the other two

// A block as the person has it. Its address is its `id`, which nothing else in the rig ever has,
// and a control's is the block's id and the control's `ref`: for presets, and one day MIDI.
struct Entry {
  int id = 0;
  Kind kind = Kind::pedal;
  Source source;         // a pedal's, an amp's or a cab's file
  juce::String name;
  juce::StringArray types;  // a pedal's
  std::vector<Control> controls;  // where they are now
  bool on = true;        // its footswitch, or its On switch
  bool out = false;      // taken out: the sound goes past it, whatever `on` says
  bool buffered = false;  // a pedal bypassed: with a buffer, or true bypass
  Quality quality = Quality::usual;  // a pedal's
  int bypass = -1;       // the control that is the circuit's own bypass, or -1

  // Why it can't be played, when a saved rig named a file that's gone or damaged: the sound goes
  // past it until it's replaced, and how it was set is kept.
  juce::String problem;
  bool missing = false;  // `problem` is that its file isn't there

  // The circuit's own bypass is in it.
  bool heard() const { return problem.isEmpty() && !out && (on || bypass >= 0); }

 private:
  friend class Rig;
  std::shared_ptr<PedalFile> file;
  juce::var saved;  // its controls as they were saved, when it has a problem
  std::array<std::shared_ptr<Pedal>, 2> pedals;  // after a buffer, and with the pickup plugged in
  std::shared_ptr<Block> block;                  // an amp, a cab, an EQ
  std::shared_ptr<Slot> slot;
};

// The guitar, the blocks and how they're set, and the chain that plays them. Everything but
// `chain.process` is for one thread, never the audio's. What adds or replaces a block takes up to a
// tenth of a second, while the old sound plays on, and throws std::runtime_error with a message to
// show, having changed nothing. Knows nothing of windows or sound cards.
class Rig {
 public:
  Chain chain;

  const std::vector<Entry> &blocks() const { return blocks_; }
  const Entry *find(int id) const;
  const Entry *first(Kind kind) const;  // the amp, say; null when there's none

  // Puts a new block at `place`, 0 the first. One amp and one cab at most. Returns its id.
  int add(Kind kind, const juce::File &file, size_t place);
  int addEq(size_t place);
  int duplicate(int id);  // after it
  void remove(int id);
  void move(int id, size_t place);  // `place`: among the others
  // Another file in its place, of the same kind. A pedal keeps the controls that have the same
  // names where they are.
  void replace(int id, const juce::File &file);

  void turn(int id, size_t control, double place);
  void switchOn(int id, bool on);
  void takeOut(int id, bool out);
  void setBuffered(int id, bool buffered);
  void setQuality(int id, Quality quality);

  const Guitar &guitar() const { return guitar_; }
  void setGuitar(const Guitar &guitar);
  Quality quality() const { return quality_; }  // high or saver
  void setQuality(Quality quality);
  double volume() const { return volume_; }  // dB
  void setVolume(double db);

  int loadedBy() const { return loaded_; }  // the pedal that loads the pickup chosen; 0: none
  int delay() const;         // samples the whole chain delays the sound by; it changes with it
  bool muted(int id) const;  // the engine can't follow this pedal
  void restart(int id);      // from rest, a muted pedal
  void tidy();               // call it now and then: frees what's no longer played

  // All of it, to save and to put back. Files are by their path, taken from `folder` when it isn't
  // a full one. `load` takes the place of everything there is; a block that can't be played says
  // why in its `problem`.
  juce::var state() const;
  void load(const juce::var &state, const juce::File &folder);

 private:
  static Entry made(Kind kind, Source source);
  Entry &entry(int id);
  void insert(Entry entry, size_t place);
  template <class Change> void change(Change how);
  std::shared_ptr<Pedal> &pedal(Entry &entry, bool pickup);
  bool saver(const Entry &entry) const;
  int loading() const;
  void update();
  void prepare();

  std::vector<Entry> blocks_;
  Guitar guitar_;
  Quality quality_ = Quality::high;
  double volume_ = 0;
  int nextId_ = 1;
  int loaded_ = 0;  // the block that loads the pickup; 0: none
  Chain::Slots playing_;  // as the chain was last given
};

}  // namespace player
