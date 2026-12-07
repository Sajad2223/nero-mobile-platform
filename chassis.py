"""Build the two UGV STEP layouts, 1:1 cut profiles and printable carriers (mm)."""

from dataclasses import dataclass
from itertools import combinations
from math import hypot, pi, sqrt
from pathlib import Path

import ezdxf
from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Builder
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB
from OCP.STEPCAFControl import STEPCAFControl_Writer
from OCP.StlAPI import StlAPI_Writer
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDocStd import TDocStd_Document
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS_Compound
from OCP.XCAFDoc import XCAFDoc_ColorGen, XCAFDoc_DocumentTool
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
REAR_TRACK = 550.0
AXLE_X = 0.0
WHEELBASE = {"A": 565.0, "B": 500.0}
FRONT_HALF_TRACK = 110.0
CASTER_TRAIL = 40.0
CASTER_RADIUS = 62.5
CASTER_HEIGHT = 161.0
SWIVEL_CLEARANCE = 105.0
RAIL_START, NOSE_OVERHANG = -149.0, 101.0
HUB_BLOCK_LENGTH, BEAM_LENGTH = 240.0, 390.0
ARM_BEAMS = (70.0, 230.0)
RIB_X = (-70.0, 368.0)
FLOOR_STATIONS = (RIB_X[0], 45.0, 150.0, 270.0, RIB_X[1])
ARM_X = 150.0
FLOOR_Z = 126.0
WHEEL_RADIUS = 85.5
TRAY_CENTERS = (-60.0, 355.0)
DECK_Z = 209.0
RF_STATIONS = ((215, 195), (-215, 155))  # 5 mm feet give 200 / 160 mm installed rise
PANEL_X, ESTOP_PROJECTION = -130.5, 39.5
TIE_POINTS = [(x, y) for x in ARM_BEAMS for y in (-95, 95)] + [
    (x, y) for x in FLOOR_STATIONS if x > RAIL_START + HUB_BLOCK_LENGTH for y in (-215, 215)
]
LB_IN_TO_KG_M = 0.45359237 / 0.0254
SIDE_KG_M = 0.1480 * LB_IN_TO_KG_M
BEAM_KG_M = 0.0868 * LB_IN_TO_KG_M
MAST20_KG_M = 0.0428 * LB_IN_TO_KG_M


def nose_beams(variant):
    pivot = WHEELBASE[variant]
    return pivot - 37.5, pivot + 37.5


def base_envelope(variant):
    """Full swivel envelope, including rear controls and the fixed GNSS antenna."""
    rear = PANEL_X - ESTOP_PROJECTION
    return WHEELBASE[variant] + SWIVEL_CLEARANCE - rear, REAR_TRACK + 44.6, 433.5


def box(x, y, z, dx, dy, dz):
    return BRepPrimAPI_MakeBox(gp_Pnt(x, y, z), dx, dy, dz).Shape()


def cylinder(x, y, z, radius, length, axis=(0, 0, 1)):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, z), gp_Dir(*axis)), radius, length).Shape()


def compound(shapes):
    builder, result = BRep_Builder(), TopoDS_Compound()
    builder.MakeCompound(result)
    for shape in shapes:
        builder.Add(result, shape)
    return result


def transform(shape, xyz, plane="xy"):
    """Map a 2-D part's local u,v,w to assembly axes and translate its origin."""
    matrices = {
        "xy": (1, 0, 0, 0, 1, 0, 0, 0, 1),
        "xz": (1, 0, 0, 0, 0, -1, 0, 1, 0),
        "yz": (0, 0, 1, 1, 0, 0, 0, 1, 0),
    }
    a = matrices[plane]
    t = gp_Trsf()
    t.SetValues(*a[:3], xyz[0], *a[3:6], xyz[1], *a[6:], xyz[2])
    return BRepBuilderAPI_Transform(shape, t, True).Shape()


def pattern(xs, ys, diameter):
    return [(x, y, diameter) for x in xs for y in ys]


