#include "global_eq.h"

#include "art.h"

namespace player {
namespace {
const char *const kKept = "global eq";
constexpr int kBoxWide = 736, kBoxHigh = 420;
}  // namespace

GlobalEq::GlobalEq(Chain &chain, juce::PropertiesFile &settings, std::function<void()> changed)
    : chain_(chain), settings_(settings), changed_(std::move(changed)), screen_(*this, EqScreen::Where::window, nullptr) {
  const juce::var kept = juce::JSON::parse(settings.getValue(kKept));
  on_ = kept.getProperty("on", false);
  view_ = EqView::read(kept["view"], view_);
  putPlaces(kept["controls"], controls_);
  play();
  switch_ = onOff("On", "Off, the sound goes past it", on_, [this](bool on) {
    on_ = on;
    play();
    remember();
    screen_.refresh();
    changed_();
  });
  close_.onClick = [this] { open(false); };
  setWantsKeyboardFocus(true);
  addAndMakeVisible(screen_);
  addAndMakeVisible(*switch_);
  addAndMakeVisible(close_);
}

void GlobalEq::open(bool open) {
  if (open == isVisible()) return;
  setVisible(open);
  if (open) {
    screen_.refresh();
    if (isShowing()) grabKeyboardFocus();
  }
  changed_();
}

void GlobalEq::hang(juce::Point<int> corner) {
  box_ = {corner.x - kBoxWide, corner.y, kBoxWide, kBoxHigh};
  screen_.setBounds(box_);
  switch_->setBounds(box_.getX() + 148, box_.getY() + 22, 56, 20);
  close_.setBounds(box_.getRight() - 92, box_.getBottom() - 53, 68, 28);
  repaint();
}

void GlobalEq::play() {
  const std::vector<Control> heard = on_ ? controls_ : Eq::controls();
  for (size_t k = 0; k < heard.size(); k++) chain_.output.set(k, heard[k].at);
}

void GlobalEq::turn(size_t control, double place) {
  Control &its = controls_.at(control);
  its.at = its.held(place);
  if (on_) chain_.output.set(control, its.at);
  remember();
}

void GlobalEq::setView(const EqView &view) {
  view_ = view;
  remember();
  changed_();
}

Seen GlobalEq::seen() const {
  Seen out;
  out.after = &chain_.heard.outTape;
  out.main = true;
  out.colour = on_ ? art::colourOf(art::Look::other) : juce::Colour(Theme::kText3);
  return out;
}

juce::var GlobalEq::state() const {
  auto *out = new juce::DynamicObject();
  out->setProperty("on", on_);
  out->setProperty("controls", placesOf(controls_));
  out->setProperty("view", view_.said());
  return out;
}

void GlobalEq::remember() { settings_.setValue(kKept, juce::JSON::toString(state(), true)); }

void GlobalEq::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const juce::Rectangle<float> all = box_.toFloat();
  theme.sheet(g, all);
  theme.write(g, "GLOBAL EQ", theme.title(15, false).withExtraKerningFactor(.08f), Theme::kText, all.getX() + 28, all.getY() + 37, 118);
  theme.write(g, "For the room and your speakers. Every preset goes through it, and it stays on this computer.", theme.text(12), Theme::kText2, all.getX() + 28, all.getY() + 63, 640);
}

void GlobalEq::mouseDown(const juce::MouseEvent &e) {
  if (!box_.contains(e.getPosition())) open(false);
}

bool GlobalEq::keyPressed(const juce::KeyPress &key) {
  if (!key.isKeyCode(juce::KeyPress::escapeKey)) return false;
  open(false);
  return true;
}

}  // namespace player
