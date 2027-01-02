#include "howls.h"

namespace player {
namespace {

// What the one called that is plugged into now, by PipeWire or PulseAudio: "analog-output-speaker",
// "[In] Mic1". It's given a second: the window waits for it, and a sound server can hang.
juce::String portOf(const char *kind, const juce::String &name) {
  juce::ChildProcess ask;
  if (!ask.start(juce::StringArray{"timeout", "1", "pactl", "--format=json", "list", kind},
                 juce::ChildProcess::wantStdOut))
    return {};
  const juce::String said = ask.readAllProcessOutput();
  ask.waitForProcessToFinish(500);
  const juce::var parsed = juce::JSON::parse(said);
  if (const juce::Array<juce::var> *all = parsed.getArray())
    for (const juce::var &each : *all)
      if (each["description"].toString() == name) return each["active_port"].toString();
  return {};
}

}  // namespace

bool howls(const juce::String &input, const juce::String &output) {
  return portOf("sinks", output).containsIgnoreCase("speaker") &&
         portOf("sources", input).containsIgnoreCase("mic");
}

}  // namespace player
