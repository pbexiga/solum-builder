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

std::vector<Control> Eq::controls() {
  return {lowCutControl(),
          control("low hz", "Low", "Hz", 40, 1000, 200),
          control("low db", "Low", "dB", -12, 12, 0),
          control("mid hz", "Mid", "Hz", 100, 8000, 750),
          control("mid db", "Mid", "dB", -12, 12, 0),
          control("high hz", "High", "Hz", 500, 15000, 3200),
          control("high db", "High", "dB", -12, 12, 0),
          highCutControl(),
          control("level", "Level", "dB", -18, 18, 0)};
}

std::vector<Band> Eq::bands(const std::vector<Control> &controls) {
  const auto at = [&](size_t k) { return controls.at(k).at; };
  return {{Band::lowCut, at(lowCut)},
          {Band::bell, at(lowHz), at(lowDb), kBandWidth},
          {Band::bell, at(midHz), at(midDb), kBandWidth},
          {Band::bell, at(highHz), at(highDb), kBandWidth},
          {Band::highCut, at(highCut)}};
}

void Eq::set(size_t control, double place) {
  switch (control) {
    case lowCut: return filters_.setHertz(0, place);
    case lowHz: return filters_.setHertz(1, place);
    case lowDb: return filters_.setDb(1, place);
    case midHz: return filters_.setHertz(2, place);
    case midDb: return filters_.setDb(2, place);
    case highHz: return filters_.setHertz(3, place);
    case highDb: return filters_.setDb(3, place);
    case highCut: return filters_.setHertz(4, place);
    case level: return level_.set(fromDb(place));
    default: return;
  }
}

}  // namespace player
