"""Q2B fixed chassis: structural dimensions and shop layout in inches, CAD kernel in mm."""

from itertools import combinations
from math import hypot, radians, tan

import ezdxf
import numpy as np
from shapely.affinity import rotate
from shapely.geometry import LineString, MultiPoint, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points, unary_union

import design as b
import greenhouse as g
from fixed_chassis_packet import C10_TAP_DEPTH_IN
import fixed_chassis_wiring as wiring

IN = 25.4
DECK_BOTTOM = 6 + 3 / 8
DECK_T = 1 / 2
DECK_TOP = DECK_BOTTOM + DECK_T
POCKET = 5 / 16
PILLAR = 2 + 3 / 8
SHELF_POST = 3 + 3 / 4
ARM_BOTTOM = DECK_TOP + PILLAR
ARM_FACE = ARM_BOTTOM + 1 / 2
SHELF_R = 7 + 1 / 4
MOTOR_FACE = 13 + 5 / 8  # Fixed case face. OEM output is another 6.5 mm outboard.
WHEEL_SEAT = 11 / 16  # Measured axially from the motor output.
RIB_T = 1 + 7 / 8
RIB_HOLES = (6, 8 + 3 / 4, 10 + 3 / 4)
HANGER_HOLES = (12, 13)
FOOT_R, FOOT_T = 12, 6
PAD_R = 15 + 1 / 2  # Outboard station of the deployed shaft center.
FOOT_BOLTS = (-5 / 8, 5 / 8)
FOOT_ROOT = (2 + 3 / 4, 3 + 1 / 2)
SENSOR_R, SENSOR_T = 12 + 3 / 4, -3 / 4
STOP_R, STOP_T = 10, 3 + 1 / 4
STOP_RELIEF_D, STOP_FACE = 2 + 1 / 4, 1 / 8
SLED_X, GATE_X, GATE_Y = -1.25, 1.125, 2.75
SLED_T, STRAP_DEPTH = 1 / 4, 1 / 8
STOP_INSIDE = 3 + 1 / 2
CS_DIAMETER = 17 / 32
CONTACTOR_CENTERS = ((9.875, -1.625), (9.625, 2.0))
POLOLU_MOUNTS = ((-10.541, -10.541), (10.541, -10.541), (10.541, 10.541))
C10_LOWER = "CLR_8_C10_FLAT"
SINKS = {"CLR_1_4_FLAT": (CS_DIAMETER, 82), "CLR_M4_FLAT": (8 / IN, 90), C10_LOWER: (23 / 64, 82)}
SHELF_KEYS = {"Compute": "T04", "Arm power": "T05", "Modules": "T08"}
SHELF_T = {"Compute": 1 / 8, "Arm power": 3 / 16, "Modules": 1 / 8}
PRINT_TRAYS = {"C07": "T04", "C09": "T08"}
TRAY_WIDTH, TRAY_DEPTH, RIB_DEPTH = 9.75, 5, 3 / 8
RIB_WIDTH = 1 / 8
PETG_G_MM3 = 0.00128  # Bambu PETG HF, 1.28 g/cm³.
ORION_HALF_PITCH = 82.804  # mm, optional metal enclosure ear pattern.
ORION_STAND = 3 / 8 * IN
# Diameters are cutting-tool sizes; the labels distinguish clearance from tap drills.
Q_CLEAR, Q_TAP = 17 / 64, 0.201
EIGHT_CLEAR, EIGHT_TAP = 11 / 64, 0.136
TEN_CLEAR, TEN_TAP = 13 / 64, 0.1495


def rectangle(w, h):
    return [(x, y) for x in (-w / 2, w / 2) for y in (-h / 2, h / 2)]


def shelf_frame(angle):
    return b.radial_frame(angle, SHELF_R * IN) @ b.radial_frame(-90)


def deck_pockets(deck):
    """Six rounded underside pockets with continuous load paths and full-depth hole bosses."""
    poly = Polygon(deck.outline)
    lands = [box(-3, -3.75, 3, 3.75), box(6.25, 0.5, 8.5, 2.625)]
    lands.append(Point(*b.xy(STOP_R, STOP_T, 240)).buffer(STOP_RELIEF_D / 2 + 1 / 4, quad_segs=24))
    for x in (-30, 30):
        for y in (-24, 24):
            lands.append(Point(9.625 + x / IN, 2 + y / IN).buffer(0.5))
    for ang in b.ANGLES:
        lands.extend(
            rotate(p, ang, origin=(0, 0))
            for p in (box(0, -2.4375, 16, 2.4375), box(10.75, 1.75, 13.375, 4.0))
        )
    for ang in b.CASSETTES:
        lands.append(rotate(box(0, -0.3125, 16, 0.3125), ang, origin=(0, 0)))
    lands.extend(
        Point(x, y).buffer((SINKS[layer][0] if layer == C10_LOWER else d) / 2 + 3 / 8, quad_segs=12)
        for x, y, d, layer in deck.holes
        if layer != wiring.SADDLE_LAYER
    )
    structure = unary_union(lands + [poly.boundary.buffer(1 / 2)])
    # Join each saddle's solid pad to the nearest existing web. This leaves pocket
    # outlines machinable as single contours and gives bottom saddles a flush seat.
    for x, y, _ in wiring.SADDLES.values():
        seat = Point(x, y)
        lands.append(seat.buffer(1 / 2, quad_segs=16))
        if seat.distance(structure) > 0:
            end = nearest_points(seat, structure)[1]
            lands.append(LineString([seat, end]).buffer(3 / 16))
    clear = poly.buffer(-1 / 2, join_style="mitre").difference(unary_union(lands))
    rounded = clear.buffer(-1 / 4, quad_segs=8).buffer(1 / 4, quad_segs=8)
    regions = [p for p in rounded.geoms if p.area > 0.7]
    if len(regions) != 6 or any(p.interiors for p in regions):
        raise ValueError(f"Review deck pocket connectivity: {len(regions)} pockets.")
    return [list(p.exterior.coords)[:-1] for p in regions]


