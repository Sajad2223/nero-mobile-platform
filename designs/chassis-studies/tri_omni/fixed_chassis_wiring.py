"""Wiring provisions on the fixed Q2B deck. XY is in inches from the pedestal center."""

# A saddle can swivel about its screw. The heading describes the intended cable direction.
SADDLES = {
    "P1": (-7.0, -5.5, 15),
    "P2": (-3.75, -5.25, 0),
    "P3": (0.0, -5.25, 0),
    "P4": (3.75, -5.25, 0),
    "P5": (7.5, -5, 15),
    "P6": (6.25, 0.25, 90),
    "P7": (5.5, 4.75, 160),
    "P8": (1.25, 5.25, 180),
    "P9": (-3.25, 5.25, 180),
    "P10": (-7.75, 5.25, 180),
    "S1": (-7.75, -3.75, 0),
    "S2": (-3.75, -3.875, 0),
    "S3": (0, -3.875, 0),
    "S4": (3.75, -3.875, 0),
    "S5": (6.875, -3.5, 10),
    "S6": (-8.5, 4, 0),
    "S7": (-4.0, 3.75, 0),
    "S8": (0, 4, 0),
    "S9": (3.75, 3.5, 0),
    "U1": (10.5, -2.75, 55),
    "U2": (-7.5, 7.5, 45),
    "U3": (-8.5, -9, -90),
}
DROPS = {"D1": (9.5, -4), "D2": (-8.5, 6.5), "D3": (-8.25, -7.25)}
ROUTES = {
    "Power south": ("P1", "P2", "P3", "P4", "P5"),
    "Power north": ("P7", "P8", "P9", "P10"),
    "Power feed north": ("P6", (5.75, 2.25), "P7"),
    "Power to drive 1": ("P5", "D1"),
    "Power to drive 2": ("P10", (-8.5, 5.25), "D2"),
    "Power to drive 3": ("P1", "D3"),
    "Signal south": ("S1", "S2", (-1.875, -4), "S3", (2.875, -4), "S4", "S5"),
    "Signal to drive 1": ("S5", "D1"),
    "Signal to drive 2": ("S6", "D2"),
    "Signal to drive 3": ("S1", "D3"),
    "Signal north": ("S6", "S7", (-2.125, 4), "S8", (3.25, 4), "S9"),
}
SADDLE_SKU = "TM2S8-C0"
BUSHING_SKU = "3108"
SADDLE_LAYER = "TAP_8_32_WIRE"
DROP_LAYER = "THRU_1IN_WIRE_BUSH"
WIRE_GROUP = "Wire management"
INCH = 25.4
# Finished bundle envelopes, including any wrap, used for routing checks.
POWER_OD = 5 / 8
SIGNAL_OD = 1 / 2
BUSHING_ID = 19.4 / INCH
SADDLE_TOP_Z = 7.0 / INCH


def route_xy(route):
    return [SADDLES[p][:2] if p in SADDLES else DROPS[p] if isinstance(p, str) else p for p in route]


DRIVE_OD = 9 / 16
LOCAL_ROUTES = {f"Under drive {i}": (f"D{i}", f"U{i}") for i in range(1, 4)}
WIRE_SET = "Wiring - saddles and drive bushings"
SADDLE_NAME = "Panduit TM2S8-C0 saddle"
BUSH_NAME = "Heyco 3108 snap bushing"


def build_hardware(sh, top, bottom):
    """Simplified vendor envelopes. Locations share the deck machining coordinates."""
    import numpy as np
    import design as b

    saddle = b.box(-8, -5.4, 0, 16, 10.8, 7)
    saddle = b.cut(saddle, b.cyl(0, 0, -0.1, 4.6, 7.2))
    saddle = b.cut(saddle, b.cyl(0, 0, 2.5, 8.45, 4.6))
    sh["harness_saddle"] = saddle
    shell = b.join(b.cyl(0, 0, -12.8, 25.3, 12.8), b.cyl(0, 0, 0, 28.6, 1.5))
    sh["drive_bushing"] = b.cut(shell, b.cyl(0, 0, -12.9, 19.4, 14.5))
    items = []
    for name, (x, y, heading) in SADDLES.items():
        under = name.startswith("U")
        pose = b.xyz(x * INCH, y * INCH, (bottom if under else top) * INCH) @ b.radial_frame(heading)
        if under:
            pose = pose @ np.diag([1.0, -1.0, -1.0, 1.0])
        items.append(("harness_saddle", f"{SADDLE_NAME} - {name}", "motor", pose, WIRE_GROUP))
    for name, (x, y) in DROPS.items():
        items.append(
            (
                "drive_bushing",
                f"{BUSH_NAME} - {name}",
                "lens",
                b.xyz(x * INCH, y * INCH, top * INCH),
                WIRE_GROUP,
            )
        )
    return items


