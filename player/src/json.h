// Reading a JSON file whose shape is known: anything else than expected says it's damaged.
#pragma once
#include <juce_core/juce_core.h>

#include <stdexcept>
#include <string>
#include <vector>

namespace player::json {

struct Damaged : std::runtime_error {
  Damaged() : runtime_error("It isn't as it should be inside.") {}
};

inline std::string text(const juce::var &from, const char *key) {
  const juce::var value = from[key];
  if (!value.isString()) throw Damaged();
  return value.toString().toStdString();
}

inline const juce::Array<juce::var> &list(const juce::var &from, const char *key) {
  const juce::Array<juce::var> *value = from[key].getArray();
  if (value == nullptr) throw Damaged();
  return *value;
}

inline double number(const juce::var &value) {
  if (!value.isDouble() && !value.isInt() && !value.isInt64()) throw Damaged();
  return value;
}

inline std::vector<double> numbers(const juce::var &from) {
  const juce::Array<juce::var> *values = from.getArray();
  if (values == nullptr) throw Damaged();
  std::vector<double> out;
  for (const juce::var &value : *values) out.push_back(number(value));
  return out;
}

}  // namespace player::json
