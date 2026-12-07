"""Compact greenhouse lift for the NERO. All CAD coordinates are millimetres."""

from collections import Counter
from itertools import combinations
import json
from math import cos, sin, pi, radians, tan
from pathlib import Path

import ezdxf
import numpy as np
from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid
from OCP.BRepCheck import BRepCheck_Analyzer
from shapely.geometry import Polygon, box as xy_box
from shapely.affinity import rotate
from shapely.ops import unary_union
from shapely.geometry.polygon import orient

import design as base

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/greenhouse_lift"
TMP = ROOT / "tmp/greenhouse"
CONTACT = 382.0
FOOT_R, FOOT_T = 316.0, 74.0
STROKE, CLOSED = 900.0, 700.0
BRIDGE_Z, COLUMN_Z = 231.0, 255.0
ARM_LOW = COLUMN_Z + CLOSED + 14 + 32 + 12
CHAIN_R, CHAIN_LEFT, CHAIN_Z, CHAIN_LOW = 63.0, 112.0, 875.0, 370.0
DENSITY = 2.70e-6
FORCE_HEIGHT_M = 2.80  # Above the parked 1.915 m face, shoulder, straight wrist and 100 mm tool offset.
AL_KEYS = {
    "T01",
    "bridge",
    "cap",
    "post",
    "T04",
    "T05",
    "T08",
    "T06",
    "module_post",
    "hanger",
    "rib",
    "flange",
    "control_shelf",
    "control_posts",
    "gate",
    "disc_spacer",
    "head_post",
    "shelf_post",
    "holder",
    "guide_base",
    "guide_post",
    "guide_head",
    "cable_tab",
}
NAMES = {
    "T01": "Main aluminium deck",
    "bridge": "Lower lift adapter",
    "cap": "NERO head adapter",
    "post": "Lower bridge pillars",
    "T04": "Compute cassette",
    "T05": "Power shelves",
    "T08": "Navigation cassette",
    "T06": "Battery sled",
    "module_post": "Cassette pillars",
    "hanger": "Motor hangers",
    "rib": "Drive ribs",
    "flange": "Wheel adapters",
    "gate": "Sled keepers",
    "disc_spacer": "GNSS spacer",
    "head_post": "Head adapter spacers",
    "shelf_post": "Power shelf spacers",
    "control_shelf": "Lift control cassette",
    "control_posts": "Lift control shelf spacers",
    "holder": "Parking-foot holders",
    "guide_base": "Cable guide mounting foot",
    "guide_post": "Cable guide mast",
    "guide_head": "Cable guide fixed anchor",
    "cable_tab": "Moving cable anchor",
}
COLORS = {
    "lift_fixed": "#406b71",
    "lift_mid": "#8baaa9",
    "lift_inner": "#bfd1c8",
    "nero": "#cdd2d2",
    "pad": "#424a4b",
    "al_adapter": "#cc955c",
    "wire": "#384b55",
}
base.COLORS.update(COLORS)
URLS = {
    "column": "https://www.linak-us.com/products/lifting-columns/lc1/",
    "lcdoc": "https://assets.linak.com/asset/590184044899/document_rgsb7ttlnh3m35ffs4n743202j?content-disposition=inline",
    "feet": "https://www.jwwinco.com/en-us/products/3.4-Installing-Lifting-Damping-with-Leveling-Feet-Lifting-Gear-and-Rubber-Bumpers/Leveling-feet/GN-343.2-Stud-Type-Steel-Base-Leveling-Mounts-With-or-Without-Plastic-or-Rubber-Cap",
    "converter": "https://www.digikey.com/en/products/detail/mean-well-usa-inc/SD-350B-24/7706516",
    "driver": "https://www.pololu.com/product/2995",
    "chain": "https://www.igus.com/cable-carriers/energy-chains-classic-series",
    "arm": "https://global.agilex.ai/products/nero-7-dof-humanoid-robot-arm",
    "crop": "https://bookstore.ksre.ksu.edu/pubs/starting-a-greenhouse-business-a-commercial-growers-guide_MF1157.pdf#page=12",
    "humidity": "https://www.umass.edu/agriculture-food-environment/greenhouse-floriculture/greenhouse-best-management-practices-bmp-manual/disease-management",
    "urdf": "https://github.com/agilexrobotics/agx_arm_urdf/tree/680fa925cd00db7e2628563d2edc5540963045de/nero",
    "packs": "https://www.amazon.com/dp/B0B58BRGL8",
    "esp": "https://www.amazon.com/dp/B0GVSD9LJB",
    "motor": "https://www.cubemars.com/goods-1031-AK7010.html",
    "wheel": "https://www.nexusrobot.com/product/8-inch-203mm-double-aluminum-omni-wheel-wbearing-rollers-14125.html",
}