def inches_profiles():
    """Shop geometry. Purchased hole patterns are retained at their specified metric dimensions."""
    deck = b.Profile(
        "C01",
        DECK_T,
        [(13.625, -3.5), (13.625, 3.5), (-3.75, 13.625), (-9.875, 10), (-9.875, -10), (-3.75, -13.625)],
    )
    for a in b.ANGLES:
        deck.drill([b.xy(r, t, a) for r in HANGER_HOLES for t in (-1.5, 1.5)], Q_CLEAR, "CLR_1_4_FLAT")
        deck.drill([b.xy(r, t, a) for r in RIB_HOLES for t in (-RIB_T, RIB_T)], Q_CLEAR, "CLR_1_4_FLAT")
        deck.drill([b.xy(FOOT_R + x, t, a) for x in FOOT_BOLTS for t in FOOT_ROOT], Q_CLEAR, "CLR_QUARTER")
        deck.drill([b.xy(SENSOR_R, SENSOR_T + dy / IN, a) for dy in (-40, 40)], 3.3 / IN, "TAP_M4_BRIDGE")
        if a == 120:
            deck.drill(
                [b.xy((258 + x) / IN, y / IN, a) for x, y in rectangle(60, 44)], 2.5 / IN, "TAP_M3_CLAMP"
            )
        elif a == 240:
            deck.drill([b.xy(r, t, a) for r in (8.75, 11) for t in (-0.75, 0.75)], EIGHT_TAP, "TAP_8_32")
    for a in b.CASSETTES:
        deck.drill([b.xy(SHELF_R + v, -u, a) for u, v in rectangle(9, 4.25)], EIGHT_CLEAR, C10_LOWER)
    saddle = [(x / IN, y / IN) for x, y in b.POSTS]
    deck.drill(saddle, 8.5 / IN, "CLR_M8_SADDLE")
    # Reserve the legacy guided-lift cable mast and auxiliary accessory holes.
    deck.drill([(x / IN, y / IN) for x in (181, 201) for y in (30, 50)], 5.5 / IN, "CLR_M5_MAST")
    deck.drill([(x / IN, y / IN) for x, y in b.BALLAST], 6.8 / IN, "TAP_M8_LEGACY")
    deck.drill([(SLED_X - 3.75, y) for y in (-1.875, 1.875)], TEN_TAP, "TAP_10_24")
    deck.drill([(GATE_X, y) for y in (-GATE_Y, GATE_Y)], EIGHT_TAP, "TAP_8_32")
    deck.drill([(4 + x / IN, y / IN) for x, y in rectangle(20.32, 17.78)], 2.05 / IN, "TAP_M2_5_IMU")
    deck.drill([((134 + x) / IN, y / IN) for x, y in POLOLU_MOUNTS], 1.6 / IN, "TAP_M2_AUX")
    for cx, cy in CONTACTOR_CENTERS:
        deck.drill([(cx + x / IN, cy + y / IN) for x, y in rectangle(60, 48)], 3.3 / IN, "TAP_M4_CARRIER")
    deck.drill([b.xy(STOP_R, STOP_T, 240)], 22.5 / IN, "SWITCH")
    deck.drill([(x, y) for x, y, _ in wiring.SADDLES.values()], EIGHT_TAP, wiring.SADDLE_LAYER)
    deck.pockets = deck_pockets(deck)
    deck.drill(list(wiring.DROPS.values()), 1, wiring.DROP_LAYER)

    arm = b.Profile("C02", 1 / 2, b.clipped(7, 7, 1))
    arm.drill(saddle, 8.5 / IN, "CLR_M8_SADDLE")
    arm.drill(rectangle(70 / IN, 70 / IN), 5.5 / IN, "HOLD_NERO_M5")
    trays = {}
    for code, group in zip(("C07", "C08", "C09"), SHELF_KEYS):
        size = (TRAY_WIDTH, TRAY_DEPTH) if code in PRINT_TRAYS else (10, 5.25)
        tray = b.Profile(code, SHELF_T[group], b.clipped(*size, 1 / 4))
        tray.drill(rectangle(9, 4.25), EIGHT_CLEAR, "CLR_8")
        trays[code] = tray
    trays["C07"].drill(
        [(-2.5 + x / IN, y / IN) for x in (-39, 19) for y in (-24.5, 24.5)], 2.8 / IN, "PI_M2_5"
    )
    trays["C07"].drill([(2 + x / IN, 0) for x in (-33, 33)], 3.4 / IN, "ESP_CARRIER_M3")
    trays["C07"].drill([(x, y) for x in (0, 1.25, 2.5, 3.75) for y in (-1.75, 1.75)], 9 / 64, "AUX_THRU")
    trays["C08"].drill(rectangle(150 / IN, 50 / IN), 4.5 / IN, "SD200_M4")
    trays["C08"].drill([(x / IN, 0) for x in (-ORION_HALF_PITCH, ORION_HALF_PITCH)], 3.3 / IN, "TAP_M4_ORION")
    trays["C09"].drill([(-1.375 + x / IN, 0) for x in (-82.804, 82.804)], 4.8 / IN, "AUX_M4_LONG")
    trays["C09"].drill([(3 + x / IN, -1.25 + y / IN) for x, y in rectangle(38.1, 38.1)], 3.4 / IN, "RTK_M3")
    trays["C09"].drill([(3 + x / IN, 1.25 + y / IN) for x, y in rectangle(36, 24)], 3.4 / IN, "AUX_M3")
    sled = b.Profile("C11", SLED_T, b.clipped(8.75, 4.75, 3 / 16))
    sled.drill([(-3.75, y) for y in (-1.875, 1.875)], TEN_CLEAR, "CLR_10")
    sled.drill(rectangle(7.5, 2.5), EIGHT_TAP, "TAP_8_32_STOP")
    sled.windows = [(x, y, 7 / 8, 5 / 32) for x in (-1.625, 2.125) for y in (-2.125, 0, 2.125)]
    for x in (-1.625, 2.125):
        # 1 × 4 1/2 in clear strap path, with 1/8 in cutter radii.
        channel = box(x - 3 / 8, -2.125, x + 3 / 8, 2.125).buffer(1 / 8, quad_segs=12)
        sled.pockets.append(list(channel.exterior.coords)[:-1])
    toe = PAD_R - FOOT_R
    foot = b.Profile(
        "C15",
        1 / 2,
        [
            (-1, 2.25),
            (1, 2.25),
            (toe + 1, 5.25),
            (toe + 1, 6.25),
            (toe + 0.5, 6.75),
            (toe - 1, 6.75),
            (-1, 3.875),
        ],
    )
    foot.drill([(x, t) for x in FOOT_BOLTS for t in FOOT_ROOT], Q_CLEAR, "CLR_1_4_FLAT")
    foot.drill([(toe + x, FOOT_T) for x in FOOT_BOLTS], Q_CLEAR, "CLR_QUARTER")
    foot.drill([(toe, FOOT_T)], 9 / 16, "FOOT_STUD_RELIEF")
    carrier = b.Profile("C18", 3 / 16, b.clipped(3.25, 2.5, 1 / 8))
    carrier.drill([(x / IN, y / IN) for x, y in rectangle(60, 48)], 4.5 / IN, "CLR_M4_FLAT")
    return {p.name: p for p in (deck, arm, *trays.values(), sled, foot, carrier)}


