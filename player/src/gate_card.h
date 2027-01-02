// The middle of a noise gate's card: whether it's open, and Listen (D-1048). It looks by itself,
// many times a second, as the lamp goes with the playing.
#pragma once
#include "learner.h"
#include "sheets.h"

namespace player {

class GateCard : public juce::Component, private juce::Timer {
 public:
  // `learned`: told when it's over, as the threshold may be another.
  GateCard(Desk &desk, int id, std::function<void()> learned);
  void refresh();
  void resized() override;
  void paint(juce::Graphics &g) override;

  static constexpr int kCardWide = 190, kCardHigh = 90;

 private:
  void timerCallback() override { refresh(); }

  Desk &desk_;
  const int id_;
  const std::function<void()> learned_;
  bool lit_ = false;
  Learner listen_;
  Words state_{"Closed"}, note_{"", Theme::kText3, 12};
};

}  // namespace player
