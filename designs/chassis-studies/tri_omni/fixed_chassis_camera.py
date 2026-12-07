"""Two interchangeable D435 mounts at station 2 of the Q2B no-lift chassis.

The direct issue is the exchange datum. Only its five camera occurrences are
replaced. Dimensions are millimetres internally. Inch stock and OEM patterns
stay distinct. Run with the project's OpenCascade Python from the root.
"""

import json
from hashlib import sha256
from itertools import product
from math import cos, radians, sin
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.Interface import Interface_Static
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.STEPControl import STEPControl_Writer
from OCP.TDF import TDF_Label, TDF_LabelSequence
from OCP.XCAFDoc import XCAFDoc_ShapeTool

import design as b
from fixed_chassis_audit import installed_parts, intersections

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "tmp/fixed_chassis_q2b_camera"
OUT = ROOT / "results/fixed_chassis"
BASE = "Fixed_Chassis_Q2B_Imperial"
DIRECT_HASH = "fdaccfc89362f325b9880aee1a8451676bce6f521b040873c2fd391ddd13140d"
FOLDER = "11_Modular_camera"
MODULE = WORK / FOLDER
IN = 25.4
DECK = 6.875 * IN
STATION = b.xyz(*b.xy(12.75 * IN, -0.75 * IN, 120), DECK)
YAW_SEAT = 1.625 * IN
PAN = YAW_SEAT + 26
PITCH = 3.375 * IN
LENS = 4.625 * IN
PLATE = IN / 8
FACE = (1, 0, 0)
FORWARD = (0, 1, 0)
LIMITS = {"pan": [-25, 25], "tilt": [-15, 10]}
STAGES = ("Camera 1 - stationary base", "Camera 2 - pan carriage", "Camera 3 - tilt cradle")
POWERED = "Camera - powered pan and tilt"
DIRECT = "Camera - direct mount"
PRINT = ("CAM01", "CAM02", "CAM03")
DIRECT_NAMES = {
    "Sensor bridge 2",
    "RealSense D435 front",
    "Optical window -29",
    "Optical window +0",
    "Optical window +29",
}
HORN = [(0, -6), (6, 0), (0, 6), (-6, 0)]
CASE = list(product((-8, 8), (-22.5, 7.5)))
WINDOWS = ((32.5, "Right IR", 7), (-17.5, "Left IR", 7), (11.5, "IR projector", 6), (-32.5, "RGB", 5))


def pitch_rotation(degrees):
    a = radians(degrees)
    return np.array([[1, 0, 0, 0], [0, cos(a), -sin(a), 0], [0, sin(a), cos(a), 0], [0, 0, 0, 1]])


def stage_poses(pan=0, tilt=0):
    yaw = b.radial_frame(pan)
    return [STATION, STATION @ yaw, STATION @ yaw @ b.xyz(z=PITCH) @ pitch_rotation(tilt) @ b.xyz(z=-PITCH)]