@dataclass
class Plate:
    """All profiles use a local rectilinear outline and true circular through-holes."""

    name: str
    bounds: tuple
    thickness: float
    holes: list
    slots: tuple = ()  # x, y, width, length along local y; semicircular ends
    underside_countersinks: tuple = ()  # x, y, major diameter of a 90-degree countersink

    def solid(self):
        x, y, w, h = self.bounds
        part = box(x, y, 0, w, h, self.thickness)
        cut_height = self.thickness + 2
        cutters = [cylinder(u, v, -1, d / 2, cut_height) for u, v, d in self.holes]
        for u, v, width, length in self.slots:
            span = length - width
            core = box(u - width / 2, v - span / 2, -1, width, span, cut_height)
            for end in (-1, 1):
                core = BRepAlgoAPI_Fuse(
                    core, cylinder(u, v + end * span / 2, -1, width / 2, cut_height)
                ).Shape()
            cutters.append(core)
        if cutters:
            part = BRepAlgoAPI_Cut(part, compound(cutters)).Shape()
        for u, v, diameter in self.underside_countersinks:
            axis = gp_Ax2(gp_Pnt(u, v, -0.1), gp_Dir(0, 0, 1))
            cone = BRepPrimAPI_MakeCone(axis, diameter / 2 + 0.1, 0, diameter / 2 + 0.1).Shape()
            part = BRepAlgoAPI_Cut(part, cone).Shape()
        return part

    def write_dxf(self):
        doc = ezdxf.new("R2010")
        doc.units = ezdxf.units.MM
        doc.header["$MEASUREMENT"] = 1
        doc.layers.new("PROFILE")
        doc.layers.new("THROUGH")
        xy = doc.modelspace()
        x, y, w, h = self.bounds
        xy.add_lwpolyline(
            [(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
            close=True,
            dxfattribs={"layer": "PROFILE"},
        )
        for u, v, d in self.holes:
            xy.add_circle((u, v), d / 2, dxfattribs={"layer": "THROUGH"})
        for u, v, width, length in self.slots:
            r, s = width / 2, (length - width) / 2
            xy.add_lwpolyline(
                [(u + r, v - s, 0), (u + r, v + s, 1), (u - r, v + s, 0), (u - r, v - s, 1)],
                format="xyb",
                close=True,
                dxfattribs={"layer": "THROUGH"},
            )
        if self.underside_countersinks:
            doc.layers.new("COUNTERSINK_UNDERSIDE")
            for u, v, diameter in self.underside_countersinks:
                xy.add_circle((u, v), diameter / 2, dxfattribs={"layer": "COUNTERSINK_UNDERSIDE"})
        doc.saveas(RESULTS / "cnc" / f"{self.name}.dxf")


def cut_parts():
    floor = pattern(FLOOR_STATIONS, [-215, 215], 9)
    floor += pattern(RIB_X, [-108, 108], 5.5)
    floor += pattern(ARM_BEAMS, [-95, 95], 9)
    floor += pattern([80, 220], [-65, 65], 9)  # removable trim under the bridge
    floor += pattern([-99], [-175, 175], 30)
    floor += pattern([-36, 14], [-157.5, -132.5, 132.5, 157.5], 4.5)
    floor += pattern([250, 270], [-10, 10], 4.5)  # fixed IMU adapter
    floor += pattern([285, 355], [-135, 45], 4.5)  # battery end stops
    floor += pattern([300, 360], [82.5, 167.5], 4.5)  # converter adapter
    floor += pattern([-34.4, 42.4], [-87, 87], 4.5)  # maxon 235811
    floor += pattern([41, 91], [-162, -138, 138, 162], 4.5)  # resistors
    floor_slots = tuple((u, v, 6, 24) for u in (289, 351) for v in (-95, 5))
    floor_slots += tuple((u, v, 62, 92) for u in (132, 215) for v in (-150, 150))
    floor_slots += ((150, 0, 90, 106),)
    # The manufacturer's mesh places the 70 mm pattern midpoint 5 mm behind joint 1.
    bridge = pattern(ARM_BEAMS, [-105, 0, 105], 9) + pattern(
        [ARM_X - 40, ARM_X + 30], [-35, 35], 5.5
    )
    tray = pattern([-80, 80], [-215, 215], 9)
    tray += pattern([-50, -25, 0, 25, 50], [-175, -150, -125, -25, 0, 25, 125, 150, 175], 4.5)
    pi = pattern([-66.5, -8.5], [-106.5, -57.5], 2.8)
    hanger = pattern([-43, 43], [149, 189], 9)
    q = 18 / sqrt(2)
    hanger += pattern([-q, q], [WHEEL_RADIUS - q, WHEEL_RADIUS + q], 6.6) + [(0, WHEEL_RADIUS, 20)]
    panel = pattern([-175, 175], [149, 189], 6.6) + pattern([-140, -65, 10], [168], 22.5)
    panel += [(112, 169, 59)] + pattern(
        [112 - 27.625, 112 + 27.625], [169 - 27.625, 169 + 27.625], 5.5
    )
    return {
        "floor": Plate("floor_3mm", (-150, -235, 535, 470), 3, floor, floor_slots),
        "bridge": Plate("arm_bridge_10mm", (50, -130, 200, 260), 10, bridge),
        "hub_tie": Plate(
            "hub_tie_6mm", (-130, 134, 130, 70), 6, pattern([-113, -65, -17], [149, 189], 9)
        ),
        "caster_pad": Plate(
            "caster_spacer_8mm", (-48, -36, 96, 72), 8, pattern([-37.5, 37.5], [-22.5, 22.5], 9)
        ),
        "camera_foot": Plate(
            "camera_mast_foot_5mm",
            (-26, -38, 52, 76),
            5,
            pattern([0], [-30, 30], 9) + pattern([0], [-10, 10], 5.5),
            underside_countersinks=((0, -10, 10.5), (0, 10, 10.5)),
        ),
        "tray": Plate("service_tray_3mm", (-100, -230, 200, 460), 3, tray),
        "pi_tray": Plate("pi_service_tray_3mm", (-100, -230, 200, 460), 3, tray + pi),
        "hanger": Plate("wheel_hanger_10mm", (-58, 53, 116, 151), 10, hanger),
        "panel": Plate("operator_panel_3mm", (-189, 131, 378, 76), 3, panel),
        "trim": Plate(
            "optional_trim_steel_10mm", (-90, -80, 180, 160), 10, pattern([-70, 70], [-65, 65], 9)
        ),
        "ground": Plate(
            "antenna_ground_plane_steel_2mm", (-75, -75, 150, 150), 2, pattern([-40, 40], [0], 5.5)
        ),
    }


def print_parts():
    sled = Plate(
        "sled",
        (-48, -34, 96, 68),
        4,
        pattern([-25, 25], [-25, 25], 4.5)
        + pattern([-35, 35], [-14, 14], 3.2)
        + pattern([-10, 10], [0], 5.5)
        + [(0, 0, 9)],
        tuple((u, v, 4, 14) for u in (-18, 18) for v in (-18, 18)),
    ).solid()
    shelf = Plate(
        "shelf", (-18, -50, 64, 100), 7, [(0, -10, 5.5), (0, 10, 5.5), (31, 0, 6.7)]
    ).solid()
    for y in (-24, 20.3):
        shelf = BRepAlgoAPI_Fuse(shelf, box(-16, y, -6, 32, 3.7, 6)).Shape()
    # Two identical end stops are reversed on assembly; the webs bear on padded pack ends.
    fence = Plate("fence", (-40, -6, 80, 12), 3, pattern([-35, 35], [0], 4.5)).solid()
    fence = BRepAlgoAPI_Fuse(fence, box(-28, -3, 3, 56, 5, 14)).Shape()
    return {"module_sled": sled, "camera_shelf": shelf, "battery_end_stop": fence}


PALETTE = {
    "al": "#b3bec4",
    "rail": "#6c7f88",
    "deck": "#688c95",
    "arm": "#dc8854",
    "rubber": "#27373d",
    "hub": "#556972",
    "case": "#334950",
    "pcb": "#28816f",
    "pack": "#bf7343",
    "print": "#c59952",
    "steel": "#8496a0",
    "red": "#db5747",
    "white": "#d9e2df",
}


def profile_x(x, y, z, length, height):
    """Area-equivalent 40-series UL section with simplified webs and true slot datums."""
    shape = box(x, y, z, length, 40, height)

    def slot(mouth, undercut):
        return BRepAlgoAPI_Fuse(
            box(x - 1, *mouth[:2], length + 2, *mouth[2:]),
            box(x - 1, *undercut[:2], length + 2, *undercut[2:]),
        ).Shape()

    cuts = [
        slot((y + 16, z - 1, 8, 5), (y + 12.5, z + 4, 15, 7.5)),
        slot((y + 16, z + height - 4, 8, 5), (y + 12.5, z + height - 11.5, 15, 7.5)),
    ]
    for level in range(20, height, 40):
        cuts += [
            slot((y - 1, z + level - 4, 5, 8), (y + 4, z + level - 7.5, 7.5, 15)),
            slot((y + 36, z + level - 4, 5, 8), (y + 28.5, z + level - 7.5, 7.5, 15)),
            cylinder(x - 1, y + 20, z + level, 3.4, length + 2, (1, 0, 0)),
        ]
    middle_void = 0
    if height == 80:
        middle_void = 36 * 22
        cuts.append(box(x - 1, y + 2, z + 29, length + 2, 36, 22))
    cells = height // 40
    catalog_area = (SIDE_KG_M if height == 80 else BEAM_KG_M) / 0.00270
    slot_area = (2 + 2 * cells) * (8 * 4 + 15 * 7.5)
    corner = sqrt((40 * height - catalog_area - slot_area - cells * pi * 3.4**2 - middle_void) / 4)
    for yy in (1.2, 40 - 1.2 - corner):
        for zz in (1.2, height - 1.2 - corner):
            cuts.append(box(x - 1, y + yy, z + zz, length + 2, corner, corner))
    return BRepAlgoAPI_Cut(shape, compound(cuts)).Shape()


def floor_rib(x):
    """450 mm aluminium angle with its horizontal leg flush beneath the belly."""
    leg, wall = 25.4, 3.175
    flange = box(x - leg / 2, -225, FLOOR_Z - wall, leg, 450, wall)
    web = box(x - leg / 2, -225, FLOOR_Z - leg, wall, 450, leg - wall)
    rib = BRepAlgoAPI_Fuse(flange, web).Shape()
    holes = pattern([x], [-215, 215], 9) + pattern([x], [-108, 108], 5.5)
    return BRepAlgoAPI_Cut(
        rib, compound([cylinder(u, v, FLOOR_Z - wall - 1, d / 2, wall + 2) for u, v, d in holes])
    ).Shape()


def mast_20x40(height):
    """Area-equivalent extrusion reference with six slots and both end-tap cores."""
    body = box(-10, -20, 0, 20, 40, height)
    cutters = []
    for y in (-10, 10):
        cutters.append(cylinder(0, y, -1, 2.1, height + 2))
        for x, inner in ((-11, -8), (8, 4.5)):
            cutters.extend(
                [
                    box(x, y - 2.6, -1, 3, 5.2, height + 2),
                    box(inner, y - 4.2, -1, 3.5, 8.4, height + 2),
                ]
            )
    for y, inner in ((-21, -18), (18, 14.5)):
        cutters.extend(
            [box(-2.6, y, -1, 5.2, 3, height + 2), box(-4.2, inner, -1, 8.4, 3.5, height + 2)]
        )
    # Interior lightening cells preserve the catalogue mass per length.
    cutters.append(box(-4, -6.5, -1, 8, 13, height + 2))
    slot_area = 6 * (2 * 5.2 + 3.5 * 8.4)
    corner = sqrt((800 - MAST20_KG_M / 0.00270 - slot_area - 2 * pi * 2.1**2 - 8 * 13) / 8)
    for x in (4.65, -4.65 - corner):
        for centre in (-10, 10):
            for y in (centre + 4.65, centre - 4.65 - corner):
                cutters.append(box(x, y, -1, corner, corner, height + 2))
    return BRepAlgoAPI_Cut(body, compound(cutters)).Shape()


def gnss_cleat():
    """20 mm length of 1-in equal angle. Local corner is at the top of the mast."""
    leg, wall = 25.4, 3.175
    bracket = BRepAlgoAPI_Fuse(
        box(0, -10, -wall, leg, 20, wall), box(0, -10, -leg, wall, 20, leg)
    ).Shape()
    holes = [cylinder(20, 0, -5, 2.75, 6), cylinder(-1, 0, -14, 2.75, 6, (1, 0, 0))]
    return BRepAlgoAPI_Cut(bracket, compound(holes)).Shape()


def panel_cleat(side):
    """60 mm angle sharing the two aft tie screws at x=-113 on each side."""
    x = PANEL_X + 3
    y = 189 - 25.4 if side == 1 else -189
    leg = box(x, y, 139, 3.175, 25.4, 60)
    cheek = box(x, 189 - 3.175 if side == 1 else -189, 139, 25.4, 3.175, 60)
    holes = [cylinder(x - 1, side * 175, z, 3.3, 6, (1, 0, 0)) for z in (149, 189)]
    holes += [cylinder(-113, side * 189 - 5, z, 4.5, 10, (0, 1, 0)) for z in (149, 189)]
    return BRepAlgoAPI_Cut(BRepAlgoAPI_Fuse(leg, cheek).Shape(), compound(holes)).Shape()


def write_angle_setups():
    """Per-face drilling layers for sawn angle. Datum is the outer corner and one cut end."""
    setups = (
        (
            "belly_rib_drill_450mm",
            450,
            {
                "DRILL_HORIZONTAL": [(12.7, y, 9) for y in (10, 440)]
                + [(12.7, y, 5.5) for y in (117, 333)]
            },
        ),
        (
            "operator_cleat_drill_60mm",
            60,
            {
                "DRILL_PANEL_FACE": [(14, y, 6.6) for y in (10, 50)],
                "DRILL_HUB_TIE_FACE": [(14.5, y, 9) for y in (10, 50)],
            },
        ),
        (
            "gnss_cleat_drill_20mm",
            20,
            {"DRILL_STEEL_PLATE_FACE": [(20, 10, 5.5)], "DRILL_MAST_FACE": [(14, 10, 5.5)]},
        ),
    )
    for name, length, faces in setups:
        document = ezdxf.new("R2010")
        document.units = ezdxf.units.MM
        document.header["$MEASUREMENT"] = 1
        document.layers.new("STOCK_REFERENCE")
        drawing = document.modelspace()
        drawing.add_lwpolyline(
            [(0, 0), (25.4, 0), (25.4, length), (0, length)],
            close=True,
            dxfattribs={"layer": "STOCK_REFERENCE"},
        )
        for face, holes in faces.items():
            document.layers.new(face)
            for x, y, diameter in holes:
                drawing.add_circle((x, y), diameter / 2, dxfattribs={"layer": face})
        document.saveas(RESULTS / "cnc" / f"{name}.dxf")


def assembly(variant, plates, prints):
    parts = []
    pivot = WHEELBASE[variant]
    nose = nose_beams(variant)
    rail_length = pivot + NOSE_OVERHANG - RAIL_START

    def add(name, solid, color, family="Frame"):
        parts.append((name, solid, PALETTE[color], family))

    add("Floor", transform(plates["floor"], (0, 0, FLOOR_Z)), "al")
    for x in RIB_X:
        add(f"Floor angle x{x:g}", floor_rib(x), "al")
    for x, y in TIE_POINTS:
        sleeve = BRepAlgoAPI_Cut(cylinder(x, y, 129, 7, 40), cylinder(x, y, 128, 4.5, 42)).Shape()
        add(f"Floor tie sleeve {x} {y}", sleeve, "al")
    for side in (-1, 1):
        tag = "L" if side == 1 else "R"
        y = side * REAR_TRACK / 2
        outer_y = 195 if side == 1 else -235
        add(f"Upper side rail {tag}", profile_x(RAIL_START, outer_y, 169, rail_length, 40), "rail")
        add(
            f"Lower hub rail {tag}",
            profile_x(RAIL_START, outer_y, 129, HUB_BLOCK_LENGTH, 40),
            "rail",
        )
        add(
            f"Inner hub tie {tag}",
            transform(plates["hub_tie"], (0, 195 if side == 1 else -189, 0), "xz"),
            "al",
        )
        add(f"Operator panel cleat {tag}", panel_cleat(side), "al")
        add(
            f"Wheel hanger {tag}",
            transform(plates["hanger"], (AXLE_X, 245 if side == 1 else -235, 0), "xz"),
            "al",
        )

        def wheel_disk(radius, width, center):
            return cylinder(AXLE_X, center - width / 2, WHEEL_RADIUS, radius, width, (0, 1, 0))

        # Seat face at |y|=245 for the 550 mm rear track.
        wheel = BRepAlgoAPI_Cut(wheel_disk(WHEEL_RADIUS, 44.6, y), wheel_disk(67, 46, y)).Shape()
        add(f"BotWheel tyre {tag} REF", wheel, "rubber", "Running gear")
        add(f"BotWheel hub {tag} REF", wheel_disk(67, 43, y), "hub", "Running gear")
        add(
            f"Wheel mounting boss {tag} REF",
            wheel_disk(25, 8.5, side * 249.25),
            "steel",
            "Running gear",
        )
        add(f"S1 case {tag} REF", box(-52, side * 145 - 30, 134, 82, 60, 30), "case", "Electronics")
        add(
            f"Brake resistor {tag} REF",
            box(33.5, side * 150 - 15, 132, 65, 30, 20),
            "print",
            "Electronics",
        )
    for x in (*ARM_BEAMS, *nose):
        z = 169
        # Cyclic axis permutation maps the longitudinal profile to the transverse span.
        rail = profile_x(0, -20, -20, BEAM_LENGTH, 40)
        t = gp_Trsf()
        t.SetValues(0, -1, 0, x, 1, 0, 0, -BEAM_LENGTH / 2, 0, 0, 1, z + 20)
        add(f"UL crossmember x{x:g}", BRepBuilderAPI_Transform(rail, t, True).Shape(), "rail")
        # Angle faces locate the bought gussets. Their webs and fasteners are omitted.
        faces = (-1, 1) if x in ARM_BEAMS else ((-1,) if x == nose[0] else (1,))
        for sign in faces:
            face = x + sign * 20
            x0 = face if sign > 0 else face - 38
            for side in (-1, 1):
                y0 = 157 if side > 0 else -195
                end_y = 191 if side > 0 else -195
                a = box(x0, end_y, z + 3, 38, 4, 34)
                b = box(face if sign > 0 else face - 4, y0, z + 3, 4, 38, 34)
                add(f"Gusset seat {x} {sign} {side} REF", BRepAlgoAPI_Fuse(a, b).Shape(), "steel")
    add("Fixed arm bridge", transform(plates["bridge"], (0, 0, DECK_Z)), "al")
    for i, cx in enumerate(TRAY_CENTERS):
        add(
            ("Pi service tray", "Forward service tray")[i],
            transform(plates[("pi_tray", "tray")[i]], (cx, 0, DECK_Z)),
            "deck",
            "Service plates",
        )
    add("Rear operator panel", transform(plates["panel"], (PANEL_X, 0, 0), "yz"), "al")
    for y, r, col, label in (
        (-140, 20, "red", "Emergency stop"),
        (-65, 14, "print", "Precharge"),
        (10, 14, "pcb", "Enable"),
    ):
        projection = ESTOP_PROJECTION if label == "Emergency stop" else 12
        add(
            label + " REF",
            cylinder(PANEL_X - projection, y, 168, r, projection, (1, 0, 0)),
            col,
            "Electronics",
        )
        add(
            label + " rear contact allowance REF",
            box(PANEL_X + 3, y - 15, 150, 60, 30, 36),
            "case",
            "Electronics",
        )
    add(
        "Master switch knob REF",
        cylinder(PANEL_X - 27, 112, 169, 29, 27, (1, 0, 0)),
        "case",
        "Electronics",
    )
    add(
        "Master switch housing and terminals REF",
        box(PANEL_X + 3, 74.5, 131.5, 60, 75, 75),
        "case",
        "Electronics",
    )
    for k, y in enumerate((0,) if variant == "A" else (-FRONT_HALF_TRACK, FRONT_HALF_TRACK), 1):
        x = pivot - CASTER_TRAIL
        add(
            f"Caster {k} spacer",
            transform(plates["caster_pad"], (pivot, y, CASTER_HEIGHT)),
            "al",
            "Running gear",
        )
        add(
            f"Caster {k} top plate REF",
            transform(
                Plate(
                    "caster_plate_ref",
                    (-45, -33, 90, 66),
                    4,
                    pattern([-37.5, 37.5], [-22.5, 22.5], 8.5),
                ).solid(),
                (pivot, y, 157),
            ),
            "steel",
            "Running gear",
        )
        add(f"Caster {k} swivel REF", cylinder(pivot, y, 130, 23, 27), "hub", "Running gear")
        for sign in (-1, 1):
            add(
                f"Caster {k} fork {sign} REF",
                box(x - 8, y + sign * 21 - 2, 60, 58, 4, 70),
                "steel",
                "Running gear",
            )
        tire = cylinder(x, y - 16, CASTER_RADIUS, CASTER_RADIUS, 32, (0, 1, 0))
        bore = cylinder(x, y - 17, CASTER_RADIUS, 26, 34, (0, 1, 0))
        add(f"Caster {k} tread REF", BRepAlgoAPI_Cut(tire, bore).Shape(), "rubber", "Running gear")
        add(
            f"Caster {k} wheel center REF",
            cylinder(x, y - 16, CASTER_RADIUS, 26, 32, (0, 1, 0)),
            "hub",
            "Running gear",
        )
    add("Battery - one Zeee 4S REF", box(296, -129.5, 132, 48, 169, 42), "pack", "Electronics")
    for y in (-135, 45):
        add(
            f"Battery end stop {y}",
            transform(prints["battery_end_stop"], (320, y, 129)),
            "print",
            "Printed parts",
        )
    add("Orion 24 V space REF", box(285, 62.5, 133, 90, 125, 45), "case", "Electronics")
    add("Arm shunt regulator REF", box(-47.5, -90, 129, 103, 180, 26), "hub", "Electronics")
    add("Fixed IMU and adapter REF", box(244, -16, 139, 32, 32, 6), "pcb", "Electronics")
    rear, front = TRAY_CENTERS
    add("Raspberry Pi PCB REF", box(rear - 70, -110, 220, 85, 56, 1.6), "pcb", "Electronics")
    for y in (-105, -85):
        add(
            f"Pi connector block {y} REF",
            box(rear - 3, y, 221.6, 18, 16, 15),
            "steel",
            "Electronics",
        )
    add("Pi active cooler REF", box(rear - 49, -100, 221.6, 37, 32, 15), "hub", "Electronics")
    add("Pi PD regulator space REF", box(rear - 65, -204, 218, 65, 56, 18), "pcb", "Electronics")
    add("USB hub space REF", box(rear - 89.5, -31, 218, 179, 60, 24), "case", "Electronics")
    add("ESP carrier", transform(prints["module_sled"], (rear, 150, 218)), "print", "Printed parts")
    add(
        "ESP32 carrier-board envelope REF",
        box(rear - 39, 130, 227, 78, 40, 12),
        "pcb",
        "Electronics",
    )
    add(
        "Covered power distribution space REF",
        box(front - 90, -205, 218, 180, 185, 105),
        "case",
        "Electronics",
    )
    add(
        "GNSS receiver and cabling space REF",
        box(front - 42.5, 73, 218, 85, 62, 24),
        "pcb",
        "Electronics",
    )

    camera_x = nose[1]
    add("Camera mast foot", transform(plates["camera_foot"], (camera_x, 0, 209)), "al")
    add("Camera mast 20x40 x 95", transform(mast_20x40(95), (camera_x, 0, 214)), "rail")
    add(
        "Anti-rotation camera shelf",
        transform(prints["camera_shelf"], (camera_x, 0, 309)),
        "print",
        "Printed parts",
    )
    add("D435 body REF", box(camera_x + 18.5, -45, 316, 25, 90, 25), "white", "Sensors")
    for y in (-32, 0, 32):
        add(
            f"Camera optic {y} REF",
            cylinder(camera_x + 43.5, y, 329, 5, 1, (1, 0, 0)),
            "rubber",
            "Sensors",
        )
    for y, length in RF_STATIONS:
        # Turn the camera-foot pattern along the side rail. Both M8 screws engage one slot.
        quarter = gp_Trsf()
        quarter.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), pi / 2)
        for name, part, z, color in (
            ("foot", plates["camera_foot"], 209, "al"),
            ("post", mast_20x40(length), 214, "rail"),
        ):
            rotated = BRepBuilderAPI_Transform(part, quarter, True).Shape()
            add(f"Sensor mast {y} {name}", transform(rotated, (ARM_X, y, z)), color, "Sensors")
    for sign in (-1, 1):
        flip = gp_Trsf()
        flip.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), pi if sign < 0 else 0)
        cleat = BRepBuilderAPI_Transform(gnss_cleat(), flip, True).Shape()
        add(
            f"GNSS plate angle {sign}",
            transform(cleat, (ARM_X + sign * 20, 215, 409)),
            "al",
            "Sensors",
        )
    add("GNSS ground plane", transform(plates["ground"], (ARM_X, 215, 409)), "steel", "Sensors")
    add("ANN-MB space REF", box(ARM_X - 30, 174, 411, 60, 82, 22.5), "white", "Sensors")
    add(
        "UWB carrier",
        transform(prints["module_sled"], (ARM_X, -215, 369)),
        "print",
        "Printed parts",
    )
    add("DWM1001 DEV space REF", box(ARM_X - 37, -241, 385, 65, 45, 10), "pcb", "Sensors")
    # The arm model is deliberately an interface datum, leaving its workspace inspectable.
    flange = Plate("datum", (-55, -40, 95, 80), 4, pattern([-40, 30], [-35, 35], 5.5)).solid()
    add(
        "NERO footprint datum - hide for mesh overlay",
        transform(flange, (ARM_X, 0, 219)),
        "arm",
        "Arm interface",
    )
    return parts


