#include "gate_card.h"

namespace player {
namespace {
constexpr int kLooks = 30;  // a second
}  // namespace

void GateCard::Learn::paintOverChildren(juce::Graphics &g) {
  if (way < 0) return;
  g.setColour(juce::Colour(Theme::kHigh));
  g.fillRect(getLocalBounds().toFloat().reduced(1, 0).removeFromBottom(3.5f).withTrimmedBottom(1).withWidth(static_cast<float>(way) * static_cast<float>(getWidth() - 2)));
}

GateCard::GateCard(Desk &desk, int id, std::function<void()> learned) : desk_(desk), id_(id), learned_(std::move(learned)) {
  learn_.setTooltip("Finds the threshold: it listens for two seconds, and puts it a little above the noise it hears");
  learn_.onClick = [this] {
    const bool on = desk_.rig().learning(id_) < 0;
    still_ = 0;
    desk_.change([id = id_, on](Rig &rig) { rig.learn(id, on); });
  };
  for (juce::Component *each : std::initializer_list<juce::Component *>{&learn_, &state_, &note_}) addAndMakeVisible(each);
  startTimerHz(kLooks);
}

void GateCard::refresh() {
  const Entry *its = desk_.rig().find(id_);
  if (its == nullptr) return;
  const double way = desk_.rig().learning(id_), before = learn_.way;
  still_ = way > before || way < 0 ? 0 : still_ + 1;
  if (still_ > kLooks) {  // no sound card is playing, so it'd never end
    still_ = 0;
    desk_.change([id = id_](Rig &rig) { rig.learn(id, false); });
    return;
  }
  learn_.way = way;
  learn_.setEnabled(its->heard());
  learn_.setButtonText(way < 0 ? "Learn" : "Listening...");
  learn_.setToggleState(way >= 0, juce::dontSendNotification);
  if (way >= 0 || before >= 0) learn_.repaint();
  if (const juce::String note = way < 0 ? "Mute the strings, then press it." : "Keep the strings muted."; note != note_.said()) note_.say(note);
  const bool open = desk_.rig().gateOpen(id_);
  if (const juce::String state = !its->heard() ? "Off" : open ? "Open" : "Closed"; state != state_.said() || open != lit_) {
    lit_ = open;
    state_.say(state);
    state_.tint(open ? Theme::kText : Theme::kText2);
    repaint();
  }
  if (way < 0 && before >= 0) learned_();
}

void GateCard::resized() {
  state_.setBounds(18, 0, getWidth() - 18, 18);
  learn_.setBounds(0, 29, 150, 30);
  note_.setBounds(0, 66, getWidth(), 18);
}

void GateCard::paint(juce::Graphics &g) { themeOf(*this).lamp(g, {6, 8}, lit_); }

}  // namespace player
