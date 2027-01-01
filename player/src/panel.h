#pragma once
#include <memory>
#include <vector>

#include "desk.h"
#include "eq_screen.h"
#include "in_out.h"
#include "layout.h"
#include "widgets.h"

namespace player {

// The large panel: a pedal or a built-in block with its controls, or the guitar, or, when there's nothing to
// show, what to add. That has the whole room under the chain while the chain is empty.
class Panel : public juce::Component, public Ground, private juce::Timer {
 public:
  void drawGround(juce::Graphics &g) override;
  juce::Rectangle<float> light() const override { return eq_ == nullptr ? juce::Rectangle<float>() : light_ - getPosition().toFloat(); }
  void lightFrom(juce::Rectangle<float> views) { light_ = views; }  // which the large EQ lies over; beside this
  explicit Panel(Desk &desk) : desk_(desk) {}
  void show(int id);  // of a pedal or a built-in block, kGuitar or kNothing
  int shown() const { return id_; }
  void begin();       // the keyboard to the boxes of what to add, when they're there
  void refresh();     // its state; made again only when it shows something else
  void showLevels(const Meters &meters) { if (levels_ != nullptr) levels_->show(meters.blocks[Meters::card], desk_.rig().most(id_)); }
  bool looks() const;  // it shows an EQ that wants the sound that comes out of it
  void look(double passed) { if (eq_ != nullptr) eq_->look(passed); }
  void resized() override;
  void paint(juce::Graphics &g) override;
  void mouseDown(const juce::MouseEvent &e) override;  // only the chain chooses
  void mouseDrag(const juce::MouseEvent &e) override;  // from between the knobs: to another page
  void mouseUp(const juce::MouseEvent &e) override;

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
  void buildControls(const Entry &its);
  void timerCallback() override;
  void turnTo(int page);
  void slide();  // the pages to where they are
  int count() const { return static_cast<int>(pages_.size()); }
  void buildEq(const Entry &its);
  void buildGate(const Entry &its);
  void buildDelay(const Entry &its);
  void buildReverb(const Entry &its);
  void buildTails(const Entry &its, size_t tails, const char *ring);
  void buildProblem(const Entry &its);
  void buildGuitar();
  void buildNothing();
  void paintGuitar(juce::Graphics &g);
  void paintNothing(juce::Graphics &g);
  void title(juce::Graphics &g, const juce::String &name, const juce::String &under, juce::Colour colour,
             float width, float below);  // `below`: what `under` may take
  const Entry *its() const { return id_ > 0 ? desk_.rig().find(id_) : nullptr; }
  float wider() const { return id_ > 0 ? static_cast<float>(getWidth()) - kPanelWide : 0; }  // an EQ, expanded
  float extra() const { return static_cast<float>(getHeight()) - kPanelHigh; }  // over the drawn height

  Desk &desk_;
  int id_ = kNothing;
  juce::Rectangle<float> light_;
  int page_ = 0;
  // The pages side by side, in what they show through; `at_` is between two of them as they slide.
  float at_ = 0, from_ = 0;
  double since_ = 0;
  bool dragged_ = false;
  juce::Component *strip_ = nullptr;
  std::vector<juce::Component *> pages_;
  bool tall_ = false;  // one row of knobs: there's room for taller art by its name
  Pill *pill_ = nullptr;
  float boxes_ = 0;  // the top of what to add
  bool lit_ = false;  // it was on when last refreshed
  juce::String made_;  // what the parts were made for
  std::unique_ptr<EqOwner> eqOwner_;  // what `eq_` shows; it outlives it
  std::vector<Placed> parts_;
  InOut *levels_ = nullptr;  // one of them
  EqScreen *eq_ = nullptr;   // one of them
  juce::Component *fed_ = nullptr;  // one of them: whether a pedal loads the guitar
};

}  // namespace player
