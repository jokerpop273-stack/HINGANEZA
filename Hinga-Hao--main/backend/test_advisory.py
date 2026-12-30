"""Run from backend/:  python -m pip install pytest   then   python -m pytest -q"""
from irrigation import RainWindows, SoilHydrology, decide
from meteo_alerts import parse_alert_payload
from terrain import classify, slope_cells


def loam() -> SoilHydrology:
    return SoilHydrology(
        texture="loam", field_capacity=0.31, wilting_point=0.14, critical=0.225,
        source="test", assumed=False,
    )


def test_skip_when_rain_over_10mm_tomorrow():
    decision, msg = decide(0.15, loam(), RainWindows(12.0, 15.0, "tomorrow", 48))
    assert decision == "skip"
    assert "rain expected tomorrow" in msg.en


def test_irrigate_when_dry_and_no_rain():
    decision, _ = decide(0.18, loam(), RainWindows(1.0, 2.0, "tonight", 48))
    assert decision == "irrigate"


def test_wait_when_moist_and_rain_in_48h():
    decision, _ = decide(0.28, loam(), RainWindows(2.0, 14.0, "tomorrow", 48))
    assert decision == "wait"


def test_saturated_soil_is_never_irrigated():
    decision, _ = decide(0.35, loam(), RainWindows(0.0, 0.0, "tonight", 48))
    assert decision == "skip"


def test_slope_classes():
    assert classify(4.9) == "low"
    assert classify(5.0) == "medium"
    assert classify(15.0) == "medium"
    assert classify(15.1) == "high"


def test_slope_of_a_tilted_plane():
    # Rises 10 m per 30 m eastwards: atan(10/30) = 18.43 degrees
    grid = [[10.0 * j for j in range(3)] for _ in range(3)]
    assert abs(slope_cells(grid, 30.0, 30.0)[0] - 18.43) < 0.1


def test_bad_alert_is_skipped_good_one_kept():
    alerts = parse_alert_payload(
        {"alerts": [{"event": "Heavy rain", "severity": "Orange"}, {"severity": "Red"}]}
    )
    assert len(alerts) == 1
    assert alerts[0].hazard == "heavy_rain" and alerts[0].severity == "moderate"