def head_parts():
    """Return neutral-position solids in station coordinates and their stage indices."""
    bridge_rotation = b.loc(b.radial_frame(120))
    cap = b.box(-17, -48, YAW_SEAT - 4.7625, 34, 96, 4.7625)
    for sign in (-1, 1):
        y0, yw = (25, 26) if sign == 1 else (-52, -32)
        cap = b.join(cap, b.box(-15, yw, 5, 30, 6, YAW_SEAT - 5))
        cap = b.join(cap, b.box(-17, y0, 0, 34, 27, 6))
        cap = b.cut(cap, b.cyl(0, sign * 40, -1, 4.5, 8))
        cap = b.cut(cap, b.cyl(0, sign * 40, YAW_SEAT - 5, 9, 6))
    # Removable custom carrier for the regulator, logic buffers and connectors.
    cap = b.join(cap, b.box(-5, -27, 10, 10, 54, PLATE))
    for y in (-IN * 5 / 8, IN * 5 / 8):
        cap = b.join(cap, b.cyl(0, y, 12, 7, 7.05))
        cap = b.cut(cap, b.cyl(0, y, 9, 2.5, 12))
    cap = cap.Moved(bridge_rotation)
    cap = b.join(cap, b.box(-12.7, -25.4, YAW_SEAT - 4.7625, 25.4, 38.1, 4.7625))
    for x, y in CASE:
        cap = b.cut(cap, b.cyl(x, y, YAW_SEAT - 5, 2.4, 6))
        cap = b.cut(cap, b.cyl(x, y, YAW_SEAT - 5, 4.6, 3.5))
    # Case rear mounting plane and separately moving horn each follow the ROBOTIS X330 drawing.
    case = b.box(-10, -24.5, 0, 20, 34, 23)
    for x, y in CASE:
        case = b.cut(case, b.cyl(x, y, -0.1, 2, 4.6))
        case = b.cut(case, b.cyl(x, y, 4.4, 1.6, 3.1))
    horn = b.cyl(0, 0, 0, 16, 3)
    for x, y in HORN:
        horn = b.cut(horn, b.cyl(x, y, -0.1, 1.6, 3.2))
    carrier = b.box(-20, -26.5, PAN, 32, 39.2, PLATE)
    carrier = b.join(carrier, b.box(-16 - PLATE, -26, PAN, PLATE, 37, PITCH + 11 - PAN))
    for x, y in HORN:
        carrier = b.cut(carrier, b.cyl(x, y, PAN - 0.1, 2.4, PLATE + 0.2))
    carrier = b.cut(carrier, b.cyl(0, 0, PAN - 0.1, 5.8, PLATE + 0.2))
    for z, y in CASE:
        carrier = b.cut(carrier, b.cyl(-20, y, PITCH - z, 2.4, 4.2, FACE))
        carrier = b.cut(carrier, b.cyl(-20, y, PITCH - z, 4.6, 2.5, FACE))
    # X330 in the tilt carriage: the original local +Z shaft points along robot +X.
    side = b.xyz(-16, 0, PITCH)
    side[:3, :3] = np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]])
    cam_floor = LENS - 12.5
    cradle = b.box(10, -9.5, PITCH - 9, PLATE, 19, cam_floor - PITCH + 9)
    cradle = b.join(cradle, b.box(-29, -12.5, cam_floor - PLATE, 58, 19.05, PLATE))
    cradle = b.join(
        cradle, b.box(-31.75, -12.5 - PLATE, cam_floor - PLATE, 63.5, PLATE, LENS + 5 - cam_floor + PLATE)
    )
    # Cable ties pass through paired slots on the back ears, below the imager face.
    for x in (-27.5, 27.5):
        cradle = b.cut(cradle, b.box(x - 1.1, -16.5, cam_floor + 1.5, 2.2, 5, 4.5))
    # Clearance for the single tripod mounting point through the bottom support.
    cradle = b.cut(cradle, b.cyl(0, 0, cam_floor - 4, 7, 5))
    for yy, zz in HORN:
        cradle = b.cut(cradle, b.cyl(9.9, yy, PITCH + zz, 2.4, PLATE + 0.2, FACE))
    cradle = b.cut(cradle, b.cyl(9.9, 0, PITCH, 5.8, PLATE + 0.2, FACE))
    housing = b.box(-45, -12.5, cam_floor, 90, 25, 25)
    for x in (-22.5, 22.5):
        cradle = b.cut(cradle, b.cyl(x, -16.5, LENS, 3.4, 5, FORWARD))
        housing = b.cut(housing, b.cyl(x, -12.6, LENS, 2.5, 3.1, FORWARD))
    board = b.box(-IN * 7 / 16, -IN * 0.75, 19.05, IN * 7 / 8, IN * 1.5, 1.6)
    for y in (-IN * 5 / 8, IN * 5 / 8):
        board = b.cut(board, b.cyl(0, y, 18.9, 3.4, 2))
    board = b.join(board, b.box(-9, -11, 20.65, 18, 22, 7)).Moved(bridge_rotation)
    items = [
        ("CAM01", "CAM01 Powered bridge", "polymer", 0, cap),
        ("yaw_body", "XL330 pan servo case", "motor", 0, case.Moved(b.loc(b.xyz(z=YAW_SEAT)))),
        ("camera_io", "Camera power and UART board allowance", "board", 0, board),
        ("yaw_horn", "XL330 pan output horn", "hub", 1, horn.Moved(b.loc(b.xyz(z=PAN - 3)))),
        ("CAM02", "CAM02 Pan carriage", "polymer", 1, carrier),
        ("tilt_body", "XL330 tilt servo case", "motor", 1, case.Moved(b.loc(side))),
        ("tilt_horn", "XL330 tilt output horn", "hub", 2, horn.Moved(b.loc(side @ b.xyz(z=23)))),
        ("CAM03", "CAM03 Tilt cradle", "polymer", 2, cradle),
        ("d435", "D435 powered camera housing", "sensor", 2, housing),
    ]
    for x, n, d in WINDOWS:
        items.append(
            ("cam_" + n.replace(" ", "_"), "D435 " + n + " window", "lens", 2, b.cyl(x, 12.5, LENS, d, 1, FORWARD))
        )
    return items


