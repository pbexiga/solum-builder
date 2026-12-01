"""Help → Loading's sums (D-424), worked by hand."""

import pytest

from solum.loading import cable_corner, divider_rows, ratio_rows


def test_a_load_ten_times_the_source_keeps_91_percent() -> None:
    rows = {r["ratio"]: r for r in ratio_rows()}
    # 10 / (10 + 1) = 0.909: 20·log10(0.909) = −0.83 dB; equal: half, −6.02 dB
    assert (rows["10×"]["kept"], rows["10×"]["db"]) == ("91 %", "−0.8 dB")
    assert (rows["1×"]["kept"], rows["1×"]["db"]) == ("50 %", "−6.0 dB")
    assert rows["100×"]["kept"] == "99 %"


def test_a_bias_divider_sags_under_its_load() -> None:
    stiff, light = divider_rows()
    # 10k + 10k: Zout 5k; into 100k the bottom is 10k ‖ 100k = 9.09k: 9 × 9.09 / 19.09 = 4.29 V
    assert (stiff["middle"], stiff["source"]) == ("4.5 V", "5 kΩ")
    assert stiff["loads"][1] == {"load": "100k", "middle": "4.29 V", "sag": "5 %"}
    assert stiff["loads"][0]["sag"] == "under 1 %"  # 1M: 0.5 %
    # 100k + 100k into 100k: 50k under 100k, 9 × 50 / 150 = 3 V, a third down
    assert light["loads"][1] == {"load": "100k", "middle": "3 V", "sag": "33 %"}


def test_a_cables_treble_corner() -> None:
    # 45k into 6 m at 100 pF/m: 1 / (2π · 45000 · 600 pF) = 5.89 kHz
    assert cable_corner(45e3, 6.0) == pytest.approx(5895, rel=1e-3)
