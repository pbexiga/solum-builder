"""MPS751 (PNP, 60 V 2 A): onsemi's MPS650/MPS651/MPS750/MPS751 family sheet (D-163).

The single-part MPS751 sheet (onsemi, ex-Fairchild, MPS751/D Rev 2, Oct 2017) has the same
limits table and no curves; the family sheet (MPS650/D Rev. 4, Sept 2013) draws the PNPs'
typical curves, so the fit uses it. Curves read from the vector drawing (axes from the grid
lines: Figure 2, 10 mA-10 A by 0-250; Figure 4, 40 mA-4.05 A by 0-2 V). V6's boost block
draws it as the MOSFET's gate turn-off (a-wai/boost_psu, Q1)."""

import math

ON751 = "onsemi MPS650/MPS651/MPS750/MPS751 data sheet, Rev. 4 (September 2013, MPS650/D)"
T = lambda what: f"{ON751}, Electrical Characteristics: {what}"  # noqa: E731

PARTS = {
    "MPS751": dict(
        id="MPS751",
        polarity="PNP",
        maker="onsemi",
        desc="MPS751 PNP, 60 V 2 A (low saturation voltage; a switch's driver or turn-off), "
        "our fit to onsemi's sheet",
        url="https://www.onsemi.com/pdf/datasheet/mps650-d.pdf",
        sheet=ON751,
        retrieved="2026-12-02",
        hfe=(
            "Figure 2. MPS750, MPS751 Typical DC Current Gain (the 25 °C curve, VCE = -2.0 V)",
            2.0,
            [
                (10.22, 150.3),
                (116.7, 150.3),
                (172.8, 148.0),
                (245.4, 144.5),
                (349.1, 139.9),
                (467.6, 134.0),
                (594.1, 128.0),
                (708.6, 122.8),
                (840.7, 117.2),
                (993.3, 111.2),
                (1190.0, 103.8),
                (1377.0, 97.71),
                (1589.0, 91.49),
                (1829.0, 85.09),
                (1970.0, 81.24),
            ],
        ),
        vbe=(
            "Figure 4. MPS750, MPS751 On Voltages (VBE(on) at VCE = -2.0 V)",
            2.0,
            [
                (40.6, 0.6843),
                (55.37, 0.6923),
                (70.94, 0.7032),
                (101.2, 0.7137),
                (155.5, 0.7277),
                (201.6, 0.7355),
                (309.3, 0.7544),
                (408.7, 0.7633),
                (640.7, 0.7807),
                (1014.0, 0.8003),
                (1397.0, 0.8161),
                (1977.0, 0.8577),
            ],
        ),
        vcs=(
            "Figure 4. MPS750, MPS751 On Voltages (VCE(sat) at IC/IB = 10)",
            10.0,
            [
                (40.81, 0.05262),
                (133.5, 0.05624),
                (221.8, 0.05735),
                (299.3, 0.06289),
                (498.8, 0.06289),
                (641.7, 0.06877),
                (812.2, 0.08451),
                (1047.0, 0.1055),
                (1228.0, 0.1255),
                (1491.0, 0.1624),
                (1787.0, 0.198),
                (1987.0, 0.2198),
            ],
        ),
        vaf=(
            math.inf,
            "none: the sheet gives no output admittance or output curves (Figure 6's "
            "saturation region doesn't show the slope), so the Early effect is left out",
        ),
        ft=(
            75e6,
            50e-3,
            5.0 - 0.7,
            "the Electrical Characteristics table: fT 75 MHz minimum at IC = 50 mA, "
            "VCE = 5.0 V (the sheet draws no fT figure, so its minimum is used)",
        ),
        checks=[
            (
                "hfe",
                {"ic": 0.05, "vce": 2.0},
                {"min": 75.0, "source": T("hFE at IC = 50 mA, VCE = 2.0 V")},
            ),
            (
                "hfe",
                {"ic": 0.5, "vce": 2.0},
                {"min": 75.0, "source": T("hFE at IC = 500 mA, VCE = 2.0 V")},
            ),
            (
                "hfe",
                {"ic": 1.0, "vce": 2.0},
                {"min": 75.0, "source": T("hFE at IC = 1.0 A, VCE = 2.0 V")},
            ),
            (
                "hfe",
                {"ic": 2.0, "vce": 2.0},
                {"min": 40.0, "source": T("hFE at IC = 2.0 A, VCE = 2.0 V")},
            ),
            (
                "vce_sat",
                {"ic": 1.0, "ib": 0.1},
                {"max": 0.3, "source": T("VCE(sat) at IC = 1.0 A, IB = 100 mA")},
            ),
            (
                "vce_sat",
                {"ic": 2.0, "ib": 0.2},
                {"max": 0.5, "source": T("VCE(sat) at IC = 2.0 A, IB = 200 mA")},
            ),
        ],
        held=[70.0, 150.0, 300.0],
        fit_grid=[50.0, 100.0, 200.0, 500.0, 1000.0],
        note=(
            "Fitted at 50 mA to 1 A. Below 40 mA the card follows the Gummel-Poon equations, "
            "not the sheet. VCE(sat) on the sheet bends up past 0.5 A (0.0746 V at 0.7 A, "
            "0.1055 V at 1 A, 0.22 V at 2 A); the card's is nearly straight (0.081, 0.099, "
            "0.157 V): Gummel-Poon has no quasi-saturation (as the 2N3906's), so the held-out "
            "checks stop at 300 mA. Every limit in the table holds. No Early voltage (none on "
            "the sheet) and no capacitance curves: fT is the table's minimum. In V6's boost "
            "block it only turns the MOSFET's gate off, which the averaged chip never "
            "switches (D-443)."
        ),
        ratings={"vceo": 60.0, "ic": 2.0},
        rating_sources={
            "vceo": f"{ON751}, Maximum Ratings: VCE 60 Vdc (MPS751)",
            "ic": f"{ON751}, Maximum Ratings: collector current continuous 2.0 Adc",
        },
        package={
            "name": "TO-92 (EBC)",
            "pins": {"E": 1, "B": 2, "C": 3},
            "source": f"{ON751}, page 1: TO-92 case 29 style 1, 1 emitter, 2 base, 3 collector",
        },
    ),
}
