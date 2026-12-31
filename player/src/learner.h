// The button that has a block listen to the guitar: a gate's Learn, a delay's Listen.
#pragma once
#include "desk.h"

namespace player {

class Learner : public juce::TextButton {
 public:
  Learner(Desk &desk, int id, const juce::String &name, const juce::String &tooltip);
  // Looks how far it is, some kLooks times a second. True once, when it's over.
  bool refresh();
  bool listening() const { return way_ >= 0; }
  void paintOverChildren(juce::Graphics &g) override;

  static constexpr int kLooks = 30;

 private:
  Desk &desk_;
  const int id_;
  const juce::String name_;
  double way_ = -1;  // how far; under 0: it isn't listening
  int heard_ = -1, still_ = 0;  // samples it had listened to, and looks since there were any more
};

}  // namespace player