def write_profile(path, profile, metric=False):
    """Emit both DXF versions directly from the same dimensioned inch sketch."""
    factor = IN if metric else 1.0
    doc = ezdxf.new("R2010")
    doc.units = 4 if metric else 1
    doc.header["$MEASUREMENT"] = int(metric)
    space = doc.modelspace()
    space.block_record.dxf.units = doc.units

    def outline(points, layer):
        space.add_lwpolyline(
            [(x * factor, y * factor) for x, y in points], close=True, dxfattribs={"layer": layer}
        )

    outline(profile.outline, "PROFILE")
    for poly in profile.pockets:
        outline(poly, "UNDERSIDE_1_8IN_TOP_VIEW" if profile.name == "C11" else "UNDERSIDE_5_16IN_TOP_VIEW")
    for x, y, d, layer in profile.holes:
        space.add_circle((x * factor, y * factor), d * factor / 2, dxfattribs={"layer": layer})
        if layer in SINKS:
            outer, angle = SINKS[layer]
            side = "UNDERSIDE" if layer == C10_LOWER else "TOP"
            space.add_circle(
                (x * factor, y * factor),
                outer * factor / 2,
                dxfattribs={"layer": f"{side}_CSINK_{angle}_DEG"},
            )
        if layer == "SWITCH":
            space.add_circle(
                (x * factor, y * factor),
                STOP_RELIEF_D * factor / 2,
                dxfattribs={"layer": "UNDERSIDE_STOP_3_8IN_TOP_VIEW"},
            )
    for x, y, length, width in profile.windows:
        a, r = (length - width) / 2, width / 2
        pts = [(x - a, y - r, 0), (x + a, y - r, 1), (x + a, y + r, 0), (x - a, y + r, 1)]
        space.add_lwpolyline(
            [(u * factor, v * factor, bulge) for u, v, bulge in pts],
            format="xyb",
            close=True,
            dxfattribs={"layer": "SLOT"},
        )
    for layer in sorted({e.dxf.layer for e in space}):
        if layer not in doc.layers:
            doc.layers.new(layer)
    from ezdxf import bbox

    bb = bbox.extents(space)
    space.reset_extents(bb.extmin, bb.extmax)
    space.reset_limits(bb.extmin.xy, bb.extmax.xy)
    doc.set_modelspace_vport(height=1.15 * max(bb.size.x, bb.size.y), center=bb.center.xy)
    doc.saveas(path)


def plate_solid(p):
    q = b.Profile(
        p.name,
        p.thickness * IN,
        [(x * IN, y * IN) for x, y in p.outline],
        [(x * IN, y * IN, d * IN, layer) for x, y, d, layer in p.holes],
        [tuple(v * IN for v in slot) for slot in p.windows],
    )
    solid = b.plate_shape(q)
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCone

    sinks = []
    for x, y, d, layer in p.holes:
        if layer in SINKS:
            outer, angle = SINKS[layer]
            cone_depth = (outer - d) / (2 * tan(radians(angle / 2)))
            underside = layer == C10_LOWER
            z = cone_depth if underside else p.thickness - cone_depth
            axis = b.gp_Ax2(b.gp_Pnt(x * IN, y * IN, z * IN), b.gp_Dir(0, 0, -1 if underside else 1))
            sinks.append(BRepPrimAPI_MakeCone(axis, d * IN / 2, outer * IN / 2, cone_depth * IN).Shape())
    if sinks:
        solid = b.cut(solid, b.compound(sinks))
    if p.name == "C01":
        x, y = b.xy(STOP_R, STOP_T, 240)
        solid = b.cut(solid, icyl(x, y, -0.01, STOP_RELIEF_D, DECK_T - STOP_FACE + 0.01))
    if p.pockets:
        depth = STRAP_DEPTH if p.name == "C11" else POCKET
        solid = b.cut(
            solid,
            b.compound([b.prism([(x * IN, y * IN) for x, y in loop], depth * IN) for loop in p.pockets]),
        )
    return solid


def ibox(x, y, z, w, d, h):
    return b.box(*(v * IN for v in (x, y, z, w, d, h)))


def icyl(x, y, z, dia, h, axis=(0, 0, 1)):
    return b.cyl(*(v * IN for v in (x, y, z, dia, h)), axis)


def spindle_flange(wheel_side_finished=True):
    motor_pilot = icyl(0, 0, -1 / 16, 19.94 / IN, 1 / 16)
    neck = icyl(0, 0, 0, 1 + 3 / 16, 3 / 16)
    body = icyl(0, 0, 3 / 16, 2 + 3 / 8, 1 / 2)
    pilot = icyl(0, 0, WHEEL_SEAT, 24.9 / IN if wheel_side_finished else 1.25, 1 / 16)
    shape = b.join(b.join(motor_pilot, neck), b.join(body, pilot))
    for x, y in b.constellation(12.5, 6):
        shape = b.cut(shape, icyl(x / IN, y / IN, -0.1, 3.4 / IN, 1))
        shape = b.cut(shape, icyl(x / IN, y / IN, 5 / 32, 6.2 / IN, 1))
    if not wheel_side_finished:
        return shape
    return b.cut(
        shape,
        b.compound(
            [
                icyl(x / IN, y / IN, WHEEL_SEAT - 3 / 8, 3.3 / IN, 1 / 2)
                for x, y in b.constellation(23.75, 6, 30)
            ]
        ),
    )


