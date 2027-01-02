#include "preset.h"

#include <algorithm>
#include <stdexcept>

namespace player {
namespace {

// The mark, the format's number (32 bits, the lowest first, as every number in it), the SHA-256 of
// all that follows, then that: one zlib stream.
constexpr char kMark[] = "solumpreset";  // and its closing zero
constexpr size_t kMarked = sizeof(kMark), kNumbered = kMarked + 4, kHeader = kNumbered + 32;
constexpr juce::uint32 kFormat = 1;
// The most it may unpack to, so a damaged or a wicked one can't fill the memory.
constexpr juce::int64 kMostBytes = 128 << 20, kMostWords = 1 << 20;

[[noreturn]] void refuse(const juce::String &why) { throw std::runtime_error(why.toStdString()); }
[[noreturn]] void damaged(const juce::File &file) {
  refuse(file.getFileName() +
         " is damaged, or isn't a preset. If someone sent it, ask for it again.");
}

juce::uint32 numberAt(const void *data) { return juce::ByteOrder::littleEndianInt(data); }

// The header's checksum, in letters; empty when it isn't a preset's header.
juce::String headed(const char *header) {
  if (std::memcmp(header, kMark, kMarked) != 0) return {};
  return juce::String::toHexString(header + kNumbered, 32, 0);
}

// `size` bytes unpacked: false when there aren't that many.
bool take(juce::InputStream &from, juce::MemoryBlock &to, juce::int64 size) {
  to.reset();
  juce::MemoryOutputStream out(to, false);
  const juce::int64 got = out.writeFromInputStream(from, size);
  out.flush();
  return got == size;
}

// The preset.json at the start of the stream; nothing: it's damaged.
juce::var words(juce::InputStream &unpacked, juce::int64 &size) {
  juce::MemoryBlock block;
  if (!take(unpacked, block, 4)) return {};
  size = numberAt(block.getData());
  if (size > kMostWords || !take(unpacked, block, size)) return {};
  const juce::var out = juce::JSON::parse(block.toString());
  return out.getDynamicObject() != nullptr ? out : juce::var();
}

juce::File home() { return juce::File::getSpecialLocation(juce::File::userHomeDirectory); }
juce::StringArray users() { return {juce::SystemStats::getLogonName(), home().getFileName()}; }

juce::File placeFrom(const juce::String &place) {
  if (place.startsWith("~/")) return home().getChildFile(place.substring(2));
  return juce::File::isAbsolutePath(place) && !place.startsWithChar('~') ? juce::File(place)
                                                                         : juce::File();
}

// A name with no way out of the folder it's looked for in.
juce::String fileName(const juce::String &name) {
  const juce::String out = legalName(
      name.fromLastOccurrenceOf("/", false, false).fromLastOccurrenceOf("\\", false, false));
  return out.containsOnly(". ") ? juce::String("file") : out;
}

}  // namespace

juce::String nameFrom(const juce::String &words) {
  juce::String out;
  for (auto at = words.getCharPointer(); !at.isEmpty(); ++at)
    out += juce::String::charToString(*at < 32 || *at == 127 ? ' ' : *at);
  return out.trim().substring(0, kLongestName).trim();
}

juce::String placeOf(const juce::File &file, const juce::File &home,
                     const juce::StringArray &users) {
  if (file == juce::File()) return {};
  const bool inside = file.isAChildOf(home);
  const juce::String place = inside
                                 ? "~/" + file.getRelativePathFrom(home).replaceCharacter('\\', '/')
                                 : file.getFullPathName();
  // the file's own name is said anyway: it's the folders that aren't to tell who it was
  const juce::String folders = place.upToLastOccurrenceOf(file.getFileName(), false, false);
  for (const juce::String &user : users)
    if (user.isNotEmpty() && folders.containsIgnoreCase(user)) return {};
  return place;
}

juce::String kindOf(const Package &holds, size_t file) {
  if (const juce::Array<juce::var> *blocks = holds.state["blocks"].getArray())
    for (const juce::var &each : *blocks)
      if (each.hasProperty("file") && static_cast<int>(each["file"]) == static_cast<int>(file))
        return each["kind"].toString();
  return {};
}

juce::String print(const Package &holds) {
  juce::String out = juce::JSON::toString(holds.state, true);
  for (const Source &each : holds.files) out << "/" << each.called << " " << each.checksum;
  return out;
}

void leaveFilesOut(Package &holds) {
  for (size_t k = 0; k < holds.files.size(); k++)
    if (kindOf(holds, k) != "pedal") holds.files[k].data = nullptr;
}

// ---- the file ----

juce::String writePreset(const juce::File &file, const juce::String &name, const Package &holds) {
  juce::Array<juce::var> files;
  juce::int64 all = 0;
  for (const Source &each : holds.files) {
    auto *one = new juce::DynamicObject();
    one->setProperty("name", each.called);
    one->setProperty("sha256", each.checksum);
    one->setProperty("size", each.size);
    one->setProperty("place", placeOf(each.file, home(), users()));
    one->setProperty("inside", each.data != nullptr);
    if (each.leftOut) one->setProperty("left out", true);
    files.add(one);
    if (each.data != nullptr) all += each.size;
  }
  if (all > kMostBytes)
    refuse("The files in this chain are too large for a preset: 128 MB at most.");
  auto *preset = new juce::DynamicObject();
  preset->setProperty("name", nameFrom(name));
  for (const juce::NamedValueSet::NamedValue &each :
       holds.state.getDynamicObject()->getProperties())
    preset->setProperty(each.name, each.value);
  preset->setProperty("files", files);
  const juce::String json = juce::JSON::toString(juce::var(preset), true);

  juce::MemoryOutputStream packed;
  {
    juce::GZIPCompressorOutputStream stream(packed, 9);
    stream.writeInt(static_cast<int>(json.getNumBytesAsUTF8()));
    stream.write(json.toRawUTF8(), json.getNumBytesAsUTF8());
    for (const Source &each : holds.files)
      if (each.data != nullptr) stream.write(each.data->getData(), each.data->getSize());
  }
  const juce::MemoryBlock checksum =
      juce::SHA256(packed.getData(), packed.getDataSize()).getRawData();

  const juce::String cant = "The preset couldn't be saved in " +
                            file.getParentDirectory().getFullPathName() +
                            ". Is the disk full, or the folder not yours to write in?";
  if (!file.getParentDirectory().createDirectory()) refuse(cant);
  juce::TemporaryFile fresh(file);
  {
    juce::FileOutputStream out(fresh.getFile());
    if (!out.openedOk()) refuse(cant);
    out.write(kMark, kMarked);
    out.writeInt(static_cast<int>(kFormat));
    out.write(checksum.getData(), checksum.getSize());
    out.write(packed.getData(), packed.getDataSize());
    out.flush();
    if (out.getStatus().failed()) refuse(cant);
  }
  if (!fresh.overwriteTargetFileWithTemporary()) refuse(cant);
  return juce::String::toHexString(checksum.getData(), static_cast<int>(checksum.getSize()), 0);
}

Preset readPreset(const juce::File &file) {
  if (!file.existsAsFile()) refuse("The preset isn't there: " + file.getFullPathName());
  juce::MemoryBlock data;
  if (file.getSize() > kMostBytes || !file.loadFileAsData(data) || data.getSize() < kHeader)
    damaged(file);
  const char *const bytes = static_cast<const char *>(data.getData());
  const juce::String checksum = headed(bytes);
  if (checksum.isEmpty()) damaged(file);
  if (numberAt(bytes + kMarked) > kFormat)
    refuse(file.getFileName() + " was saved by a newer solum-player. Update this one to open it.");
  if (checksumOf(bytes + kHeader, data.getSize() - kHeader) != checksum) damaged(file);

  juce::MemoryInputStream packed(bytes + kHeader, data.getSize() - kHeader, false);
  juce::GZIPDecompressorInputStream unpacked(packed);
  juce::int64 left = 0;
  const juce::var preset = words(unpacked, left);
  if (preset.isVoid()) damaged(file);
  Preset out;
  out.name = nameFrom(preset["name"].toString());
  if (out.name.isEmpty()) out.name = nameFrom(file.getFileNameWithoutExtension());
  left = kMostBytes;
  if (const juce::Array<juce::var> *files = preset["files"].getArray())
    for (const juce::var &each : *files) {
      Source source;
      source.called = fileName(each["name"].toString());
      source.checksum = each["sha256"].toString().toLowerCase();
      source.size = each["size"];
      source.file = placeFrom(each["place"].toString());
      source.leftOut = each["left out"];
      if (each["inside"]) {
        juce::MemoryBlock inside;
        if (source.size < 0 || source.size > left || !take(unpacked, inside, source.size) ||
            checksumOf(inside.getData(), inside.getSize()) != source.checksum)
          damaged(file);
        left -= source.size;
        source.data = std::make_shared<const juce::MemoryBlock>(std::move(inside));
      }
      out.holds.files.push_back(std::move(source));
    }
  auto *state = new juce::DynamicObject();
  for (const juce::NamedValueSet::NamedValue &each : preset.getDynamicObject()->getProperties())
    if (each.name.toString() != "name" && each.name.toString() != "files")
      state->setProperty(each.name, each.value);
  out.holds.state = state;
  return out;
}

std::optional<Glance> glance(const juce::File &file) {
  juce::FileInputStream in(file);
  char header[kHeader];
  if (!in.openedOk() || in.read(header, static_cast<int>(kHeader)) != static_cast<int>(kHeader))
    return {};
  Glance out;
  out.checksum = headed(header);
  if (out.checksum.isEmpty()) return {};
  if (numberAt(header + kMarked) <= kFormat) {
    juce::GZIPDecompressorInputStream unpacked(in);
    juce::int64 size = 0;
    out.name = nameFrom(words(unpacked, size)["name"].toString());
  }
  if (out.name.isEmpty()) out.name = nameFrom(file.getFileNameWithoutExtension());
  return out;
}

// ---- files that aren't in it ----

std::vector<Lost> findFiles(Package &holds, const juce::File &beside, const juce::File &library) {
  std::vector<Lost> out;
  for (size_t k = 0; k < holds.files.size(); k++) {
    Source &wanted = holds.files[k];
    if (wanted.data != nullptr) continue;
    Lost lost{k, kindOf(holds, k), {}};
    const ShelfIs &shelf = shelfCalled(lost.kind);
    // Whether that's it; one of its name that isn't is kept in mind.
    const auto is = [&](const juce::File &file) {
      if (!file.hasFileExtension(shelf.ending) || !file.existsAsFile()) return false;
      const juce::int64 size = file.getSize();
      const bool named = file.getFileName().equalsIgnoreCase(wanted.called);
      if (size <= 0 || size > kMostBytes ||
          (size != wanted.size && !(named && lost.other.data == nullptr)))
        return false;
      Source source;
      try {
        source = readSource(file);
      } catch (const std::runtime_error &) {
        return false;
      }
      if (source.checksum != wanted.checksum) {
        if (named && lost.other.data == nullptr) lost.other = std::move(source);
        return false;
      }
      source.called = wanted.called;  // as it was called in the preset: nothing has changed
      wanted = std::move(source);
      return true;
    };
    const auto in = [&](const juce::File &folder, bool deep) {
      if (!folder.isDirectory()) return false;
      // `is` looks at the ending
      const juce::Array<juce::File> files = folder.findChildFiles(juce::File::findFiles, deep);
      return std::any_of(files.begin(), files.end(), is);
    };
    if (is(wanted.file) || in(beside, false) || in(library.getChildFile(shelf.folder), true))
      continue;
    if (!wanted.leftOut) out.push_back(std::move(lost));
  }
  return out;
}

}  // namespace player
