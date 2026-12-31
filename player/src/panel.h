#pragma once
#include <memory>
#include <vector>

#include "desk.h"
#include "layout.h"
#include "widgets.h"

namespace player {

// The large panel: a pedal or a built-in block with its controls, or the guitar, or, when there's nothing to
// show, what to add. That has the whole room under the chain while the chain is empty.
class Panel : public juce::Component {
 public:
  explicit Panel(Desk &desk) : desk_(desk) {}
  void show(int id);  // of a pedal or a built-in block, kGuitar or kNothing
  void begin();       // the keyboard to the boxes of what to add, when they're there
  void refresh();     // its state; made again only when it shows something else
  void resized() override;
  void paint(juce::Graphics &g) override;

 private:
  struct Placed {
    std::unique_ptr<juce::Component> what;
    std::function<void()> place, show;
  };

  template <class Part> Part &part(std::unique_ptr<Part> what, std::function<void(Part &)> place,
                                   std::function<void(Part &)> show = nullptr);
  juce::TextButton &button(const juce::String &words, juce::Rectangle<float> area,
                           std::function<void()> pressed);
  void build();
  void buildBlock(const Entry &its);
  size_t buildControls(const Entry &its);  // how many pages there are
  void buildGate(const Entry &its);
  void buildDelay(const Entry &its);
  void buildReverb(const Entry &its);
  void buildTails(const Entry &its, size_t tails, const char *ring);
  void buildProblem(const Entry &its);
  void buildGuitar();
  void buildNothing();
  void paintGuitar(juce::Graphics &g);
  void paintNothing(juce::Graphics &g);
  void title(juce::Graphics &g, const juce::String &name, const juce::String &under, juce::uint32 colour,
             float width, float below);  // `below`: what `under` may take
  const Entry *its() const { return id_ > 0 ? desk_.rig().find(id_) : nullptr; }
  float extra() const { return static_cast<float>(getHeight()) - kPanelHigh; }  // over the drawn height

  Desk &desk_;
  int id_ = kNothing;
  size_t page_ = 0;
  float boxes_ = 0;  // the top of what to add
  juce::String made_;  // what the parts were made for
  std::vector<Placed> parts_;
  juce::Component *fed_ = nullptr;  // one of them: whether a pedal loads the guitar
};

}  // namespace player