# Fitted items from the compact A2 inventory, prior to lift integration.
A2_EQUIPMENT = [
    (
        2,
        "Nexus 14125 omni wheels",
        3,
        3.9,
        "wheels",
        "https://www.nexusrobot.com/product/8-inch-203mm-double-aluminum-omni-wheel-wbearing-rollers-14125.html",
    ),
    (
        3,
        "CubeMars AK70-10 actuators with drivers",
        3,
        1.863,
        "actuators",
        "https://www.cubemars.com/goods-1031-AK7010.html",
    ),
    (4, "Remaining onboard equipment and fittings", 1, 1.542692253, "balance", ""),
    (
        5,
        "Zeee 4S 10 Ah EC5 battery packs",
        2,
        1.426,
        "batteries",
        "https://islandhobbynut.com/products/zeee-4s-10000mah-14-8v-120c-w-ec5-connector-soft-case-2pack",
    ),
    (
        7,
        "MEAN WELL SD-200B-24 arm power converter",
        1,
        1.08,
        "equipment",
        "https://perpaexpo.com.tr/meanwell-sd-200b-24-dc-dc-converter/",
    ),
    (
        10,
        "TE KILOVAC EV200AAANA contactors",
        2,
        0.86,
        "equipment",
        "https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/5986/EV200_Series.pdf#page=1",
    ),
    (
        14,
        "Blue Sea 6006 battery disconnect",
        1,
        0.29,
        "equipment",
        "https://www.bluesea.com/products/6006/m-Series_Mini_On-Off_Battery",
    ),
    (
        18,
        "Orion Jr 2 battery management unit",
        1,
        0.21,
        "equipment",
        "https://www.orionbms.com/downloads/documents/orionjr2_specifications.pdf#page=2",
    ),
    (
        20,
        "SparkFun GNSS antenna ground plate",
        1,
        0.191007747,
        "equipment",
        "https://www.sparkfun.com/sparkfun-gps-rtk-sma-kit.html",
    ),
    (
        21,
        "SparkFun GNSS antenna with 5 m coax",
        1,
        0.175,
        "equipment",
        "https://www.sparkfun.com/sparkfun-gps-rtk-sma-kit.html",
    ),
    (
        22,
        "RealSense D435 depth camera",
        1,
        0.075,
        "equipment",
        "https://www.realsenseai.com/wp-content/uploads/dlm_uploads/2025/08/Intel-RealSense-D400-Series-Datasheet-August-2025.pdf#page=69",
    ),
    (
        23,
        "Schneider XB5AS8442 emergency stop",
        1,
        0.06,
        "equipment",
        "https://download.se.com/files?filename=Catalog&p_Doc_Ref=DIA5ED2121213EN#page=44",
    ),
    (
        26,
        "Pololu D36V50F12 auxiliary regulator",
        1,
        0.007,
        "equipment",
        "https://www.pololu.com/product/4095/specs",
    ),
    (
        27,
        "SparkFun ZED-F9P RTK receiver board",
        1,
        0.0068,
        "equipment",
        "https://www.sparkfun.com/sparkfun-gps-rtk-sma-kit.html",
    ),
    (
        28,
        "Adafruit BNO085 inertial sensor board",
        1,
        0.0025,
        "equipment",
        "https://www.adafruit.com/product/4754",
    ),
]


def grid(w, h):
    return [(x, y) for x in (-w / 2, w / 2) for y in (-h / 2, h / 2)]


def save_profile(p, extras=()):
    """Write review contours with separate drill, pocket and counterbore layers in mm."""
    doc = ezdxf.new("R2010")
    doc.units = 4
    m = doc.modelspace()
    m.add_lwpolyline(p.outline, close=True, dxfattribs={"layer": "PROFILE"})
    for x, y, d, layer in [*p.holes, *extras]:
        m.add_circle((x, y), d / 2, dxfattribs={"layer": layer})
    for poly in p.pockets:
        m.add_lwpolyline(poly, close=True, dxfattribs={"layer": "UNDERSIDE_POCKET_6_TOP_VIEW"})
    for layer in {e.dxf.layer for e in m}:
        if layer not in doc.layers:
            doc.layers.new(layer)
    doc.saveas(OUT / (p.name.split()[0] + "_review.dxf"))


