#include "sound_card.h"

#include <algorithm>
#include <array>
#include <cmath>

namespace player {
namespace {

constexpr int kWide = 500, kSide = 20, kHead = Theme::kBand, kBand = 122, kFoot = 52;
constexpr int kNames = 72;  // the names' column
constexpr int kList = 32, kButtons = 30, kLevel = 178;  // high
constexpr int kInLevel = 124;  // from the left to what's beside the level's knob
constexpr size_t kMost = 7;  // buttons in a line

}  // namespace

// The card's own delay, in and then out, without the pedals': in all, and each on a bar of 20 ms or
// as much as there is, a line every 5. Or, over the bar, what's the matter with the card.
class SoundCard::Band : public juce::Component, public juce::SettableTooltipClient {
 public:
  Band() {
    setTooltip(
        "Only the sound going into the card and coming out of it. Delay, in the bottom line, has "
        "the pedals' too");
    for (Part &each : parts_) addAndMakeVisible(each.words);
    for (Words *each : {&total_, &wrong_}) addAndMakeVisible(each);
    wrong_.centre();
  }
  void show(double in, double out) {
    const bool plays = in >= 0;
    const std::array<double, 2> now{plays ? in : 0, plays ? out : 0};
    const juce::String total =
        plays ? juce::String(1000 * (in + out), 1) + " ms" : juce::String("-");
    bool same = total == total_.said();
    for (size_t k = 0; k < now.size(); k++) {
      const juce::String words =
          parts_[k].name + " " +
          (plays ? juce::String(1000 * now[k], now[k] < .001 ? 2 : 1) + " ms" : juce::String("-"));
      same = same && words == parts_[k].words.said();
      parts_[k].words.say(words);
      parts_[k].seconds = now[k];
    }
    if (same) return;
    total_.say(total);
    repaint();
  }
  const juce::String said() const { return wrong_.said(); }
  void say(const juce::String &wrong) {
    wrong_.say(wrong);
    wrong_.setHelpText(wrong);
    repaint();
  }
  void resized() override {
    total_.setBounds(0, 0, 0, 0);  // drawn here, large
    wrong_.setBounds(60, 16, getWidth() - 120, 40);
    for (size_t k = 0; k < parts_.size(); k++)
      parts_[k].words.setBounds(key(k) + 14, 71, kKey - 16, 18);
  }
  void paint(juce::Graphics &g) override {
    const Theme &theme = themeOf(*this);
    const auto wide = static_cast<float>(getWidth());
    g.fillAll(theme.colour(Theme::kBack));
    if (wrong_.said().isEmpty()) {
      drawWaves(g);
      theme.centred(g, total_.said(), theme.title(36, false), Theme::kText, wide / 2, 46, 180);
    } else {
      theme.write(g, juce::String::charToString(0x25b2), theme.text(14), Theme::kWarning, 36, 28,
                  18);
    }
    theme.write(g, "The sound card's delay", theme.text(12), Theme::kText2, kSide, 82, 200);
    const juce::Rectangle<float> bar(kSide, 94, wide - 2 * kSide, 13);
    g.setColour(theme.colour(Theme::kWell));
    g.fillRect(bar);
    double all = 0;
    for (const Part &each : parts_) all += each.seconds;
    const double scale = bar.getWidth() / std::max(.02, all);
    const int every = all > .1 ? 20 : all > .04 ? 10 : 5;  // ms
    for (int k = every; .001 * k * scale < bar.getWidth() - 1; k += every) {
      const float at = bar.getX() + static_cast<float>(.001 * k * scale);
      theme.rule(g, {at, bar.getY(), 1, bar.getHeight()});
      if (.001 * k > all)
        theme.write(g, juce::String(k) + " ms", theme.text(10), Theme::kText3, at + 4,
                    bar.getBottom() - 3, 40);
    }
    double x = 0;
    for (size_t k = 0; k < parts_.size(); k++) {
      const Part &each = parts_[k];
      g.setColour(theme.colour(each.colour));
      if (each.seconds > 0)
        g.fillRect(bar.getX() + static_cast<float>(x), bar.getY(),
                   std::max(1.5f, static_cast<float>(each.seconds * scale) - 1), bar.getHeight());
      x += each.seconds * scale;
      g.fillRect(static_cast<float>(key(k)), 73.0f, 9.0f, 9.0f);
    }
  }

