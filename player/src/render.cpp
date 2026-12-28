// solum-player-render: a WAV through the player's chain, with no sound card. For the tests.
#include <juce_audio_formats/juce_audio_formats.h>
#include <juce_core/juce_core.h>

#include <iostream>
#include <stdexcept>

#include "amp.h"
#include "cab.h"
#include "chain.h"
#include "load.h"
#include "pedal.h"
#include "wav.h"

namespace {

const char *const kUsage =
    "usage: solum-player-render IN.wav OUT.wav [options]\n"
    "  --pedal=FILE.solum  --amp=FILE.nam  --cab=FILE.wav\n"
    "  --knob=NAME:PERCENT   a pedal's knob, instead of where it's drawn (as often as needed)\n"
    "  --turn=NAME:PERCENT   the same, turned there halfway through\n"
    "  --pickup=NAME         the guitar's, of those in the file (Off)\n"
    "  --pot=NAME            its volume pot: 250k, 500k or 1M (the pickup's usual one)\n"
    "  --guitar-volume=PERCENT, --turn-guitar=PERCENT  the pot's place, and halfway through\n"
    "  --light               the engine's light mode\n"
    "  --interface=DBU       the interface's input level (12)\n"
    "  --input=DB            the amp's Input (0)\n"
    "  --volume=DB           (0)\n"
    "  --amp-off  --cab-off  the block's switch\n"
    "  --buffer=SAMPLES      what the sound card would ask for at a time (64)\n"
    "IN.wav is what the interface gives, at 48 kHz.\n";

juce::File file(const juce::String &path) {
  return juce::File::getCurrentWorkingDirectory().getChildFile(path);
}

double number(const juce::ArgumentList &args, const char *option, double otherwise) {
  const juce::String given = args.getValueForOption(option);
  return given.isEmpty() ? otherwise : given.getDoubleValue();
}

// Each `option`'s knob, by its place in the pedal, and where to turn it (0 to 1).
std::vector<std::pair<size_t, double>> knobs(const player::PedalFile &pedal, const char *option,
                                             const juce::ArgumentList &args) {
  std::vector<std::pair<size_t, double>> out;
  for (const juce::ArgumentList::Argument &arg : args.arguments) {
    if (!arg.isLongOption(option)) continue;
    const juce::String setting = arg.getLongOptionValue();
    const juce::String name = setting.upToLastOccurrenceOf(":", false, false);
    size_t k = 0;
    while (k < pedal.knobs.size() && pedal.knobs[k].name != name) k++;
    if (k == pedal.knobs.size())
      throw std::runtime_error("The pedal has no knob called " + name.toStdString() + ".");
    out.emplace_back(k, setting.fromLastOccurrenceOf(":", false, false).getDoubleValue() / 100);
  }
  return out;
}

void write(const juce::File &to, const std::vector<float> &samples) {
  to.deleteFile();
  std::unique_ptr<juce::OutputStream> stream = to.createOutputStream();
  if (stream == nullptr) throw std::runtime_error("Couldn't write the output file.");
  juce::WavAudioFormat format;
  const auto writer = format.createWriterFor(
      stream, juce::AudioFormatWriterOptions{}
                  .withSampleRate(player::kRate)
                  .withNumChannels(1)
                  .withBitsPerSample(32)
                  .withSampleFormat(juce::AudioFormatWriterOptions::SampleFormat::floatingPoint));
  const float *channels[] = {samples.data()};
  if (writer == nullptr ||
      !writer->writeFromFloatArrays(channels, 1, static_cast<int>(samples.size())))
    throw std::runtime_error("Couldn't write the output file.");
}

void render(const juce::ArgumentList &args) {
  const player::Audio clip = player::readWav(file(args[0].text), 60);
  if (clip.rate != static_cast<int>(player::kRate))
    throw std::runtime_error("The input has to be at 48 kHz.");

  player::Chain chain;
  chain.setInterfaceLevel(number(args, "--interface", player::kDefaultDbu));
  chain.setVolume(number(args, "--volume", 0));
  player::Chain::Blocks blocks;
  std::shared_ptr<player::Pedal> pedal;
  if (const juce::String path = args.getValueForOption("--pedal"); path.isNotEmpty()) {
    player::PedalFile drawn = player::readPedalFile(file(path));
    player::Plugged plugged;
    plugged.guitar = drawn.guitarCalled(args.getValueForOption("--pickup"));
    plugged.pot = drawn.potCalled(args.getValueForOption("--pot"), plugged.guitar);
    plugged.volume = number(args, "--guitar-volume", 100) / 100;
    for (const auto &[k, at] : knobs(drawn, "knob", args)) drawn.knobs[k].at = at;
    blocks.push_back(pedal = std::make_shared<player::Pedal>(
        std::move(drawn), plugged,
        args.containsOption("--light") ? player::Mode::light : player::Mode::normal));
  }
  const juce::String capture = args.getValueForOption("--amp");
  const auto amp = capture.isEmpty() ? std::make_shared<player::Amp>()
                                     : std::make_shared<player::Amp>(file(capture));
  amp->setInput(number(args, "--input", 0));
  amp->switchOn(!args.containsOption("--amp-off"));
  blocks.push_back(amp);
  if (const juce::String path = args.getValueForOption("--cab"); path.isNotEmpty()) {
    const auto cab = std::make_shared<player::Cab>(file(path));
    cab->switchOn(!args.containsOption("--cab-off"));
    blocks.push_back(cab);
  }
  chain.setBlocks(blocks);

  const std::vector<float> in(clip.samples.begin(), clip.samples.end());
  std::vector<float> out(in.size());
  const int buffer = juce::jmax(1, static_cast<int>(number(args, "--buffer", 64)));
  const int length = static_cast<int>(in.size());
  player::Load load;
  const auto started = player::Load::Clock::now();
  bool turned = pedal == nullptr;
  for (int j = 0; j < length; j += buffer) {
    if (!turned && j >= length / 2) {
      turned = true;
      const auto turns = knobs(pedal->file(), "turn", args);
      for (const auto &[k, at] : turns) pedal->turn(k, at);
      const bool guitar = args.containsOption("--turn-guitar");
      if (guitar) pedal->turnGuitar(number(args, "--turn-guitar", 100) / 100);
      // this runs faster than time: let the pedal's thread design its filter, as it would live
      if (guitar || !turns.empty()) juce::Thread::sleep(200);
    }
    const auto block = player::Load::Clock::now();
    const int n = juce::jmin(buffer, length - j);
    chain.process(in.data() + j, out.data() + j, n);
    load.add(block, n);
  }
  const std::chrono::duration<double> took = player::Load::Clock::now() - started;
  write(file(args[1].text), out);
  std::cout << "CPU " << juce::roundToInt(100 * took.count() * player::kRate / length)
            << " % of a core, " << juce::roundToInt(100 * load.worst()) << " % at worst\n";
  if (pedal != nullptr && pedal->muted()) std::cout << "the pedal ended muted\n";
}

}  // namespace

int main(int argc, char *argv[]) {
  const juce::ArgumentList args(argc, argv);
  if (args.size() < 2 || args[0].isOption() || args[1].isOption()) {
    std::cerr << kUsage;
    return 2;
  }
  try {
    render(args);
  } catch (const std::exception &err) {
    std::cerr << "solum-player-render: " << err.what() << "\n";
    return 1;
  }
  return 0;
}