def single_step(shape, path):
    writer = STEPControl_Writer()
    assert writer.Transfer(shape, b.STEPControl_AsIs) == b.IFSelect_RetDone
    assert writer.Write(str(path)) == b.IFSelect_RetDone


def direct_file():
    path = WORK / "baseline" / (BASE + ".step")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(OUT / (BASE + "_Shop_Quote.zip")) as z:
            path.write_bytes(z.read(FOLDER + "/Direct_full_robot_in.step"))
    assert sha256(path.read_bytes()).hexdigest() == DIRECT_HASH, "Unexpected fixed camera datum"
    return path


def exchange(items):
    """Edit the existing XCAF assembly. Other components retain names, placements and colors."""
    src = direct_file()
    doc = b.TDocStd_Document(b.TCollection_ExtendedString("XCAF"))
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    reader.SetColorMode(True)
    assert reader.ReadFile(str(src)) == b.IFSelect_RetDone and reader.Transfer(doc)
    tree = b.XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    colors = b.XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    roots = TDF_LabelSequence()
    tree.GetFreeShapes(roots)
    assert roots.Length() == 1
    root = roots.Value(1)

    def children(label):
        seq = TDF_LabelSequence()
        XCAFDoc_ShapeTool.GetComponents_s(label, seq, False)
        for i in range(1, seq.Length() + 1):
            child = seq.Value(i)
            definition = TDF_Label()
            tag = b.TDataStd_Name()
            assert XCAFDoc_ShapeTool.GetReferredShape_s(child, definition)
            assert child.FindAttribute(b.TDataStd_Name.GetID_s(), tag)
            yield tag.Get().ToExtString(), child, definition

    def name(label, value):
        b.TDataStd_Name.Set_s(label, b.TCollection_ExtendedString(value))

    sensors = next(d for n, _, d in children(root) if n == "Sensors")
    remove = [c for n, c, _ in children(sensors) if n in DIRECT_NAMES]
    assert len(remove) == 5
    for child in remove:
        tree.RemoveComponent(child)
    nodes = []
    for title in STAGES:
        node = tree.NewShape()
        name(node, title)
        name(tree.AddComponent(root, node, b.TopLoc_Location()), title)
        nodes.append(node)
    for key, title, color, idx, shape in items:
        label = tree.AddShape(shape, False, False)
        name(label, title)
        rgb = [int(b.COLORS[color][i : i + 2], 16) / 255 for i in (1, 3, 5)]
        colors.SetColor(label, b.Quantity_Color(*rgb, b.Quantity_TOC_sRGB), b.XCAFDoc_ColorGen)
        name(tree.AddComponent(nodes[idx], label, b.loc(STATION)), title)
    tree.UpdateAssemblies()
    writer = b.STEPCAFControl_Writer()
    writer.SetColorMode(True)
    writer.SetNameMode(True)
    assert writer.Transfer(root, b.STEPControl_AsIs)
    path = WORK / (BASE + ".step")
    assert writer.Write(str(path)) == b.IFSelect_RetDone
    return path