def printed_tray(profile):
    """Keep the existing post seats at Z=0 and board face at +1/8 in. Ribs grow below that plane."""
    from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain

    def pocket_prism(poly):
        # Holes in a milling pocket leave integral support around the equipment fasteners.
        def wire(ring):
            builder = b.BRepBuilderAPI_MakePolygon()
            for x, y in list(ring.coords)[:-1]:
                builder.Add(b.gp_Pnt(x * IN, y * IN, -RIB_DEPTH * IN - 0.1))
            builder.Close()
            return builder.Wire()

        poly = orient(poly, sign=1)
        face = b.BRepBuilderAPI_MakeFace(wire(poly.exterior), True)
        for interior in poly.interiors:
            face.Add(wire(interior))
        return b.BRepPrimAPI_MakePrism(face.Face(), b.gp_Vec(0, 0, RIB_DEPTH * IN + 0.1)).Shape()

    panel = b.prism([(x * IN, y * IN) for x, y in profile.outline], (RIB_DEPTH + profile.thickness) * IN)
    panel = panel.Moved(b.loc(b.xyz(z=-RIB_DEPTH * IN)))
    keep = []
    relief = []
    for x, y, _, layer in profile.holes:
        inside = 5 / 8 if layer == "CLR_8" else (10 / IN if layer == "AUX_M4_LONG" else 3 / 8)
        keep.append(Point(x, y).buffer(inside / 2 + RIB_WIDTH, quad_segs=8))
        relief.append(icyl(x, y, -RIB_DEPTH - 0.01, inside, RIB_DEPTH + 0.01))
    boss_lands = unary_union(keep)
    x_rails = [-TRAY_WIDTH / 2, -2.5, 0, 2.5, TRAY_WIDTH / 2]
    row = 1 if profile.name == "C07" else 1.25
    y_rails = [-TRAY_DEPTH / 2, -row, 0, row, TRAY_DEPTH / 2]
    pockets, vents = [], []
    for i, (left, right) in enumerate(zip(x_rails, x_rails[1:])):
        for j, (bottom, top) in enumerate(zip(y_rails, y_rails[1:])):
            xl = left + (RIB_WIDTH if i == 0 else RIB_WIDTH / 2)
            xr = right - (RIB_WIDTH if i == 3 else RIB_WIDTH / 2)
            yb = bottom + (RIB_WIDTH if j == 0 else RIB_WIDTH / 2)
            yt = top - (RIB_WIDTH if j == 3 else RIB_WIDTH / 2)
            pocket = box(xl, yb, xr, yt).buffer(-1 / 8, join_style="mitre").buffer(1 / 8, quad_segs=4)
            pocket = pocket.intersection(Polygon(profile.outline).buffer(-RIB_WIDTH)).difference(boss_lands)
            regions = pocket.geoms if pocket.geom_type == "MultiPolygon" else (pocket,)
            pockets.extend(pocket_prism(region) for region in regions if region.area > 0.015)
            # Shorten or omit vents near mounting lands. Each closed slot stays wholly within its cell.
            for length in (1.5, 1, 5 / 8):
                cx, cy = (xl + xr) / 2, (yb + yt) / 2
                radius = 3 / 16
                if pocket.covers(
                    box(
                        cx - length / 2 - 1 / 16,
                        cy - radius - 1 / 16,
                        cx + length / 2 + 1 / 16,
                        cy + radius + 1 / 16,
                    )
                ):
                    vents.append(
                        b.through_slot(cx * IN, cy * IN, length * IN, 2 * radius * IN, profile.thickness * IN)
                    )
                    break
    panel = b.cut(panel, b.compound(pockets))
    panel = b.cut(panel, b.compound(relief))
    through = [icyl(x, y, -0.02, d, profile.thickness + 0.04) for x, y, d, _ in profile.holes]
    panel = b.cut(panel, b.compound(through + vents))
    merged = ShapeUpgrade_UnifySameDomain(panel, True, True, False)
    merged.Build()
    return merged.Shape()


def machine_solids(profiles):
    sh = {k: printed_tray(p) if k in PRINT_TRAYS else plate_solid(p) for k, p in profiles.items()}
    hanger_outer = MOTOR_FACE + 5 / 16
    hanger = b.join(
        ibox(MOTOR_FACE, -2.25, DECK_BOTTOM - 4.5, 5 / 16, 4.5, 4.5),
        ibox(hanger_outer - 2.375, -2.25, DECK_BOTTOM - 3 / 8, 2.375, 4.5, 3 / 8),
    )
    cutters = [icyl(MOTOR_FACE - 0.05, 0, 4, 77.6 / IN, 0.45, (1, 0, 0))]
    cutters.extend(
        icyl(MOTOR_FACE - 0.05, u / IN, 4 + v / IN, 3.4 / IN, 0.45, (1, 0, 0))
        for u, v in b.constellation(41.5, 8, 22.5)
    )
    cutters.extend(icyl(r, t, DECK_BOTTOM - 0.44, Q_TAP, 0.50) for r in HANGER_HOLES for t in (-1.5, 1.5))
    sh["C04"] = b.cut(hanger, b.compound(cutters))
    sh["C05"] = spindle_flange()
    rib = ibox(5.375, -0.25, DECK_BOTTOM - 1.75, 6, 0.5, 1.75)
    sh["C06"] = b.cut(rib, b.compound([icyl(r, 0, DECK_BOTTOM - 0.75, Q_TAP, 1) for r in RIB_HOLES]))
    sh["C03"] = g.spacer(IN, 6.8, PILLAR * IN)
    # RAF catalog p. 10: #8-32 blind thread at each end. The smooth bores describe the tapped envelope.
    depth = C10_TAP_DEPTH_IN * IN
    height = SHELF_POST * IN
    sh["C10"] = b.cut(
        b.cyl(0, 0, 0, 0.5 * IN, height),
        b.compound(
            [
                b.cyl(0, 0, -1, EIGHT_TAP * IN, depth + 1),
                b.cyl(0, 0, height - depth, EIGHT_TAP * IN, depth + 1),
            ]
        ),
    )
    gate = b.join(ibox(-0.5, -3 / 16, 0, 1, 7 / 16, 7 / 16), ibox(-0.5, -1 / 2, 9 / 32, 1, 3 / 4, 5 / 32))
    sh["C12"] = b.cut(gate, icyl(0, 0, -0.05, EIGHT_CLEAR, 0.5))
    sh["C13"] = b.cut(g.spacer(7 / 8 * IN, 7, 3 / 8 * IN), icyl(0, 0, 3 / 32, 11 / 16, 5 / 16))
    sh["C14"] = g.spacer(3 / 8 * IN, 4.5, 5 / 8 * IN)
    cap = b.prism([(x * IN, y * IN) for x, y in b.clipped(2, 1.125, 1 / 4)], 3 / 8 * IN)
    holder = b.join(icyl(0, 0, -3.875, 1, 3.625), cap.Moved(b.loc(b.xyz(z=-3 / 8 * IN))))
    cuts = [icyl(0, 0, -3.9, 10.2 / IN, 1.025), icyl(0, 0, -2.875, 9 / 16, 3)]
    cuts.extend(icyl(x, 0, -0.45, Q_TAP, 0.5) for x in FOOT_BOLTS)
    sh["C16"] = b.cut(holder, b.compound(cuts))
    angle = b.join(ibox(0, -1.625, 0, 0.5, 3.25, 1 / 16), ibox(0, -1.625, 0, 1 / 16, 3.25, 0.5))
    sh["C17"] = b.cut(angle, b.compound([icyl(1 / 4, y, -0.01, EIGHT_CLEAR, 0.15) for y in (-1.25, 1.25)]))
    return sh


