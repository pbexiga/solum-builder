#include "sound_card.h"

#include <algorithm>
#include <array>
#include <cmath>

namespace player {
namespace {

constexpr int kLabelled = 46, kControl = 30, kApart = 10;

// The interface's level, with its two buttons.
class Level : public juce::Component {
 public:
  Level(double dbu, std::function<void(double)> set) {
    level_.setTitle("Interface input level");
    level_.setSliderStyle(juce::Slider::IncDecButtons);
    level_.setTextBoxStyle(juce::Slider::TextBoxLeft, false, 84, kControl);
    level_.setRange(0, 30, 0.1);
    level_.setTextValueSuffix(" dBu");
    level_.setValue(dbu, juce::dontSendNotification);
    level_.onValueChange = [this, set = std::move(set)] { set(level_.getValue()); };
    addAndMakeVisible(level_);
  }
  void resized() override { level_.setBounds(getLocalBounds()); }

 private:
  juce::Slider level_;
};

struct Rule : juce::Component {
  void paint(juce::Graphics &g) override { g.fillAll(juce::Colour(Theme::kLine)); }
};

}  // namespace

// Side by side, each with its name over it.
class SoundCard::Fields : public juce::Component {
 public:
  template <class Part> Part *add(const juce::String &name, std::unique_ptr<Part> part, float share) {
    Part *out = part.get();
    addAndMakeVisible(*part);
    all_.push_back({name, share, std::move(part)});
    return out;
  }
  void resized() override {
    float shares = 0;
    for (const One &each : all_) shares += each.share;
    const float room = static_cast<float>(getWidth() - kApart * (static_cast<int>(all_.size()) - 1));
    float x = 0;
    for (const One &each : all_) {
      const float wide = room * each.share / shares;
      each.part->setBounds(juce::Rectangle<float>(x, kLabelled - kControl, wide, kControl).toNearestInt());
      x += wide + kApart;
    }
  }
  void paint(juce::Graphics &g) override {
    const Theme &theme = themeOf(*this);
    for (const One &each : all_)
      theme.write(g, each.name, theme.text(12), Theme::kText2, static_cast<float>(each.part->getX()), 10, static_cast<float>(each.part->getWidth()));
  }

 private:
  struct One {
    juce::String name;
    float share;
    std::unique_ptr<juce::Component> part;
  };
  std::vector<One> all_;
};

// What's the matter with the card.
class SoundCard::Warning : public juce::Component {
 public:
  Warning() {
    words_.keepToOneLine();
    addAndMakeVisible(words_);
  }
  const juce::String said() const { return words_.said(); }
  void say(const juce::String &words) {
    words_.say(words);
    setTooltip(words);
  }
  void resized() override { words_.setBounds(34, 9, getWidth() - 44, getHeight() - 12); }
  void paint(juce::Graphics &g) override {
    g.setColour(juce::Colour(Theme::kWarning));
    g.drawRoundedRectangle(getLocalBounds().toFloat().reduced(.5f), 4, 1);
    themeOf(*this).write(g, juce::String::charToString(0x25b2), themeOf(*this).text(13), Theme::kWarning, 12, 21, 16);
  }

