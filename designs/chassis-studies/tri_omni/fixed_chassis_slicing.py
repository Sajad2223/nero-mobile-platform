"""Slice both Q2B trays offline with the installed P1S profiles and account for retained material."""

import json
import math
import re
import subprocess
from hashlib import sha256
from pathlib import Path

from fixed_chassis_packet import OUT, TRAY_STLS, WORK

APP = Path("/Applications/BambuStudio.app/Contents")
PROFILE = APP / "Resources/profiles/BBL"
SLICER = WORK / "slicer"
PRESETS = {
    "machine": "Bambu Lab P1S 0.4 nozzle",
    "process": "0.20mm Standard @BBL X1C",  # The installed P1S machine's default process.
    "filament": "Bambu PETG HF @BBL P1S 0.4 nozzle",
}
SETTINGS = dict(
    wall_loops="5",
    top_shell_layers="5",
    bottom_shell_layers="5",
    sparse_infill_density="35%",
    sparse_infill_pattern="gyroid",
    brim_type="outer_only",
    brim_width="3",
    brim_object_gap="0.1",
    skirt_loops="0",
    enable_support="0",
    enable_arc_fitting="0",
    curr_bed_type="Textured PEI Plate",
)


def preset(kind, name):
    """Resolve Bambu's installed inheritance and G-code template includes for the CLI."""
    leaf = json.loads((PROFILE / kind / f"{name}.json").read_text())
    merged = preset(kind, leaf["inherits"]) if leaf.get("inherits") else {}
    for include in leaf.get("include", []):
        merged.update(preset(kind, include))
    merged.update({k: v for k, v in leaf.items() if k not in ("inherits", "include")})
    return merged


def deposition(gcode):
    """Integrate positive XY extrusion by feature. Exclude startup, retractions and disposable brim."""
    code = gcode.read_text()
    assert "; EXECUTABLE_BLOCK_END" in code and "; MACHINE_END_GCODE_START" in code
    assert "; use_relative_e_distances = 1" in code and "; enable_arc_fitting = 0" in code
    assert "; printer_model = Bambu Lab P1S" in code and "; filament_density: 1.28" in code
    total_g = float(re.search(r"total filament weight \[g\] : ([\d.]+)", code)[1])
    cfg = re.search(r"^; BambuStudio (.+)$", code, re.M)[1]
    time = re.search(r"total estimated time: (.+)$", code, re.M)[1]
    feature = "Custom"
    lengths = {}
    bounds = [math.inf, math.inf, -math.inf, -math.inf]
    position = [0.0, 0.0]
    for line in code[code.index("; CHANGE_LAYER") :].splitlines():
        if line.startswith("; FEATURE: "):
            feature = line.removeprefix("; FEATURE: ").strip()
        elif line.startswith("; MACHINE_END_GCODE_START"):
            break
        elif line.startswith(("G0 ", "G1 ")):
            moves = dict((k, float(v)) for k, v in re.findall(r"\b([XYE])(-?[\d.]+)", line.split(";")[0]))
            point = [moves.get("X", position[0]), moves.get("Y", position[1])]
            if feature != "Custom" and moves.get("E", 0) > 0 and point != position:
                lengths[feature] = lengths.get(feature, 0.0) + moves["E"]
                for j in (0, 1):
                    bounds[j] = min(bounds[j], position[j], point[j])
                    bounds[j + 2] = max(bounds[j + 2], position[j], point[j])
            position = point
    assert "Brim" in lengths and all("support" not in feat.lower() for feat in lengths)
    assert "Outer wall" in lengths and "Inner wall" in lengths
    # Reserve half a 0.6 mm line on each side when checking the bed and the P1S cutter exclusion.
    limits = [bounds[0] - 0.3, bounds[1] - 0.3, bounds[2] + 0.3, bounds[3] + 0.3]
    assert min(limits[:2]) >= 0 and max(limits[2:]) <= 256 and (limits[0] >= 18 or limits[1] >= 28), limits
    grams_per_mm = math.pi * (1.75 / 2) ** 2 * 0.00128
    brim_g = lengths["Brim"] * grams_per_mm
    part_g = (sum(lengths.values()) - lengths["Brim"]) * grams_per_mm
    assert abs(part_g + brim_g - total_g) < max(0.18, total_g * 0.008), (total_g, part_g, brim_g)
    return dict(
        studio=cfg,
        part_g=round(part_g, 2),
        brim_g=round(brim_g, 2),
        total_g=total_g,
        estimated_time=time.strip(),
        deposited_xy_mm=[round(n, 2) for n in limits],
        layers=int(re.search(r"total layer number: (\d+)", code)[1]),
        supports=False,
    )


def main():
    SLICER.mkdir(parents=True, exist_ok=True)
    for kind, name in PRESETS.items():
        data = preset(kind, name)
        if kind == "process":
            data.update(SETTINGS)
        (SLICER / f"{kind}.json").write_text(json.dumps(data, indent=2))
    report = {}
    for key, name in TRAY_STLS.items():
        run = SLICER / key
        run.mkdir(exist_ok=True)
        stl = OUT / name
        command = [
            str(APP / "MacOS/BambuStudio"),
            "--datadir",
            str(run / "prefs"),
            "--load-settings",
            str(SLICER / "machine.json") + ";" + str(SLICER / "process.json"),
            "--load-filaments",
            str(SLICER / "filament.json"),
            "--arrange",
            "1",
            "--orient",
            "0",
            "--slice",
            "1",
            "--outputdir",
            str(run),
            str(stl),
        ]
        with (run / "slice.log").open("w") as log:
            subprocess.run(command, cwd=run, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=150)
        assert json.loads((run / "result.json").read_text())["return_code"] == 0
        report[key] = deposition(run / "plate_1.gcode")
        report[key]["stl_sha256"] = sha256(stl.read_bytes()).hexdigest()
        print(key, report[key], flush=True)
    (WORK / "tray_slices.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
