#include "advanced.h"

namespace player {
namespace {

constexpr int kAdvancedWide = 880, kAdvancedHigh = 440;
constexpr int kLeft = 24, kLeftWide = 450, kRight = 512, kRightWide = 344, kTop = 58;

// Automatic, and as many as there are cores for.
juce::StringArray choices() {
  juce::StringArray out{"Automatic", "One", "Two", "Three"};
  out.removeRange(2 + Team::most(), out.size());
  return out;
}

}  // namespace

// One of two, with what it means under its name.
class Advanced::Choice : public juce::Button {
 public:
  Choice(const juce::String &name, const juce::String &more) : Button(name), words_(more) {
    words_.setInterceptsMouseClicks(false, false);
    addAndMakeVisible(words_);
  }
  void resized() override { words_.setBounds(42, 32, getWidth() - 54, getHeight() - 34); }
  void paintButton(juce::Graphics &g, bool over, bool) override {
    const Theme &theme = themeOf(*this);
    const auto all = getLocalBounds().toFloat();
    if (getToggleState()) theme.chosen(g, all);
    else theme.card(g, all, over);
    const auto dot = juce::Rectangle<float>(16, 16).withCentre({22, 22});
    g.setColour(juce::Colour(getToggleState() ? Theme::kHigh : Theme::kText2));
    g.drawEllipse(dot.reduced(.6f), 1.2f);
    if (getToggleState()) g.fillEllipse(dot.reduced(4.5f));
    theme.write(g, getButtonText(), theme.text(14), Theme::kText, 42, 26, all.getWidth() - 54);
    if (hasKeyboardFocus(true)) theme.focus(g, all);
  }

 private:
  Words words_;
};

Advanced::Advanced(Desk &desk, Presets &presets, Sound &sound, std::function<void(int)> coresChosen)
    : Sheet("Advanced", kAdvancedWide, kAdvancedHigh), desk_(desk), sound_(sound),
      high_(std::make_unique<Choice>("High fidelity", "The pedals as true as they get. Each adds 0.65 ms of delay.")),
      saver_(std::make_unique<Choice>("CPU saver", "A bit over half the work, and no added delay. Loud high notes get more false tones.")),
      seamlessWords_("Two presets, or your own amp and cab and the global ones, cross over with no gap. For that moment both are "
                     "worked out, which takes up to double the CPU: with a chain that's near the limit you may hear a crackle. Off, "
                     "there's a dip of about 20 ms.", Theme::kText2, 12),
      cores_(choices(), false, [this, coresChosen](int which) {
        coresChosen(which);
        refresh();
      }) {
  high_->onClick = [this] { desk_.change([](Rig &rig) { rig.setQuality(Quality::high); }); };
  saver_->onClick = [this] { desk_.change([](Rig &rig) { rig.setQuality(Quality::saver); }); };
  back_.onClick = [this] { desk_.change([](Rig &rig) { rig.setAll(rig.quality()); }); };
  seamless_.setToggleState(presets.how() == Chain::How::seamless, juce::dontSendNotification);
  seamless_.onClick = [this, &presets] { presets.setSeamless(seamless_.getToggleState()); };
  for (juce::Component *each : std::initializer_list<juce::Component *>{high_.get(), saver_.get(), &own_, &now_, &cores_, &seamless_, &seamlessWords_})
    addAndMakeVisible(each);
  addChildComponent(back_);
  answer("Close", true, [this] { cancel(); });
  refresh();
  resized();
}

Advanced::~Advanced() = default;

void Advanced::refresh() {
  const Rig &rig = desk_.rig();
  high_->setToggleState(rig.quality() == Quality::high, juce::dontSendNotification);
  saver_->setToggleState(rig.quality() == Quality::saver, juce::dontSendNotification);
  juce::StringArray own;
  for (const Entry &each : rig.blocks())
    if (each.kind == Kind::pedal && !each.onlyHigh() && each.quality != Quality::usual)
      own.add(rig.nameOf(each) + " (" + (each.quality == Quality::saver ? "CPU saver" : "High fidelity") + ")");
  own_.say(own.isEmpty() ? juce::String("No pedal has a setting of its own. That's changed on the pedal.")
                         : (own.size() == 1 ? juce::String("One pedal has its own setting: ") : juce::String(own.size()) + " pedals have their own setting: ") +
                               own.joinIntoString(", ") + ".");
  back_.setVisible(!own.isEmpty());

  const int now = sound_.cores.now(), wanted = sound_.cores.choice;
  cores_.show(std::min(wanted, 1 + Team::most()));
  const char *const counts[] = {"one", "two", "three"};
  now_.say((sound_.buffer() == 0 ? juce::String() : juce::String("Now using ") + counts[now - 1] + ". ") +
           (sound_.team.refused() && wanted != 1 ? "The system didn't give the player another one with the priority that sound needs, so it stays on one."
                                                 : "The sound and the delay are the same whichever you pick."));
  resized();
}

void Advanced::resized() {
  if (high_ == nullptr) return;
  Sheet::resized();
  high_->setBounds(kLeft, kTop + 52, kLeftWide, 60);
  saver_->setBounds(kLeft, kTop + 122, kLeftWide, 78);
  back_.setBounds(kLeft + kLeftWide - 140, kTop + 214, 140, 30);
  own_.setBounds(kLeft, kTop + 218, back_.isVisible() ? kLeftWide - 156 : kLeftWide, 104);
  cores_.setBounds(kRight, kTop + 66, 75 * static_cast<int>(choices().size()), 28);
  now_.setBounds(kRight, kTop + 104, kRightWide, 50);
  seamless_.setBounds(kRight, kTop + 178, kRightWide, 20);
  seamlessWords_.setBounds(kRight + 27, kTop + 203, kRightWide - 27, 124);
}

void Advanced::paint(juce::Graphics &g) {
  Sheet::paint(g);
  const Theme &theme = themeOf(*this);
  const auto part = [&](const char *name, const char *more, float x) {
    theme.write(g, name, theme.title(12, false).withExtraKerningFactor(.14f), Theme::kText, x, kTop + 16, 300);
    theme.write(g, more, theme.text(12), Theme::kText2, x, kTop + 38, 340);
  };
  part("QUALITY", "Saved with the preset", kLeft);
  part("THIS COMPUTER", "Processor cores that work the sound out", kRight);
  g.setColour(juce::Colour(Theme::kLine));
  g.fillRect(kRight - 20, kTop + 4, 1, kAdvancedHigh - kTop - 70);
  g.fillRect(kRight, kTop + 164, kRightWide, 1);
}

}  // namespace player