def chassis_deck(original):
    d = base.Profile("G01 chassis deck", 10, [base.xy(346, t, a) for a in base.ANGLES for t in (-90, 90)])
    for a in base.ANGLES:
        d.drill([base.xy(r, t, a) for r in (309, 333) for t in (-40, 40)], 6.6)
        d.drill([base.xy(r, t, a) for r in (151, 209, 274) for t in (-47, 47)], 6.6)
        d.drill([base.xy(324, t, a) for t in (-60, 20)], 3.3, "TAP_M4")
    d.holes += original.holes[36:-1]
    d.drill([base.xy(267, 83, 240)], 22.5, "SWITCH")
    for a in base.ANGLES:
        d.drill([base.xy(FOOT_R + t, FOOT_T, a) for t in (-16, 16)], 6.6)
    d.drill([(x, y) for x in (181, 201) for y in (30, 50)], 5.5)
    # Tie all foot mounts and the fixed cable guide into the full-depth deck.
    lands = [rotate(xy_box(286, 49, 345, 94), a, origin=(0, 0)) for a in base.ANGLES]
    lands.append(xy_box(160, 15, 213, 63))
    keep = unary_union(lands)
    for loop in base.underside_pockets(d):
        rest = Polygon(loop).difference(keep)
        # Open and re-round clipped pockets; remove isolated, unmachinable remnants.
        rest = rest.buffer(-3, quad_segs=5).buffer(3, quad_segs=5)
        for p in getattr(rest, "geoms", [rest]):
            if p.area > 450:
                assert not p.interiors
                d.pockets.append(list(orient(p, sign=1).exterior.coords)[:-1])
    solid = base.plate_shape(base.Profile(d.name, 10, d.outline, d.holes))
    solid = base.cut(solid, base.compound([base.prism(p, 6) for p in d.pockets]))
    return d, solid


def tube(w, d, h, wall, clip=4):
    outer = base.prism(base.clipped(w, d, clip), h)
    inner = base.prism(base.clipped(w - 2 * wall, d - 2 * wall, max(1, clip - wall)), h + 2)
    return base.cut(outer, inner.Moved(base.loc(base.xyz(z=-1))))


def spacer(d, bore, h):
    return base.cut(base.cyl(0, 0, 0, d, h), base.cyl(0, 0, -1, bore, h + 2))


