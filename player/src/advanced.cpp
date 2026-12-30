#include "advanced.h"

#include "quality.h"

namespace player {
namespace {

constexpr int kAdvancedWide = 880, kAdvancedHigh = 566;
constexpr int kLeft = 24, kLeftWide = 450, kRight = 512, kRightWide = 344, kTop = 58;
constexpr int kRowHigh = 34, kRowsHigh = 13 * kRowHigh / 2;  // six and a half: that there are more is seen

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
  void explain(const juce::String &more) { words_.say(more); }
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

// A pedal of the chain, and the quality it plays in.
class Advanced::Pedal : public juce::Component {
 public:
  Pedal(Desk &desk, const Entry &its) : id(its.id), called(desk.rig().nameOf(its)), onlyHigh(its.onlyHigh()), name_(called, Theme::kText), quality_(qualityOf(desk, its)) {
    name_.keepToOneLine();
    addAndMakeVisible(name_);
    addAndMakeVisible(*quality_);
  }
  bool isFor(const Rig &rig, const Entry &its) const { return its.id == id && rig.nameOf(its) == called && its.onlyHigh() == onlyHigh; }
  void show(const Entry &its) { showQuality(*quality_, its); }
  void resized() override {
    constexpr int kWide = 244, kBar = 14;  // the buttons, and room for the bar that scrolls
    quality_->setBounds(getWidth() - kBar - kWide, 4, kWide, 26);
    name_.setBounds(0, 8, getWidth() - kBar - kWide - 8, 20);
  }
  void paint(juce::Graphics &g) override {
    g.setColour(juce::Colour(Theme::kLine));
    g.fillRect(0, 0, getWidth() - 14, 1);
  }

 private:
  const int id;
  const juce::String called;
  const bool onlyHigh;
  Words name_;
  std::unique_ptr<OneOf> quality_;
};

Advanced::Advanced(Desk &desk, Presets &presets, Sound &sound, std::function<void(int)> coresChosen,
                   std::function<void(bool)> lowLatencyChosen)
    : Sheet("Advanced", kAdvancedWide, kAdvancedHigh), desk_(desk), sound_(sound),
      high_(std::make_unique<Choice>("High fidelity", "")),
      saver_(std::make_unique<Choice>("CPU saver", "A bit over half the work, and no added delay. Loud high notes get more false tones.")),
      seamlessWords_("Two presets, or your own amp and cab and the global ones, cross over with no gap. For that moment both are "
                     "worked out, which takes up to double the CPU: with a chain that's near the limit you may hear a crackle. Off, "
                     "there's a dip of about 20 ms.", Theme::kText2, 12),
      lowWords_("Pedals in a row add 0.06 ms of delay instead of 0.65. Turn it off if you're recording and will blend the sound "
                "with a clean track of the same guitar: every frequency is then delayed exactly the same.", Theme::kText2, 12),
      cores_(choices(), false, [this, coresChosen](int which) {
        coresChosen(which);
        refresh();
      }) {
  high_->onClick = [this] { desk_.change([](Rig &rig) { rig.setQuality(Quality::high); }); };
  saver_->onClick = [this] { desk_.change([](Rig &rig) { rig.setQuality(Quality::saver); }); };
  back_.onClick = [this] { desk_.change([](Rig &rig) { rig.setAll(rig.quality()); }); };
  seamless_.setToggleState(presets.how() == Chain::How::seamless, juce::dontSendNotification);
  seamless_.onClick = [this, &presets] { presets.setSeamless(seamless_.getToggleState()); };
  low_.onClick = [this, lowLatencyChosen] { lowLatencyChosen(low_.getToggleState()); };
  for (juce::Component *each : std::initializer_list<juce::Component *>{high_.get(), saver_.get(), &own_, &rows_, &now_, &cores_, &low_, &lowWords_, &seamless_, &seamlessWords_})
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
  high_->explain(juce::String("The pedals as true as they get. A row adds ") + (rig.lowLatency() ? "0.06" : "0.65") + " ms of delay.");
  low_.setToggleState(rig.lowLatency(), juce::dontSendNotification);
  saver_->setToggleState(rig.quality() == Quality::saver, juce::dontSendNotification);
  list();

  const int now = sound_.cores.now(), wanted = sound_.cores.choice;
  cores_.show(std::min(wanted, 1 + Team::most()));
  const char *const counts[] = {"one", "two", "three"};
  now_.say((sound_.buffer() == 0 ? juce::String() : juce::String("Now using ") + counts[now - 1] + ". ") +
           (sound_.team.refused() && wanted != 1 ? "The system didn't give the player another one with the priority that sound needs, so it stays on one."
                                                 : "The sound and the delay are the same whichever you pick."));
  resized();
}

// The rows are made again only when the pedals aren't the same: one of them may be what's asking.
void Advanced::list() {
  const Rig &rig = desk_.rig();
  std::vector<const Entry *> all;
  for (const Entry &each : rig.blocks())
    if (each.kind == Kind::pedal) all.push_back(&each);
  const bool same = std::equal(all.begin(), all.end(), pedals_.begin(), pedals_.end(),
                               [&](const Entry *its, const Pedal *row) { return row->isFor(rig, *its); });
  if (!same) {
    rows_.clear();
    pedals_.clear();
    for (const Entry *each : all) {
      auto row = std::make_unique<Pedal>(desk_, *each);
      pedals_.push_back(row.get());
      rows_.add(std::move(row), kRowHigh);
    }
  }
  bool own = false;
  for (size_t k = 0; k < all.size(); k++) {
    pedals_[k]->show(*all[k]);
    own = own || (!all[k]->onlyHigh() && all[k]->quality != Quality::usual);
  }
  own_.say(all.empty() ? "There's no pedal in the chain." : "Pedal by pedal. Default is the one chosen above.");
  back_.setVisible(own);
}

void Advanced::resized() {
  if (high_ == nullptr) return;
  Sheet::resized();
  high_->setBounds(kLeft, kTop + 52, kLeftWide, 60);
  saver_->setBounds(kLeft, kTop + 122, kLeftWide, 78);
  back_.setBounds(kLeft + kLeftWide - 140, kTop + 212, 140, 28);
  own_.setBounds(kLeft, kTop + 218, kLeftWide - 156, 20);
  rows_.setBounds(kLeft, kTop + 250, kLeftWide, kRowsHigh);
  cores_.setBounds(kRight, kTop + 66, 75 * static_cast<int>(choices().size()), 28);
  now_.setBounds(kRight, kTop + 104, kRightWide, 50);
  low_.setBounds(kRight, kTop + 178, kRightWide, 20);
  lowWords_.setBounds(kRight + 27, kTop + 203, kRightWide - 27, 92);
  seamless_.setBounds(kRight, kTop + 319, kRightWide, 20);
  seamlessWords_.setBounds(kRight + 27, kTop + 344, kRightWide - 27, 108);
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
  g.fillRect(kRight, kTop + 305, kRightWide, 1);
}

}  // namespace player
