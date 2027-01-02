#include "add_block.h"

#include <algorithm>
#include <cmath>

#include "art.h"
#include "calm.h"
#include "widgets.h"

namespace player {
namespace {

using Area = juce::Rectangle<float>;
constexpr int kBox = 172, kLarge = 160, kSmall = 78, kBetween = 12, kRound = 18;

struct Offer {
  Kind kind;
  art::Look look;
  const char *name, *first, *second;
};
constexpr Offer kOffers[] = {
    {Kind::pedal, art::Look::pedal, "Pedal", "A .solum file", "from Solum Builder"},
    {Kind::eq, art::Look::builtIn, "Built in", "EQ, gate, delay,", "reverb, no file"},
    {Kind::amp, art::Look::amp, "Amp", "A NAM capture,", ".nam"},
    {Kind::cab, art::Look::cab, "Cab", "An impulse", "response, .wav"}};

}  // namespace

// ---- the boxes ----

class AddBlock::Card : public juce::Button {
 public:
  Card(AddBlock &its, size_t at, Desk &desk, std::function<void()> picked)
      : Button(kOffers[at].name), offer(kOffers[at]), of_(its), at_(at), desk_(desk) {
    onClick = [this, picked = std::move(picked)] {
      if (picked) picked();
      desk_.add(offer.kind);
    };
  }

  void refresh() {
    const Entry *old = offer.kind == Kind::amp || offer.kind == Kind::cab
                           ? desk_.rig().first(offer.kind)
                           : nullptr;
    first_ = old != nullptr ? "Replaces" : offer.first;
    second_ = old != nullptr ? old->name : juce::String(offer.second);
    Theme &window = themeOf(of_);
    wearIn(*this, offer.look == art::Look::builtIn ? window.grey(false)
                                                   : window.painted(offer.look, true, false));
    setTitle(getName() + ": " + first_ + " " + second_);
    setTooltip(old != nullptr ? "Replaces " + second_ : juce::String());
    repaint();
  }

  bool keyPressed(const juce::KeyPress &key) override {
    if (Button::keyPressed(key)) return true;
    const int code = key.getKeyCode();
    if (code != juce::KeyPress::leftKey && code != juce::KeyPress::rightKey &&
        code != juce::KeyPress::upKey && code != juce::KeyPress::downKey)
      return false;
    of_.go(at_, key);
    return true;
  }
  // One box is marked, not the mouse's and the keyboard's.
  void mouseEnter(const juce::MouseEvent &e) override {
    Button::mouseEnter(e);
    if (of_.hasKeyboardFocus(true)) grabKeyboardFocus();
  }

  void paintButton(juce::Graphics &g, bool over, bool) override {
    const Theme &theme = themeOf(*this);
    const Area all = getLocalBounds().toFloat();
    const float wide = all.getWidth(), high = all.getHeight();
    const bool small = high < 100;
    theme.card(g, all, over || hasKeyboardFocus(true));
    const Area at =
        small ? Area(38, 38).withCentre({34, high / 2}) : Area(63, 63).withCentre({wide / 2, 51});
    theme.cardIcon(g, at, offer.look, wide);
    if (small) {
      const float x = 60, room = wide - x - 8;
      theme.write(g, getName(), theme.title(18, false), Theme::kText, x, 29, room);
      theme.write(g, first_, theme.text(12), Theme::kText2, x, 47, room);
      theme.write(g, second_, theme.text(12), Theme::kText2, x, 62, room);
    } else {
      theme.centred(g, getName(), theme.title(21, false), Theme::kText, wide / 2, high - 47,
                    wide - 16);
      theme.centred(g, first_, theme.text(12), Theme::kText2, wide / 2, high - 27, wide - 16);
      theme.centred(g, second_, theme.text(12), Theme::kText2, wide / 2, high - 12, wide - 16);
    }
  }

  const Offer &offer;

