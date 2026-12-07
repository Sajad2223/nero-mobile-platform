"""Offline slicing, camera views and floor visibility for the two Q2B mounts."""

import argparse
import io
import json
import math
import re
import subprocess
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import trimesh

from fixed_chassis_slicing import APP, PRESETS, SETTINGS, preset
from packet import render_views

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "tmp/fixed_chassis_q2b_camera"
V4_SCENE = ROOT / "tmp/fixed_chassis_q2b_wiring/render_scene"
KIT = WORK / "11_Modular_camera"


def retained_material(gcode):
    code = gcode.read_text()
    assert "EXECUTABLE_BLOCK_END" in code and "printer_model = Bambu Lab P1S" in code
    assert "use_relative_e_distances = 1" in code and "enable_arc_fitting = 0" in code
    grams = float(re.search(r"total filament weight \[g\] : ([\d.]+)", code)[1])
    feature = "Custom"
    mass = {}
    position = [0, 0]
    for line in code[code.index("; CHANGE_LAYER") :].splitlines():
        if line.startswith("; FEATURE: "):
            feature = line.removeprefix("; FEATURE: ").strip()
        elif line.startswith("; MACHINE_END_GCODE_START"):
            break
        elif line.startswith(("G0 ", "G1 ")):
            move = {k: float(v) for k, v in re.findall(r"\b([XYE])(-?[\d.]+)", line.split(";")[0])}
            end = [move.get("X", position[0]), move.get("Y", position[1])]
            if feature != "Custom" and move.get("E", 0) > 0 and end != position:
                mass[feature] = mass.get(feature, 0) + move["E"] * math.pi * (1.75 / 2) ** 2 * 0.00128
            position = end
    retained = sum(v for k, v in mass.items() if not any(f in k.lower() for f in ("brim", "support", "skirt")))
    assert abs(sum(mass.values()) - grams) < max(0.2, grams * 0.01)
    return round(retained, 2), grams, re.search(r"total estimated time: (.+)$", code, re.M)[1].strip()