def installed_accessories(sh):
    """Fixed equipment representations with manufacturer or explicitly assigned shop hole patterns."""
    sh["orion_spacer"] = g.spacer(ORION_STAND, 4.5, ORION_STAND)
    face = STOP_FACE * IN
    sh["button"] = b.join(
        b.join(b.cyl(0, 0, -face, 21.8, face), b.cyl(0, 0, 0, 40, 39.5)),
        b.box(-21.5, -15, -43 - face, 43, 30, 43),
    )
    for key, height in (("saddle", 75), ("short_saddle", 75 - IN / 2)):
        stand = b.join(b.box(-17, -52, height - 6, 34, 104, 6), b.box(-15, -32, 5, 30, 6, height - 10))
        for piece in (
            b.box(-15, 26, 5, 30, 6, height - 10),
            b.box(-17, -52, 0, 34, 27, 6),
            b.box(-17, 25, 0, 34, 27, 6),
        ):
            stand = b.join(stand, piece)
        for y in (-40, 40):
            stand = b.cut(stand, b.cyl(0, y, -0.1, 4.5, 6.2))
            stand = b.cut(stand, b.cyl(0, y, height - 6.1, 9, 6.2))
        for y, d in ((0, 6.8), (-22, 3.4), (22, 3.4)):
            stand = b.cut(stand, b.cyl(0, y, height - 6.1, d, 6.2))
        sh[key] = stand
    panel = b.join(b.box(-15, -32, 0, 30, 64, 4), b.box(-9, -25, 3, 4, 50, 58))
    sh["uwb_stand"] = b.cut(panel, b.compound([b.cyl(0, y, -1, 3.4, 6) for y in (-22, 22)]))
    disc = b.join(b.cyl(0, 0, 0, 4 * IN, IN / 16), b.cyl(0, 0, -IN / 4, 5 / 8 * IN, IN / 4))
    sh["gnss_disc"] = b.cut(disc, b.cyl(0, 0, -IN / 4 - 0.1, 5.1, IN / 2))
    supply = b.box(-107.5, -57.5, 0, 215, 115, 50)
    sh["converter"] = b.cut(supply, b.compound([b.cyl(x, y, -0.1, 3.3, 5.1) for x, y in rectangle(150, 50)]))
    sh["converter"] = b.join(sh["converter"], b.box(-122, -45, 14, 14.5, 90, 15))
    # Conservative full-height case from Ewert's 7.14 × 4.01 × 1.50 in specification.
    case = b.box(-76.38, -4.01 * IN / 2, 0, 152.76, 4.01 * IN, 1.5 * IN)
    ears = b.box(-7.14 * IN / 2, -9.5, 0, 7.14 * IN, 19, 3)
    sh["Orion BMS bay"] = b.cut(
        b.join(case, ears),
        b.compound([b.cyl(x, 0, -0.1, 4.7752, 3.2) for x in (-ORION_HALF_PITCH, ORION_HALF_PITCH)]),
    )
    sh["12 V buck"] = b.cut(
        b.box(-12.7, -12.7, 0, 25.4, 25.4, 9.5),
        b.compound([b.cyl(x, y, -0.1, 2.1844, 10) for x, y in POLOLU_MOUNTS]),
    )
    for key, w, h, t, mount, diam in [
        ("imu", 25.4, 22.86, 6, (20.32, 17.78), 2.5),
        ("Regen clamp", 66, 50, 15.3, (60, 44), 3.2),
        ("RTK receiver", 43.2, 43.2, 14, (38.1, 38.1), 3.302),
    ]:
        part = b.box(-w / 2, -h / 2, 0, w, h, t)
        sh[key] = b.cut(part, b.compound([b.cyl(x, y, -1, diam, t + 2) for x, y in rectangle(*mount)]))


def assemble(sh, installed, ids):
    """Place the Q2B custom parts and position the supplier models on their new mating faces."""
    items = []

    def add(k, title, c, tf, group):
        items.append((k, f"{ids[k]} - {title}" if k in ids else title, c, tf, group))

    top = DECK_TOP * IN
    dz = top - 171

    def at(x, y, z):
        return b.xyz(x * IN, y * IN, z * IN)

    add("T01", "deck", "deck", at(0, 0, DECK_BOTTOM), "Structure")
    add("T02", "pedestal", "armplate", at(0, 0, ARM_BOTTOM), "Structure")
    for i, (x, y) in enumerate(b.POSTS, 1):
        add("post", f"pillar {i}", "rib", b.xyz(x, y, top), "Structure")
    add("T06", "removable sled", "tray", at(SLED_X, 0, DECK_TOP), "Batteries")
    for side in (-1, 1):
        add(
            "pack_stop",
            f"pack end {side:+}",
            "hub",
            at(SLED_X + side * STOP_INSIDE, 0, DECK_TOP + SLED_T) @ b.radial_frame(0 if side > 0 else 180),
            "Batteries",
        )
        add(
            "gate",
            f"keeper {side:+}",
            "hub",
            at(GATE_X, side * GATE_Y, DECK_TOP) @ b.radial_frame(0 if side > 0 else 180),
            "Structure",
        )
        tf = at(SLED_X, side * 1.0625, DECK_TOP + SLED_T)
        add("pad", f"Pack pad {side:+}", "motor", tf, "Batteries")
        add("pack", f"Zeee pack {side:+}", "battery", tf @ b.xyz(z=3), "Batteries")
    holder_top = top
    for j, a in enumerate(b.ANGLES, 1):
        dr = f"Drive {j}"
        frame = b.radial_frame(a)
        add("hanger", f"station {j}", "rib", frame, dr)
        add("motor", f"AK70-10 {j}", "motor", frame @ b.xyz(MOTOR_FACE * IN - 365, 0, 0), dr)
        out = MOTOR_FACE * IN + 6.5
        axial = b.orient_radial_axis()
        add("flange", f"station {j}", "hub", frame @ b.xyz(out, 0, b.WHEEL_R) @ axial, dr)
        add(
            "wheel",
            f"Nexus 14125 {j}",
            "wheel",
            frame @ b.xyz(out + WHEEL_SEAT * IN + 19.4, 0, b.WHEEL_R) @ axial,
            dr,
        )
        for s in (-1, 1):
            add("rib", f"station {j} side {s:+}", "rib", frame @ at(0, s * RIB_T, 0), "Structure")
        add(
            "short_saddle" if a == 240 else "saddle",
            f"Sensor bridge {j}",
            "polymer",
            frame @ at(SENSOR_R, SENSOR_T, DECK_TOP),
            "Sensors",
        )
        add("foot_plates", f"foot {j}", "al_adapter", frame @ at(FOOT_R, 0, DECK_TOP), "Parking feet")
        padxy = frame @ at(PAD_R, FOOT_T, 0)
        add("holder", f"foot {j}", "rib", padxy @ b.xyz(z=holder_top), "Parking feet")
        for k, c in (("park_pad", "pad"), ("stud", "rib")):
            add(k, f"Foot {j} {k}", c, padxy @ at(0, 0, -1 / 8), "Parking feet")
    # Module posts land on the same corner pattern used in the deck and all three trays.
    shelf_top = DECK_TOP + SHELF_POST
    for (group, k), angle in zip(SHELF_KEYS.items(), b.CASSETTES):
        cf = shelf_frame(angle)
        for i, (u, v) in enumerate(rectangle(9, 4.25), 1):
            add("module_post", f"{group} {i}", "rib", cf @ at(u, v, DECK_TOP), "Structure")
        add(k, group, "polymer" if k in PRINT_TRAYS.values() else "tray", cf @ at(0, 0, shelf_top), group)
    onboard = {
        "pi": (-2.5, 0, 8),
        "pi_ports": (-2.5, 0, 9.6),
        "cooler": (-2.5, 0, 9.6),
        "cradle": (2, 0, 0),
        "esp": (2, 0, 6),
        "CAN interface": (2.125, -1.75, 6),
        "converter": (0, 0, 0),
        "RTK receiver": (3, -1.25, 8),
        "Pi PD supply": (3, 1.25, 6),
    }
    for k, name, c, tf, group in installed:
        if k == "Orion BMS bay":
            group = "Arm power"
            tf = shelf_frame(b.CASSETTES[1]) @ at(0, 0, shelf_top) @ b.xyz(z=-ORION_STAND)
            for x in (-ORION_HALF_PITCH, ORION_HALF_PITCH):
                add("orion_spacer", f"Orion aluminum spacer {x:+g}", "rib", tf @ b.xyz(x), group)
            tf = tf @ np.diag([1.0, -1.0, -1.0, 1.0])
        elif k in onboard:
            u, v, stand = onboard[k]
            ang = b.CASSETTES[list(SHELF_KEYS).index(group)]
            tf = shelf_frame(ang) @ at(u, v, shelf_top + SHELF_T[group]) @ b.xyz(z=stand)
        elif k in ("camera", "lens", "disc_spacer", "antenna", "gnss_disc", "uwb_stand", "uwb"):
            a = 120 if k in ("camera", "lens") else (240 if k in ("uwb_stand", "uwb") else 0)
            dx, dy = b.xy(SENSOR_R * IN - 324, SENSOR_T * IN + 20, a)
            rise = dz + (3 / 8 * IN - 10 if k in ("gnss_disc", "antenna") else 0)
            if k in ("uwb_stand", "uwb"):
                rise -= IN / 2
            if k == "antenna":
                rise += IN / 16 - 2
            tf = b.xyz(dx, dy, rise) @ tf
        elif k == "imu":
            tf = b.xyz(4 * IN, 0, top + 8)
        elif k == "button":
            tf = b.radial_frame(240, STOP_R * IN, STOP_T * IN, top)
        elif k == "Resistor":
            tf = b.radial_frame(120, 9.5 * IN, 2.25 * IN, top)
        elif k == "Contactor envelope":
            upper = name.endswith("+1")
            cx, cy = CONTACTOR_CENTERS[int(upper)]
            tf = at(cx, cy, DECK_TOP + (5 / 8 if upper else 0))
            add("contactor_carrier", name + " transfer plate", "al_adapter", tf, "Fixed power")
            tf = tf @ at(0, 0, 3 / 16)
        elif group == "Fixed power" and k != "button":
            tf = b.xyz(z=dz) @ tf
        else:
            continue
        add(k, name, c, tf, group)
    for dx in (-30, 30):
        for dy in (-24, 24):
            add(
                "contactor_post",
                f"{dx:+} {dy:+}",
                "rib",
                b.xyz(9.625 * IN + dx, 2 * IN + dy, top),
                "Fixed power",
            )
    return items