 private:
  AddBlock &of_;
  const size_t at_;
  Desk &desk_;
  juce::String first_, second_;
};

AddBlock::AddBlock(Desk &desk, Boxes which, std::function<void()> picked) {
  const bool all = which == Boxes::all;
  for (size_t k = 0; k < (all ? std::size(kOffers) : 1); k++) {  // the pedal's is the first
    cards_.push_back(std::make_unique<Card>(*this, k, desk, picked));
    addAndMakeVisible(*cards_.back());
  }
  setSize(all ? 2 * kBox + kBetween : kBox, all ? kLarge + kBetween + kSmall : kLarge);
}
AddBlock::~AddBlock() = default;

void AddBlock::refresh() {
  for (const auto &each : cards_) each->refresh();
}

void AddBlock::begin() { cards_[0]->grabKeyboardFocus(); }

void AddBlock::resized() {
  for (int k = 0; k < static_cast<int>(cards_.size()); k++)
    cards_[static_cast<size_t>(k)]->setBounds(
        k % 2 * (kBox + kBetween), k / 2 * (kLarge + kBetween), kBox, k < 2 ? kLarge : kSmall);
}

void AddBlock::go(size_t from, const juce::KeyPress &key) {
  const int code = key.getKeyCode();
  const size_t to = code == juce::KeyPress::rightKey  ? from | 1
                    : code == juce::KeyPress::leftKey ? from & ~size_t{1}
                    : code == juce::KeyPress::downKey ? from | 2
                                                      : from & ~size_t{2};
  if (to < cards_.size()) cards_[to]->grabKeyboardFocus();
}

// ---- the window ----

AddWindow::AddWindow(Desk &desk, std::function<void()> changed, std::function<void()> moved)
    : changed_(std::move(changed)),
      moved_(std::move(moved)),
      boxes_(desk, AddBlock::Boxes::all, [this] { open(false); }) {
  setTitle("Add a block");
  setFocusContainerType(FocusContainerType::keyboardFocusContainer);  // Tab goes round in it
  sheet_.addAndMakeVisible(boxes_);
  sheet_.setSize(boxes_.getWidth() + 2 * kRound, boxes_.getHeight() + 2 * kRound);
  boxes_.setTopLeftPosition(kRound, kRound);
  under_.setInterceptsMouseClicks(false, true);
  under_.addAndMakeVisible(sheet_);
  addAndMakeVisible(under_);
  setVisible(false);
}

void AddWindow::open(bool open) {
  if (open == open_) return;
  open_ = open;
  setInterceptsMouseClicks(open, open);
  if (open) {
    before_ = getCurrentlyFocusedComponent();
    refresh();
    setVisible(true);
    toFront(false);
    boxes_.begin();
  } else if (hasKeyboardFocus(true)) {
    if (before_ != nullptr && before_->isShowing())
      before_->grabKeyboardFocus();
    else
      giveAwayKeyboardFocus();
  }
  last_ = juce::Time::getMillisecondCounterHiRes();
  if (calm())
    way_ = open ? 1 : 0;
  else
    startTimerHz(60);
  show();
  changed_();
}

void AddWindow::timerCallback() {
  const double now = juce::Time::getMillisecondCounterHiRes(), passed = (now - last_) / 1000;
  last_ = now;
  const Theme::Manner &manner = themeOf(*this).manner;
  way_ = std::clamp(way_ + (open_ ? passed / manner.opens : -passed / manner.closes), 0.0, 1.0);
  show();
}

void AddWindow::show() {
  if (open_ ? way_ >= 1 : way_ <= 0) stopTimer();
  if (!open_ && way_ <= 0) setVisible(false);
  if (themeOf(*this).manner.flows > 0) {  // the shape comes out of the +, and then what's in it
    under_.setAlpha(1);
    sheet_.setTransform({});
    sheet_.setAlpha(Theme::body(way_));
    under_.repaint();
    return moved_();
  }
  const auto out = static_cast<float>(std::pow(1 - way_, 3));
  sheet_.setAlpha(1);
  const bool slides = themeOf(*this).manner.drops > 0;
  under_.setAlpha(slides ? 1 : 1 - out);
  sheet_.setTransform(juce::AffineTransform::translation(
      0, slides ? -out * static_cast<float>(sheet_.getBottom()) : 0));
}

void AddWindow::hang(juce::Rectangle<float> plus, int top) {
  plus_ = plus;
  const float wide = static_cast<float>(sheet_.getWidth()), edge = 28;
  sheet_.setTopLeftPosition(
      juce::roundToInt(juce::jlimit(edge, static_cast<float>(getWidth()) - edge - wide,
                                    plus.getCentreX() - wide / 2)),
      8);
  under_.setBounds(getLocalBounds().withTrimmedTop(top));
}

// as far up as the chain's foot: the rest of it is the chain's
void AddWindow::Under::paint(juce::Graphics &g) {
  const juce::Point<float> at = getPosition().toFloat();
  themeOf(*this).hangs(g, of.plus_ - at, of.sheet() - at, of.way());
}

void AddWindow::Sheet::paint(juce::Graphics &g) {
  // it's `under_`'s there
  if (themeOf(*this).manner.flows <= 0) themeOf(*this).sheet(g, getLocalBounds().toFloat());
}

bool AddWindow::keyPressed(const juce::KeyPress &key) {
  if (!key.isKeyCode(juce::KeyPress::escapeKey)) return false;
  open(false);
  return true;
}

std::unique_ptr<juce::AccessibilityHandler> AddWindow::createAccessibilityHandler() {
  return std::make_unique<juce::AccessibilityHandler>(*this, juce::AccessibilityRole::dialogWindow);
}

}  // namespace player