def check_assembly_clearances(parts):
    """Permit touching mounting faces and reject solids that occupy the same volume."""
    bounded = []
    for name, shape, _, _ in parts:
        if not BRepCheck_Analyzer(shape).IsValid():
            raise ValueError(f"Invalid CAD solid: {name}")
        box_bounds = Bnd_Box()
        BRepBndLib.AddOptimal_s(shape, box_bounds, False, False)
        bounded.append(
            (name, shape, box_bounds.CornerMin().Coord(), box_bounds.CornerMax().Coord())
        )
    for (name_a, a, low_a, high_a), (name_b, b, low_b, high_b) in combinations(bounded, 2):
        overlap = (min(high_a[i], high_b[i]) - max(low_a[i], low_b[i]) for i in range(3))
        if min(overlap) <= 1e-5:
            continue
        intersection = BRepAlgoAPI_Common(a, b).Shape()
        properties = GProp_GProps()
        BRepGProp.VolumeProperties_s(intersection, properties)
        if properties.Mass() > 1e-3:  # cubic millimetres of shared material
            raise ValueError(f"Interference between {name_a} and {name_b}.")


def check_caster_sweeps(variant, parts):
    """Check the whole swivel cylinder against every low non-caster part, at all headings."""
    pivots = (0,) if variant == "A" else (-FRONT_HALF_TRACK, FRONT_HALF_TRACK)
    if len(pivots) == 2 and pivots[1] - pivots[0] < 2 * SWIVEL_CLEARANCE:
        raise ValueError("The two caster sweep envelopes overlap.")
    for name, solid, _, _ in parts:
        if name.startswith("Caster "):
            continue
        bounds = Bnd_Box()
        BRepBndLib.AddOptimal_s(solid, bounds, False, False)
        xmin, ymin, zmin = bounds.CornerMin().Coord()
        xmax, ymax, _ = bounds.CornerMax().Coord()
        if zmin >= CASTER_HEIGHT - 1e-5:
            continue
        for y in pivots:
            dx = max(xmin - WHEELBASE[variant], WHEELBASE[variant] - xmax, 0)
            dy = max(ymin - y, y - ymax, 0)
            if hypot(dx, dy) < SWIVEL_CLEARANCE - 1e-5:
                raise ValueError(f"{name} enters a caster swivel envelope on UGV {variant}.")


