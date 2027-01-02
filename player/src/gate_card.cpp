#include "gate_card.h"

namespace player {

GateCard::GateCard(Desk &desk, int id, std::function<void()> learned)
    : desk_(desk),
      id_(id),
      learned_(std::move(learned)),
      listen_(desk, id, "Listen",
              "Finds the threshold: it listens for two seconds, and puts it a little above the "
              "noise it hears") {
  for (juce::Component *each : std::initializer_list<juce::Component *>{&listen_, &state_, &note_})
    addAndMakeVisible(each);
  startTimerHz(Learner::kLooks);
}

void GateCard::refresh() {
  const Entry *its = desk_.rig().find(id_);
  if (its == nullptr) return;
  const bool over = listen_.refresh();
  if (const juce::String note =
          listen_.listening() ? "Keep the strings muted." : "Mute the strings, then press it.";
      note != note_.said())
    note_.say(note);
  const bool open = desk_.rig().gateOpen(id_);
  if (const juce::String state = !its->heard() ? "Off"
                                 : open        ? "Open"
                                               : "Closed";
      state != state_.said() || open != lit_) {
    lit_ = open;
    state_.say(state);
    state_.tint(open ? Theme::kText : Theme::kText2);
    repaint();
  }
  if (over) learned_();
}

void GateCard::resized() {
  state_.setBounds(18, 0, getWidth() - 18, 18);
  listen_.setBounds(0, 29, 150, 30);
  note_.setBounds(0, 66, getWidth(), 18);
}

void GateCard::paint(juce::Graphics &g) { themeOf(*this).lamp(g, {6, 8}, lit_); }

}  // namespace player
