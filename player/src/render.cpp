// solum-player-render: a WAV through the player's chain, with no sound card. For the tests.
#include <juce_audio_formats/juce_audio_formats.h>
#include <juce_core/juce_core.h>

#include <algorithm>
#include <chrono>
#include <iostream>
#include <optional>
#include <stdexcept>
#include <thread>

#include "edge.h"
#include "load.h"
#include "pitch.h"
#include "preset.h"
#include "rig.h"
#include "wav.h"

namespace {

const char *const kUsage =
    "usage: solum-player-render IN.wav OUT.wav [options]\n"
    "  --pedal=FILE.solum  --amp=FILE.nam  --cab=FILE.wav   in that order\n"
    "  --set=NAME:PLACE      a pedal's knob (percent) or switch (its position's name), instead of\n"
    "                        where it's drawn (as often as needed)\n"
    "  --turn=NAME:PLACE     the same, put there halfway through\n"
    "  --pickup=NAME         the guitar's (none: buffered)\n"
    "  --pot=NAME            its volume pot: 250k, 500k or 1M (the pickup's usual one)\n"
    "  --guitar-volume=PERCENT, --turn-guitar=PERCENT  the pot's place, and halfway through\n"
    "  --light               the engine's light mode\n"
    "  --low-latency         the engine's prompt filters, as the player has them unless told "
    "otherwise\n"
    "  --interface=DBU       the interface's input level (12)\n"
    "  --input=DB            the amp's Input (0)\n"
    "  --volume=DB           (0)\n"
    "  --amp-off  --cab-off  the block's switch\n"
    "  --rig=FILE.json       instead of the above but --interface: a whole rig, or a\n"
    "                        .solumpreset, and what's done to it while it plays, in \"events\"\n"
    "  --save=FILE           the rig as it is at the end, as a preset\n"
    "  --buffer=SAMPLES      what the sound card would ask for at a time (64)\n"
    "  --cores=N             threads that work it out (1), at whatever priority they get\n"
    "  --live                a buffer at a time as a sound card asks for them, not as fast as can "
    "be\n"
    "  --would-take          only says what a preset or --rig would take, timed as before it's "
    "opened\n"
    "  --tune=A              only says what the tuner hears of IN.wav, 15 times a second, its A so "
    "many hertz\n"
    "IN.wav is what the interface gives, at its own rate, 44.1 kHz or more.\n";

juce::File file(const juce::String &path) {
  return juce::File::getCurrentWorkingDirectory().getChildFile(path);
}

double number(const juce::ArgumentList &args, const char *option, double otherwise) {
  const juce::String given = args.getValueForOption(option);
  return given.isEmpty() ? otherwise : given.getDoubleValue();
}

// Puts the pedal's knobs and switches where each `option` says.
void turn(player::Rig &rig, int pedal, const char *option, const juce::ArgumentList &args) {
  for (const juce::ArgumentList::Argument &arg : args.arguments) {
    if (!arg.isLongOption(option)) continue;
    const juce::String setting = arg.getLongOptionValue();
    const juce::String name = setting.upToLastOccurrenceOf(":", false, false);
    const juce::String place = setting.fromLastOccurrenceOf(":", false, false);
    const std::vector<player::Control> &controls = rig.find(pedal)->controls;
    size_t k = 0;
    while (k < controls.size() && controls[k].name != name) k++;
    if (k == controls.size())
      throw std::runtime_error("The pedal has no knob or switch called " + name.toStdString() +
                               ".");
    if (!controls[k].isSwitch()) {
      rig.turn(pedal, k, place.getDoubleValue() / 100);
    } else if (controls[k].positions.contains(place)) {
      rig.turn(pedal, k, controls[k].positions.indexOf(place));
    } else {
      throw std::runtime_error(name.toStdString() + " has no position called " +
                               place.toStdString() + ".");
    }
  }
}

// The rig the options describe; a pedal is its first block.
void build(player::Rig &rig, const juce::ArgumentList &args) {
  if (args.containsOption("--light")) rig.setQuality(player::Quality::saver);
  rig.setGuitar(player::guitarCalled(args.getValueForOption("--pickup"),
                                     args.getValueForOption("--pot"),
                                     number(args, "--guitar-volume", 100) / 100));
  if (const juce::String path = args.getValueForOption("--pedal"); path.isNotEmpty())
    turn(rig, rig.add(player::Kind::pedal, file(path), 0), "set", args);
  if (const juce::String path = args.getValueForOption("--amp"); path.isNotEmpty()) {
    const int amp = rig.add(player::Kind::amp, file(path), 9);
    rig.turn(amp, 0, number(args, "--input", 0));
    rig.switchOn(amp, !args.containsOption("--amp-off"));
  }
  if (const juce::String path = args.getValueForOption("--cab"); path.isNotEmpty())
    rig.switchOn(rig.add(player::Kind::cab, file(path), 9), !args.containsOption("--cab-off"));
  rig.load(rig.state());  // made with everything there from the start: nothing glides
  rig.setVolume(number(args, "--volume", 0));  // further than a preset may
}

// A preset with its files, and what couldn't be found said. They're looked for as the window does,
// in the folder "library" beside it for the library.
player::Package opened(const juce::File &from) {
  player::Preset preset = player::readPreset(from);
  const juce::File beside = from.getParentDirectory();
  for (const player::Lost &each :
       player::findFiles(preset.holds, beside, beside.getChildFile("library")))
    std::cout << "lost: " << each.kind << " " << preset.holds.files[each.which].called
              << (each.other.data != nullptr ? " (another has its name)" : "") << "\n";
  return preset.holds;
}

player::Chain::How fade(const juce::var &event) {
  return event["seamless"] ? player::Chain::How::seamless : player::Chain::How::dip;
}

std::optional<player::Kind> ownKind(const juce::String &word) {  // a built-in block's
  if (word == "eq") return player::Kind::eq;
  if (word == "gate") return player::Kind::gate;
  if (word == "delay") return player::Kind::delay;
  if (word == "reverb") return player::Kind::reverb;
  return {};
}

// What `event` says: {"at": seconds, "do": "on", "block": 2, "to": false}.
void happen(player::Rig &rig, const juce::var &event, const juce::File &folder) {
  const juce::String what = event["do"].toString();
  const int id = event["block"];
  const juce::var to = event["to"];
  const auto quality = [&] {
    return to.toString() == "cpu saver"       ? player::Quality::saver
           : to.toString() == "high fidelity" ? player::Quality::high
                                              : player::Quality::usual;
  };
  if (what == "on")
    rig.switchOn(id, to);
  else if (what == "buffered")
    rig.setBuffered(id, to);
  else if (what == "move")
    rig.move(id, static_cast<size_t>(static_cast<int>(to)));
  else if (what == "remove")
    rig.remove(id);
  else if (what == "duplicate")
    rig.duplicate(id);
  else if (what == "replace")
    rig.replace(id, folder.getChildFile(to.toString()));
  else if (what == "add pedal")
    rig.add(player::Kind::pedal, folder.getChildFile(event["file"].toString()),
            static_cast<size_t>(static_cast<int>(to)));
  else if (what == "try" && ownKind(to.toString()))
    rig.tryOut(*ownKind(to.toString()), 0, {},
               static_cast<size_t>(static_cast<int>(event["place"])));
  else if (what == "try")  // "block" 0 or none: a new one
    rig.tryOut(to.toString() == "amp"   ? player::Kind::amp
               : to.toString() == "cab" ? player::Kind::cab
                                        : player::Kind::pedal,
               id, player::readSource(folder.getChildFile(event["file"].toString())),
               static_cast<size_t>(static_cast<int>(event["place"])));
  else if (what == "keep")
    rig.keepTried();
  else if (what == "give up")
    rig.giveUp();
  else if (what.startsWith("add ") && ownKind(what.substring(4)))
    rig.add(*ownKind(what.substring(4)), player::Source{},
            static_cast<size_t>(static_cast<int>(to)));
  else if (what == "learn")
    rig.learn(id, to);
  else if (what == "turn")
    rig.turn(id, static_cast<size_t>(static_cast<int>(event["control"])), to);
  else if (what == "quality")
    id > 0 ? rig.setQuality(id, quality()) : rig.setQuality(quality());
  else if (what == "low latency")
    rig.setLowLatency(to);
  else if (what == "open")
    rig.load(opened(folder.getChildFile(to.toString())), fade(event));
  else if (what == "new")
    rig.clear(fade(event));
  else if (what == "global")
    rig.setGlobal(to, fade(event));
  else if (what == "pair")
    rig.setPair(player::readPreset(folder.getChildFile(to.toString())).holds);
  else if (what == "clear global")
    rig.clearGlobal(to.toString() == "amp" ? player::Kind::amp : player::Kind::cab);
  else if (what == "place")
    rig.makePlace(to.toString() == "amp" ? player::Kind::amp : player::Kind::cab);
  else if (what == "use")
    rig.useInPreset(to.toString() == "amp" ? player::Kind::amp : player::Kind::cab);
  else if (what == "add amp" || what == "add cab")
    rig.add(what == "add amp" ? player::Kind::amp : player::Kind::cab,
            folder.getChildFile(event["file"].toString()),
            static_cast<size_t>(static_cast<int>(to)));
  else if (what == "volume")
    rig.setVolume(to);
  else if (what == "mute")
    rig.chain.setMute(to);
  else if (what == "guitar")
    rig.setGuitar(player::guitarCalled(to["pickup"].toString(), to["pot"].toString(),
                                       to.getProperty("volume", 1)));
  else
    throw std::runtime_error("There's nothing to do called " + what.toStdString() + ".");
}

void write(const juce::File &to, const std::vector<float> &samples, int rate) {
  to.deleteFile();
  std::unique_ptr<juce::OutputStream> stream = to.createOutputStream();
  if (stream == nullptr) throw std::runtime_error("Couldn't write the output file.");
  juce::WavAudioFormat format;
  const auto writer = format.createWriterFor(
      stream, juce::AudioFormatWriterOptions{}
                  .withSampleRate(rate)
                  .withNumChannels(1)
                  .withBitsPerSample(32)
                  .withSampleFormat(juce::AudioFormatWriterOptions::SampleFormat::floatingPoint));
  const float *channels[] = {samples.data()};
  if (writer == nullptr ||
      !writer->writeFromFloatArrays(channels, 1, static_cast<int>(samples.size())))
    throw std::runtime_error("Couldn't write the output file.");
}

// Seconds, the hertz it hears just then, and the note, cents and words it shows; "-" for none.
void tune(const std::vector<double> &guitar, double dbu, double a) {
  constexpr int each = static_cast<int>(player::kRate / 15);
  const auto tape = std::make_unique<player::Tape>();
  player::Ear ear;
  player::Tuning shown;
  std::vector<double> volts = guitar;
  for (double &x : volts) x *= player::fullScaleVolts(dbu);
  for (size_t j = 0; j + each <= volts.size(); j += each) {
    tape->write(volts.data() + j, each, 1);
    const player::Ear::Heard heard = ear.hear(*tape, tape->count());
    shown.hear(heard, a, each / player::kRate);
    std::cout << static_cast<double>(j + each) / player::kRate << "\t"
              << juce::String(heard.hertz, 4) << "\t";
    if (shown.any())
      std::cout << shown.name() << shown.octave() << "\t" << juce::String(shown.cents(), 3) << "\t"
                << shown.says() << "\n";
    else
      std::cout << "-\t0\t-\n";
  }
}

void render(const juce::ArgumentList &args) {
  const player::Audio clip = player::readWav(*player::readSource(file(args[0].text)).data, 60);
  const double rate = clip.rate;
  const bool tunes = args.containsOption("--tune");
  if (!player::Edge::takes(rate) || (tunes && clip.rate != static_cast<int>(player::kRate)))
    throw std::runtime_error(tunes ? "The input has to be at 48 kHz."
                                   : "The input has to be at 44.1 kHz or more.");
  if (tunes)
    return tune(clip.samples, number(args, "--interface", player::kDefaultDbu),
                number(args, "--tune", 440));

  player::Rig rig;
  rig.setLowLatency(args.containsOption("--low-latency"));
  rig.chain.setInterfaceLevel(number(args, "--interface", player::kDefaultDbu));
  juce::Array<juce::var> events;
  juce::File folder;
  if (const juce::String path = args.getValueForOption("--rig"); path.isNotEmpty()) {
    const juce::var from = juce::JSON::parse(file(path));
    folder = file(path).getParentDirectory();
    if (file(path).hasFileExtension(player::kPresetEnding))
      rig.load(opened(file(path)));
    else
      rig.load(from, folder);
    if (from["events"].isArray()) events = *from["events"].getArray();
  } else {
    build(rig, args);
  }

  if (args.containsOption("--would-take")) {
    const auto started = std::chrono::steady_clock::now();
    const double takes = rig.wouldTake(rig.state(), static_cast<int>(number(args, "--buffer", 64)),
                                       static_cast<int>(number(args, "--cores", 1)));
    const std::chrono::duration<double> took = std::chrono::steady_clock::now() - started;
    std::cout << "It would take " << juce::roundToInt(100 * takes) << " % at worst, found in "
              << juce::roundToInt(1000 * took.count()) << " ms\n";
    return;
  }

  const std::vector<float> in(clip.samples.begin(), clip.samples.end());
  std::vector<float> out(in.size());
  const int buffer = juce::jmax(1, static_cast<int>(number(args, "--buffer", 64)));
  const int length = static_cast<int>(in.size());
  player::Edge edge(rig.chain);
  edge.prepare(rate, buffer);
  player::Load load;
  player::Team team;
  const int cores = static_cast<int>(number(args, "--cores", 1));
  if (cores > 1) {
    team.anyPriority = true;
    team.start();
    while (team.ready() < std::min(cores - 1, player::Team::most())) juce::Thread::sleep(1);
  }
  using Clock = std::chrono::steady_clock;
  const bool live = args.containsOption("--live");
  auto due = Clock::now();
  int late = 0, next = 0;
  const bool guitar = args.containsOption("--turn-guitar"), knob = args.containsOption("--turn");
  bool turned = !guitar && !knob;
  std::chrono::duration<double> took{0};
  for (int j = 0; j < length; j += buffer) {
    bool changed = false;
    if (!turned && j >= length / 2) {
      turned = changed = true;
      if (knob) turn(rig, rig.blocks().at(0).id, "turn", args);
      if (guitar) {
        player::Guitar now = rig.guitar();
        now.volume = number(args, "--turn-guitar", 100) / 100;
        rig.setGuitar(now);
      }
    }
    for (; next < events.size() && j >= static_cast<double>(events[next]["at"]) * rate; next++) {
      happen(rig, events[next], folder);
      changed = true;
    }
    // this runs faster than time: let the pedals' threads design their filters, as they would live
    if (changed) juce::Thread::sleep(200);
    const int n = juce::jmin(buffer, length - j);
    if (live) {
      std::this_thread::sleep_until(due);
      due = std::max(due, Clock::now() - std::chrono::milliseconds(1)) +
            std::chrono::nanoseconds(static_cast<juce::int64>(1e9 * n / rate));
    }
    const auto block = Clock::now();
    edge.process(in.data() + j, out.data() + j, n, &team, cores);
    const std::chrono::duration<double> once = Clock::now() - block;
    took += once;
    late += once.count() * rate > n;
    load.add(once.count() * rate / n, n);
    rig.tidy();
  }
  write(file(args[1].text), out, clip.rate);
  if (const juce::String to = args.getValueForOption("--save"); to.isNotEmpty())
    player::writePreset(file(to), "Saved", rig.state());
  std::cout << "CPU " << juce::roundToInt(100 * took.count() * rate / length) << " % of a core, "
            << juce::roundToInt(100 * load.worst()) << " % at worst, " << late
            << " blocks late, delay " << rig.delay() << " samples\n";
  if (load.tooMuch()) std::cout << "It would have been muted\n";
  for (const player::Entry &each : rig.blocks())
    if (rig.muted(each.id)) std::cout << each.name << " ended muted\n";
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
