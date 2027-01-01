#include "themes.h"

#include <algorithm>

#include "LookData.h"
#include "backline.h"

namespace player {
namespace {

constexpr int kPictureWide = 166, kPictureHigh = 101, kNameHigh = 24, kApart = 20, kIn = 24, kDown = 14;
constexpr int kAround = 2;  // the edge of the one worn
const char *const kSays[] = {"Stays on this computer.", "Changes as you click."};

}  // namespace

std::vector<ThemeChoice> &themes() {
  static std::vector<ThemeChoice> all{
      {"Classic", "Quiet, with thin lines", [] { return std::make_unique<Theme>(); },
       juce::ImageFileFormat::loadFrom(LookData::classic_png, LookData::classic_pngSize)},
      {"Backline", "Painted steel that has been on the road", [] { return std::make_unique<Backline>(); },
       juce::ImageFileFormat::loadFrom(LookData::backline_png, LookData::backline_pngSize)}};
  return all;
}

const ThemeChoice &themeCalled(const juce::String &name) {
  const std::vector<ThemeChoice> &all = themes();
  const auto found = std::find_if(all.begin(), all.end(), [&](const ThemeChoice &each) { return each.name == name; });
  return found == all.end() ? all.front() : *found;
}

class ThemePicker::Card : public juce::Button {
 public:
  explicit Card(const ThemeChoice &its) : Button(its.name), choice(its) { setTooltip(its.about); }
  void paintButton(juce::Graphics &g, bool over, bool) override {
    const Theme &theme = themeOf(*this);
    const bool worn = getToggleState();
    const juce::Rectangle<float> area(kAround, kAround, kPictureWide, kPictureHigh);
    theme.picture(g, area, choice.picture, worn, over);
    const float y = area.getBottom() + 18;
    theme.write(g, choice.name, theme.text(13, worn), Theme::kText, area.getX(), y, area.getWidth());
    if (worn) theme.write(g, juce::String::charToString(0x2713) + " In use", theme.text(12), Theme::kHigh, area.getX(), y, area.getWidth(), juce::Justification::right);
    if (hasKeyboardFocus(false)) theme.focus(g, getLocalBounds().toFloat());
  }
  const ThemeChoice choice;
};

ThemePicker::ThemePicker(const juce::String &worn, std::function<void(const ThemeChoice &)> chosen) {
  for (const ThemeChoice &each : themes()) {
    Card &card = *cards_.emplace_back(std::make_unique<Card>(each));
    card.setToggleState(each.name == worn, juce::dontSendNotification);
    card.onClick = [this, &card, chosen] {
      for (const auto &one : cards_) one->setToggleState(one.get() == &card, juce::dontSendNotification);
      chosen(card.choice);
    };
    addAndMakeVisible(card);
  }
}

ThemePicker::~ThemePicker() = default;

// In the middle between the words and the window's edge.
void ThemePicker::resized() {
  const juce::Font font = themeOf(*this).text(12);
  float words = 0;
  for (const char *line : kSays) words = std::max(words, juce::GlyphArrangement::getStringWidth(font, line));
  const int count = static_cast<int>(cards_.size()), all = count * kPictureWide + (count - 1) * kApart;
  int x = (kIn + juce::roundToInt(words) + getWidth() - all) / 2;
  for (const auto &each : cards_) {
    each->setBounds(x - kAround, kDown - kAround, kPictureWide + 2 * kAround, kPictureHigh + 2 * kAround + kNameHigh);
    x += kPictureWide + kApart;
  }
}

void ThemePicker::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  theme.rule(g, {1, 0, static_cast<float>(getWidth() - 2), 1});
  theme.write(g, "THEME", theme.title(12, false).withExtraKerningFactor(.14f), Theme::kText, kIn, 30, 200);
  float y = 52;
  for (const char *line : kSays) {
    theme.write(g, line, theme.text(12), Theme::kText2, kIn, y, 200);
    y += 16;
  }
}

}  // namespace player
