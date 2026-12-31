"""The sound card: any usual rate, one that's pulled out, and one that isn't there (D-1056)."""

from pathlib import Path

import numpy as np
import pytest

from solum.audio.render import RATE
from solum.audio.wav import Audio, read_wav, write_wav
from solum.realtime.native import Samples
from solum.simulate import Simulator
from tests.player.playing import pedal_file, run
from tests.player.test_preset_window import Player
from tests.player.test_window import Json, amp

RATES = [44100, 88200, 96000, 192000]
WAY = 0.0512e-3  # seconds each way, for all but the highest treble


def at(rate: int, folder: Path, x: Samples, *options: str) -> Samples:
    """What a card at that rate gets back."""
    source, out = folder / "in.wav", folder / "out.wav"
    source.write_bytes(write_wav(Audio(rate, x)))
    done = run(str(source), str(out), *options)
    assert done.returncode == 0, done.stderr
    audio = read_wav(out.read_bytes())
    assert (audio.rate, len(audio.samples)) == (rate, len(x))
    return audio.samples


def tones(rate: int, hertz: list[float], seconds: float = 0.5) -> Samples:
    t = np.arange(int(rate * seconds)) / rate
    return np.asarray(0.5 / len(hertz) * sum(np.sin(2 * np.pi * f * t) for f in hertz))