def engineering_shapes():
    profiles, sh, installed = base.build()
    deck, sh["T01"] = chassis_deck(profiles[0])
    save_profile(deck)
    sh["rib"] = base.box(138, -6, 116, 151, 12, 45)
    for rr in (151, 209, 274):
        sh["rib"] = base.cut(sh["rib"], base.cyl(rr, 0, 143, 5, 19))
    for p in profiles:
        key = p.name.split()[0]
        if key == "T08":
            p.name = "G06 navigation cassette"
            p.holes = [
                (x - 12 if x in (72, 108) and layer == "THRU" else x, y, dia, layer)
                for x, y, dia, layer in p.holes
            ]
            save_profile(p)
        if key == "T05":
            save_profile(base.Profile("G04 lift power shelf", 4, p.outline, p.holes))
        if key in ("T04", "T08"):
            p.thickness = 3
            sh[key] = base.plate_shape(p)
    sh["post"] = spacer(26, 6.8, 60)
    sh["module_post"] = spacer(12, 3.3, 94)
    bridge = base.Profile("G02 lower adapter", 14, base.clipped(210, 186, 11))
    bridge.drill(base.POSTS, 8.5)
    bridge.drill(grid(175, 150), 6.8, "TAP_M8")
    cb = [(x, y, 14, "TOP_CB_8.5_DEEP") for x, y in base.POSTS]
    sh["bridge"] = base.cut(
        base.plate_shape(bridge), base.compound([base.cyl(x, y, 5.5, 14, 9) for x, y in base.POSTS])
    )
    save_profile(bridge, cb)
    cap = base.Profile("G03 arm adapter", 12, base.clipped(198, 148, 10))
    cap.drill(grid(160, 120), 8.5)
    cap.drill(grid(70, 70), 5.5, "VERIFY_NERO_M5")
    cap.drill([(90, -13), (90, 13)], 3.3, "TAP_M4")
    sh["cap"] = base.plate_shape(cap)
    save_profile(cap)
    for key, w, d, t, bolts, fixings in [
        ("footplate", 200, 175, 10, (175, 150), (153.6, 113.3)),
        ("headplate", 185, 145, 14, (160, 120), (116.2, 77.1)),
    ]:
        p = base.Profile(key, t, base.clipped(w, d, 3))
        p.drill(grid(*bolts), 9)
        p.drill(grid(*fixings), 8.5)
        sh[key] = base.plate_shape(p)
    # Catalog envelope of the relieved factory top plate; the opening is for the moving plug.
    sh["headplate"] = base.cut(sh["headplate"], base.box(-25, -20, -1, 70, 40, 17))
    for key, w, d, h in [
        ("outer", 175, 140, CLOSED - 28),
        ("middle", 154, 119, CLOSED - 30),
        ("inner", 134, 99, CLOSED - 30),
    ]:
        sh[key] = tube(w, d, h, 4, 8)
    sh["head_post"] = spacer(16, 6.8, 32)
    sh["shelf_post"] = spacer(10, 3.3, 78)
    sh["guide_base"] = base.box(173, 20, 0, 36, 40, 8)
    sh["guide_base"] = base.cut(
        sh["guide_base"], base.compound([base.cyl(x, y, -1, 4.2, 10) for x in (181, 201) for y in (30, 50)])
    )
    sh["guide_post"] = tube(20, 20, CHAIN_Z - 179, 2, 2)
    sh["guide_head"] = base.join(base.box(180, 30, 0, 70, 20, 6), base.box(225, -18, 0, 25, 52, 6))
    sh["cable_tab"] = base.box(82, -19, 0, 40, 38, 5)
    sh["cable_tab"] = base.cut(
        sh["cable_tab"], base.compound([base.cyl(90, y, -1, 4.5, 7) for y in (-13, 13)])
    )
    # Foot carrier: M12 tapped lower section, clearance bore above for the stored stud.
    holder = base.join(base.cyl(0, 0, 63, 26, 90), base.box(-24, -14, 152, 48, 28, 9))
    holder = base.cut(holder, base.cyl(0, 0, 62, 10.2, 25))
    holder = base.cut(holder, base.cyl(0, 0, 86, 14, 70))
    for x in (-16, 16):
        holder = base.cut(holder, base.cyl(x, 0, 151, 5.0, 12))
    sh["holder"] = holder
    sh["park_pad"] = base.join(base.cyl(0, 0, 0, 50, 13), base.cyl(0, 0, 13, 18, 16))
    sh["stud"] = base.cyl(0, 0, 29, 12, 100)
    sh["lift_supply"] = base.box(-107.5, -57.5, 0, 215, 115, 50)
    ctrl_plate = base.Profile("G05 lift control shelf", 3, base.clipped(250, 132, 5))
    ctrl_plate.drill(base.CORNERS, 4.5)
    ctrl_plate.drill(grid(144, 70), 4.5, "VERIFY_CASE_OR_ADAPTER")
    save_profile(ctrl_plate)
    sh["control_shelf"] = base.plate_shape(ctrl_plate)
    sh["control_posts"] = spacer(10, 3.3, 72)
    sh["ctrl_case"] = base.cut(base.box(-82, -47, 0, 164, 94, 62), base.box(-79, -44, 3, 158, 88, 56))
    sh["driver_bay"] = base.box(-73, -33, 0, 45, 35, 16)
    sh["brake_bay"] = base.box(-18, -33, 0, 84, 48, 39)
    sh["io_bay"] = base.box(-73, 19, 0, 140, 19, 18)
    items = []
    for k, n, c, tf, g in installed:
        tf = tf.copy()
        if k == "T02":
            continue
        if g.startswith("Drive "):
            tf[:2, 3] += base.xy(-18, 0, (int(g[-1]) - 1) * 120)
        elif k in ("RTK receiver", "Pi PD supply"):
            tf = tf @ base.xyz(-12, 0, 0)
        elif k in ("camera", "lens"):
            # Face the camera along +Y, the designated direction of aisle travel.
            x, y = base.xy(324, -20, 120)
            if k == "lens":
                x -= tf[1, 3]
                y += 12.5
            tf = base.radial_frame(90)
            tf[:3, 3] = (x, y, 246 if k == "camera" else 258.5)
        elif k in ("antenna", "gnss_disc", "disc_spacer"):
            tf = base.xyz(324, -20, tf[2, 3])
        elif g == "Sensors" and k != "imu":
            ang = (
                (int(n[-1]) - 1) * 120
                if k == "saddle"
                else (
                    0
                    if k in ("camera", "lens")
                    else 120
                    if k in ("gnss_disc", "disc_spacer", "antenna")
                    else 240
                )
            )
            tf[:2, 3] += base.xy(-6, -20, ang)
        elif k == "button":
            tf[:2, 3] += base.xy(-27, 3, 240)
        elif k == "Master isolator":
            tf[:2, 3] += base.xy(-8, 10, 120)
        if g in ("Compute", "Arm power", "Modules"):
            tf[2, 3] += 20
        if k != "module_post" and g in ("Compute", "Modules") and k not in ("T04", "T08"):
            tf[2, 3] -= 1
        items.append((k, n, c, tf, g))

    def add(k, n, c, tf, g="Lift foundation"):
        items.append((k, n, c, tf, g))

    add("bridge", "G02 CNC saddle over battery sled", "al_adapter", base.xyz(z=BRIDGE_Z))
    add("footplate", "OEM bottom mounting plate - fit reference", "rib", base.xyz(z=COLUMN_Z - 10))
    add("outer", "LC1-S fixed outer tube - envelope", "lift_fixed", base.xyz(z=COLUMN_Z), "Lift - fixed")
    add("guide_base", "Guide mast foot", "rib", base.xyz(z=171))
    add("guide_post", "Fixed cable guide mast", "rib", base.xyz(190, 40, 179))
    add("guide_head", "Fixed return anchor", "rib", base.xyz(z=CHAIN_Z))
    t = base.radial_frame(60, 185, 0, 347) @ base.radial_frame(-90)
    add("T05", "G04 upper converter shelf", "tray", t, "Arm power")
    add("lift_supply", "24 V lift converter SD-350B-24 envelope", "power", t @ base.xyz(z=4), "Arm power")
    for i, (u, v) in enumerate(base.CORNERS):
        add("shelf_post", f"Upper shelf stand-off {i + 1}", "rib", t @ base.xyz(u, v, -78), "Arm power")
    control = base.radial_frame(-60, 185, 0, 340) @ base.radial_frame(-90)
    add("control_shelf", "Lift interlock shelf", "tray", control, "Modules")
    for i, (x, y) in enumerate(base.CORNERS):
        add("control_posts", f"Control shelf spacer {i + 1}", "rib", control @ base.xyz(x, y, -72), "Modules")
    add(
        "ctrl_case",
        "Sealed lift control enclosure allowance",
        "lift_fixed",
        control @ base.xyz(z=3),
        "Modules",
    )
    for k in ("driver_bay", "brake_bay", "io_bay"):
        add(k, k.replace("_", " "), "board", control @ base.xyz(z=10), "Modules")
    for a in base.ANGLES:
        add("holder", f"Foot carrier {a} deg", "rib", base.radial_frame(a, FOOT_R, FOOT_T), "Parking feet")
    return sh, items


