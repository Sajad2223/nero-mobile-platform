"""Audit installed Q2B fasteners, webbing and representative arm poses in the exported inch STEP."""

import json
import math
import sys
from hashlib import sha256
from xml.etree import ElementTree
from zipfile import ZipFile

import numpy as np
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCone
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TDF import TDF_Label, TDF_LabelSequence
from OCP.XCAFDoc import XCAFDoc_ShapeTool

import design as b
import greenhouse as g
from fixed_chassis_packet import C10_MPN, C10_TAP_DEPTH_IN, OUT, PACK, STEP, TRAY_STLS, WORK

IN = 25.4
T = XCAFDoc_ShapeTool


def installed_parts(path):
    """Read named, placed occurrences from the actual exchange assembly."""
    doc = b.TDocStd_Document(b.TCollection_ExtendedString("XCAF"))
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    assert reader.ReadFile(str(path)) == b.IFSelect_RetDone and reader.Transfer(doc)
    tree = b.XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    roots = TDF_LabelSequence()
    tree.GetFreeShapes(roots)
    assert roots.Length() == 1

    def references(parent):
        children = TDF_LabelSequence()
        assert T.GetComponents_s(parent, children, False)
        for i in range(1, children.Length() + 1):
            child = children.Value(i)
            definition = TDF_Label()
            assert T.GetReferredShape_s(child, definition)
            attr = b.TDataStd_Name()
            assert child.FindAttribute(b.TDataStd_Name.GetID_s(), attr)
            yield attr.Get().ToExtString(), child, definition

    parts = []
    for group, group_instance, definition in references(roots.Value(1)):
        for name, instance, _ in references(definition):
            shape = T.GetShape_s(instance).Moved(T.GetLocation_s(group_instance))
            parts.append((group, name, shape, b.bounds(shape)))
    return parts


def intersections(shape, parts):
    bounds = b.bounds(shape)
    results = []
    for _, name, other, box in parts:
        if np.min(np.minimum(bounds[1], box[1]) - np.maximum(bounds[0], box[0])) > 0.002:
            volume = b.volume(b.BRepAlgoAPI_Common(shape, other).Shape())
            if volume > 0.07:
                results.append((name, round(volume, 2)))
    return results


