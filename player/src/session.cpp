#include "session.h"

namespace player {

juce::String Session::print() const {
  const Package now = rig_.state();
  // a knob put back by hand lands within a thousandth
  juce::String out = juce::JSON::toString(
      now.state,
      juce::JSON::FormatOptions{}.withSpacing(juce::JSON::Spacing::none).withMaxDecimalPlaces(3));
  for (const Source &each : now.files) out << "/" << each.called << " " << each.checksum;
  return out;
}

juce::String Session::group() const {
  const Library::Item *its = library_.find(file_);
  return its == nullptr ? juce::String() : its->group;
}

Session::Mark Session::mark() const {
  // not blocks(): the global pair isn't in it
  if (file_ == juce::File())
    return rig_.state().state["blocks"].size() == 0 ? Mark::none : Mark::neverSaved;
  if (print() != settled_) return Mark::changed;
  if (!library_.holds(file_)) return Mark::elsewhere;
  return library_.gone() ? Mark::neverSaved : Mark::none;  // with its folder it's gone too, for now
}

bool Session::wouldLose() const {
  const Mark now = mark();
  return now == Mark::changed || now == Mark::neverSaved;
}

void Session::clear(Chain::How how) {
  rig_.clear(how);
  name_ = checksum_ = {};
  file_ = juce::File();
  settle();
}

void Session::open(const Preset &preset, const juce::File &from, bool answered, Chain::How how) {
  rig_.load(preset.holds, how);
  name_ = preset.name;
  file_ = from;
  const std::optional<Glance> seen = glance(from);
  checksum_ = seen ? seen->checksum : juce::String();
  settle();
  if (answered) settled_ = {};
}

void Session::saveTo(const juce::File &file, const juce::String &name) {
  checksum_ = writePreset(file, name, rig_.state());
  file_ = file;
  name_ = nameFrom(name);
  settle();
  library_.refresh();
}

void Session::saveAs(const juce::String &name, const juce::String &group) {
  if (nameFrom(name).isEmpty()) throw std::runtime_error("A preset needs a name.");
  saveTo(library_.placeFor(name, group), name);
}

void Session::follow() {
  if (file_ == juce::File() || file_.existsAsFile() || (library_.gone() && library_.holds(file_)))
    return;
  for (const Library::Item &each : library_.items())
    if (library_.checksum(each) == checksum_) {
      file_ = each.file;
      return;
    }
  file_ = juce::File();  // it plays on, and only here
  settled_ = {};
}

void Session::moved(const juce::File &from, const juce::File &to) {
  if (file_ != from) return;
  file_ = to;
  if (const Library::Item *its = library_.find(to)) {
    name_ = its->name;
    checksum_ = library_.checksum(*its);
  }
}

}  // namespace player
