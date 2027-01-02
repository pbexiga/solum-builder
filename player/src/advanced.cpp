#include "advanced.h"

#include "quality.h"

namespace player {
namespace {

constexpr int kAdvancedWide = 880, kAdvancedHigh = 528;
constexpr int kLeft = 24, kLeftWide = 450, kRight = 512, kRightWide = 344, kTop = 58;
// four and a half: that there are more is seen
constexpr int kRowHigh = 34, kRowsHigh = 9 * kRowHigh / 2;
constexpr int kGlobal = kTop + 360;
constexpr Kind kPair[] = {Kind::amp, Kind::cab};

// Automatic, and as many as there are cores for.
juce::StringArray choices() {
  juce::StringArray out{"Automatic", "One", "Two", "Three"};
  out.removeRange(2 + Team::most(), out.size());
  return out;
}

}  // namespace

// A pedal of the chain, and the quality it plays in.
class Advanced::Pedal : public juce::Component {
 public:
  Pedal(Desk &desk, const Entry &its)
      : id(its.id),
        called(desk.rig().nameOf(its)),
        onlyHigh(its.onlyHigh()),
        name_(called, Theme::kText),
        quality_(qualityOf(desk, its)) {
    name_.keepToOneLine();
    addAndMakeVisible(name_);
    addAndMakeVisible(*quality_);
  }
  bool isFor(const Rig &rig, const Entry &its) const {
    return its.id == id && rig.nameOf(its) == called && its.onlyHigh() == onlyHigh;
  }
  void show(const Entry &its) { showQuality(*quality_, its); }
  void resized() override {
    constexpr int kWide = 244, kBar = 14;  // the buttons, and room for the bar that scrolls
    quality_->setBounds(getWidth() - kBar - kWide, 4, kWide, 26);
    name_.setBounds(0, 8, getWidth() - kBar - kWide - 8, 20);
  }
  void paint(juce::Graphics &g) override {
    themeOf(*this).rule(g, {0, 0, static_cast<float>(getWidth() - 14), 1});
  }