def running_chain(stroke):
    """Cable carrier fit envelope: fixed length, two vertical runs and a constant-radius return."""
    zc = CHAIN_LOW + stroke / 2
    xm = CHAIN_LEFT
    xf = xm + 2 * CHAIN_R
    zmove = ARM_LOW + stroke
    assert zc < CHAIN_Z
    center = xm + CHAIN_R
    points = []
    for radius, angles in [
        (CHAIN_R + 7, np.linspace(pi, 2 * pi, 33)),
        (CHAIN_R - 7, np.linspace(2 * pi, pi, 33)),
    ]:
        points.extend([(center + radius * cos(a), zc + radius * sin(a)) for a in angles])
    rotate_xz = np.array([[1, 0, 0, 0], [0, 0, -1, 17], [0, 1, 0, 0], [0, 0, 0, 1.0]])
    curve = base.prism(points, 34).Moved(base.loc(rotate_xz))
    return base.compound(
        [
            curve,
            base.box(xm - 7, -17, zc, 14, 34, zmove - zc),
            base.box(xf - 7, -17, zc, 14, 34, CHAIN_Z - zc),
        ]
    )


def hull_solid(triangles):
    sewing = BRepBuilderAPI_Sewing(0.001)
    for vertices in triangles:
        poly = base.BRepBuilderAPI_MakePolygon()
        for x, y, z in vertices:
            poly.Add(base.gp_Pnt(x, y, z))
        poly.Close()
        sewing.Add(base.BRepBuilderAPI_MakeFace(poly.Wire()).Face())
    sewing.Perform()
    shell = base.TopoDS.Shell_s(sewing.SewedShape())
    return BRepBuilderAPI_MakeSolid(shell).Solid()


def configure(sh, items, stroke, parked, arm_angles, hulls):
    shapes = dict(sh)
    occ = list(items)
    z = ARM_LOW + stroke
    zcol = COLUMN_Z

    def add(k, n, col, tf, group):
        occ.append((k, n, col, tf, group))

    add("middle", "LC1-S middle stage", "lift_mid", base.xyz(z=zcol + 20 + stroke / 2), "Lift - sliding")
    add("inner", "LC1-S inner stage", "lift_inner", base.xyz(z=zcol + 30 + stroke), "Lift - sliding")
    add(
        "headplate", "OEM relieved top plate - fit reference", "rib", base.xyz(z=z - 58), "Lift - moving head"
    )
    for i, (x, y) in enumerate(grid(160, 120)):
        add("head_post", f"Moving head spacer {i + 1}", "rib", base.xyz(x, y, z - 44), "Lift - moving head")
    add("cap", "G03 NERO head adapter", "al_adapter", base.xyz(z=z - 12), "Lift - moving head")
    add("cable_tab", "Moving cable anchor", "rib", base.xyz(z=z), "Lift - moving head")
    shapes["chain"] = running_chain(stroke)
    add("chain", "Cable carrier routing envelope", "wire", base.xyz(), "Moving harness")
    for a in base.ANGLES:
        tf = base.radial_frame(a, FOOT_R, FOOT_T, -2 if parked else 22)
        for k, col in [("park_pad", "pad"), ("stud", "rib")]:
            add(k, f"{a}-degree parking foot {k}", col, tf, "Parking feet")
    arm, poses = base.posed_arm(arm_angles)
    for name, shape in hulls.items():
        key = "arm_" + name
        shapes[key] = shape
        tf = poses[name].copy()
        tf[:3, 3] *= 1000
        tf[2, 3] += z - base.ARM_Z
        add(key, "NERO " + name + " - link envelope", "nero", tf, "NERO arm")
    arm[:, :, 2] += z - base.ARM_Z
    return shapes, occ, arm, poses


