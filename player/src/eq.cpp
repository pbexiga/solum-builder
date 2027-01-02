#include "eq.h"

namespace player {
namespace {

constexpr double kBandWidth = 0.7;  // the bands' Q: about two octaves

Control control(const char *ref, const char *name, const char *unit, double low, double high,
                double at) {
  Control out;
  out.ref = ref;
  out.name = name;
  out.unit = unit;
  out.low = low;
  out.high = high;
  out.at = out.usual = at;
  return out;
}

}  // namespace

juce::var EqView::said() const {
  auto *out = new juce::DynamicObject();
  out->setProperty("spectrum", spectrum);
  out->setProperty("peaks", peaks);
  out->setProperty("full range", wide);
  return out;
}

EqView EqView::read(const juce::var &from, EqView otherwise) {
  return {from.getProperty("spectrum", otherwise.spectrum),
          from.getProperty("peaks", otherwise.peaks),
          from.getProperty("full range", otherwise.wide)};
}

std::vector<Control> Eq::controls() {
  Control flat = control("flat", "Flat", "", 0, 1, 0);
  flat.positions = {"Off", "On"};
  return {lowCutControl(),
          control("low hz", "Low", "Hz", 40, 500, 200),
          control("low db", "Low", "dB", -12, 12, 0),
          control("mid hz", "Mid", "Hz", 200, 5000, 750),
          control("mid db", "Mid", "dB", -12, 12, 0),
          control("high hz", "High", "Hz", 1000, 15000, 3200),
          control("high db", "High", "dB", -12, 12, 0),
          highCutControl(),
          control("level", "Level", "dB", -18, 18, 0),
          flat};
}

std::vector<Band> Eq::bands(const std::vector<Control> &controls) {
  const auto at = [&](size_t k) { return controls.at(k).at; };
  return {{Band::lowCut, at(lowCut)},
          {Band::bell, at(lowHz), at(lowDb), kBandWidth},
          {Band::bell, at(midHz), at(midDb), kBandWidth},
          {Band::bell, at(highHz), at(highDb), kBandWidth},
          {Band::highCut, at(highCut)}};
}

std::vector<Control> Eq::flattened(std::vector<Control> controls) {
  for (const Handle &each : kBands) {
    Control &its = controls.at(each.cuts() ? each.hertz : each.db);
    its.at = its.usual;
  }
  controls.at(flat).at = 0;
  return controls;
}

void Eq::set(size_t control, double place) {
  switch (control) {
    case lowCut:
      return filters_.setHertz(0, place);
    case lowHz:
      return filters_.setHertz(1, place);
    case lowDb:
      return filters_.setDb(1, place);
    case midHz:
      return filters_.setHertz(2, place);
    case midDb:
      return filters_.setDb(2, place);
    case highHz:
      return filters_.setHertz(3, place);
    case highDb:
      return filters_.setDb(3, place);
    case highCut:
      return filters_.setHertz(4, place);
    case level:
      return level_.set(fromDb(place));
    case flat:
      return filters_.setFlat(place > .5);
    default:
      return;
  }
}

}  // namespace player
