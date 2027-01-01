// The themes there are, and where one is picked (D-1064).
#pragma once
#include <functional>
#include <memory>
#include <vector>

#include "widgets.h"

namespace player {

struct ThemeChoice {
  juce::String name, about;
  std::function<std::unique_ptr<Theme>()> make;
  juce::Image picture;  // the whole window in it, twice as large as its card (player/README.md)
};
std::vector<ThemeChoice> &themes();  // the first is the one worn when none is set
const ThemeChoice &themeCalled(const juce::String &name);  // the first, when there's none of that name

// Each with its picture, the one worn marked. Only for where there's more than one.
class ThemePicker : public juce::Component {
 public:
  static constexpr int kHigh = 152;
  ThemePicker(const juce::String &worn, std::function<void(const ThemeChoice &)> chosen);
  ~ThemePicker() override;
  void resized() override;
  void paint(juce::Graphics &g) override;

 private:
  class Card;
  std::vector<std::unique_ptr<Card>> cards_;
};

}  // namespace player