def intersections(sh, occ):
    """Exact solid intersection after a bounding-box screen for lift-related changes."""
    check = {
        "bridge",
        "headplate",
        "footplate",
        "outer",
        "middle",
        "inner",
        "cap",
        "holder",
        "lift_supply",
        "park_pad",
        "camera",
        "lens",
        "antenna",
        "gnss_disc",
        "ctrl_case",
        "control_posts",
        "control_shelf",
        "guide_base",
        "guide_post",
        "guide_head",
        "cable_tab",
        "chain",
        "head_post",
        "shelf_post",
    }
    placed = [(k, n, g, sh[k].Moved(base.loc(tf))) for k, n, col, tf, g in occ]
    boxes = [base.bounds(s) for k, n, g, s in placed]
    hits = []
    for i, j in combinations(range(len(occ)), 2):
        a, n, gr, sa = placed[i]
        b, m, gs, sb = placed[j]
        if a not in check and b not in check:
            continue
        if {a, b} == {"holder", "stud"}:
            continue  # threaded fastener engagement
        ba, bb = boxes[i], boxes[j]
        if np.any(np.minimum(ba[1], bb[1]) - np.maximum(ba[0], bb[0]) < 0.03):
            continue
        overlap = base.volume(base.BRepAlgoAPI_Common(sa, sb).Shape())
        if overlap > 0.8:
            hits.append((n, m, round(overlap, 2)))
    return hits


def service_checks(sh, occ):
    """Sweep loaded cassette projections through 100 mm and the low battery through 420 mm."""
    from shapely.geometry import MultiPoint

    fixed = []
    for k, n, c, tf, g in occ:
        if k.startswith("arm_") or k == "wheel":
            continue
        shape = sh[k].Moved(base.loc(tf))
        bounds = base.bounds(shape)
        if bounds[1][2] < 218:
            continue
        tri = base.triangle_mesh(shape)
        hull = MultiPoint(np.unique(tri[:, :, :2].reshape(-1, 2).round(5), axis=0)).convex_hull
        fixed.append((n, g, hull, bounds))
    result = {}
    for a, group in zip(base.CASSETTES, ("Compute", "Arm power", "Modules")):
        plate = Polygon(
            [base.cassette_xy(u, v, a) for u, v in [(-125, -66), (125, -66), (125, 66), (-125, 66)]]
        )
        heights = [b[1][2] for _, g, _, b in fixed if g == group]
        clearance = []
        for n, g, h, b in fixed:
            if g == group or b[1][2] < 265.01 or b[0][2] > max(heights) + 100:
                continue
            clearance.append((plate.distance(h), n))
        result[group] = min(clearance)
        assert result[group][0] > 0.1, (group, result[group])
    # Path of the sled with both packs; keepers are released before withdrawal.
    sled = xy_box(-31 - 110 - 420, -60, -31 + 110, 60)
    clearances = []
    for k, n, c, tf, g in occ:
        if k in {"gate", "pack", "pad", "T06"} and (g == "Batteries" or k == "gate"):
            continue
        shape = sh[k].Moved(base.loc(tf))
        bb = base.bounds(shape)
        if bb[1][2] < 171.01 or bb[0][2] > 218.99:
            continue
        q = MultiPoint(
            np.unique(base.triangle_mesh(shape)[:, :, :2].reshape(-1, 2).round(4), axis=0)
        ).convex_hull
        clearances.append((sled.distance(q), n))
    # A clearance-prism also includes open corners of the angled wheel sweep;
    # inspect exact slot geometry if a projection is conservative.
    result["battery_plan_clearance"] = min(clearances)
    return result


def make_mesh_cache(sh):
    cache = {k: base.triangle_mesh(v) for k, v in sh.items() if not k.startswith("arm_")}
    metals = []
    rollers = []
    for part in base.parts_of(sh["wheel"], base.TopAbs_SOLID):
        radius = np.linalg.norm(base.bounds(part).mean(axis=0)[:2])
        (rollers if radius > 75 and base.volume(part) > 1400 else metals).append(base.triangle_mesh(part))
    cache["wheel_metal"] = np.concatenate(metals)
    cache["wheel_rubber"] = np.concatenate(rollers)
    return cache