def export_step(parts, path):
    check_assembly_clearances(parts)
    doc = TDocStd_Document(TCollection_ExtendedString("BinXCAF"))
    shapes = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    colors = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    group = shapes.NewShape()
    TDataStd_Name.Set_s(group, TCollection_ExtendedString(path.stem))
    families = {}
    for name, solid, color, family in parts:
        if family not in families:
            families[family] = shapes.NewShape()
            TDataStd_Name.Set_s(families[family], TCollection_ExtendedString(family))
            shapes.AddComponent(group, families[family], TopLoc_Location())
        label = shapes.AddShape(solid, False)
        TDataStd_Name.Set_s(label, TCollection_ExtendedString(name))
        rgb = tuple(int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))
        colors.SetColor(label, Quantity_Color(*rgb, Quantity_TOC_RGB), XCAFDoc_ColorGen)
        shapes.AddComponent(families[family], label, TopLoc_Location())
    shapes.UpdateAssemblies()
    writer = STEPCAFControl_Writer()
    if not writer.Transfer(doc) or writer.Write(str(path)) != IFSelect_RetDone:
        raise OSError(f"STEP export failed: {path}")


def main():
    for folder in ("cad", "cnc", "print"):
        (RESULTS / folder).mkdir(parents=True, exist_ok=True)
    definitions = cut_parts()
    plates = {name: p.solid() for name, p in definitions.items()}
    prints = print_parts()
    for plate in definitions.values():
        plate.write_dxf()
    write_angle_setups()
    for name, solid in prints.items():
        if not BRepCheck_Analyzer(solid).IsValid():
            raise ValueError(f"Invalid printed part: {name}")
        writer = StlAPI_Writer()
        writer.ASCIIMode = False
        printable = solid
        if name == "camera_shelf":
            flip = gp_Trsf()
            flip.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(1, 0, 0)), pi)
            printable = transform(BRepBuilderAPI_Transform(solid, flip, True).Shape(), (0, 0, 7))
        BRepMesh_IncrementalMesh(printable, 0.12, False, 0.18, True)
        if not writer.Write(printable, str(RESULTS / "print" / f"{name}.stl")):
            raise OSError(name)
    for variant in ("A", "B"):
        parts = assembly(variant, plates, prints)
        check_caster_sweeps(variant, parts)
        export_step(parts, RESULTS / "cad" / f"UGV_{variant}.step")


if __name__ == "__main__":
    main()