def slice_prints():
    results = {}
    staging = WORK / "slicing"
    staging.mkdir(exist_ok=True)
    settings = {kind: preset(kind, name) for kind, name in PRESETS.items()}
    settings["process"].update(SETTINGS)
    for kind in ("machine", "filament"):
        (staging / (kind + ".json")).write_text(json.dumps(settings[kind]))
    with ZipFile(WORK / "baseline/Fixed_Chassis_Q2B_Imperial_Shop_Quote.zip") as z:
        mesh = trimesh.load_mesh(io.BytesIO(z.read("04_Print_mm/sensor_bridge.stl")), file_type="stl")
        mesh.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [1, 0, 0]))
        mesh.apply_translation(-mesh.bounds[0])
        mesh.export(KIT / "Direct_bridge_P1S_mm.stl")
    for path in sorted(KIT.glob("*.stl")):
        key = path.stem.split("_")[0]
        mesh = trimesh.load_mesh(path)
        assert mesh.is_watertight and mesh.is_winding_consistent and max(mesh.extents) < 256, key
        run = staging / key
        run.mkdir(exist_ok=True)
        support = key in ("CAM01", "Direct")
        process = dict(
            settings["process"],
            enable_support="1" if support else "0",
            support_type="normal(auto)",
            support_on_build_plate_only="0",
        )
        (run / "process.json").write_text(json.dumps(process))
        command = [
            str(APP / "MacOS/BambuStudio"),
            "--datadir",
            str(run / "prefs"),
            "--load-settings",
            f"{staging / 'machine.json'};{run / 'process.json'}",
            "--load-filaments",
            str(staging / "filament.json"),
            "--arrange",
            "1",
            "--orient",
            "0",
            "--slice",
            "1",
            "--outputdir",
            str(run),
            str(path),
        ]
        with (run / "cli.log").open("w") as log:
            subprocess.run(command, cwd=run, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
        grams, total, duration = retained_material(run / "plate_1.gcode")
        results[key] = dict(
            retained_g=grams,
            filament_total_g=total,
            support=support,
            footprint_mm=mesh.extents.round(2).tolist(),
            time=duration,
        )
    (WORK / "camera_slices.json").write_text(json.dumps(results, indent=2))


def illustration():
    meta = json.loads((WORK / "native.json").read_text())
    look = np.array([0.67, 1.45, 0.66])
    right = np.cross([0.0, 0.0, 1.0], look)
    right /= np.linalg.norm(right)
    colors = {
        "polymer": "#37807D",
        "sensor": "#657786",
        "lens": "#182F42",
        "hub": "#CB8B52",
        "motor": "#3A4A59",
        "board": "#537E65",
    }
    with np.load(WORK / "head_meshes.npz") as head:
        mesh = dict(head)
    rows = []
    for key, name, color, _ in meta["parts"]:
        transform = np.eye(4)
        transform[:3, 3] = 75 * right
        rows.append([key, name, colors[color], transform.tolist(), "Powered"])
    with np.load(V4_SCENE / "meshes.npz") as old:
        for key, name, color, transform, _ in json.loads((V4_SCENE / "scene.json").read_text()):
            if name == "Sensor bridge 2" or key in ("camera", "lens"):
                transform = np.array(transform)
                transform[:3, 3] -= np.array(meta["station_mm"]) + 75 * right
                mesh["old_" + key] = old[key]
                rows.append(["old_" + key, name, color, transform.tolist(), "Direct"])
    scene = WORK / "illustration"
    scene.mkdir(exist_ok=True)
    np.savez_compressed(scene / "meshes.npz", **mesh)
    (scene / "scene.json").write_text(json.dumps(rows))
    render_views(scene, V4_SCENE, [(WORK / "camera_compare.png", tuple(look), "base", 1240, 550)])


def floor_visibility():
    """Intersect 61 lower image rays from each stereo imager with the assembled meshes."""

    def mesh_from(triangles):
        v = np.concatenate(triangles).reshape(-1, 3)
        return trimesh.Trimesh(vertices=v, faces=np.arange(len(v)).reshape(-1, 3), process=False)

    meta = json.loads((WORK / "native.json").read_text())
    station = np.array(meta["station_mm"])
    near = []
    with np.load(V4_SCENE / "meshes.npz") as meshes:
        for key, name, _, transform, _ in json.loads((V4_SCENE / "scene.json").read_text()):
            tf = np.array(transform)
            if key == "camera":
                fixed_center = tf[:3, 3] + [0, 0, 12.5]
            if key in ("camera", "lens"):
                continue
            triangles = meshes[key] @ tf[:3, :3].T + tf[:3, 3]
            if name == "Sensor bridge 2":
                direct = mesh_from([triangles])
            elif triangles[:, :, 1].max() >= station[1] - 40 and triangles[:, :, 2].min() <= 340:
                near.append(triangles)
    chassis = mesh_from(near)
    with np.load(WORK / "head_meshes.npz") as data:
        head = dict(data)
    results = []
    for mode, pan, tilt in [("direct", 0, 0)] + [
        ("powered", a, b) for a in (-25, 0, 25) for b in (-15, -8, 0, 10)
    ]:
        yaw = trimesh.transformations.rotation_matrix(math.radians(pan), [0, 0, 1])[:3, :3]
        pitch = trimesh.transformations.rotation_matrix(math.radians(tilt), [1, 0, 0])[:3, :3]
        combined = yaw @ pitch
        pivot = np.array([0.0, 0.0, meta["pitch_mm"]])
        if mode == "direct":
            local = direct
            pos = fixed_center + [0, 12.5, 0]
        else:
            tri = []
            for key, _, _, stage in meta["parts"]:
                if key == "d435" or key.startswith("cam_"):
                    continue
                pts = head[key]
                if stage == 1:
                    pts = pts @ yaw.T
                elif stage == 2:
                    pts = (pts - pivot) @ combined.T + yaw @ pivot
                tri.append(pts + station)
            local = mesh_from(tri)
            pos = station + pivot + combined @ np.array([0, 12.5, meta["lens_mm"] - meta["pitch_mm"]])
        origins = []
        directions = []
        for x in (0, -17.5, 32.5):
            for u in np.linspace(-math.tan(math.radians(43.5)), math.tan(math.radians(43.5)), 61):
                origins.append(pos + combined @ [x, 1, 0])
                directions.append(combined @ [u, 1, -math.tan(math.radians(29))])
        o = np.array(origins)
        d = np.array(directions)
        t = -o[:, 2] / d[:, 2]
        visible = np.ones(len(d), bool)
        for scene in (chassis, local):
            points, indices, _ = scene.ray.intersects_location(o, d, multiple_hits=False)
            if len(indices):
                visible[indices[points[:, 2] >= 0]] = False
        results.append(
            dict(
                mode=mode,
                pan_deg=pan,
                tilt_deg=tilt,
                height_mm=round(float(pos[2]), 2),
                floor_m=round(float(np.linalg.norm(d[30, :2]) * t[30] / 1000), 3),
                axial_m=round(float(t[30] / 1000), 3),
                center_depth_pair_visible=bool(visible[91] and visible[152]),
                stereo_clear_lowest_rays_of_61=int(visible.reshape(3, 61)[1:].all(axis=0).sum()),
            )
        )
    (WORK / "optics.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    actions = {"slice": slice_prints, "picture": illustration, "visibility": floor_visibility}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=actions)
    actions[parser.parse_args().action]()
