#include "learner.h"

#include "widgets.h"

namespace player {

Learner::Learner(Desk &desk, int id, const juce::String &name, const juce::String &tooltip)
    : TextButton(name), desk_(desk), id_(id), name_(name) {
  setTooltip(tooltip);
  onClick = [this] {
    still_ = 0;
    desk_.change([id = id_, on = desk_.rig().learning(id_) < 0](Rig &rig) { rig.learn(id, on); });
  };
}

bool Learner::refresh() {
  const Entry *its = desk_.rig().find(id_);
  if (its == nullptr) return false;
  const double before = way_;
  way_ = desk_.rig().learning(id_);
  const int heard = desk_.rig().listened(id_);
  still_ = heard != heard_ || way_ < 0 ? 0 : still_ + 1;
  heard_ = heard;
  if (still_ > kLooks) {  // no sound card is playing, so it'd never end
    still_ = 0;
    desk_.change([id = id_](Rig &rig) { rig.learn(id, false); });
    way_ = -1;
  }
  setEnabled(its->heard());
  setButtonText(way_ < 0 ? name_ : juce::String("Listening..."));
  setToggleState(way_ >= 0, juce::dontSendNotification);
  if (way_ >= 0 || before >= 0) repaint();
  return way_ < 0 && before >= 0;
}

void Learner::paintOverChildren(juce::Graphics &g) {
  if (way_ < 0) return;
  g.setColour(themeOf(*this).colour(Theme::kHigh));
  g.fillRect(getLocalBounds()
                 .toFloat()
                 .reduced(1, 0)
                 .removeFromBottom(3.5f)
                 .withTrimmedBottom(1)
                 .withWidth(static_cast<float>(way_) * static_cast<float>(getWidth() - 2)));
}

}  // namespace player
