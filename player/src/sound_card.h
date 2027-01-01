#pragma once
#include <juce_audio_utils/juce_audio_utils.h>

#include "card_choices.h"
#include "out_meter.h"
#include "sheets.h"

namespace player {

// The window behind *Sound card*: the input the guitar is in, the outputs, the buffer and the rate,
// how many volts the card takes, and how much of that the guitar uses. At the first start it's what
// there is, and its button is *Start playing* (D-1058).
class SoundCard : public Sheet, private juce::ChangeListener {
 public:
  struct Does {
    std::function<void(double)> levelSet;  // dBu
    std::function<void(juce::PopupMenu, juce::Component &)> pop;
    std::function<void()> test;  // plays the sound that tells left from right
    std::function<void()> start;  // the first start's; none: it's a later one
  };
  SoundCard(Cards &cards, double dbu, Does does);
  ~SoundCard() override;
  void show(const Meter &guitar) { in_->show(guitar, false); }
  void look();  // now and then: is the card still there?
  // The card's own, in seconds; under 0 when none plays.
  void showDelay(double in, double out);

 private:
  class Fields;
  class Delay;
  class Warning;
  class List;
  void changeListenerCallback(juce::ChangeBroadcaster *) override { refresh(); }
  void refresh();
  std::unique_ptr<List> list(const juce::String &title, std::function<CardChoices::Choices()> all);

  Cards &cards_;
  juce::AudioDeviceManager &manager_;  // there for longer than `cards_`, when the player closes with this open
  CardChoices choices_{cards_};
  const Does does_;
  OutMeter *in_;
  Warning *warning_;
  Delay *delay_;
  List *inCard_, *inChannel_, *outCard_, *outChannel_, *buffer_, *rate_, *driver_ = nullptr;
};

}  // namespace player
