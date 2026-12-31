#include "sound_card.h"

namespace player {
namespace {

// JUCE's own, which makes itself as high as it needs: with many inputs it scrolls.
class Choice : public juce::Viewport {
 public:
  explicit Choice(juce::AudioDeviceManager &cards) : its_(cards, 1, 1, 1, 2, false, false, false, false) {
    setViewedComponent(&its_, false);
    setScrollBarsShown(true, false);
  }
  void resized() override {
    Viewport::resized();
    its_.setSize(getWidth() - getScrollBarThickness(), its_.getHeight());
  }

 private:
  juce::AudioDeviceSelectorComponent its_;
};

// The interface's level, after its name.
class Level : public juce::Component {
 public:
  Level(double dbu, std::function<void(double)> set) {
    level_.setTitle("Interface input level");
    level_.setSliderStyle(juce::Slider::IncDecButtons);
    level_.setRange(0, 30, 0.1);
    level_.setTextValueSuffix(" dBu");
    level_.setValue(dbu, juce::dontSendNotification);
    level_.onValueChange = [this, set = std::move(set)] { set(level_.getValue()); };
    addAndMakeVisible(level_);
  }
  void resized() override { level_.setBounds(186, 0, 170, getHeight()); }  // under JUCE's own
  void paint(juce::Graphics &g) override {
    const Theme &theme = themeOf(*this);
    theme.write(g, "Interface input level:", theme.text(13), Theme::kText, 0, 19, 180, juce::Justification::right);
  }

 private:
  juce::Slider level_;
};

}  // namespace

SoundCard::SoundCard(juce::AudioDeviceManager &cards, double dbu, std::function<void(double)> levelSet) : Sheet("Sound card", 580) {
  row(std::make_unique<Choice>(cards), 296);
  row(std::make_unique<Level>(dbu, std::move(levelSet)), 28);
  in_ = &row(std::make_unique<OutMeter>("In", "Your guitar, as the sound card gives it. When it clips, turn the interface's gain down"), 18);
  say("Plug your guitar into an instrument input (Inst or Hi-Z). There are two ways to set its level:");
  say("Exact: turn the interface's gain all the way down. 12.5 dBu is a good default; your interface's manual has its own, the maximum "
      "level of its instrument input. In stays low, and that's fine.");
  say("By the meter: set the level to 0 dBu, strum as hard as you ever do, and turn the gain up to just before In clips.");
  answer("Close", true, [this] { cancel(); });
}

}  // namespace player
