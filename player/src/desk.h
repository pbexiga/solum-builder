#pragma once
#include <juce_gui_basics/juce_gui_basics.h>

#include <functional>

#include "rig.h"

namespace player {

inline constexpr int kNothing = 0, kGuitar = -1;  // what can be open, beside a block's id

// What the parts of the window ask of the whole. A part shows the rig as it is when it's told to
// (`refresh`), and changes it only through here.
class Desk {
 public:
  virtual ~Desk() = default;
  virtual const Rig &rig() const = 0;
  // A knob or a switch: heard at once.
  virtual void turn(int id, size_t control, double place) = 0;
  // Anything else: `how`, then every part shows what became of it; or why it couldn't be.
  virtual void change(const std::function<void(Rig &)> &how) = 0;
  virtual int open() const = 0;  // the block chosen: its id, kGuitar or kNothing
  virtual void open(int id) = 0;
  // A new block where its kind nearly always belongs, or, when the chain has its one amp or cab,
  // another in its place. Asks for a file, but for an EQ.
  virtual void add(Kind kind) = 0;
  virtual void replace(int id) = 0;
  virtual void menu(int id, juce::Component &at) = 0;  // what else can be done with a block
  virtual void toggleAdd() = 0;  // the window to add a block
  virtual bool adding() const = 0;
};

}  // namespace player
