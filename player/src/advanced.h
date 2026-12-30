// The window behind Advanced: the chain's quality, and what stays with this computer.
#pragma once
#include <memory>

#include "desk.h"
#include "presets.h"
#include "sound.h"

namespace player {

class Advanced : public Sheet {
 public:
  Advanced(Desk &desk, Presets &presets, Sound &sound, std::function<void(int)> coresChosen);
  ~Advanced() override;
  void refresh();  // when the chain has changed, and now and then for the cores
  void fit() override {}
  void resized() override;
  void paint(juce::Graphics &g) override;

 private:
  class Choice;
  Desk &desk_;
  Sound &sound_;
  std::unique_ptr<Choice> high_, saver_;
  Words own_{{}}, now_{{}, Theme::kText2, 12}, seamlessWords_;
  juce::TextButton back_{"All back to default"};
  OneOf cores_;
  Tick seamless_{"Seamless preset changes"};
};

}  // namespace player