 private:
  void setTooltip(const juce::String &words) { words_.setHelpText(words); }
  Words words_{{}, Theme::kWarning};
};

// The sound card's own delay, in and then out, without the pedals': each as long as it takes, on a
// scale of 20 ms or as much as there is, a line every 5.
class SoundCard::Delay : public juce::Component {
 public:
  static constexpr int kHigh = 62;
  Delay() {
    for (Part &each : parts_) addAndMakeVisible(each.words);
    addAndMakeVisible(total_);
  }
  void show(double in, double out) {
    const bool plays = in >= 0;
    const double all = plays ? in + out : 0;
    const std::array<double, 2> now{plays ? in : 0, plays ? out : 0};
    const juce::String total = plays ? say(all, 1) : juce::String("-");
    for (size_t k = 0; k < now.size(); k++) {
      const juce::String words = parts_[k].name + "  " + (plays ? say(now[k], now[k] < .001 ? 2 : 1) : juce::String("-"));
      if (words == parts_[k].words.said() && total == total_.said()) continue;
      parts_[k].words.say(words);
      repaint();
    }
    for (size_t k = 0; k < now.size(); k++) parts_[k].seconds = now[k];
    total_.say(total);
    atTheRight();
  }
  void resized() override {
    atTheRight();
    for (size_t k = 0; k < parts_.size(); k++) parts_[k].words.setBounds(static_cast<int>(k) * kEach + 15, 42, kEach - 20, 18);
  }
  void paint(juce::Graphics &g) override {
    const Theme &theme = themeOf(*this);
    theme.write(g, "Sound card delay: only the sound going in and coming out, without the pedals", theme.text(12), Theme::kText2, 0, 11, static_cast<float>(getWidth() - 70));
    const juce::Rectangle<float> bar(0, 20, static_cast<float>(getWidth()), 12);
    g.setColour(juce::Colour(Theme::kWell));
    g.fillRect(bar);
    double all = 0;
    for (const Part &each : parts_) all += each.seconds;
    const double scale = bar.getWidth() / std::max(.02, all);
    for (int k = 1; k * .005 * scale < bar.getWidth() - 1; k++) {
      const auto at = static_cast<float>(k * .005 * scale);
      g.setColour(juce::Colour(Theme::kLine));
      g.fillRect(at, bar.getY(), 1.0f, bar.getHeight());
      if (k * .005 > all) theme.write(g, juce::String(5 * k) + " ms", theme.text(9), Theme::kText3, at + 4, bar.getBottom() - 2.5f, 40);
    }
    double x = 0;
    for (size_t k = 0; k < parts_.size(); k++) {
      const Part &each = parts_[k];
      const auto wide = static_cast<float>(each.seconds * scale);
      g.setColour(juce::Colour(each.colour));
      if (each.seconds > 0) g.fillRect(static_cast<float>(x), bar.getY(), std::max(1.5f, wide - 1), bar.getHeight());
      x += each.seconds * scale;
      g.fillRect(static_cast<float>(k) * kEach, 46.0f, 9.0f, 9.0f);
    }
  }

 private:
  static constexpr int kEach = 130;
  void atTheRight() {
    const int wide = juce::roundToInt(std::ceil(juce::GlyphArrangement::getStringWidth(themeOf(*this).text(13), total_.said()))) + 2;
    total_.setBounds(getWidth() - wide, 0, wide, 18);
  }
  static juce::String say(double seconds, int places) { return juce::String(1000 * seconds, places) + " ms"; }
  struct Part {
    juce::String name;
    juce::uint32 colour;
    Words words{{}, Theme::kText2, 12};
    double seconds = 0;
  };
  std::array<Part, 2> parts_{Part{"Input", Theme::kText2}, Part{"Output", Theme::kEdge}};
  Words total_{{}, Theme::kText, 13};
};

// A button that says what's chosen and lists the rest.
class SoundCard::List : public juce::TextButton {
 public:
  List(const juce::String &title, std::function<CardChoices::Choices()> all, std::function<void(juce::PopupMenu, juce::Component &)> pop)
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
      menu.addItem(each.name, true, each.chosen, [safe = SafePointer<List>(this), take = each.take] { if (safe != nullptr) take(); });
    pop_(std::move(menu), *this);
  }

 private:
  const std::function<CardChoices::Choices()> all_;
  const std::function<void(juce::PopupMenu, juce::Component &)> pop_;
};

std::unique_ptr<SoundCard::List> SoundCard::list(const juce::String &title, std::function<CardChoices::Choices()> all) {
  return std::make_unique<List>(title, [this, all = std::move(all)] {
    CardChoices::Choices out = all();
    for (CardChoices::Choice &each : out)
      each.take = [this, take = std::move(each.take)] {
        take();
        refresh();
      };
    return out;
  }, does_.pop);
}

