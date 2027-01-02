// The window behind About, in Advanced: what this is, its version, its keys and whose work is in it
// (D-1081).
#pragma once
#include <memory>
#include <vector>

#include "sheets.h"

namespace player {

class About : public Sheet {
 public:
  About();
  ~About() override;
  void fit() override { resized(); }  // now that it has a theme to measure its links by
  void resized() override;
  void paint(juce::Graphics &g) override;

 private:
  class Link;
  struct Row {
    std::unique_ptr<Words> name;
    std::unique_ptr<juce::Component> says;
  };
  Row row(const juce::String &name, std::unique_ptr<juce::Component> says);
  Words what_, credits_, rights_;
  std::unique_ptr<Link> site_, licence_, names_;
  std::vector<Row> facts_, keys_;
};

}  // namespace player