def build():
    WORK.mkdir(parents=True, exist_ok=True)
    MODULE.mkdir(exist_ok=True)
    body_dir = WORK / "native_bodies"
    body_dir.mkdir(exist_ok=True)
    STEPControl_Writer()
    assert Interface_Static.SetCVal_s("write.step.unit", "INCH")
    items = head_parts()
    volumes = {}
    neutral = []
    for key, name, color, stage, shape in items:
        assert b.BRepCheck_Analyzer(shape).IsValid() and len(list(b.parts_of(shape, b.TopAbs_SOLID))) == 1, key
        solid = next(b.parts_of(shape, b.TopAbs_SOLID))
        single_step(solid, body_dir / (key + ".step"))
        mesh = b.triangle_mesh(shape)
        neutral.append((key, name, color, stage))
        if key in PRINT:
            # Rotate the bridge onto its broad top, the cradle onto its rear face.
            if key == "CAM01":
                mesh = mesh @ pitch_rotation(180)[:3, :3].T
            if key == "CAM03":
                mesh = mesh @ pitch_rotation(90)[:3, :3].T
            mesh -= mesh.min(axis=(0, 1))
            b.write_stl(MODULE / (key + "_P1S_mm.stl"), mesh)
            volumes[key] = round(b.volume(shape), 3)
    np.savez_compressed(WORK / "head_meshes.npz", **{k: b.triangle_mesh(s) for k, _, _, _, s in items})
    (WORK / "native.json").write_text(
        json.dumps(
            {
                "parts": neutral,
                "station_mm": STATION[:3, 3].tolist(),
                "pan_mm": PAN,
                "pitch_mm": PITCH,
                "lens_mm": LENS,
                "limits": LIMITS,
                "stages": STAGES,
                "powered": POWERED,
                "direct": DIRECT,
                "print_volumes_mm3": volumes,
            },
            indent=2,
        )
    )
    b.export_step(
        {k: s for k, _, _, _, s in items},
        [(k, k, c, np.eye(4), "Camera parts") for k, _, c, _, _ in items],
        WORK / "Native_camera_parts_in.step",
        "Q2B local camera component solids",
    )
    path = exchange(items)
    print(path, volumes, flush=True)