def installed_hardware(parts):
    """Screen the full, rated-size head envelopes before installing overlying hardware."""
    solids = [p for p in parts if not p[0].startswith("Owned arm")]
    deck = next(p[3] for p in solids if p[1].startswith("C01 "))
    z = deck[1, 2]
    counts = {}

    def clear(label, probe, among=solids):
        hits = intersections(probe, among)
        if hits:
            raise ValueError(f"{label}: {hits}")
        counts[label] = counts.get(label, 0) + 1

    def flush(x, y, top, radius, minor, angle):
        h = (radius - minor) / math.tan(math.radians(angle / 2))
        axis = b.gp_Ax2(b.gp_Pnt(x, y, top - h), b.gp_Dir(0, 0, 1))
        return BRepPrimAPI_MakeCone(axis, minor, radius, h).Shape()

    switch_xy = b.xy(10 * IN, 3.25 * IN, 240)
    deck_body = next(p[2] for p in solids if p[1].startswith("C01 "))
    wall_gauge = b.cyl(switch_xy[0] + 16, switch_xy[1], z - IN / 2, 2, IN / 2)
    panel_thickness = b.volume(b.BRepAlgoAPI_Common(wall_gauge, deck_body).Shape()) / math.pi
    assert abs(panel_thickness - IN / 8) < 0.0001
    rear = b.box(-21.5, -15, -43 - IN / 8, 43, 30, 43).Moved(
        b.loc(b.radial_frame(240, 10 * IN, 3.25 * IN, z))
    )
    clear("E-stop rear contact block", rear, [p for p in solids if p[1] != "Latching emergency stop"])
    for a in (0, 120, 240):
        for rs, ts, h, label in [
            ((12, 13), (-1.5, 1.5), z, "82 degree C04/C06 heads"),
            ((6, 8.75, 10.75), (-1.875, 1.875), z, "82 degree C04/C06 heads"),
            ((11.375, 12.625), (2.75, 3.5), z + 0.5 * IN, "82 degree C15 root heads"),
        ]:
            for r in rs:
                for t in ts:
                    x, y = b.xy(r * IN, t * IN, a)
                    clear(label, flush(x, y, h, 17 / 64 * IN, 17 / 128 * IN, 82))
                    if label == "82 degree C15 root heads":
                        clear("C15 underside socket", b.cyl(x, y, z - 1.5 * IN, 0.75 * IN, IN - 0.05))
        for r in (14.875, 16.125):
            x, y = b.xy(r * IN, 6 * IN, a)
            top = z + 0.5 * IN
            clear(
                "C16 head and washer",
                b.join(b.cyl(x, y, top, 12.7, 1.6), b.cyl(x, y, top + 1.6, 9.525, 6.35)),
            )
        for t in (-40, 40):
            x, y = b.xy(12.75 * IN, -0.75 * IN + t, a)
            clear("bridge M4 socket head", b.cyl(x, y, z + 6, 7, 4))
            # Remove each top instrument first. Probe the printed bridge and its supporting deck.
            clear(
                "bridge 8 mm straight tool",
                b.cyl(x, y, z + 10, 8, 75),
                [part for part in solids if part[1].startswith(("Sensor bridge", "C01 "))],
            )
    for x, y, elev in ((9.875, -1.625, 0), (9.625, 2, 0.625)):
        for dx in (-30, 30):
            for dy in (-24, 24):
                clear(
                    "90 degree C18 carrier heads",
                    flush(x * IN + dx, y * IN + dy, z + (elev + 3 / 16) * IN, 4, 2.25, 90),
                )
    top = z + 0.25 * IN
    for side in (-1, 1):
        for offset in (-1.25, 1.25):
            clear(
                "C17 screw head and washer",
                b.cyl((-1.25 + side * 3.75) * IN, offset * IN, top + IN / 16, 9.5, 4.5),
            )
        clear("C11 retainer head and washer", b.cyl(-5 * IN, side * 1.875 * IN, top, 11.1, 5))
    pack_top = max(p[3][1, 2] for p in solids if p[1].startswith("Zeee pack"))
    arm_floor = next(p[3][0, 2] for p in solids if p[1].startswith("C02 "))
    loops = []
    for x in (-1.25 - 1.625, -1.25 + 2.125):
        x = x * IN - 10
        for s in (-1, 1):
            y1, y2 = sorted((s * 0.9, s * 2.125 * IN))
            t = 1.25
            bottom = z + 0.45
            sections = [
                b.box(x, y1 - t / 2, bottom, 20, y2 - y1 + t, t),
                b.box(x, y1 - t / 2, pack_top, 20, y2 - y1 + t, t),
                *(b.box(x, y - t / 2, bottom, 20, t, pack_top - bottom + t) for y in (y1, y2)),
            ]
            loop = b.compound(sections)
            clear("20 mm webbing loops", loop)
            # Two different straps may share a central slot, but may not cut into one another.
            if any(b.volume(b.BRepAlgoAPI_Common(loop, prior).Shape()) > 0.05 for prior in loops):
                raise ValueError("Straps intersect in the center slot")
            loops.append(loop)
    # Nominal low-profile M5 heads below the arm plate. Check the removal path of their full Z envelopes.
    low_head = 3.2
    for x in (-35, 35):
        for y in (-35, 35):
            head = b.cyl(x, y, arm_floor - low_head, 10, low_head)
            clear("M5 arm head allowance", head)
            assert all(b.volume(b.BRepAlgoAPI_Common(head, v).Shape()) < 0.06 for v in loops)
    return {
        "passed": counts,
        "pack_to_plate_mm": arm_floor - pack_top,
        "emergency_stop_panel_mm": panel_thickness,
        "minimum_vertical_allowance_with_web_and_arm_head_mm": arm_floor - pack_top - 1.25 - low_head,
    }


