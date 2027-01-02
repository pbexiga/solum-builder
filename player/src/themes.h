// The themes there are, and where one is picked (D-1064).
#pragma once
#include <functional>
#include <memory>
#include <optional>
#include <vector>

#include "widgets.h"

namespace player {

struct ThemeChoice {
  juce::String name, about;
  std::function<std::unique_ptr<Theme>()> make;
  juce::Image picture;  // the whole window in it, twice as large as its card (player/README.md)
  // the chain's, over the picture, in a theme where they can move; `live`: they do
  std::function<void(juce::Graphics &, juce::Rectangle<float>, const std::optional<Theme::Live> &)>
      lines{};
};
std::vector<ThemeChoice> &themes();  // the first is the one worn when none is set
// the first, when there's none of that name
const ThemeChoice &themeCalled(const juce::String &name);

// Each with its picture, the one worn marked; beside the name of one whose lines can move, whether
// they do.
class ThemePicker : public juce::Component, private juce::Timer {
 public:
  static constexpr int kHigh = 152;
  ThemePicker(const juce::String &worn, std::function<void(const ThemeChoice &)> chosen, bool live,
              std::function<void(bool)> liveChosen);
  ~ThemePicker() override;
  void resized() override;
  void paint(juce::Graphics &g) override;

 private:
  class Card;
  void timerCallback() override;
  void refresh();
  bool live_;
  double since_ = 0;  // the lines began, ms
  std::unique_ptr<Thrown> moves_;
  std::vector<std::unique_ptr<Card>> cards_;
};

}  // namespace player
