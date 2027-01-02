#include "themes.h"

#include <algorithm>
#include <cmath>

#include "LookData.h"
#include "backline.h"
#include "calm.h"
#include "river.h"

namespace player {
namespace {

constexpr int kPictureWide = 166, kPictureHigh = 101, kNameHigh = 24, kApart = 20, kIn = 24,
              kDown = 14;
constexpr int kAround = 6;  // the edge of the one worn
const char *const kSays[] = {"Stays on this computer.", "Changes as you click."};

}  // namespace

std::vector<ThemeChoice> &themes() {
  static std::vector<ThemeChoice> all{
      {"Classic", "Quiet, with thin lines", [] { return std::make_unique<Theme>(); },
       juce::ImageFileFormat::loadFrom(LookData::classic_png, LookData::classic_pngSize)},
      {"Backline", "Painted steel that has been on the road",
       [] { return std::make_unique<Backline>(); },
       juce::ImageFileFormat::loadFrom(LookData::backline_png, LookData::backline_pngSize)},
      {"River", "The signal runs through it", [] { return std::make_unique<River>(); },
       juce::ImageFileFormat::loadFrom(LookData::river_png, LookData::river_pngSize),
       River::onPicture}};
  return all;
}

const ThemeChoice &themeCalled(const juce::String &name) {
  const std::vector<ThemeChoice> &all = themes();
  const auto found = std::find_if(all.begin(), all.end(),
                                  [&](const ThemeChoice &each) { return each.name == name; });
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
    if (choice.lines) choice.lines(g, area, live);
    const float y = area.getBottom() + 18;
    theme.write(g, choice.name, theme.text(13, worn), Theme::kText, area.getX(), y,
                area.getWidth());
    if (worn)
      theme.write(g, juce::String::charToString(0x2713), theme.text(13), Theme::kHigh,
                  area.getX() +
                      juce::GlyphArrangement::getStringWidth(theme.text(13, true), choice.name) + 6,
                  y, 20);
    if (hasKeyboardFocus(false)) theme.focus(g, getLocalBounds().toFloat());
  }
  const ThemeChoice choice;
  std::optional<Theme::Live> live;  // its lines are moving
};

ThemePicker::ThemePicker(const juce::String &worn, std::function<void(const ThemeChoice &)> chosen,
                         bool live, std::function<void(bool)> liveChosen)
    : live_(live) {
  for (const ThemeChoice &each : themes()) {
    Card &card = *cards_.emplace_back(std::make_unique<Card>(each));
    card.setToggleState(each.name == worn, juce::dontSendNotification);
    card.onClick = [this, &card, chosen] {
      for (const auto &one : cards_)
        one->setToggleState(one.get() == &card, juce::dontSendNotification);
      refresh();
      chosen(card.choice);
    };
    addAndMakeVisible(card);
  }
  moves_ = onOff("Live waves", "They move as you play. It takes a little more of the processor",
                 live, [this, liveChosen](bool on) {
                   live_ = on;
                   refresh();
                   liveChosen(on);
                 });
  addAndMakeVisible(*moves_);
  refresh();
}

// The switch is for the theme worn, and its picture shows what it does.
void ThemePicker::refresh() {
  bool moves = false;
  for (const auto &each : cards_) {
    if (!each->choice.lines) continue;
    const bool worn = each->getToggleState();
    moves_->setEnabled(worn && !calm());
    moves_->setAlpha(moves_->isEnabled() ? 1.0f : .45f);
    moves = worn && live_ && !calm();
    each->live = moves ? std::optional<Theme::Live>(Theme::Live{}) : std::nullopt;
    each->repaint();
  }
  if (!moves) return stopTimer();
  since_ = juce::Time::getMillisecondCounterHiRes();
  startTimerHz(15);
}

// As if a chord were struck every other second.
void ThemePicker::timerCallback() {
  const double at = (juce::Time::getMillisecondCounterHiRes() - since_) / 1000;
  for (const auto &each : cards_) {
    if (!each->live) continue;
    each->live = Theme::Live{static_cast<float>(.75 * std::exp(-1.2 * std::fmod(at, 2))),
                             static_cast<float>(std::fmod(at, juce::MathConstants<double>::twoPi))};
    each->repaint(kAround, kAround + 9, kPictureWide, 9);
  }
}

ThemePicker::~ThemePicker() = default;

// In the middle between the words and the window's edge.
void ThemePicker::resized() {
  if (moves_ == nullptr) return;
  const juce::Font font = themeOf(*this).text(12);
  float words = 0;
  for (const char *line : kSays)
    words = std::max(words, juce::GlyphArrangement::getStringWidth(font, line));
  const int count = static_cast<int>(cards_.size()),
            all = count * kPictureWide + (count - 1) * kApart;
  int x = (kIn + juce::roundToInt(words) + getWidth() - all) / 2;
  for (const auto &each : cards_) {
    each->setBounds(x - kAround, kDown - kAround, kPictureWide + 2 * kAround,
                    kPictureHigh + 2 * kAround + kNameHigh);
    const int wide = 38 + juce::roundToInt(std::ceil(
                              juce::GlyphArrangement::getStringWidth(font, moves_->getName())));
    if (each->choice.lines)
      moves_->setBounds(x + kPictureWide - wide, kDown + kPictureHigh + 4, wide, 20);
    x += kPictureWide + kApart;
  }
}

void ThemePicker::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  theme.rule(g, {1, 0, static_cast<float>(getWidth() - 2), 1});
  theme.write(g, "THEME", theme.title(12, false).withExtraKerningFactor(.14f), Theme::kText, kIn,
              30, 200);
  float y = 52;
  for (const char *line : kSays) {
    theme.write(g, line, theme.text(12), Theme::kText2, kIn, y, 200);
    y += 16;
  }
}

}  // namespace player
