// The player's own blocks as a list to choose from (D-1048). They come from no file, so there are
// no groups, stars nor names to change.
#pragma once
#include <functional>

#include "rig.h"
#include "shelf_list.h"

namespace player {

// What's said of one.
struct BuiltIn {
  Kind kind;
  const char *name, *does, *goes;  // `goes`: where in the chain it does best
  struct Fact {
    const char *what, *is;
  };
  Fact facts[2];
};
const BuiltIn &aboutBuiltIn(Kind kind);
juce::String settingOf(const Entry &its);  // what one in the chain is set to, in a word or a figure

class BuiltInList : public Rows {
 public:
  BuiltInList();
  void choose(std::optional<Kind> kind);
  // whether there's one in the chain: it's the most there can be, and its row says so
  void refresh(bool reverb);
  const std::optional<Kind> &chosen() const { return chosen_; }
  std::function<void(Kind)> picked, twice;  // clicked or come to by the arrows; and clicked again

 private:
  struct Row;
  std::optional<Kind> chosen_;
};

}  // namespace player