def purchased_posts(parts):
    """Probe both blind ends and both mounting stacks on each installed RAF standoff."""
    deck = next(p for p in parts if p[1].startswith("C01 "))
    posts = [p for p in parts if p[1].startswith("C10 ")]
    assert len(posts) == 12 and all(C10_MPN in p[1] for p in posts)
    counts = {}
    positions = []
    rib_obstructions = []
    depth = C10_TAP_DEPTH_IN * IN
    for group, code, skin in (
        ("Compute", "C07", 1 / 8),
        ("Arm power", "C08", 3 / 16),
        ("Modules", "C09", 1 / 8),
    ):
        tray = next(p for p in parts if p[0] == group and p[1].startswith(code + " "))
        supports = [p for p in posts if p[1].partition(" - ")[2].startswith(group + " ")]
        assert len(supports) == 4
        for _, name, post, box in supports:
            x, y = box.mean(axis=0)[:2]
            positions.append((x, y))
            bottom, top = box[:, 2]
            assert np.allclose(np.ptp(box, axis=0), [0.5 * IN, 0.5 * IN, 3.75 * IN], atol=0.001)
            assert abs(bottom - deck[3][1, 2]) < 0.001 and abs(top + skin * IN - tray[3][1, 2]) < 0.001
            core = b.BRepAlgoAPI_Common(b.cyl(x, y, bottom, 2.5, top - bottom), post).Shape()
            assert np.allclose(b.bounds(core)[:, 2], [bottom + depth, top - depth], atol=0.001), name
            # Full annular bearing immediately inside the deck and tray, outside the clearance hole.
            for support, z in ((deck, bottom - 0.15), (tray, top + 0.02)):
                seat = b.cut(b.cyl(x, y, z, 12.65, 0.1), b.cyl(x, y, z - 0.1, 4.5, 0.3))
                assert abs(b.volume(b.BRepAlgoAPI_Common(seat, support[2]).Shape()) - b.volume(seat)) < 0.001
            for piece, z, thick in ((deck, deck[3][0, 2], 0.5), (tray, top, skin)):
                shank = b.cyl(x, y, z, 0.164 * IN, thick * IN)
                assert not intersections(shank, [piece]), (name, "screw clearance")
            # Upper socket head and 1/32 to 1/16 in thick washer. Lower screw has an 82-degree flat head.
            face = tray[3][1, 2]
            washer = b.cyl(x, y, face, 7 / 16 * IN, IN / 16)
            head = b.cyl(x, y, face + IN / 32, 8.0, 4.3 + IN / 32)
            assert not intersections(b.join(washer, head), parts), (name, "upper head")
            face = deck[3][0, 2]
            r_head, r_shank = 0.359 * IN / 2, 0.164 * IN / 2
            cone_h = (r_head - r_shank) / math.tan(math.radians(41))
            axis = b.gp_Ax2(b.gp_Pnt(x, y, face), b.gp_Dir(0, 0, 1))
            flush_head = BRepPrimAPI_MakeCone(axis, r_head, r_shank, cone_h).Shape()
            assert not intersections(flush_head, parts), (name, "underside flat head")
            driver = b.cyl(x, y, face - IN, IN / 8, IN)
            hits = intersections(driver, parts)
            assert all(item.startswith("C06 ") for item, _ in hits), (name, hits)
            if hits:
                rib_obstructions.append(name)
        # #8 flat heads measure 0.311–0.359 in across. A smaller head sits deeper in the fixed seat.
        recess_max = (23 / 64 - 0.311) / (2 * math.tan(math.radians(41)))
        penetration = [
            3 / 4 - 1 / 2,
            3 / 4 - 1 / 2 + recess_max,
            1 / 2 - skin - 1 / 32,
            1 / 2 - skin - 1 / 16,
        ]
        assert min(penetration) >= 1 / 4 and max(penetration) <= C10_TAP_DEPTH_IN - 3 / 32
        counts[code] = {"posts": len(supports), "penetration_range_in": [min(penetration), max(penetration)]}
    assert np.allclose(np.mean(positions, axis=0), [0, 0], atol=0.001)
    return {
        "part_number": C10_MPN,
        "trays": counts,
        "verified_blind_ends": 24,
        "verified_flush_lower_heads": 12,
        "lower_driver_paths_requiring_rib_removal": rib_obstructions,
        "catalog_thread_depth_in": C10_TAP_DEPTH_IN,
        "minimum_nominal_bottom_clearance_in": 3 / 32,
    }