 private:
  const int id;
  const juce::String called;
  const bool onlyHigh;
  Words name_;
  std::unique_ptr<OneOf> quality_;
};

Advanced::Advanced(Desk &desk, Presets &presets, Sound &sound, std::function<void(int)> coresChosen,
                   std::function<void(bool)> lowLatencyChosen, const juce::String &worn,
                   std::function<void(const ThemeChoice &)> themeChosen, bool live,
                   std::function<void(bool)> liveChosen)
    : Sheet("Advanced", kAdvancedWide, kAdvancedHigh + ThemePicker::kHigh),
      desk_(desk),
      sound_(sound),
      which_({"High fidelity", "CPU saver"}, false,
             [this](int which) {
               desk_.change([which](Rig &rig) {
                 rig.setQuality(which == 0 ? Quality::high : Quality::saver);
               });
             }),
      seamlessWords_(
          "Two presets, or your own amp and cab and the global ones, cross over with no gap. For "
          "that moment both are "
          "worked out, which takes up to double the CPU: with a chain that's near the limit you "
          "may hear a crackle. Off, "
          "there's a dip of about 20 ms.",
          Theme::kText2, 12),
      lowWords_(
          "Pedals in a row add 0.06 ms of delay instead of 0.65. Turn it off if you're recording "
          "and will blend the sound "
          "with a clean track of the same guitar: every frequency is then delayed exactly the "
          "same.",
          Theme::kText2, 12),
      cores_(choices(), false, [this, coresChosen](int which) {
        coresChosen(which);
        refresh();
      }) {
  which_.even();
  for (size_t k = 0; k < 2; k++) {
    clear_[k].setButtonText("Clear");
    clear_[k].setTitle(k == 0 ? "Clear the global amp" : "Clear the global cab");
    clear_[k].onClick = [this, k] { desk_.change([k](Rig &rig) { rig.clearGlobal(kPair[k]); }); };
    globals_[k].keepToOneLine();
    addAndMakeVisible(globals_[k]);
    addAndMakeVisible(clear_[k]);
  }
  back_.onClick = [this] { desk_.change([](Rig &rig) { rig.setAll(rig.quality()); }); };
  seamless_ = onOff("Seamless preset changes", "", presets.how() == Chain::How::seamless,
                    [&presets](bool on) { presets.setSeamless(on); });
  low_ = onOff("Low latency", "", desk.rig().lowLatency(),
               [lowLatencyChosen](bool on) { lowLatencyChosen(on); });
  aboutIt_.onClick = [this] {
    if (askedAbout) askedAbout();
  };
  close_.onClick = [this] { cancel(); };
  for (juce::Component *each : std::initializer_list<juce::Component *>{
           &which_, &about_, &aboutIt_, &close_, &own_, &rows_, &now_, &cores_, low_.get(),
           &lowWords_, seamless_.get(), &seamlessWords_})
    addAndMakeVisible(each);
  addChildComponent(back_);
  addAndMakeVisible(*(themes_ = std::make_unique<ThemePicker>(worn, std::move(themeChosen), live,
                                                              std::move(liveChosen))));
  refresh();
  resized();
}

Advanced::~Advanced() = default;

void Advanced::refresh() {
  const Rig &rig = desk_.rig();
  const bool high = rig.quality() == Quality::high;
  which_.show(high ? 0 : 1);
  about_.say(high ? juce::String("The pedals as true as they get. A row adds ") +
                        (rig.lowLatency() ? "0.06" : "0.65") + " ms of delay."
                  : juce::String("A bit over half the work, and no added delay. Loud high notes "
                                 "get more false tones."));
  low_->show(rig.lowLatency() ? 1 : 0);
  list();
  for (size_t k = 0; k < 2; k++) {
    const Entry *its = rig.globalOne(kPair[k]);
    globals_[k].say((k == 0 ? "Amp: " : "Cab: ") +
                    (its == nullptr ? juce::String("None") : its->name));
    globals_[k].tint(its == nullptr ? Theme::kText2 : Theme::kText);
    clear_[k].setEnabled(its != nullptr);
  }

  const int now = sound_.cores.now(), wanted = sound_.cores.choice;
  cores_.show(std::min(wanted, 1 + Team::most()));
  const char *const counts[] = {"one", "two", "three"};
  now_.say((sound_.buffer() == 0 ? juce::String()
                                 : juce::String("Now using ") + counts[now - 1] + ". ") +
           (sound_.team.refused() && wanted != 1
                ? "The system didn't give the player another one with the priority that sound "
                  "needs, so it stays on one."
                : "The sound and the delay are the same whichever you pick."));
  resized();
}

// The rows are made again only when the pedals aren't the same: one of them may be what's asking.
void Advanced::list() {
  const Rig &rig = desk_.rig();
  std::vector<const Entry *> all;
  for (const Entry &each : rig.blocks())
    if (each.kind == Kind::pedal) all.push_back(&each);
  const bool same =
      std::equal(all.begin(), all.end(), pedals_.begin(), pedals_.end(),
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
  own_.say(all.empty() ? "There's no pedal in the chain."
                       : "Pedal by pedal. Default is the one chosen above.");
  back_.setVisible(own);
}

void Advanced::resized() {
  if (low_ == nullptr) return;
  Sheet::resized();
  close_.setBounds(getWidth() - 84, 8, 68, 28);
  aboutIt_.setBounds(close_.getX() - 76, 8, 68, 28);
  which_.setBounds(kLeft, kTop + 66, 240, 28);
  about_.setBounds(kLeft, kTop + 104, kLeftWide, 36);
  back_.setBounds(kLeft + kLeftWide - 140, kTop + 154, 140, 28);
  own_.setBounds(kLeft, kTop + 160, kLeftWide - 156, 20);
  rows_.setBounds(kLeft, kTop + 192, kLeftWide, kRowsHigh);
  for (int k = 0; k < 2; k++) {
    const int y = kGlobal + 28 + k * kRowHigh;
    globals_[k].setBounds(kLeft, y + 4, kLeftWide - 90, 20);
    clear_[k].setBounds(kLeft + kLeftWide - 74, y, 74, 26);
  }
  cores_.setBounds(kRight, kTop + 66, 75 * static_cast<int>(choices().size()), 28);
  now_.setBounds(kRight, kTop + 104, kRightWide, 50);
  low_->setBounds(kRight, kTop + 178, kRightWide, 20);
  lowWords_.setBounds(kRight + 37, kTop + 203, kRightWide - 37, 92);
  seamless_->setBounds(kRight, kTop + 319, kRightWide, 20);
  seamlessWords_.setBounds(kRight + 37, kTop + 344, kRightWide - 37, 108);
  themes_->setBounds(0, kAdvancedHigh, getWidth(), ThemePicker::kHigh);
}

void Advanced::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  theme.hung(g, getLocalBounds().toFloat(), getTitle(), kLeft);
  const juce::Font heading = theme.title(12, false).withExtraKerningFactor(.14f);
  const auto part = [&](const char *name, const char *more, float x) {
    theme.write(g, name, heading, Theme::kText, x, kTop + 16, 300);
    theme.write(g, more, theme.text(12), Theme::kText2, x, kTop + 38, 340);
  };
  part("QUALITY", "Saved with the preset", kLeft);
  part("THIS COMPUTER", "Processor cores that work the sound out", kRight);
  theme.rule(g, {kLeft, kGlobal, kLeftWide, 1});
  theme.write(g, "GLOBAL AMP AND CAB", heading, Theme::kText, kLeft, kGlobal + 18, 250);
  theme.write(g, "Kept on this computer", theme.text(12), Theme::kText2, kLeft + 200, kGlobal + 18,
              240);
  theme.rule(g, {kRight - 20, kTop + 4, 1, kAdvancedHigh - kTop - 24});
  for (const float y : {164.0f, 305.0f}) theme.rule(g, {kRight, kTop + y, kRightWide, 1});
}

}  // namespace player