def audit():
    """Reopen both issues and screen neutral assembly, the mechanical sweep and arm envelope."""
    from fixed_chassis_audit import arm_poses

    direct = installed_parts(direct_file())
    current = WORK / (BASE + ".step")
    parts = installed_parts(current)
    originals = {(g, n): (s, bb) for g, n, s, bb in direct if n not in DIRECT_NAMES}
    items = head_parts()
    candidates = {n: (s.Moved(b.loc(STATION)), g) for _, n, _, g, s in items}
    assert len(parts) == len(direct) - 5 + len(items)
    for group, name, part, bb in parts:
        if name in candidates:
            original, stage = candidates[name]
            assert group == STAGES[stage]
            box = b.bounds(original)
        else:
            original, box = originals.pop((group, name))
        assert np.max(np.abs(bb - box)) < 0.002 and abs(b.volume(part) - b.volume(original)) < 0.03, name
    assert not originals
    fixed = [p for p in direct if p[1] not in DIRECT_NAMES and not p[0].startswith("Owned arm")]
    # An enclosing cylinder includes both servo stages and a reserved, dressed USB loop.
    cx, cy, z = STATION[:3, 3]
    reserve = b.cyl(cx, cy, 238, 6.75 * IN, 85)
    assert not intersections(reserve, fixed)
    nearby = []
    bb = b.bounds(reserve)
    for _, n, s, box in fixed:
        gap = np.linalg.norm(np.maximum(np.maximum(bb[0] - box[1], box[0] - bb[1]), 0))
        if gap < 45:
            nearby.append((round(BRepExtrema_DistShapeShape(reserve, s).Value(), 3), n))
    for key, name, _, idx, s in items:
        world = s.Moved(b.loc(STATION))
        assert not intersections(world, fixed), name
        if idx:
            # Cylinder containment holds for every yaw; bound all pitch angles
            # by enclosing each projected vertex arc in intervals of one degree.
            mesh = b.triangle_mesh(s).reshape(-1, 3)
            for tilt in range(-15, 11) if idx == 2 else [0]:
                t = stage_poses(0, tilt)[idx]
                pts = mesh @ t[:3, :3].T + t[:3, 3]
                # arc travel over half of a one-degree interval is below 0.6 mm for this head
                assert np.linalg.norm(pts[:, :2] - [cx, cy], axis=1).max() < 6.75 * IN / 2 - 0.6
                assert pts[:, 2].min() > 238 + 0.6 and pts[:, 2].max() < 323 - 0.6
    # Printed supports, OEM cases/horns, camera and board must not penetrate each other.
    for pan, tilt in product(range(-25, 26, 5), range(-15, 11, 5)):
        poses = stage_poses(pan, tilt)
        positioned = []
        for key, name, _, idx, s in items:
            world = s.Moved(b.loc(poses[idx]))
            assert not intersections(world, positioned), (pan, tilt, name, intersections(world, positioned))
            positioned.append((idx, name, world, b.bounds(world)))
    direct_br = next(p[2] for p in direct if p[1] == "Sensor bridge 2")
    restored = arm_poses(
        fixed
        + [("Camera", "Powered head and cable swept reserve", reserve, bb)]
        + [
            (STAGES[0], n, s.Moved(b.loc(STATION)), b.bounds(s.Moved(b.loc(STATION))))
            for _, n, _, i, s in items
            if i == 0
        ]
    )
    neutral = arm_poses(parts)
    solids = sum(sum(1 for _ in b.parts_of(p[2], b.TopAbs_SOLID)) for p in parts)
    data = {
        "direct_sha256": DIRECT_HASH,
        "step_sha256": sha256(current.read_bytes()).hexdigest(),
        "untouched_occurrences": len(direct) - 5,
        "occurrences": len(parts),
        "solids": solids,
        "checked_pan_tilt_poses": 66,
        "rotating_radius_with_cables_mm": 6.75 * IN / 2,
        "rotating_vertical_range_mm": [238, 323],
        "nearest_static": sorted(nearby)[:4],
        "direct_bridge_solid_g": round(b.volume(direct_br) * 0.00128, 3),
        "neutral_arm": neutral,
        "swept_arm": restored,
    }
    (WORK / "camera_checks.json").write_text(json.dumps(data, indent=2))
    print(json.dumps({k: v for k, v in data.items() if k not in ("neutral_arm", "swept_arm")}), flush=True)
    print("Arm clear, neutral and cable sweep", neutral["clear"], restored["clear"], flush=True)