def printed_trays(parts):
    """Independently check oriented STL shells, installed support planes and fastener access in the STEP."""
    from fixed_chassis_imperial import inches_profiles, shelf_frame

    profiles = inches_profiles()
    scene = [p for p in parts if not p[0].startswith("Owned arm")]
    stats = {}
    previous = OUT / "Fixed_Chassis_Q2A_Imperial_Shop_Quote.zip"
    with ZipFile(previous) as ref:
        prior = json.loads(ref.read("08_Connection_audit.json"))["cad_checks"]
        for code, group, angle in (("C07", "Compute", 180), ("C09", "Modules", -60)):
            tray = next(p[2] for p in scene if p[0] == group and p[1].startswith(code + " "))
            posts = [
                p
                for p in scene
                if p[1].startswith("C10 ") and p[1].partition(" - ")[2].startswith(group + " ")
            ]
            assert len(posts) == 4
            seat_z = posts[0][3][1, 2]
            upper_z = b.bounds(tray)[1, 2]
            assert abs(upper_z - seat_z - IN / 8) < 1e-4
            assert abs(seat_z - b.bounds(tray)[0, 2] - 3 / 8 * IN) < 1e-4
            for _, _, post, bounds in posts:
                x, y = bounds.mean(axis=0)[:2]
                assert np.allclose(np.ptp(bounds, axis=0), [12.7, 12.7, 95.25], atol=0.001)
                # Measure an actual area of material bearing on each post and the open annulus under it.
                seat = b.cut(b.cyl(x, y, seat_z + 0.01, 12.65, 0.2), b.cyl(x, y, seat_z, 4.50, 0.3))
                assert abs(b.volume(b.BRepAlgoAPI_Common(seat, tray).Shape()) - b.volume(seat)) < 0.001
                passage = b.cyl(x, y, seat_z - 9.53, 15.875 - 0.01, 9.52)
                assert b.volume(b.BRepAlgoAPI_Common(passage, tray).Shape()) < 0.001
                screw = b.join(b.cyl(x, y, upper_z, 7 / 16 * IN, 1), b.cyl(x, y, upper_z + 1, 8, 4.3))
                assert not intersections(screw, scene), (code, x, y, "post head")
            for x, y, _, layer in profiles[code].holes:
                if layer == "CLR_8":
                    continue
                xy = (shelf_frame(angle) @ np.array([x * IN, y * IN, 0, 1]))[:2]
                room = 10 if layer == "AUX_M4_LONG" else 3 / 8 * IN
                probe = b.cyl(*xy, seat_z - 9.53, room - 0.01, 9.52)
                assert not intersections(probe, scene), (code, layer, "rear hardware access")
            model = b.read_step(next((PACK / "04_Print_mm").glob(code + "_*.step")))
            raw = (OUT / TRAY_STLS[code]).read_bytes()
            mesh = np.frombuffer(raw, dtype=b.MESH_DTYPE, offset=84)["tri"].astype(float)
            assert len(raw) == 84 + 50 * len(mesh) and len(mesh) == int.from_bytes(raw[80:84], "little")
            assert np.allclose(np.ptp(mesh.reshape(-1, 3), axis=0), [247.65, 127, 12.7], atol=0.004)
            assert abs(mesh[:, :, 2].min()) < 0.001
            # Rays in printable coordinates independently check the handedness and height of every hole.
            a = mesh[:, 0]
            u, v = mesh[:, 1] - a, mesh[:, 2] - a
            den = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
            usable = abs(den) > 1e-8

            def heights(x, y):
                dx, dy = x - a[usable, 0], y - a[usable, 1]
                s = (dx * v[usable, 1] - dy * v[usable, 0]) / den[usable]
                t = (u[usable, 0] * dy - u[usable, 1] * dx) / den[usable]
                hit = (s >= 0) & (t >= 0) & (s + t <= 1)
                return np.unique(np.round((a[usable, 2] + s * u[usable, 2] + t * v[usable, 2])[hit], 4))

            for hx, hy, bore, _ in profiles[code].holes:
                assert not len(heights(hx * IN + 0.083, -hy * IN + 0.049))
                rim = heights((hx + bore / 2) * IN + 0.48, -hy * IN + 0.083)
                assert len(rim) == 2 and np.allclose(rim, [0, IN / 8], atol=0.01), (code, hx, hy, rim)
            verts, ix = np.unique(np.round(mesh.reshape(-1, 3), 4), axis=0, return_inverse=True)
            faces = ix.reshape(-1, 3)
            edges = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
            undirected, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
            assert np.all(counts == 2) and len(np.unique(edges, axis=0)) == len(edges)
            adjacent = [[] for _ in verts]
            for start, end in undirected:
                adjacent[start].append(end)
                adjacent[end].append(start)
            seen = {0}
            frontier = [0]
            while frontier:
                for neighbor in adjacent[frontier.pop()]:
                    if neighbor not in seen:
                        seen.add(neighbor)
                        frontier.append(neighbor)
            assert len(seen) == len(verts)
            normal = np.cross(mesh[:, 1] - mesh[:, 0], mesh[:, 2] - mesh[:, 0])
            assert np.min(np.linalg.norm(normal, axis=1)) > 1e-7
            poly_volume = float(np.einsum("ij,ij->", mesh[:, 0], normal)) / 6
            assert abs(poly_volume / b.volume(model) - 1) < 0.001
            # Place the exchange part at its installed datum and compare the entire solid.
            tf = b.xyz(z=seat_z) @ shelf_frame(angle)
            agreed = b.volume(b.BRepAlgoAPI_Common(model.Moved(b.loc(tf)), tray).Shape())
            assert abs(agreed - b.volume(model)) < 0.05
            old_name = next(n for n in ref.namelist() if n.startswith("02_Machined_parts/" + code + "_"))
            old_path = WORK / ("previous_" + code + ".step")
            old_path.write_bytes(ref.read(old_name))
            centers = []
            for shape in (b.read_step(old_path), model):
                gp = b.GProp_GProps()
                b.BRepGProp.VolumeProperties_s(shape, gp)
                centers.append((tf @ np.array([*gp.CentreOfMass().Coord(), 1]))[:3].tolist())
            stats[code] = dict(
                sha256=sha256(raw).hexdigest(),
                triangles=len(mesh),
                closed_shells=1,
                stl_volume_mm3=poly_volume,
                step_volume_mm3=b.volume(model),
                matched_posts=len(posts),
                upper_equipment_face_mm=upper_z,
                radial_post_gap_mm=(15.875 - 12.7) / 2,
                verified_lower_accesses=len(profiles[code].holes) - 4,
                previous_g=prior["parts"][code]["mass_g"],
                previous_center_mm=centers[0],
                center_mm=centers[1],
            )
    return stats