def spectrum(x: Samples) -> Samples:
    """Its last fifth of a second, a whole number of turns of any multiple of 5 Hz, by 5 Hz."""
    rate = len(x) * 2
    last = x[-rate // 5 :]
    return np.asarray(np.fft.rfft(last) / len(last) * 2)


# ---- any rate ----


@pytest.mark.parametrize("rate", RATES)
def test_any_rate_sounds_as_it_did(rate: int, tmp_path: Path) -> None:
    """Level to 20 kHz, and a tenth of a millisecond late."""
    hertz = [100.0, 1000.0, 5000.0, 10000.0, 15000.0, 19000.0, 20000.0]
    x = tones(rate, hertz)
    before, after = spectrum(x), spectrum(at(rate, tmp_path, x))
    lines = np.array([round(f / 5) for f in hertz])
    change = after[lines] / before[lines]
    assert np.abs(20 * np.log10(np.abs(change))).max() < 0.05
    late = -np.angle(change[:2]) / (2 * np.pi * np.array(hertz[:2]))
    assert late == pytest.approx([2 * WAY] * 2, abs=1e-6)


@pytest.mark.parametrize("rate", RATES)
@pytest.mark.parametrize("hertz", [1000.0, 7000.0, 18000.0])
def test_no_rate_adds_a_tone(rate: int, hertz: float, tmp_path: Path) -> None:
    """All that's there beside the tone, together."""
    after = np.abs(spectrum(at(rate, tmp_path, tones(rate, [hertz]))))
    rest = np.delete(after, round(hertz / 5))
    assert 10 * np.log10((rest**2).sum() / after.max() ** 2) < -80


def test_at_its_own_rate_nothing_is_touched(tmp_path: Path) -> None:
    x = tones(RATE, [1000.0, 19000.0])
    assert np.abs(at(RATE, tmp_path, x) - x).max() < 1e-7


@pytest.mark.parametrize("rate", [44100, 96000])
def test_any_buffer_is_the_same_at_any_rate(rate: int, tmp_path: Path) -> None:
    x = tones(rate, [110.0, 3000.0], 0.2)
    whole = at(rate, tmp_path, x, "--buffer=1024")
    for buffer in (1, 37, 64):
        assert np.array_equal(at(rate, tmp_path, x, f"--buffer={buffer}"), whole)


@pytest.mark.parametrize("rate", RATES)
def test_a_pedal_is_the_same_at_any_rate(sim: Simulator, rate: int, tmp_path: Path) -> None:
    """A Tube Screamer driven hard, its harmonics against the ones at 48 kHz."""
    pedal = f"--pedal={pedal_file(sim, 'ts808', tmp_path)}"
    # not 1 kHz: what's left of the folding would fall on its harmonics, another way at each rate
    lines = [198 * k for k in range(1, 11)]
    ours = np.abs(spectrum(at(rate, tmp_path, tones(rate, [990.0]), pedal)))[lines]
    theirs = np.abs(spectrum(at(RATE, tmp_path, tones(RATE, [990.0]), pedal)))[lines]
    loud = theirs > theirs.max() * 1e-3
    assert loud.sum() > 2
    assert 20 * np.log10(ours[loud] / theirs[loud]) == pytest.approx(0, abs=0.1)


def test_never_louder_than_full_scale_at_any_rate(tmp_path: Path) -> None:
    out = at(44100, tmp_path, tones(44100, [100.0, 3000.0]), "--volume=60")
    assert np.abs(out).max() == pytest.approx(1.0)


def test_a_rate_without_room_for_the_treble_is_refused(tmp_path: Path) -> None:
    (tmp_path / "in.wav").write_bytes(write_wav(Audio(32000, np.zeros(3200))))
    done = run(str(tmp_path / "in.wav"), str(tmp_path / "out.wav"))
    assert done.returncode == 1
    assert "44.1 kHz or more" in done.stderr


# ---- in the window, at a made-up card ----


@pytest.fixture
def me(tmp_path: Path) -> Player:
    return Player(tmp_path / "me")


def loaded(me: Player, *options: str) -> Json:
    said: Json = me.start("--card", *options, blocks=[amp()])["load"]
    return said


def button(me: Player) -> Json:
    [its] = [part for part in me.parts if part["name"] == "Sound card"]
    return its


GONE = 'Sound card not found: "One card". Plug it in, or choose another.'
CHOSEN = "--use-card=One card:64"


@pytest.mark.parametrize(
    ("rate", "says", "buffer"),
    [(44100, "44.1 kHz, 64 samples", 70), (96000, "96 kHz, 64 samples", 32)],
)
def test_a_card_plays_at_its_rate(me: Player, rate: int, says: str, buffer: int) -> None:
    load = loaded(me, f"{CHOSEN}:{rate}", "--play=0.6")
    assert load["card"] == says
    assert load["buffer"] == buffer  # what that is at the player's own rate
    assert load["peak"] > 0
    assert load["now"] > 0


def test_the_delay_goes_by_the_cards_rate(me: Player) -> None:
    loaded(me, f"{CHOSEN}:96000", "--play=0.3", "--press=Delay")
    # 64 samples of 96 kHz and the way to 48
    assert me.words().count("0.72 ms") == 2


def test_a_card_too_slow_says_so(me: Player) -> None:
    load = loaded(me, f"{CHOSEN}:16000", "--play=0.4")
    assert "16 kHz" in load["card"] and "44.1 or more" in load["card"]
    assert load["peak"] == 0


@pytest.mark.parametrize("pulled", ["--unplug", "--unplug-told"])
def test_a_card_pulled_out_plays_again_when_its_back(me: Player, pulled: str) -> None:
    """No other card takes its place meanwhile, though there is one."""
    pull = (CHOSEN, "--play=0.3", f"{pulled}=One card", "--play=2")
    load = loaded(me, *pull, "--play=0.3")
    assert (load["card"], load["peak"], load["buffer"]) == (GONE, 0, 0)
    assert button(me).get("says") == GONE  # and it's amber
    load = loaded(me, *pull, "--plug=One card", "--play=2.5")
    assert load["card"] == "48 kHz, 64 samples"
    assert load["peak"] > 0
    assert "says" not in button(me)


def test_a_card_that_is_not_there_at_the_start_is_waited_for(me: Player) -> None:
    loaded(me, "--use-card=One card:128:44100", "--play=0.3")
    load = loaded(me, "--without=One card", "--play=0.5")
    assert (load["card"], load["peak"]) == (GONE, 0)
    # it's still the one that's remembered, with all that was chosen
    load = loaded(me, "--without=One card", "--plug=One card", "--play=2.5")
    assert load["card"] == "44.1 kHz, 128 samples"
    assert load["peak"] > 0


def test_another_card_can_be_chosen_instead(me: Player) -> None:
    loaded(me, CHOSEN, "--play=0.3")
    load = loaded(me, "--without=One card", "--use-card=Another card:32", "--play=0.6")
    assert load["card"] == "48 kHz, 32 samples"
    assert load["peak"] > 0
    assert loaded(me, "--play=0.3")["card"] == "48 kHz, 32 samples"


def test_the_first_start_takes_the_systems_card_at_48(me: Player) -> None:
    assert loaded(me, "--play=0.3")["card"] == "48 kHz, 64 samples"


def test_sound_card_takes_the_place_of_too_much(me: Player) -> None:
    """Another buffer plays again, which closes that window: not the one it's chosen in."""
    slow = ("--load=1.5:4", "--press=Sound card...")
    me.start("--card", *slow, blocks=[amp()])
    assert "instrument input" in me.words()
    assert "Play again" not in me.buttons()
    me.start("--card", *slow, "--press=Close", blocks=[amp()])
    assert "Play again" in me.buttons()


def test_the_interfaces_level_is_12_5_until_its_changed_and_is_remembered(me: Player) -> None:
    def level() -> float:
        return float(next(p["at"] for p in me.parts if p["name"] == "Interface input level"))

    def given(*options: str) -> float:
        """The highest that goes into the amp."""
        said = me.start(
            "--card", CHOSEN, "--press=Sound card", *options, "--play=1", blocks=[amp()]
        )
        return float(said["levels"]["amp in"])

    usual = given()
    assert level() == 12.5
    assert given("--turn=Interface input level:16") / usual == pytest.approx(
        10 ** (3.5 / 20), rel=0.02
    )
    assert given() / usual == pytest.approx(10 ** (3.5 / 20), rel=0.02)
    assert level() == 16


@pytest.mark.parametrize(("hard", "says"), [(1, "-10 dB"), (5, "Clips")])
def test_its_meter_says_how_near_the_guitar_is_to_clipping(
    me: Player, hard: int, says: str
) -> None:
    me.start("--card", f"--hard={hard}", CHOSEN, "--press=Sound card", "--play=1", volume=-40)
    [meter] = [part for part in me.parts if part["is"] == "levels" and part["name"] == "In"]
    assert meter["at"] == says


def test_it_fits_the_smallest_window(me: Player) -> None:
    many = "--use-card=Another card:64"
    me.start("--card", many, "--press=Sound card", "--size=1100x670", blocks=[amp()])
    [close] = [part for part in me.parts if part["name"] == "Close"]
    assert close["area"][3] < 670
