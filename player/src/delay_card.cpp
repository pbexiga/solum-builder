#include "delay_card.h"

#include "echo.h"

namespace player {
namespace {
constexpr int kMiddle = 62, kColumn = 126, kColumnWide = 112;  // Time's, and where the rest stands

const Control &controlOf(Desk &desk, int id, size_t which) { return desk.rig().find(id)->controls.at(which); }
void say(Words &its, const juce::String &words) { if (words != its.said()) its.say(words); }
}  // namespace

DelayCard::DelayCard(Desk &desk, int id)
    : desk_(desk), id_(id),
      time_(controlOf(desk, id, Echo::time), 40, Knob::Words::under, [this](double place) { desk_.turn(id_, Echo::time, place); refresh(); }),
      notes_(makeSwitch(controlOf(desk, id, Echo::note), Names::over, [this](double place) { desk_.turn(id_, Echo::note, place); refresh(); })),
      listen_(desk, id, "Listen", "Takes the tempo from your guitar: press it, then strike muted strings five times on the beat") {
  tempo_.centre();
  for (juce::Component *each : std::initializer_list<juce::Component *>{&time_, notes_.get(), &tempo_, &apart_, &listen_, &note_}) addAndMakeVisible(each);
  startTimerHz(Learner::kLooks);
}

void DelayCard::refresh() {
  const Entry *its = desk_.rig().find(id_);
  if (its == nullptr) return;
  listen_.refresh();
  const double beat = its->controls.at(Echo::time).at;
  time_.show(beat);
  notes_->show(its->controls.at(Echo::note).at);
  say(tempo_, juce::String(juce::roundToInt(60 / beat)) + " BPM");
  say(apart_, juce::String(juce::roundToInt(1000 * Echo::between(its->controls))) + " ms apart");
  const int struck = juce::roundToInt(Echo::kStrikes * desk_.rig().learning(id_));
  say(note_, !listen_.listening() ? juce::String("Strike muted strings.")
             : struck < 1         ? juce::String("Strike them in time.")
                                  : "Keep the beat: " + juce::String(struck) + " of " + juce::String(Echo::kStrikes));
}

void DelayCard::resized() {
  time_.centre({kMiddle, 74}, 100);
  tempo_.setBounds(kMiddle - 50, 162, 100, 18);
  notes_->setBounds(kColumn, 24, kColumnWide, 52);
  apart_.setBounds(kColumn, 80, kColumnWide + 14, 18);
  listen_.setBounds(kColumn, 112, kColumnWide, 28);
  note_.setBounds(kColumn, 146, kColumnWide + 14, 18);
}

}  // namespace player