def mass_model(sh, occurrences):
    """Installed quantities, mass tolerances and height bounds for independent stability checks."""
    rows = []

    def row(key, name, qty, kg, kind, lo=None, hi=None, z=0.55, source=""):
        rows.append(
            dict(
                key=key,
                name=name,
                qty=qty,
                kg=kg,
                kind=kind,
                low=kg if lo is None else lo,
                high=kg if hi is None else hi,
                z_high=z,
                source=source,
            )
        )

    counts = Counter(e[0] for e in occurrences)
    for k in sorted(AL_KEYS):
        qty = counts[k]
        if not qty:
            raise ValueError(k)
        highest = max(
            base.bounds(sh[k].Moved(base.loc(tf)))[1, 2] for key, _, _, tf, _ in occurrences if key == k
        )
        kg = qty * base.volume(sh[k]) * DENSITY
        row(k, NAMES[k], qty, kg, "CAD aluminium", z=(highest + 2) / 1000)
    # Fixed equipment values retained from the advisor baseline. The residual includes the
    # Pi/ESP32, UWB, wire, brackets and ordinary drive-system fasteners.
    for i, name, qty, kg, kind, source in A2_EQUIPMENT:
        row(
            "a2_" + str(i),
            name,
            qty,
            kg,
            "A2 allowance" if kind == "balance" else "A2 inventory",
            kg - 1 if kind == "balance" else None,
            kg + 1 if kind == "balance" else None,
            source=source,
        )
    row("column", "LC1-S column, 700 / 900 mm", 1, 16.0, "Estimate", 12, 20, 1.857, URLS["column"])
    row(
        "oem_plates", "LC1 factory plate kit and eight screws", 1, 4.0, "Estimate", 2, 6, 1.871, URLS["lcdoc"]
    )
    row("lift_electrics", "Lift switching, interlocks and enclosure", 1, 1.50, "Allowance", 0.9, 2.1, 0.55)
    row(
        "chain",
        "Flexible carrier, cables and strain relief",
        1,
        0.80,
        "Allowance",
        0.5,
        1.1,
        1.93,
        URLS["chain"],
    )
    row(
        "parking", "M12 swivel feet and locking hardware", 3, 0.90, "Estimate", 0.60, 1.20, 0.18, URLS["feet"]
    )
    row(
        "lift_supply",
        "MEAN WELL SD-350B-24 lift converter",
        1,
        1.10,
        "Catalog",
        z=0.41,
        source=URLS["converter"],
    )
    row("hood", "Splash covers, bellows and fittings", 1, 1.20, "Allowance", 0.8, 1.6, 1.93)
    row("arm", "AgileX NERO 7-axis arm", 1, 4.8, "Catalog", z=FORCE_HEIGHT_M, source=URLS["arm"])
    rows.sort(key=lambda x: -x["kg"])
    return rows


def analyze(rows):
    """Bound moments about the worst of the three foot-to-foot lines in every horizontal direction."""
    g = 9.81
    edge = (np.hypot(FOOT_R, FOOT_T) / 2 - 5) / 1000
    other = [r for r in rows if r["key"] != "arm"]
    base_min = sum(r["low"] for r in other)
    near = base.arm_mass_bounds()[:3]
    arm_distal = 4.8 - sum(p["mass_kg"] for p in near)
    restore = g * (base_min * (edge - 0.020) + sum(p["mass_kg"] * (edge - p["radius_m"]) for p in near))
    overturn = g * (arm_distal * (0.700 - edge) + 3 * (0.680 - edge))
    # Height bounds account for tilt, with upper masses for destabilizing terms and lower masses
    # for restoring terms. Use the highest allowed force application point across all allowed poses.
    hsum = sum(r["high"] * r["z_high"] for r in rows) + 3 * FORCE_HEIGHT_M
    table = []
    for angle, force in [(0, 0), (0.2, 2), (0.2, 3), (0.5, 0), (0.5, 3), (0.5, 5), (1.0, 0), (1.0, 5)]:
        t = radians(angle)
        adverse = g * hsum * tan(t) + force * FORCE_HEIGHT_M / cos(t)
        table.append(dict(deg=angle, side_N=force, ratio=restore / (overturn + adverse)))
    max_at_half = (restore / 1.5 - overturn - g * hsum * tan(radians(0.5))) * cos(radians(0.5)) / FORCE_HEIGHT_M
    combined_ratio = restore / (overturn + g * hsum * tan(radians(0.2)) + 8)
    high = sum(r["high"] for r in rows) + 3
    rx_max = high / 3 * (1 + 2 * 0.040 / 0.382)
    torque = (2 / 3) * 0.1016 * high * (0.2 + g * (0.03 + sin(radians(1.0))))
    return dict(
        edge_m=edge,
        base_min=base_min,
        base_nominal=sum(r["kg"] for r in other),
        unloaded=sum(r["kg"] for r in rows),
        loaded=sum(r["kg"] for r in rows) + 3,
        loaded_min=base_min + 7.8,
        loaded_max=high,
        custom_al=sum(r["kg"] for r in rows if r["kind"] == "CAD aluminium"),
        hsum_kgm=hsum,
        restore_Nm=restore,
        overturn_Nm=overturn,
        arm_distal_kg=arm_distal,
        near=near,
        scenarios=table,
        contact_ratio_at_point2_deg_8Nm=combined_ratio,
        side_limit_at_half_deg_N=max_at_half,
        wheel_quasistatic_kg=rx_max,
        shock_wheel_N=rx_max * 2 * g,
        shock_bending_Nm=rx_max * 2 * g * 0.0285,
        estimated_drive_torque_Nm=torque,
    )