def inspection(sh, items, profiles):
    """Test installed solid intersections, stock lands and service sweeps from actual Q2B parts."""
    placed = []
    for k, n, c, tf, group in items:
        s = sh[k].Moved(b.loc(tf))
        placed.append((k, n, group, s, b.bounds(s)))
    hits = []
    for (k, n, _, s, box_a), (j, m, _, t, box_b) in combinations(placed, 2):
        if np.min(np.minimum(box_a[1], box_b[1]) - np.maximum(box_a[0], box_b[0])) < 0.005:
            continue
        v = b.volume(b.BRepAlgoAPI_Common(s, t).Shape())
        if v > 0.05:
            hits.append([k, j, n, m, round(v, 3)])
    deck = profiles["C01"]
    outer = Polygon(deck.outline)
    assert all(outer.contains(Point(x, y)) for x, y, d, _ in deck.holes)
    top_bores = [(x, y, SINKS.get(k, (d, 0))[0], k) for x, y, d, k in deck.holes]
    edge = min(outer.boundary.distance(Point(x, y)) - d / 2 for x, y, d, _ in top_bores)
    gap = min(
        hypot(x - u, y - v) - (d + dia) / 2 for (x, y, d, _), (u, v, dia, _) in combinations(top_bores, 2)
    )
    land = min(
        Polygon(p).distance(Point(x, y)) - (SINKS[layer][0] if layer == C10_LOWER else d) / 2
        for p in deck.pockets
        for x, y, d, layer in deck.holes
        if layer != wiring.DROP_LAYER
    )
    center = Point(*b.xy(STOP_R, STOP_T, 240))
    relief_lands = {
        "edge": center.distance(outer.boundary) - STOP_RELIEF_D / 2,
        "other_through_bore": min(
            center.distance(Point(x, y)) - (d + STOP_RELIEF_D) / 2
            for x, y, d, k in deck.holes
            if k != "SWITCH"
        ),
        "lightening_pocket": min(center.distance(Polygon(p)) - STOP_RELIEF_D / 2 for p in deck.pockets),
    }
    assert min(relief_lands.values()) >= 1 / 8
    if edge < 0.25 or gap < 0.08 or land < 0.35:
        raise ValueError((edge, gap, land))

    # Convex XY projections over an actual Z interval conservatively cover the straight service paths.
    polys = {}

    def projection(name, shape):
        if name not in polys:
            verts = b.triangle_mesh(shape).reshape(-1, 3)[:, :2]
            polys[name] = MultiPoint(np.unique(verts.round(6), axis=0)).convex_hull
        return polys[name]

    service = {}
    lift = 4 * IN
    for group, key in SHELF_KEYS.items():
        moving = [r for r in placed if r[2] == group]
        clear = []
        for k, n, _, s, bb in moving:
            for j, m, other, t, tb in placed:
                if other == group or tb[1, 2] <= bb[0, 2] + 0.02 or tb[0, 2] >= bb[1, 2] + lift - 0.02:
                    continue
                # The ribs slide vertically past the tray's own posts inside open-ended counterbores.
                # The independent STEP audit measures those eight sliding fits along their full depth.
                if (
                    k in PRINT_TRAYS.values()
                    and j == "module_post"
                    and m.partition(" - ")[2].startswith(group + " ")
                ):
                    continue
                clear.append((projection(n, s).distance(projection(m, t)), n, m))
        service[group] = min(clear)
    clear = []
    slide = 16.5 * IN
    for k, n, group, s, bb in placed:
        if group != "Batteries":
            continue
        sweep = box(bb[0, 0] - slide, bb[0, 1], bb[1, 0], bb[1, 1])
        for j, m, other, t, tb in placed:
            if (
                other == "Batteries"
                or j == "gate"
                or tb[0, 2] >= bb[1, 2] - 0.02
                or tb[1, 2] <= bb[0, 2] + 0.02
            ):
                continue
            clear.append((sweep.distance(projection(m, t)), n, m))
    service["battery"] = min(clear)
    lo = np.min([r[-1][0] for r in placed], axis=0)
    hi = np.max([r[-1][1] for r in placed], axis=0)
    radius = max(hypot(x, y) for _, n, _, s, _ in placed for x, y in projection(n, s).exterior.coords)
    return dict(
        pair_intersections_mm3=hits,
        deck_min_land_in={"edge": edge, "between_holes": gap, "pocket": land},
        switch_relief_lands_in=relief_lands,
        services_mm=service,
        chassis_envelope_mm=(hi - lo).tolist(),
        centered_rotation_diameter_in=2 * radius / IN,
        chassis_top_mm=hi[2],
        parked_floor_mm=lo[2],
    )


