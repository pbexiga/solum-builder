// The window about the files that aren't in a preset nor to be found (D-1031): one answer for each,
// and nothing opens until they all have one.
#pragma once
#include <functional>
#include <vector>

#include "desk.h"
#include "preset.h"
#include "sheets.h"

namespace player {

class LostFiles : public Sheet {
 public:
  // `open` is told the preset with the answers in it.
  LostFiles(Desk &desk, Preset preset, std::vector<Lost> lost, std::function<void(const Preset &)> open);

 private:
  enum class Answer { none, found, swapped, anyway, leftOut, kept };
  struct File {
    Lost lost;
    Kind kind = Kind::pedal;
    Answer answer = Answer::none;
    Source source;          // the one chosen
    juce::var controls;     // `kept`: how it's set now
    juce::String said;      // what's wrong with the last one tried
  };
  class Card;

  void locate(size_t which, bool same);
  void answer(size_t which, Answer answer, const Source &source);
  void keepMine();
  bool canKeep(const File &file) const;
  void refresh();
  Preset answered() const;

  Desk &desk_;
  const Preset preset_;
  std::vector<File> files_;
  std::vector<Card *> cards_;
  juce::TextButton *open_ = nullptr;
};

}  // namespace player
