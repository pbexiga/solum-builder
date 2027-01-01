// The left of a delay's card: Time with its tempo, Note with what comes of the two, and Listen
// (D-1050). It looks by itself, as Listen goes with the playing.
#pragma once
#include <memory>

#include "learner.h"
#include "sheets.h"

namespace player {

class DelayCard : public juce::Component, private juce::Timer {
 public:
  DelayCard(Desk &desk, int id);
  void refresh();
  void resized() override;
  void paint(juce::Graphics &g) override;

  static constexpr int kCardWide = 254, kCardHigh = 184;

 private:
  void timerCallback() override { refresh(); }
  void flash();  // the light by Time, once for each repeat

  Desk &desk_;
  const int id_;
  Knob time_;
  std::unique_ptr<Thrown> notes_;
  Words tempo_{"", Theme::kText3, 13}, apart_{"", Theme::kText3, 12}, note_{"", Theme::kText3, 12};
  Learner listen_;
  bool lit_ = false;
  double since_ = 0, way_ = 0;  // the last look, and how far it is to the next repeat, 0 to 1
};

}  // namespace player