def routing_dxf(path, deck):
    """Side-separated, non-CAM wiring overlay in the deck's top-view inch datum."""
    import ezdxf

    doc = ezdxf.new("R2010")
    doc.units = 1
    doc.header["$MEASUREMENT"] = 0
    space = doc.modelspace()
    space.block_record.dxf.units = 1
    for layer, color in (
        ("Deck_reference", 8),
        ("Top_power", 30),
        ("Top_signal", 4),
        ("Under_drive", 3),
        ("Anchors", 7),
        ("Bushings", 5),
        ("Labels", 7),
    ):
        doc.layers.new(layer, dxfattribs={"color": color})
    space.add_lwpolyline(deck.outline, close=True, dxfattribs={"layer": "Deck_reference"})
    for name, seq in {**ROUTES, **LOCAL_ROUTES}.items():
        layer = (
            "Under_drive"
            if name.startswith("Under")
            else "Top_power"
            if name.startswith("Power")
            else "Top_signal"
        )
        space.add_lwpolyline(route_xy(seq), dxfattribs={"layer": layer})
    for key, coords in {**SADDLES, **DROPS}.items():
        x, y = coords[:2]
        drop = key in DROPS
        space.add_circle(
            (x, y), 0.5 if drop else 0.16, dxfattribs={"layer": "Bushings" if drop else "Anchors"}
        )
        space.add_text(key, height=0.22, dxfattribs={"layer": "Labels"}).set_placement((x + 0.17, y + 0.18))
    space.add_text(
        "INSTALLATION REFERENCE - TOP VIEW, INCHES - NOT FOR CNC", height=0.32, dxfattribs={"layer": "Labels"}
    ).set_placement((-9.5, -14.6))
    doc.set_modelspace_vport(height=34, center=(1.75, 0))
    doc.saveas(path)