SoundCard::SoundCard(Cards &cards, double dbu, Does does)
    : Sheet(does.start ? "Plug in your guitar" : "Sound card", 660), cards_(cards), manager_(cards.manager()), does_(std::move(does)) {
  if (does_.start) say("Nothing is heard until you press Start playing. Sound card, at the top, has all this again.");
  warning_ = &row(std::make_unique<Warning>(), 34);
  auto guitar = std::make_unique<Fields>(), speakers = std::make_unique<Fields>(), how = std::make_unique<Fields>(), level = std::make_unique<Fields>();
  inCard_ = guitar->add("Input", list("Input", [this] { return choices_.cards(true); }), 1.6f);
  inChannel_ = guitar->add("", list("Input channel", [this] { return choices_.channels(true); }), 1);
  outCard_ = speakers->add("Output", list("Output", [this] { return choices_.cards(false); }), 1.6f);
  outChannel_ = speakers->add("", list("Output channels", [this] { return choices_.channels(false); }), 1);
  buffer_ = how->add("Buffer", list("Buffer", [this] { return choices_.buffers(); }), 1);
  rate_ = how->add("Sample rate", list("Sample rate", [this] { return choices_.rates(); }), 1);
  if (choices_.drivers().size() > 1) driver_ = how->add("Driver", list("Driver", [this] { return choices_.drivers(); }), 1);
  level->add("Interface input level", std::make_unique<Level>(dbu, does_.levelSet), 1);
  in_ = level->add("In: play something loud", std::make_unique<OutMeter>("In", "Your guitar, as the sound card gives it. When it clips, turn the interface's gain down"), 2.4f);
  row(std::move(guitar), kLabelled);
  row(std::move(speakers), kLabelled);
  row(std::move(how), kLabelled);
  delay_ = &row(std::make_unique<Delay>(), Delay::kHigh);
  row(std::make_unique<Rule>(), 1);
  row(std::move(level), kLabelled);
  Sheet::say("Plug your guitar into an instrument input (Inst or Hi-Z). There are two ways to set its level:");
  Sheet::say("Exact: turn the interface's gain all the way down. 12.5 dBu is a good default; your interface's manual has its own, the maximum "
             "level of its instrument input. In stays low, and that's fine.");
  Sheet::say("By the meter: set the level to 0 dBu, strum as hard as you ever do, and turn the gain up to just before In clips.");
  juce::TextButton &test = aside("Play a test sound", does_.test);
  test.setTooltip("Left, then right");
  test.getProperties().remove("quiet");
  if (does_.start) answer("Start playing", true, does_.start);
  else answer("Close", true, [this] { cancel(); });
  manager_.addChangeListener(this);
  refresh();
}

SoundCard::~SoundCard() { manager_.removeChangeListener(this); }

void SoundCard::refresh() {
  const bool there = cards_.device() != nullptr;
  for (const bool input : {true, false}) {
    (input ? inCard_ : outCard_)->show(choices_.card(input), true);
    (input ? inChannel_ : outChannel_)->show(choices_.channel(input), there);
  }
  buffer_->show(choices_.buffer(), choices_.buffers().size() > 1);
  rate_->show(choices_.rate(), choices_.rates().size() > 1,
              choices_.driver() == "JACK" ? "With JACK, every program on the computer shares one rate" : "");
  if (driver_ != nullptr) driver_->show(choices_.driver(), true);
  look();
}

void SoundCard::showDelay(double in, double out) { delay_->show(in, out); }

void SoundCard::look() {
  const CardSays says = cards_.says();
  const juce::String words = choices_.wrong().isNotEmpty() ? choices_.wrong() : says.plays ? juce::String() : says.words;
  if (words == warning_->said() && warning_->isVisible() == words.isNotEmpty()) return;
  warning_->say(words);
  warning_->setVisible(words.isNotEmpty());
  if (getParentComponent() != nullptr) fit();
}

}  // namespace player
