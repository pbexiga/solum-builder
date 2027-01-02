// The window behind Advanced: the chain's quality, and what stays with this computer.
#pragma once
#include <memory>

#include "desk.h"
#include "presets.h"
#include "shelf_list.h"
#include "sound.h"
#include "themes.h"

namespace player {

class Advanced : public Sheet {
 public:
  // `worn`: the theme's name. `live`: its waves move, where it has such.
  Advanced(Desk &desk, Presets &presets, Sound &sound, std::function<void(int)> coresChosen,
           std::function<void(bool)> lowLatencyChosen, const juce::String &worn,
           std::function<void(const ThemeChoice &)> themeChosen, bool live,
           std::function<void(bool)> liveChosen);
  ~Advanced() override;
  std::function<void()> askedAbout;  // for that window
  void refresh();  // when the chain has changed, and now and then for the cores
  void fit() override {}
  void resized() override;
  void paint(juce::Graphics &g) override;

 private:
  class Pedal;
  void list();
  Desk &desk_;
  Sound &sound_;
  OneOf which_;
  Words about_{{}, Theme::kText2, 12};  // that one
  juce::TextButton aboutIt_{"About"}, close_{"Close"};
  Rows rows_;  // the chain's pedals
  std::vector<Pedal *> pedals_;
  Words own_{{}}, now_{{}, Theme::kText2, 12}, seamlessWords_, lowWords_;
  juce::TextButton back_{"All back to default"};
  OneOf cores_;
  Words globals_[2]{Words{{}}, Words{{}}};  // the global amp's name, and the cab's
  juce::TextButton clear_[2];
  std::unique_ptr<Thrown> low_, seamless_;
  std::unique_ptr<ThemePicker> themes_;
};

}  // namespace player