 private:
  static constexpr int kKey = 84;
  int key(size_t k) const {
    return getWidth() - kSide + 6 - static_cast<int>(parts_.size() - k) * kKey;
  }
  // A note before the figure and one after it: what goes in, and comes out.
  void drawWaves(juce::Graphics &g) const {
    constexpr int kLines = 9;
    const float way = static_cast<float>(getWidth()) / 2 - 90, pi = juce::MathConstants<float>::pi;
    for (const float from : {0.0f, static_cast<float>(getWidth()) - way})
      for (int k = -kLines; k <= kLines; k++) {
        juce::Path line;
        for (float x = 0; x <= way; x += 2) {
          const float tall = .04f + .96f * std::pow(std::max(0.0f, std::sin(x / way * pi)), 1.4f);
          const juce::Point<float> at(from + x, 32 + 23 * tall * (1 + .1f * std::cos(.3f * x)) *
                                                         static_cast<float>(k) / kLines);
          if (x > 0)
            line.lineTo(at);
          else
            line.startNewSubPath(at);
        }
        g.setColour(themeOf(*this)
                        .colour(Theme::kHigh)
                        .withAlpha(.5f - .035f * static_cast<float>(std::abs(k))));
        g.strokePath(line, juce::PathStrokeType(.8f));
      }
  }
  struct Part {
    juce::String name;
    Theme::Tone colour;
    Words words{{}, Theme::kText2, 12};
    double seconds = 0;
  };
  std::array<Part, 2> parts_{Part{"In", Theme::kHigh}, Part{"Out", Theme::kText2}};
  Words total_{{}, Theme::kText, 13}, wrong_{{}, Theme::kWarning};
};

// A button that says what's chosen and lists the rest.
class SoundCard::List : public juce::TextButton {
 public:
  List(const juce::String &title, std::function<CardChoices::Choices()> all,
       std::function<void(juce::PopupMenu, juce::Component &)> pop)
      : all_(std::move(all)), pop_(std::move(pop)) {
    setTitle(title);
    getProperties().set("list", true);
  }
  void show(const juce::String &now, bool enabled, const juce::String &tip = {}) {
    setButtonText(now);
    setTooltip(tip.isNotEmpty() ? tip : now);
    setEnabled(enabled);
  }
  using Button::clicked;
  void clicked() override {
    juce::PopupMenu menu;
    for (const CardChoices::Choice &each : all_())
      menu.addItem(each.name, true, each.chosen,
                   [safe = SafePointer<List>(this), take = each.take] {
                     if (safe != nullptr) take();
                   });
    pop_(std::move(menu), *this);
  }

 private:
  const std::function<CardChoices::Choices()> all_;
  const std::function<void(juce::PopupMenu, juce::Component &)> pop_;
};

// A button for each of them; a list when there are more than fit in a line, or only one.
class SoundCard::Several : public juce::Component {
 public:
  Several(const juce::String &name, juce::String unit, std::function<CardChoices::Choices()> all,
          std::function<void(juce::PopupMenu, juce::Component &)> pop)
      : unit_(" " + unit), all_(all), list_(name, std::move(all), std::move(pop)) {
    setTitle(name);
    addChildComponent(list_);
  }
  void show(const juce::String &now, const juce::String &tip) {
    const CardChoices::Choices all = all_();
    const bool buttons = all.size() > 1 && all.size() <= kMost;
    juce::StringArray names;
    int chosen = -1;
    for (const CardChoices::Choice &each : all) {
      if (each.chosen) chosen = names.size();
      names.add(each.name.upToFirstOccurrenceOf(unit_, false, false));
    }
    if (buttons && (buttons_ == nullptr || names != names_)) {
      before_ = std::move(buttons_);  // not freed yet: it may be what was pressed
      if (before_ != nullptr) removeChildComponent(before_.get());
      buttons_ = std::make_unique<OneOf>(names, false, [this](int which) {
        const CardChoices::Choices there = all_();
        if (which < static_cast<int>(there.size())) there[static_cast<size_t>(which)].take();
      });
      buttons_->even();
      addAndMakeVisible(*buttons_);
      names_ = names;
      resized();
    }
    if (buttons_ != nullptr) {
      buttons_->setVisible(buttons);
      buttons_->show(chosen);
    }
    list_.setVisible(!buttons);
    list_.show(now, all.size() > 1, tip);
  }
  void resized() override {
    list_.setBounds(getLocalBounds());
    if (buttons_ != nullptr) buttons_->setBounds(getLocalBounds());
  }