def mounting_checks(sh, items):
    """Independently locate circular faces in the assembled B-reps at the expected mating axes."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder

    cache = {}
    for k, n, c, tf, group in items:
        if k not in {
            "T01",
            "T02",
            "post",
            "T04",
            "T05",
            "T08",
            "module_post",
            "hanger",
            "motor",
            "flange",
            "rib",
            "T06",
            "gate",
            "foot_plates",
            "holder",
            "pack_stop",
            "contactor_carrier",
            "contactor_post",
            "saddle",
            "short_saddle",
            "cradle",
            "pi",
            "converter",
            "RTK receiver",
            "Orion BMS bay",
            "orion_spacer",
            "imu",
            "Regen clamp",
            "12 V buck",
            "uwb_stand",
            "disc_spacer",
            "gnss_disc",
        }:
            continue
        cylinders = cache.setdefault(k, [])
        for face in b.parts_of(sh[k], b.TopAbs_FACE):
            s = BRepAdaptor_Surface(b.TopoDS.Face_s(face))
            if s.GetType() != GeomAbs_Cylinder:
                continue
            cyl = s.Cylinder()
            center = tf[:3, :3] @ np.array(cyl.Location().Coord()) + tf[:3, 3]
            axis = tf[:3, :3] @ np.array(cyl.Axis().Direction().Coord())
            cylinders.append((center, axis, cyl.Radius()))
    counts = {}

    def joint(label, point, direction, parts):
        for key, diam in parts:
            if not any(
                abs(radius - diam / 2) < 0.001
                and abs(abs(axis @ direction) - 1) < 1e-8
                and np.linalg.norm(np.cross(center - point, direction)) < 0.001
                for center, axis, radius in cache[key]
            ):
                raise ValueError(f"Missing {key} bore at {point} for {label}")
        counts[label] = counts.get(label, 0) + 1

    up = np.array([0, 0, 1])

    def zjoint(label, xy, parts):
        joint(label, np.array([*xy, 0]), up, parts)

    for a in b.ANGLES:
        frame = b.radial_frame(a)
        for rs, ts, key in [(HANGER_HOLES, (-1.5, 1.5), "hanger"), (RIB_HOLES, (-RIB_T, RIB_T), "rib")]:
            for r in rs:
                for t in ts:
                    zjoint(
                        key + " to deck", b.xy(r * IN, t * IN, a), [("T01", Q_CLEAR * IN), (key, Q_TAP * IN)]
                    )
        for x in FOOT_BOLTS:
            for t in FOOT_ROOT:
                zjoint(
                    "foot plate to deck",
                    b.xy((FOOT_R + x) * IN, t * IN, a),
                    [("T01", Q_CLEAR * IN), ("foot_plates", Q_CLEAR * IN)],
                )
            zjoint(
                "holder to foot plate",
                b.xy((PAD_R + x) * IN, FOOT_T * IN, a),
                [("foot_plates", Q_CLEAR * IN), ("holder", Q_TAP * IN)],
            )
        for rad, count, clock, key, diam in [(41.5, 8, 22.5, "hanger", 3.4), (12.5, 6, 0, "flange", 3.4)]:
            for u, v in b.constellation(rad, count, clock):
                p = frame[:3, :3] @ np.array([MOTOR_FACE * IN, u, b.WHEEL_R + v])
                joint(key + " to motor", p, frame[:3, 0], [(key, diam), ("motor", 2.5)])
    for (group, key), a in zip(SHELF_KEYS.items(), b.CASSETTES):
        for u, v in rectangle(9, 4.25):
            zjoint(
                "cassette and deck posts",
                b.xy((SHELF_R + v) * IN, -u * IN, a),
                [("T01", EIGHT_CLEAR * IN), ("module_post", EIGHT_TAP * IN), (key, EIGHT_CLEAR * IN)],
            )
    for x, y in b.POSTS:
        zjoint("lift saddle pattern and pedestal", (x, y), [("T01", 8.5), ("T02", 8.5), ("post", 6.8)])
    for side in (-1, 1):
        zjoint(
            "battery retainers",
            ((SLED_X - 3.75) * IN, side * 1.875 * IN),
            [("T01", TEN_TAP * IN), ("T06", TEN_CLEAR * IN)],
        )
        zjoint(
            "battery keepers",
            (GATE_X * IN, side * GATE_Y * IN),
            [("T01", EIGHT_TAP * IN), ("gate", EIGHT_CLEAR * IN)],
        )
        for y in (-1.25, 1.25):
            zjoint(
                "battery stop to sled",
                ((SLED_X + side * 3.75) * IN, y * IN),
                [("T06", EIGHT_TAP * IN), ("pack_stop", EIGHT_CLEAR * IN)],
            )
    for a in b.ANGLES:
        for y in (-40, 40):
            zjoint(
                "sensor bridge to deck",
                b.xy(SENSOR_R * IN, SENSOR_T * IN + y, a),
                [("T01", 3.3), ("short_saddle" if a == 240 else "saddle", 4.5)],
            )
    for x, y in rectangle(20.32, 17.78):
        zjoint("IMU standoffs", (4 * IN + x, y), [("T01", 2.05), ("imu", 2.5)])
    for x, y in POLOLU_MOUNTS:
        zjoint("12 V regulator standoffs", (134 + x, y), [("T01", 1.6), ("12 V buck", 2.1844)])
    for x, y in rectangle(60, 44):
        zjoint("regen clamp standoffs", b.xy(258 + x, y, 120), [("T01", 2.5), ("Regen clamp", 3.2)])
    for upper, (cx, cy) in enumerate(CONTACTOR_CENTERS):
        for x, y in rectangle(60, 48):
            stack = [("T01", 3.3), ("contactor_carrier", 4.5)]
            if upper:
                stack.append(("contactor_post", 4.5))
            zjoint("contactor plate to deck", (cx * IN + x, cy * IN + y), stack)
    for key, fitting, u, v, positions, sizes in (
        ("T04", "pi", -2.5, 0, [(x, y) for x in (-39, 19) for y in (-24.5, 24.5)], (2.8, 2.7)),
        ("T04", "cradle", 2, 0, [(-33, 0), (33, 0)], (3.4, 3.4)),
        ("T05", "converter", 0, 0, rectangle(150, 50), (4.5, 3.3)),
        ("T08", "RTK receiver", 3, -1.25, rectangle(38.1, 38.1), (3.4, 3.302)),
        ("T05", "Orion BMS bay", 0, 0, [(-ORION_HALF_PITCH, 0), (ORION_HALF_PITCH, 0)], (3.3, 4.7752)),
    ):
        tf = next(tf for k, _, _, tf, _ in items if k == key)
        for x, y in positions:
            pt = tf @ np.array([u * IN + x, v * IN + y, 0, 1])
            stack = [(key, sizes[0]), (fitting, sizes[1])]
            if fitting == "Orion BMS bay":
                stack.append(("orion_spacer", 4.5))
            zjoint(fitting + " to tray", pt[:2], stack)
    for y in (-22, 22):
        zjoint(
            "UWB foot to bridge",
            b.xy(SENSOR_R * IN, SENSOR_T * IN + y, 240),
            [("short_saddle", 3.4), ("uwb_stand", 3.4)],
        )
    zjoint(
        "GNSS stack",
        b.xy(SENSOR_R * IN, SENSOR_T * IN, 0),
        [("saddle", 6.8), ("disc_spacer", 7.0), ("gnss_disc", 5.1)],
    )
    return counts


def engineering_checks(sh, items, solids, ledger):
    """Screen a stationary fixed-arm case with an explicit base mass range and support-edge reserve."""
    from math import radians, tan

    aluminium = sum(p["mass_g"] * p["qty"] for p in solids.values() if p["source"] == "machine") / 1000
    c10 = solids["C10"]
    # A prototype acceptance range for twelve posts, including unspecified alloy and drill details.
    # Keep the low restoring case near the earlier through-bore estimate and use a heavier lot for tilt.
    post_mass = {"low": 0.360, "kg": c10["mass_g"] * c10["qty"] / 1000, "high": 0.420}
    assert post_mass["low"] < post_mass["kg"] < post_mass["high"]
    printed_solid = sum(solids[code]["mass_g"] for code in PRINT_TRAYS) / 1000
    rows = [r for r in ledger if r["key"].startswith("a2_") or r["key"] in ("parking", "foot_fix")]
    # The old foot-fixing allowance includes the four contactor spacers, now individually modeled.
    spacer_old = 4 * g.DENSITY * b.volume(g.spacer(9, 4.5, 16))
    base_without_trays = {
        k: aluminium + post_mass[k] + sum(r[k] for r in rows) - spacer_old for k in ("low", "kg", "high")
    }
    orion_spacers = 2 * b.volume(sh["orion_spacer"]) * 0.0000027
    for key in ("kg", "high"):
        base_without_trays[key] += orion_spacers
    # No credit for either tray in the adverse restoring bound. The solid PETG ceiling bounds tilt.
    base = {k: value + (0 if k == "low" else printed_solid) for k, value in base_without_trays.items()}
    edge = hypot(PAD_R, FOOT_T) * IN / 2000 - 0.005
    near = b.arm_mass_bounds()[:3]
    distal = 4.8 - sum(link["mass_kg"] for link in near)
    other = sum(link["mass_kg"] * (edge - link["radius_m"]) for link in near)
    overturn = 9.81 * (distal * (0.70 - edge) + 3 * (0.68 - edge))
    restore = 9.81 * (base["low"] * (edge - 0.020) + other)
    min_mass = (1.5 * overturn / 9.81 - other) / (edge - 0.020)
    # All base equipment is below 0.34 m. 1.15 m bounds the parked arm/tool height for a tilt sensitivity.
    tilt = 9.81 * (base["high"] * 0.34 + (4.8 + 3) * 1.15) * tan(radians(0.2))
    # Full rotational wheel envelope is separated from the hanger by a fixed axial gap.
    s, h = [
        next(sh[k].Moved(b.loc(tf)) for k, n, c, tf, grp in items if k == key and grp == "Drive 1")
        for key in ("wheel", "hanger")
    ]
    wheel_x = b.bounds(s)[:, 0]
    axial = wheel_x[0] - b.bounds(h)[1, 0]
    output_face = MOTOR_FACE * IN + 6.5
    wheel_load_offsets = [float(wheel_x.mean() - output_face), float(wheel_x[1] - output_face)]
    if axial < IN / 8:
        raise ValueError(f"Wheel to hanger axial clearance {axial} mm")
    # A moving pad and stud share a Z translation. Check both travel limits against the tapped zone.
    tap_bottom = (DECK_TOP - 3.875) * IN
    stud_z = b.bounds(sh["stud"])[:, 2]
    pad_z = b.bounds(sh["park_pad"])[:, 2]
    for floor in (-1 / 8 * IN, 3 / 8 * IN):
        overlap = min(tap_bottom + IN, stud_z[1] + floor) - max(tap_bottom, stud_z[0] + floor)
        if overlap < IN - 0.01 or pad_z[1] + floor >= tap_bottom:
            raise ValueError(
                "Foot adjustment exceeds available thread engagement or pad-to-holder clearance."
            )
    # A 3/4 in outside diameter socket below each C15 root. Other through holes use their own access check.
    for a in b.ANGLES:
        for x in FOOT_BOLTS:
            for t in FOOT_ROOT:
                xc, yc = b.xy((FOOT_R + x) * IN, t * IN, a)
                socket = b.cyl(xc, yc, (DECK_BOTTOM - 1) * IN, 0.75 * IN, IN - 0.05)
                for k, n, c, tf, grp in items:
                    if k not in ("hanger", "rib", "motor", "wheel"):
                        continue
                    shape = sh[k].Moved(b.loc(tf))
                    bb = b.bounds(shape)
                    if (
                        bb[0, 0] > xc + 0.375 * IN
                        or bb[1, 0] < xc - 0.375 * IN
                        or bb[0, 1] > yc + 0.375 * IN
                        or bb[1, 1] < yc - 0.375 * IN
                    ):
                        continue
                    if b.volume(b.BRepAlgoAPI_Common(socket, shape).Shape()) > 0.05:
                        raise ValueError(f"Foot bolt access blocked by {n}")
    return dict(
        purchased_orion_spacers_kg=orion_spacers,
        purchased_c10_lot_kg=post_mass,
        fabricated_al_kg=aluminium,
        printed_solid_kg=printed_solid,
        base_without_prints_kg=base_without_trays,
        base_kg=base,
        parked_edge_m=edge,
        restoring_Nm=restore,
        overturning_level_Nm=overturn,
        overturning_adverse_Nm=overturn + 8 + tilt,
        adverse_minimum_base_kg=(1.5 * (overturn + 8 + tilt) / 9.81 - other) / (edge - 0.020),
        static_min_base_kg=min_mass,
        level_static_ratio=restore / overturn,
        tilt_and_8Nm_ratio=restore / (overturn + 8 + tilt),
        wheel_hanger_gap_mm=axial,
        wheel_center_and_outer_offsets_mm=wheel_load_offsets,
        foot_socket_diameter_in=0.75,
        retracted_pad_clearance_in=3 / 8,
        foot_engagement_in=1,
        arm_mass_kg=4.8,
    )
