"""IRF740: Vishay IRF740 data sheet, S21-0853-Rev. D, 16-Aug-2021 (document 91054),
https://www.vishay.com/docs/91054/irf740.pdf. Curves read from the vector drawing with raw.py
(axes from the grid lines): Fig. 1 Typical Output Characteristics, TC = 25 °C (log-log,
0.1-51.6 V by 0.164-40.3 A; the 4.5, 5.0 and 5.5 V curves: the higher ones are drawn thick
and overlap, so they aren't read; the 5.5 V curve's flat part only, as its rise is drawn as
one line shared with the curves above it); Fig. 3 Typical Transfer Characteristics, the 25 °C curve
(VDS = 50 V; it starts at 0.1 A at 4.0 V, the 150 °C one at 1.25 A); Fig. 5 capacitances
(VGS = 0, 1 MHz); Fig. 7 body diode, 25 °C. The table gives VGS(th) 2.0-4.0 V at 250 µA
(no typical: the middle, 3.0 V, as D-161 takes a range's middle, at low weight) and
RDS(on) 0.55 Ω max at VGS 10 V, 6 A (a check, not fitted)."""

SPEC = {
    "output": {
        "vgs": [4.5, 5.0, 5.5],
        "vds_top": 52.0,
        "step": 0.05,
        "weight": 0.5,
        "curves": {
            4.5: [
                (0.1028, 0.1657),
                (0.1509, 0.235),
                (0.2308, 0.3405),
                (0.3649, 0.479),
                (0.5517, 0.5979),
                (0.8904, 0.6684),
                (1.1, 0.6895),
            ],
            5.0: [
                (0.1015, 0.2064),
                (0.1847, 0.3783),
                (0.3373, 0.669),
                (0.6158, 1.196),
                (1.073, 1.916),
                (1.447, 2.352),
                (2.003, 2.638),
                (2.236, 2.657),
            ],
            5.5: [(4.054, 6.181), (4.954, 6.387), (51.07, 6.529)],
        },
    },
    "transfer": {
        "vds": 50.0,
        "top": 10.0,
        "weight": 1.0,
        "points": [
            (4.016, 0.1007),
            (4.213, 0.2445),
            (4.482, 0.7124),
            (4.648, 1.164),
            (4.922, 2.432),
            (5.203, 4.228),
            (5.571, 7.252),
            (6.009, 11.84),
            (6.551, 18.52),
            (6.98, 24.05),
            (7.471, 30.65),
            (8.058, 37.4),
        ],
    },
    "vth": [(3.0, 250e-6, 2.0)],
    "vds_on": [],
    "start": {
        "vto": 3.5,
        "kp": 6.0,
        "ksubthres": 0.1,
        "mtriode": 1.0,
        "lambda": 0.001,
        "rs": 0.03,
        "rd": 0.3,
    },
}

# Fig. 5 read along each curve, then at these VDS by log-linear interpolation between points
SPEC["caps"] = [
    (1.001, 2142.0, 1905.0, 1002.0),
    (2, 1815.4, 1386.3, 697.4),
    (5, 1513.9, 884.3, 400.2),
    (10, 1344.8, 591.2, 230.7),
    (25, 1163.5, 211.7, 44.3),
    (49, 1155.3, 140.3, 26.1),
]
SPEC["cap_start"] = {
    "cgs": 1.1e-9,
    "cgdmax": 1.2e-9,
    "cgdmin": 3e-11,
    "a": 1.0,
    "cjo": 1e-9,
    "m": 0.5,
    "vj": 0.8,
}
SPEC["body"] = [
    (0.6372, 0.09946),
    (0.6634, 0.1864),
    (0.701, 0.556),
    (0.7538, 1.589),
    (0.8096, 3.9),
    (0.9137, 9.974),
    (1.04, 20.43),
    (1.186, 34.18),
]
SPEC["body_start"] = {"is": 1e-9, "n": 1.2, "rb": 0.02}

# Stage two (fit_ac.py): the DC card fit_vdmos.py found, held fixed.
SPEC["dc"] = {
    "vto": 4.2612,
    "kp": 10.63,
    "ksubthres": 0.32888,
    "mtriode": 0.89385,
    "lambda": 0.0028292,
    "rs": 0.030822,
    "rd": 0.32065,
}