def save_scene(shapes, occ, cache, folder, foundation=False):
    folder.mkdir(parents=True, exist_ok=True)
    keep = [e for e in occ if not e[0].startswith("arm_")]
    if foundation:
        keep = [
            e
            for e in keep
            if e[0]
            not in {
                "footplate",
                "outer",
                "middle",
                "inner",
                "headplate",
                "cap",
                "head_post",
                "guide_post",
                "guide_head",
                "cable_tab",
                "chain",
            }
        ]
    keys = {e[0] for e in keep}
    np.savez_compressed(
        folder / "meshes.npz",
        **{k: v for k, v in cache.items() if k in keys or k in {"wheel_metal", "wheel_rubber"}},
    )
    (folder / "scene.json").write_text(
        json.dumps([(k, n, base.COLORS[c], tf.tolist(), gr) for k, n, c, tf, gr in keep])
    )


def main():
    """Generate both Fusion-compatible configurations and verify geometry before writing the design record."""
    TMP.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    poses = json.loads((TMP / "poses.json").read_text())
    hulls = {n: hull_solid(v) for n, v in np.load(TMP / "arm_hulls.npz").items()}
    sh, items = engineering_shapes()
    source_meshes = make_mesh_cache(sh)
    data = dict(positions=poses, configurations={}, sources=URLS)
    for label, stroke, parked, angles in [
        ("low", 0, False, {}),
        ("mid", 450, True, {}),
        ("high", 900, True, base.EXTENDED_POSE),
    ]:
        shapes, occ, arm, joints = configure(sh, items, stroke, parked, angles, hulls)
        hits = intersections(shapes, occ)
        if hits:
            raise ValueError(f"{label} interference, cubic mm: {hits}")
        if label == "mid":
            continue
        if label == "low":
            data["service_mm"] = service_checks(shapes, occ)
        else:
            rows = mass_model(shapes, occ)
            data["mass_ledger"] = rows
            data["stability"] = analyze(rows)
        for k in set(e[0] for e in occ):
            if k != "wheel" and (
                not BRepCheck_Analyzer(shapes[k]).IsValid() or base.volume(shapes[k]) < 0.01
            ):
                raise ValueError(k)
        if label == "high":
            expected_pose = np.array([-580.01, 0, 138.0])
            actual = joints["link5"][:3, 3] * 1000 - [0, 0, base.ARM_Z]
            assert np.max(np.abs(actual - expected_pose)) < 0.05
        filename = "NERO_Greenhouse_" + ("Travel" if label == "low" else "Raised_Work") + ".step"
        path = base.export_step(shapes, occ, OUT / filename, "NERO greenhouse lift | " + label)
        restored = base.read_step(path)
        expected = sum(sum(1 for _ in base.parts_of(shapes[k], base.TopAbs_SOLID)) for k, _, _, _, _ in occ)
        got = sum(1 for _ in base.parts_of(restored, base.TopAbs_SOLID))
        if got != expected:
            raise ValueError(f"STEP readback: {got} vs {expected}")
        bb = base.bounds(restored)
        data["configurations"][label] = dict(
            file=filename,
            solids=got,
            occurrences=len(occ),
            xyz_bounds_mm=bb.round(3).tolist(),
            strokes_mm=stroke,
            arm_face_mm=ARM_LOW + stroke,
            parked=parked,
            interferences=hits,
        )
        cache = dict(source_meshes)
        cache["chain"] = base.triangle_mesh(shapes["chain"])
        save_scene(shapes, occ, cache, TMP / label)
        if label == "low":
            save_scene(shapes, occ, cache, TMP / "foundation", True)
        base.write_stl(
            TMP
            / "low"
            / ("NERO_reference_at_assembly_origin_mm.stl" if label == "low" else "NERO_full_reach_mm.stl"),
            arm,
        )
    if len(poses["samples"]) != 3 or min(p["clearance_mm"] for p in poses["samples"]) < 20:
        raise ValueError(poses)
    for p in OUT.glob("*.dxf"):
        drawing = ezdxf.readfile(p)
        assert drawing.units == 4 and not drawing.audit().has_errors and len(drawing.modelspace()) > 5
    (OUT / "design_data.json").write_text(json.dumps(data, indent=2) + "\n")
    print(
        json.dumps(
            {
                k: data["stability"][k]
                for k in ("loaded", "unloaded", "custom_al", "loaded_min", "loaded_max", "scenarios")
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