def arm_poses(parts):
    """Explore specified joint-space samples. A positive result is a base collision with an arm link envelope."""
    sys.path.insert(0, str(b.ROOT))
    from UGVConcept.detailed import pose_matrix

    floor = next(p[3][1, 2] for p in parts if p[1].startswith("C02 "))
    scene = [p for p in parts if not p[0].startswith("Owned arm")]
    with np.load(g.TMP / "arm_hulls.npz") as saved:
        hulls = {key: g.hull_solid(mesh) for key, mesh in saved.items()}
    with ZipFile(b.REF / "tri_omni/nero_collision_meshes.zip") as f:
        urdf = ElementTree.fromstring(f.read("nero/urdf/nero_description.urdf"))
    joints = []
    for j in urdf.findall("joint"):
        o = j.find("origin")
        xyz = np.fromstring(o.get("xyz"), sep=" ") * 1000
        rpy = np.fromstring(o.get("rpy"), sep=" ")
        if j.get("type") == "revolute":
            assert j.find("axis").get("xyz") == "0 0 1"
        joints.append(
            (
                j.get("name"),
                j.find("parent").get("link"),
                j.find("child").get("link"),
                np.array(pose_matrix(xyz, rpy)),
            )
        )
    outcomes = []
    tag = next(p[2] for p in scene if p[1].startswith("DWM1001-DEV"))
    clearance = None
    for yaw in range(-150, 151, 30):
        for shoulder, elbow in ((0, 0), (30, 0), (60, 0), (75, 0), (90, 0), (90, -45), (90, 45), (95, 90)):
            angles = {"joint1": yaw, "joint2": shoulder, "joint4": elbow}
            transforms = {"world": b.xyz(z=floor)}
            hits = []
            for j, parent, child, joint_tf in joints:
                tf = transforms[parent] @ joint_tf @ b.radial_frame(angles.get(j, 0))
                transforms[child] = tf
                if child in hulls and child not in ("base_link", "link1"):
                    world_link = hulls[child].Moved(b.loc(tf))
                    if (yaw, shoulder, elbow, child) == (60, 90, 45, "link4"):
                        gap = BRepExtrema_DistShapeShape(world_link, tag)
                        assert gap.IsDone()
                        clearance = gap.Value()
                    for name, volume in intersections(world_link, scene):
                        hits.append((child, name, volume))
            outcomes.append({"degrees": [yaw, shoulder, elbow], "hits": hits})
    assert clearance is not None and clearance > 0
    return {
        "tested": len(outcomes),
        "clear": sum(not x["hits"] for x in outcomes),
        "colliding": [x for x in outcomes if x["hits"]],
        "clear_samples_deg": [x["degrees"] for x in outcomes if not x["hits"]],
        "axes": "J1, J2, J4. J3/J5/J6/J7 zero.",
        "link4_to_UWB_at_60_90_45_mm": clearance,
    }