def check_routes(parts, pocket_loops, top, bottom):
    """Check reserved corridors against installed STEP envelopes and battery withdrawal."""
    import numpy as np
    from shapely import affinity
    from shapely.geometry import LineString, MultiPoint, Point, Polygon
    from shapely.ops import unary_union
    import design as b

    mounts = {
        name.rsplit(" - ", 1)[-1]: (name, shape, bbox)
        for group, name, shape, bbox in parts
        if group == WIRE_GROUP
    }
    assert set(mounts) == set(SADDLES) | set(DROPS)
    stations = {**SADDLES, **DROPS}
    for key, (_, shape, bbox) in mounts.items():
        np.testing.assert_allclose(bbox.mean(axis=0)[:2] / INCH, stations[key][:2], atol=0.0001)
        seat = bbox[1, 2] if key.startswith("U") else bbox[0, 2] if key in SADDLES else bbox[1, 2] - 1.5
        assert abs(seat / INCH - (bottom if key.startswith("U") else top)) < 0.0001
    deck = next(s for _, n, s, _ in parts if n.startswith("C01 "))
    cylinders = []
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder

    for face in b.parts_of(deck, b.TopAbs_FACE):
        adapt = BRepAdaptor_Surface(b.TopoDS.Face_s(face))
        if adapt.GetType() == GeomAbs_Cylinder:
            cyl = adapt.Cylinder()
            x, y, _ = cyl.Location().Coord()
            cylinders.append(
                (x / INCH, y / INCH, cyl.Radius() * 2 / INCH, np.ptp(b.bounds(face), axis=0)[2] / INCH)
            )
    for key, coords in stations.items():
        d, depth = (1, 3 / 16) if key in DROPS else (0.136, 0.5)
        assert any(
            max(abs(a - bb) for a, bb in zip((x, y, diam, h), (*coords[:2], d, depth))) < 0.0001
            for x, y, diam, h in cylinders
        ), (key, "bore and panel thickness")
    pockets = unary_union([Polygon(loop) for loop in pocket_loops])
    land = {key: pockets.boundary.distance(Point(xy)) - 0.5 for key, xy in DROPS.items()}
    assert min(land.values()) > 0.30 and all(pockets.contains(Point(xy)) for xy in DROPS.values())
    # For every installed component, project the convex hull of triangles crossing the
    # occupied Z band. The battery hull includes the entire 16 1/2 inch release stroke.
    upper, lower = [], []
    for group, name, shape, bbox in parts:
        if name.startswith("C01 ") or group in (WIRE_GROUP, "Owned arm / reference"):
            continue
        for points, lo, hi in (
            (upper, top + SADDLE_TOP_Z, top + SADDLE_TOP_Z + POWER_OD),
            (lower, bottom - SADDLE_TOP_Z - DRIVE_OD, bottom - SADDLE_TOP_Z),
        ):
            if bbox[1, 2] / INCH <= lo or bbox[0, 2] / INCH >= hi:
                continue
            mesh = b.triangle_mesh(shape) / INCH
            hit = (mesh[:, :, 2].min(axis=1) < hi) & (mesh[:, :, 2].max(axis=1) > lo)
            if not np.any(hit):
                continue
            poly = MultiPoint(np.unique(mesh[hit, :, :2].reshape(-1, 2).round(5), axis=0)).convex_hull
            if group == "Batteries":
                poly = poly.union(affinity.translate(poly, xoff=-16.5)).convex_hull
            points.append((poly, name))
    gaps = {}
    heat = []
    for name, seq in {**ROUTES, **LOCAL_ROUTES}.items():
        line = LineString(route_xy(seq))
        under = name.startswith("Under")
        radius = (DRIVE_OD if under else POWER_OD if name.startswith("Power") else SIGNAL_OD) / 2
        env = lower if under else upper
        gap, near = min((line.distance(poly) - radius, n) for poly, n in env)
        assert gap > 0.02, (name, gap, near)
        gaps[name] = {"clearance_in": round(gap, 4), "nearest": near}
        if not under:
            heat.extend(line.distance(poly) - radius for poly, n in env if n.startswith("Brake resistor"))
    from math import cos, sin, radians

    sockets = [Point(b.xy(r, t, a)) for r in (11.375, 12.625) for t in (2.75, 3.5) for a in (0, 120, 240)]
    foot_gap = min(
        LineString(route_xy(seq)).distance(p) - (DRIVE_OD + 0.75) / 2
        for seq in LOCAL_ROUTES.values()
        for p in sockets
    )
    assert foot_gap > 0.10, foot_gap
    wheel_gap = {}
    for i, degrees in enumerate((0, 120, 240), 1):
        wheel = next(s for g, n, s, _ in parts if g == f"Drive {i}" and n.startswith("Nexus 14125"))
        axis = np.array([cos(radians(degrees)), sin(radians(degrees))])
        inboard = float(np.min(b.triangle_mesh(wheel)[:, :, :2].reshape(-1, 2) @ axis)) / INCH
        outboard = max(np.dot(pt, axis) for pt in route_xy(LOCAL_ROUTES[f"Under drive {i}"])) + DRIVE_OD / 2
        wheel_gap[f"Drive {i}"] = inboard - outboard
    assert min(wheel_gap.values()) > 1, wheel_gap
    mains = [
        LineString(route_xy(seq))
        for name, seq in ROUTES.items()
        if name in ("Power south", "Power north", "Power feed north")
    ]
    data = [
        LineString(route_xy(seq)) for name, seq in ROUTES.items() if name in ("Signal south", "Signal north")
    ]
    lane_gap = min(a.distance(c) for a in mains for c in data) - (POWER_OD + SIGNAL_OD) / 2
    assert lane_gap > 0.4
    return {
        "saddles": len(SADDLES),
        "bushings": len(DROPS),
        "saddles_underneath": 3,
        "rim_to_pocket_wall_in": land,
        "through_panel_in": 3 / 16,
        "saddle_land_in": 1 / 2,
        "drive_bundle_radial_gap_mm": (BUSHING_ID - DRIVE_OD) * INCH / 2,
        "main_power_signal_jacket_gap_in": lane_gap,
        "corridor_results": gaps,
        "min_brake_resistor_jacket_gap_in": min(heat),
        "under_bundle_to_foot_socket_in": foot_gap,
        "under_bundle_axial_gap_to_rotating_wheels_in": wheel_gap,
        "scope": "Corridors and hardware only. Connector tails, bend radii, temperature, service loops and moving joints require the installed harness.",
    }