def installation():
    """Screen print screw access, matched hole patterns and the incremental parked load."""
    from math import atan2, tan
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder

    items = head_parts()
    sh = {key: shape for key, _, _, _, shape in items}

    def bore(key, point, axis, d):
        for face in b.parts_of(sh[key], b.TopAbs_FACE):
            surf = BRepAdaptor_Surface(b.TopoDS.Face_s(face))
            if surf.GetType() != GeomAbs_Cylinder:
                continue
            c = surf.Cylinder()
            if (
                abs(2 * c.Radius() - d) < 0.001
                and abs(np.dot(c.Axis().Direction().Coord(), axis)) > 0.999999
                and np.linalg.norm(np.cross(np.array(c.Location().Coord()) - point, axis)) < 0.001
            ):
                return
        raise ValueError((key, point, d))

    up = (0, 0, 1)
    for x, y in CASE:
        for key, d in (("CAM01", 2.4), ("yaw_body", 2)):
            bore(key, [x, y, YAW_SEAT], up, d)
        for key, d in (("CAM02", 2.4), ("tilt_body", 2)):
            bore(key, [-16, y, PITCH - x], FACE, d)
    for x, y in HORN:
        for key, d in (("CAM02", 2.4), ("yaw_horn", 1.6)):
            bore(key, [x, y, PAN], up, d)
        for key, d in (("CAM03", 2.4), ("tilt_horn", 1.6)):
            bore(key, [10, x, PITCH + y], FACE, d)
    for x in (-22.5, 22.5):
        for key, d in (("CAM03", 3.4), ("d435", 2.5)):
            bore(key, [x, -12.5, LENS], FORWARD, d)
    existing = installed_parts(direct_file())
    sh["deck"] = next(p[2] for p in existing if p[1].startswith("C01 "))
    for s in (-40, 40):
        x, y = b.xy(0, s, 120)
        bore("CAM01", [x, y, 0], up, 4.5)
        bore("deck", STATION[:3, 3] + [x, y, 0], up, 3.3)
        # Straight screwdriver insertion through the cap into each M4 fastener.
        tool = b.cyl(x, y, 6.1, 7.8, 50)
        assert b.volume(b.BRepAlgoAPI_Common(sh["CAM01"], tool).Shape()) < 0.001
    for y in (-IN * 5 / 8, IN * 5 / 8):
        xw, yw = b.xy(0, y, 120)
        bore("CAM01", [xw, yw, 19.05], up, 2.5)
        bore("camera_io", [xw, yw, 19.05], up, 3.4)
    with ZipFile(WORK / "baseline" / (BASE + "_Shop_Quote.zip")) as archive:
        old = json.loads(archive.read("08_Connection_audit.json"))["cad_checks"]["screen"]
    sl = json.loads((WORK / "camera_slices.json").read_text())
    old_print = sl["Direct"]["retained_g"] / 1000
    new_print = sum(sl[k]["retained_g"] for k in PRINT) / 1000
    motors = 0.036
    nominal_misc = 0.043
    upper_misc = 0.050
    delta = new_print - old_print + motors + nominal_misc
    high_delta = delta + upper_misc - nominal_misc
    # Each edge is checked with signed station projection and bounded local offsets.
    # The 20 mm base CG allowance stays in the restoring term from the direct screen.
    edges = []
    for i in range(3):
        a = atan2(6, 15.5) + radians(60 + 120 * i)
        proj = (cos(a) * STATION[0, 3] + sin(a) * STATION[1, 3]) / 1000
        # Both old and new print mass may sit anywhere within 60 mm of the station.
        print_moment = (new_print - old_print) * proj + (new_print + old_print) * 0.060
        # Use the maximum incremental hardware mass if it makes the moment less favorable.
        for misc in (0, upper_misc):
            gain = new_print - old_print + motors + misc
            restoring = old["restoring_Nm"] + 9.81 * gain * (old["parked_edge_m"] - 0.020)
            first = print_moment + motors * (proj + 0.036) + misc * (proj + 0.085725) + 0.075 * 0.0083
            extra_tilt = 9.81 * tan(radians(0.2)) * ((new_print + motors + misc) * 0.34 + 0.075 * 0.04)
            overturning = old["overturning_adverse_Nm"] + 9.81 * max(0, first) + extra_tilt
            edges.append(
                {
                    "edge": i + 1,
                    "other_g": 1000 * misc,
                    "station_projection_m": round(proj, 6),
                    "ratio": restoring / overturning,
                }
            )
    # Radius bounds on the bare CAD pieces used above. Servo includes its own shaft.
    for key, limit in ((k, 60) for k in PRINT):
        pts = b.triangle_mesh(sh[key]).reshape(-1, 3)
        assert np.linalg.norm(pts[:, :2], axis=1).max() < limit
    angles = range(-15, 11)
    for key in ("tilt_body", "yaw_body"):
        pts = b.triangle_mesh(sh[key]).reshape(-1, 3)
        assert np.linalg.norm(pts[:, :2], axis=1).max() < 36
    assert max(abs(sin(radians(t)) * (LENS - PITCH)) for t in angles) < 8.3
    result = {
        "matched_axes": 22,
        "m4_tool_diameter_mm": 7.8,
        "motor_frame_screw_penetration_mm": 6.5,
        "horn_screw_penetration_mm": 6 - PLATE,
        "camera_m3_penetration_mm": 6 - PLATE,
        "powered_print_g": round(new_print * 1000, 2),
        "direct_print_g": round(old_print * 1000, 2),
        "nominal_extra_kg": delta,
        "nominal_base_kg": old["base_kg"]["kg"] + delta,
        "nominal_with_arm_kg": old["base_kg"]["kg"] + delta + 4.8,
        "upper_delta_kg": high_delta,
        "direct_adverse_ratio": old["tilt_and_8Nm_ratio"],
        "powered_adverse_ratio": min(e["ratio"] for e in edges),
        "other_mass_limit_g": 50,
        "edge_cases": edges,
    }
    (WORK / "installation.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)


def service():
    """Check chassis fastener installation, harness corridors and removable tray travel with the camera."""
    from shapely.geometry import MultiPoint, box as rectangle
    import fixed_chassis_imperial as q
    from fixed_chassis_audit import installed_hardware
    from fixed_chassis_wiring import check_routes

    parts = installed_parts(WORK / (BASE + ".step"))
    fasteners = installed_hardware(parts)
    routes = check_routes(parts, q.inches_profiles()["C01"].pockets, q.DECK_TOP, q.DECK_BOTTOM)
    cx, cy, _ = STATION[:3, 3]
    reserve = b.cyl(cx, cy, 238, 6.75 * IN, 85)
    fixed_head = [p for p in parts if p[0] == STAGES[0]]
    shapes = [("rotating camera and cable reserve", reserve)] + [(n, s) for _, n, s, _ in fixed_head]
    pads = []
    for n, s in shapes:
        pts = b.triangle_mesh(s).reshape(-1, 3)
        pads.append((n, MultiPoint(pts[:, :2]).convex_hull, b.bounds(s)))
    service_gaps = {}
    for group in ("Compute", "Arm power", "Modules", "Batteries"):
        clear = []
        for grp, n, s, bb in parts:
            if grp != group:
                continue
            bottom, top = bb[:, 2]
            if group == "Batteries":
                footprint = rectangle(bb[0, 0] - 16.5 * IN, bb[0, 1], bb[1, 0], bb[1, 1])
            else:
                top += 4 * IN
                footprint = MultiPoint(b.triangle_mesh(s).reshape(-1, 3)[:, :2]).convex_hull
            for label, polygon, other in pads:
                if min(top, other[1, 2]) - max(bottom, other[0, 2]) > 0.02:
                    clear.append((round(footprint.distance(polygon), 3), n, label))
        service_gaps[group] = min(clear) if clear else None
        assert not clear or min(clear)[0] > 1, (group, min(clear))
    # Check a separately dressed circuit board up to 12.45 mm above its two seats.
    probe = b.box(-IN * 7 / 16, -IN * 0.75, 20.65, IN * 7 / 8, 1.5 * IN, 10.85).Moved(
        b.loc(STATION @ b.radial_frame(120))
    )
    assert not intersections(probe, [p for p in parts if p[1] != "Camera power and UART board allowance"])
    result = {
        "hardware": fasteners,
        "wiring": routes,
        "additional_service_clearances_mm": service_gaps,
        "pcb_allowed_top_above_deck_mm": 31.5,
    }
    (WORK / "camera_service.json").write_text(json.dumps(result, indent=2))
    print(service_gaps, flush=True)


if __name__ == "__main__":
    import sys

    {"build": build, "audit": audit, "installation": installation, "service": service}[
        sys.argv[1] if len(sys.argv) > 1 else "build"
    ]()