def orion_mount(parts):
    """Check the inverted BMS on its aluminum carrier and estimate its change in first moment."""
    from fixed_chassis_imperial import ORION_STAND, shelf_frame

    def get(group, prefix, records=parts):
        return next(p for p in records if p[0] == group and p[1].startswith(prefix))

    def center(record):
        prop = b.GProp_GProps()
        b.BRepGProp.VolumeProperties_s(record[2], prop)
        return list(prop.CentreOfMass().Coord())

    def gap(a, c):
        check = BRepExtrema_DistShapeShape(a[2], c[2])
        assert check.IsDone()
        return check.Value()

    frame = shelf_frame(b.CASSETTES[1])
    plate = get("Arm power", "C08 ")
    bms = get("Arm power", "Orion BMS")
    spacers = [p for p in parts if p[1].startswith("Orion aluminum spacer")]
    assert len(spacers) == 2 and abs(gap(plate, bms) - ORION_STAND) < 0.001
    seat = plate[3][0, 2]
    for spacer in spacers:
        assert gap(plate, spacer) < 0.001 and gap(bms, spacer) < 0.001
        x, y = spacer[3].mean(axis=0)[:2]
        ear_bottom = seat - ORION_STAND - 3
        assert not intersections(b.cyl(x, y, ear_bottom - 4.8, 9, 4.79), parts)
        ap = b.cyl(x, y, ear_bottom - 30, 8, 25.2)
        assert not intersections(ap, [p for p in parts if p[0] == "Arm power"])
    for x in (-75, 75):
        for y in (-25, 25):
            world = (frame @ np.array([x, y, 0, 1]))[:2]
            assert not intersections(b.cyl(*world, seat - 5, 8, 4.99), parts)
    printed_gaps = {c: gap(bms, get(group, c + " ")) for group, c in (("Compute", "C07"), ("Modules", "C09"))}
    assert min(printed_gaps.values()) > 25
    prior = installed_parts(OUT / "Fixed_Chassis_Q2A_Imperial.step")
    original_bms = get("Modules", "Orion BMS", prior)
    original_power = get("Arm power", "C08 ", prior)
    return dict(
        air_gap_to_metal_plate_mm=gap(plate, bms),
        to_printed_trays_mm=printed_gaps,
        case_to_deck_mm=gap(bms, get("Structure", "C01 ")),
        spacers=2,
        usable_screw_engagement_mm=18 - 1 - 3 - ORION_STAND,
        plate_thickness_mm=plate[3][1, 2] - seat,
        previous_bms_mm=center(original_bms),
        installed_bms_mm=center(bms),
        carrier_mm=center(plate),
        previous_carrier_mm=center(original_power),
        spacer_centers_mm=[center(p) for p in spacers],
        deck_center_mm=center(get("Structure", "C01 ")),
        previous_deck_center_mm=center(get("Structure", "C01 ", prior)),
    )


def wheel_access():
    """Test a real M4 shank through both catalog webs, in the actual STEP wheel axis frame."""
    wheel = b.read_step(b.REF / "tri_omni/Nexus_14125.step")
    # The two 3 mm webs bound a drilled 16.4 mm core. End at the near mounting face.
    obstructed = 0
    for x, y in b.constellation(23.75, 6, 30):
        shank = b.cyl(x, y, -19.39, 4, 22.38)
        blocked = b.volume(b.BRepAlgoAPI_Common(shank, wheel).Shape())
        assert blocked > 30
        obstructed += 1
    return {"outboard_M4_paths_blocked": obstructed, "web_clocking_deg": 30, "wheel_web_bore_mm": 28.5}


def main():
    from fixed_chassis_imperial import DECK_BOTTOM, DECK_TOP, inches_profiles
    from fixed_chassis_wiring import check_routes

    parts = installed_parts(PACK / STEP)
    result = {
        "step_sha256": sha256((PACK / STEP).read_bytes()).hexdigest(),
        "occurrences": len(parts),
        "wiring": check_routes(parts, inches_profiles()["C01"].pockets, DECK_TOP, DECK_BOTTOM),
        "hardware": installed_hardware(parts),
        "purchased_posts": purchased_posts(parts),
        "printed_trays": printed_trays(parts),
        "orion_carrier": orion_mount(parts),
        "wheel": wheel_access(),
        "arm_samples": arm_poses(parts),
    }
    (WORK / "connection_audit.json").write_text(json.dumps(result, indent=2))
    print(
        json.dumps(
            {
                **result,
                "arm_samples": {
                    k: v
                    for k, v in result["arm_samples"].items()
                    if k not in ("colliding", "clear_samples_deg")
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