 private:
  const juce::String unit_;
  const std::function<CardChoices::Choices()> all_;
  List list_;
  juce::StringArray names_;
  std::unique_ptr<OneOf> buttons_, before_;
};

CardChoices::Choices SoundCard::then(CardChoices::Choices all) {
  for (CardChoices::Choice &each : all)
    each.take = [this, take = std::move(each.take)] {
      take();
      refresh();
    };
  return all;
}

SoundCard::List &SoundCard::list(const juce::String &title,
                                 std::function<CardChoices::Choices()> all) {
  lists_.push_back(std::make_unique<List>(
      title, [this, all = std::move(all)] { return then(all()); }, does_.pop));
  addAndMakeVisible(*lists_.back());
  return *lists_.back();
}

SoundCard::SoundCard(Cards &cards, double dbu, double exact, Does does)
    : Sheet(does.start ? "Plug in your guitar" : "Sound card", kWide, 0),
      cards_(cards),
      manager_(cards.manager()),
      does_(std::move(does)),
      exact_(exact),
      band_(std::make_unique<Band>()),
      ways_({"Gain all the way down", "By the meter"}, false,
            [this](int which) { setWay(which == 1); }),
      level_(
          [&] {
            Control its;
            its.ref = its.name = "Interface input level";
            its.at = dbu;
            its.high = 30;
            its.unit = "dBu";
            its.usual = kInterfaceDbu;
            return its;
          }(),
          34, Knob::Words::figure,
          [this](double now) {
            if (now > 0) exact_ = now;
            does_.levelSet(now);
          }) {
  addAndMakeVisible(*band_);
  inCard_ = &list("Input", [this] { return choices_.cards(true); });
  inChannel_ = &list("Input channel", [this] { return choices_.channels(true); });
  outCard_ = &list("Output", [this] { return choices_.cards(false); });
  outChannel_ = &list("Output channels", [this] { return choices_.channels(false); });
  buffer_ = std::make_unique<Several>(
      "Buffer", "samples", [this] { return then(choices_.buffers()); }, does_.pop);
  rate_ = std::make_unique<Several>(
      "Sample rate", "kHz", [this] { return then(choices_.rates()); }, does_.pop);
  for (Several *each : {buffer_.get(), rate_.get()}) addAndMakeVisible(each);
  if (choices_.drivers().size() > 1)
    driver_ = &list("Driver", [this] { return choices_.drivers(); });
  ways_.even();
  for (juce::Component *each :
       std::initializer_list<juce::Component *>{&ways_, &level_, &in_, &how_})
    addAndMakeVisible(each);
  close_ = &(does_.start ? answer("Start playing", true, does_.start)
                         : answer("Close", false, [this] { cancel(); }));
  test_ = &aside("Play a test sound", does_.test);
  test_->setTooltip("Left, then right");
  test_->getProperties().remove("quiet");
  manager_.addChangeListener(this);
  refresh();
  setWay(dbu <= 0);
}

SoundCard::~SoundCard() { manager_.removeChangeListener(this); }

// The two ways to set the guitar's level (D-1057).
void SoundCard::setWay(bool byMeter) {
  ways_.show(byMeter ? 1 : 0);
  level_.show(byMeter ? 0 : exact_);
  level_.setEnabled(!byMeter);
  does_.levelSet(byMeter ? 0 : exact_);
  how_.say(byMeter ? "Use an instrument input (Inst or Hi-Z). Strum as hard as you ever do, and "
                     "turn the interface's gain up to just before In clips."
                   : "Use an instrument input (Inst or Hi-Z) with its gain all the way down, and "
                     "set the maximum level its manual gives. "
                     "12.5 dBu is a good start. In stays low, and that's fine.");
}

void SoundCard::refresh() {
  const bool there = cards_.device() != nullptr;
  for (const bool input : {true, false}) {
    (input ? inCard_ : outCard_)->show(choices_.card(input), true);
    (input ? inChannel_ : outChannel_)->show(choices_.channel(input), there);
  }
  buffer_->show(choices_.buffer(), {});
  rate_->show(choices_.rate(), choices_.driver() == "JACK"
                                   ? "With JACK, every program on the computer shares one rate"
                                   : "");
  if (driver_ != nullptr) driver_->show(choices_.driver(), true);
  look();
}

void SoundCard::showDelay(double in, double out) { band_->show(in, out); }

void SoundCard::look() {
  const CardSays says = cards_.says();
  const juce::String words = choices_.wrong().isNotEmpty() ? choices_.wrong()
                             : says.plays                  ? juce::String()
                                                           : says.words;
  if (words != band_->said()) band_->say(words);
}

int SoundCard::levelAt() const {
  return kHead + kBand + 16 + 2 * 40 + 4 + 2 * 38 + (driver_ != nullptr ? 42 : 0) + 8;
}

void SoundCard::fit() {
  setSize(kWide, levelAt() + kLevel + (does_.start ? kFoot : 0));
  resized();
}

void SoundCard::resized() {
  const auto wide = [this](const juce::TextButton &button) {
    return juce::roundToInt(juce::GlyphArrangement::getStringWidth(themeOf(*this).text(13),
                                                                   button.getButtonText())) +
           28;
  };
  const int right = kWide - kSide, x = kSide + kNames, room = right - x, high = getHeight();
  close_->setBounds(does_.start
                        ? juce::Rectangle<int>(right - 120, high - kFoot + 11, 120, kButtons)
                        : juce::Rectangle<int>(kWide - 16 - 64, 8, 64, 28));
  const int test = wide(*test_);
  test_->setBounds((does_.start ? kWide - 16 : close_->getX() - 8) - test, 8, test, 28);
  band_->setBounds(1, kHead + 1, kWide - 2, kBand - 1);
  int y = kHead + kBand + 16;
  const int card = room * 3 / 5;
  for (const auto &[whole, part] :
       {std::pair{inCard_, inChannel_}, std::pair{outCard_, outChannel_}}) {
    whole->setBounds(x, y, card, kList);
    part->setBounds(x + card + 8, y, room - card - 8, kList);
    y += 40;
  }
  y += 4;
  for (Several *each : {buffer_.get(), rate_.get()}) {
    each->setBounds(x, y, room, kButtons);
    y += 38;
  }
  if (driver_ != nullptr) driver_->setBounds(x, y, room, kList);
  y = levelAt();
  ways_.setBounds(x + 76, y + 14, room - 76, 28);
  level_.centre({kSide + 44.0f, static_cast<float>(y) + 102}, 88);
  in_.setBounds(kSide + kInLevel + 24, y + 58, right - kSide - kInLevel - 24, 20);
  how_.setBounds(kSide + kInLevel, y + 90, right - kSide - kInLevel, 76);
}

void SoundCard::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const juce::Rectangle<float> all = getLocalBounds().toFloat();
  theme.hung(g, all, getTitle(), kSide);
  const int level = levelAt();
  for (const int y : {kHead + kBand, level})
    theme.rule(g, {1, static_cast<float>(y), kWide - 2, 1});
  if (does_.start) theme.rule(g, {1, static_cast<float>(getHeight() - kFoot), kWide - 2, 1});
  theme.capitals(g, "Guitar level", 13, kSide, static_cast<float>(level) + 33, 260);
  const auto named = [&](const juce::String &words, const juce::Component &what) {
    theme.write(g, words, theme.text(13), Theme::kText2, kSide,
                static_cast<float>(what.getBounds().getCentreY()) + 4.5f, kNames);
  };
  named("Input", *inCard_);
  named("Output", *outCard_);
  named("Buffer", *buffer_);
  named("Rate, kHz", *rate_);
  if (driver_ != nullptr) named("Driver", *driver_);
  theme.write(g, "In", theme.text(12), Theme::kText2, kSide + kInLevel,
              static_cast<float>(in_.getBounds().getCentreY()) + 4.5f, 20);
  if (does_.start)
    theme.write(g, "Nothing is heard until you press", theme.text(12), Theme::kText2, kSide,
                static_cast<float>(close_->getBounds().getCentreY()) + 4.5f,
                static_cast<float>(close_->getX() - kSide - 12), juce::Justification::right);
}

}  // namespace player
