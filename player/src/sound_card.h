#pragma once
#include <juce_audio_utils/juce_audio_utils.h>

#include "card_choices.h"
#include "out_meter.h"
#include "sheets.h"

namespace player {

// The window under *Sound card*, hung from its button (D-1059): the card's own delay, the input the
// guitar is in, the outputs, the buffer and the rate; under them how many volts the card takes, and
// how much of that the guitar uses. At the first start it's what there is, and its button is
// *Start playing* (D-1058).
class SoundCard : public Sheet, private juce::ChangeListener {
 public:
  struct Does {
    std::function<void(double)> levelSet;  // dBu
    std::function<void(juce::PopupMenu, juce::Component &)> pop;
    std::function<void()> test;  // plays the sound that tells left from right
    std::function<void()> start;  // the first start's; none: it's a later one
  };
  // `dbu`: the interface's level; 0: it's set by the meter. `exact`: the last that wasn't 0.
  SoundCard(Cards &cards, double dbu, double exact, Does does);
  ~SoundCard() override;
  void show(const Meter &guitar) { in_.show(guitar, false); }
  void look();  // now and then: is the card still there?
  // The card's own, in seconds; under 0 when none plays.
  void showDelay(double in, double out);

  void fit() override;
  void resized() override;
  void paint(juce::Graphics &g) override;
  bool dims() const override { return does_.start != nullptr; }  // nothing else can be used yet

 private:
  class Band;
  class List;
  class Several;
  void changeListenerCallback(juce::ChangeBroadcaster *) override { refresh(); }
  void refresh();
  void setWay(bool byMeter);
  CardChoices::Choices then(CardChoices::Choices all);  // each, and what's shown after it
  List &list(const juce::String &title, std::function<CardChoices::Choices()> all);
  int levelAt() const;  // where the guitar's level begins

  Cards &cards_;
  juce::AudioDeviceManager &manager_;  // there for longer than `cards_`, when the player closes with this open
  CardChoices choices_{cards_};
  const Does does_;
  double exact_;
  std::vector<std::unique_ptr<List>> lists_;
  std::unique_ptr<Band> band_;
  List *inCard_, *inChannel_, *outCard_, *outChannel_, *driver_ = nullptr;
  std::unique_ptr<Several> buffer_, rate_;
  OneOf ways_;
  Knob level_;
  OutMeter in_{"In", "Your guitar, as the sound card gives it. When it clips, turn the interface's gain down"};
  Words how_{{}, Theme::kText2, 12};
  juce::TextButton *close_, *test_;
};

}  // namespace player
