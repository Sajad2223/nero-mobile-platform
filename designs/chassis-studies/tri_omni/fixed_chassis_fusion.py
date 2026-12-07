"""Build and check the Q2B review tools in Autodesk Fusion's embedded Python interpreter."""

from collections import Counter
from hashlib import sha256
from itertools import product
import json
from math import hypot, isclose
from zipfile import ZipFile

import adsk.core as ac
import adsk.fusion as af

from fixed_chassis_packet import C10_MPN, C10_VENDOR, OUT, PARTS, STEP, ZIP
import fixed_chassis_wiring as wire


TITLE = "NERO Q2B - Fixed Chassis"
NATIVE = OUT / "Fixed_Chassis_Q2B_Imperial.f3d"
PRINT_MATERIAL = "Bambu PETG HF (solid density only)"
PETG_TDS = "https://store.bblcdn.com/s6/default/20423d7f839c4a66b9712508549c68b4/Bambu_PETG_HF_TDS.pdf"
VIEWS = {
    "01 Assembly isometric": ((1.15, -1.65, 0.9), True),
    "02 Electronics from above": ((-0.60, -1.0, 1.55), False),
    "03 Rear service": ((-1.45, 1.10, 0.72), False),
    "04 Deck plan": ((0, 0, 1), False),
    "05 Underside and drives": ((0.65, -0.56, -1.45), False),
    "06 Side elevation": ((0, -1, 0), True),
}
PART_LABELS = {c: n.replace("_", " ") for c, _, n, _ in PARTS}
PART_LABELS["C05"] = "Wheel flange (fit reference)"
PART_LABELS["C10"] = "Cassette post"
PART_LABELS["C13"] = "GNSS spacer"
PRINTED = "3D printed - all parts"
ALUMINIUM = "Aluminium - chassis and spacers"
ALUMINIUM_WEBS = "Aluminium - chassis, spacers and wheel webs"
WEB_GROUP = "Nexus aluminum wheel webs"
WHEEL_REST = "Nexus remaining wheel hardware and rollers"
CNC = "CNC - custom machined parts"
PURCHASED = "Purchased equipment and reference geometry"
DECK_DESCRIPTION = "CNC C01. Twelve lower RAF seats, 22 full-depth #8-32 harness taps and three 1 inch passages through 3/16 inch pocket floors. See the wiring issue of the Q2B inch DXF."
CAM_POWER = "Camera - powered pan and tilt"
CAM_DIRECT = "Camera - direct mount"
CAM_CLOSE = "07 Camera station close-up"


def release():
    with ZipFile(ZIP) as archive:
        audit = json.loads(archive.read("08_Connection_audit.json"))
    step = OUT / STEP.removeprefix("01_")
    if sha256(step.read_bytes()).hexdigest() != audit["step_sha256"]:
        raise ValueError("The STEP differs from the audited Q2B release.")
    return audit


def entity_key(entity):
    occ = af.Occurrence.cast(entity)
    if occ:
        return occ.fullPathName
    return entity.assemblyContext.fullPathName + "/" + entity.name


def wheel_bodies(occ):
    return list(occ.bRepBodies) + [b for child in occ.childOccurrences for b in child.bRepBodies]


def organize_wheel_webs(design):
    """Give the wheel webs their own occurrence so native Isolate hides the other 153 solids."""
    wheels = [o for o in design.rootComponent.allOccurrences if o.component.name.startswith("Nexus 14125")]
    assert len(wheels) == 3 and all(o.component == wheels[0].component for o in wheels)
    comp = wheels[0].component
    if comp.bRepBodies.count == 0:
        assert {o.component.name: o.bRepBodies.count for o in comp.occurrences} == {
            WEB_GROUP: 2,
            WHEEL_REST: 153,
        }
        return

    def signature(w):
        result = Counter()
        for body in wheel_bodies(w):
            box = body.boundingBox
            values = (body.volume, *box.minPoint.asArray(), *box.maxPoint.asArray())
            result[tuple(round(v, 4) for v in values)] += 1
        return result

    assert all(len(wheel_bodies(w)) == 155 for w in wheels)
    before = [signature(w) for w in wheels]
    targets = {o.component.name: o for o in comp.occurrences}
    for name in (WEB_GROUP, WHEEL_REST):
        if name not in targets:
            child = comp.occurrences.addNewComponent(ac.Matrix3D.create())
            child.component.name = name
            targets[name] = child
    while comp.bRepBodies.count:
        body = comp.bRepBodies.item(comp.bRepBodies.count - 1)
        name = WEB_GROUP if abs(body.volume - 67.2099) < 0.005 else WHEEL_REST
        count = comp.bRepBodies.count
        moved = body.moveToComponent(targets[name])
        if not moved or comp.bRepBodies.count != count - 1:
            raise RuntimeError(f"Fusion could not move the wheel solid into {name}.")
    assert [signature(w) for w in wheels] == before, "A wheel solid changed position or volume."
    for w in wheels:
        assert {o.component.name: o.bRepBodies.count for o in w.childOccurrences} == {
            WEB_GROUP: 2,
            WHEEL_REST: 153,
        }


def inventory(design, audit):
    """Identify installed occurrences, including repeated copies in different assembly contexts."""
    roots = list(design.rootComponent.occurrences)
    powered = next((o for o in roots if o.component.name == CAM_POWER), None)
    direct = next((o for o in roots if o.component.name == CAM_DIRECT), None)
    leaf = [o for parent in roots if parent.component.name not in (CAM_POWER, CAM_DIRECT) for o in parent.childOccurrences]
    head = [o for stage in powered.childOccurrences for o in stage.childOccurrences] if powered else []
    leaf.extend(head)
    assert len(leaf) == audit["occurrences"]
    assert (
        sum(len(wheel_bodies(o)) for o in leaf)
        == audit["cad_checks"]["reopened_solids"]
    )
    coded = {code: [] for code in PART_LABELS}
    printed, alu, wheels, drives, electric, packs, arm, power_stack = [], [], [], [], [], [], [], []
    for occ in leaf:
        name = occ.component.name
        number = name.split(" ", 1)[0]
        group = occ.fullPathName.split("+", 1)[0].rsplit(":", 1)[0]
        if number in coded:
            coded[number].append(occ)
        is_print = number in ("C07", "C09", "CAM01", "CAM02", "CAM03") or name.startswith(
            ("Sensor bridge ", "UWB upright adapter", "ESP removable carrier")
        )
        is_al = (number in coded and not is_print) or name.startswith("Orion aluminum spacer")
        if is_print:
            printed.append(occ)
        if is_al:
            alu.append(occ)
        if name.startswith("Nexus 14125"):
            web = next(c for c in occ.childOccurrences if c.component.name == WEB_GROUP)
            assert web.bRepBodies.count == 2 and all(abs(b.volume - 67.2099) < 0.005 for b in web.bRepBodies)
            wheels.append(web)
        if name.startswith(("Nexus 14125", "AK70-10")):
            drives.append(occ)
        if group in ("Compute", "Arm power", "Modules", "Sensors", "Fixed power", CAM_POWER) and not (is_print or is_al):
            electric.append(occ)
        if group == "Arm power":
            power_stack.append(occ)
        if name.startswith("Zeee pack"):
            packs.append(occ)
        if name.startswith("NERO envelope"):
            arm.append(occ)
    for code, members in coded.items():
        spec = audit["cad_checks"]["parts"][code]
        assert len(members) == spec["qty"], (code, len(members))
        body = members[0].component.bRepBodies.item(0)
        assert members[0].component.bRepBodies.count == 1 and isclose(
            body.volume * 1000, spec["volume_mm3"], rel_tol=0.002, abs_tol=0.2
        ), code
    assert (len(alu), len(printed), len(wheels), len(packs), len(arm), len(drives), len(power_stack)) == (
        51,
        9 if powered else 7,
        3,
        2,
        8,
        6,
        5,
    )
    machined = [
        o
        for code, members in coded.items()
        if audit["cad_checks"]["parts"][code]["source"] == "machine"
        for o in members
    ]
    assert len(machined) == 37
    fabricated = {entity_key(o) for o in machined + printed}
    other = [o for o in leaf if entity_key(o) not in fabricated]
    groups = {
        ALUMINIUM: alu,
        ALUMINIUM_WEBS: alu + wheels,
        PRINTED: printed,
        "Chassis without NERO": [o for o in leaf if not o.component.name.startswith("NERO envelope")],
        "Electronics and sensors": electric,
        "Batteries - two packs": packs,
        "Drives - wheels and motors": drives,
        "Power - C08 with BMS": power_stack,
        "NERO - arm reference": arm,
        PURCHASED: other,
        CNC: machined,
        wire.WIRE_SET: [occ for occ in leaf if occ.fullPathName.split("+", 1)[0].startswith(wire.WIRE_GROUP)],
    }
    assert len(groups[wire.WIRE_SET]) == audit["wiring"]["saddles"] + audit["wiring"]["bushings"]
    groups.update({f"{code} - {PART_LABELS[code]}": members for code, members in coded.items()})
    if powered:
        assert direct and direct.childOccurrences.count == 5 and len(head) == 13
        groups[CAM_POWER] = [powered]
        groups[CAM_DIRECT] = [direct]
        for code in ("CAM01", "CAM02", "CAM03"):
            groups[code+" - camera print"] = [o for o in head if o.component.name.startswith(code+" ")]
    return leaf, groups


def add_route_sketches(design):
    """Create switchable installation guides at their routed elevations, in Fusion centimetres."""
    group = next(o.component for o in design.rootComponent.occurrences if o.component.name == wire.WIRE_GROUP)
    for family, elevation, network in (
        ("Power", 6.875 + wire.SADDLE_TOP_Z + wire.POWER_OD / 2, wire.ROUTES),
        ("Signal", 6.875 + wire.SADDLE_TOP_Z + wire.SIGNAL_OD / 2, wire.ROUTES),
        ("Under", 6.375 - wire.SADDLE_TOP_Z - wire.DRIVE_OD / 2, wire.LOCAL_ROUTES),
    ):
        title = family + " cable routes"
        sketch = group.sketches.itemByName(title)
        if not sketch:
            plane_name = family + " bundle center plane"
            plane = group.constructionPlanes.itemByName(plane_name)
            if not plane:
                config = group.constructionPlanes.createInput()
                assert config.setByOffset(group.xYConstructionPlane, ac.ValueInput.createByReal(2.54 * elevation))
                plane = group.constructionPlanes.add(config)
                plane.name = plane_name
            plane.isLightBulbOn = False
            sketch = group.sketches.add(plane)
            sketch.name = title
        expected = [(a,b) for name, route in network.items() if name.startswith(family)
                    for a,b in zip(wire.route_xy(route), wire.route_xy(route)[1:])]
        if not sketch.sketchCurves.sketchLines.count:
            for a, b in expected:
                start = ac.Point3D.create(2.54*a[0],2.54*a[1],0)
                end = ac.Point3D.create(2.54*b[0],2.54*b[1],0)
                sketch.sketchCurves.sketchLines.addByTwoPoints(start, end)
        assert sketch.sketchCurves.sketchLines.count == len(expected), title
        sketch.isLightBulbOn = False


def update_sets(design, groups):
    """Replace only changed review sets. Fusion can append duplicate members on assignment."""
    for name, members in groups.items():
        current = design.selectionSets.itemByName(name)
        if current and Counter(map(entity_key, current.entities)) == Counter(map(entity_key, members)):
            continue
        if current:
            assert current.deleteMe(), name
        added = design.selectionSets.add(members, name)
        assert added and Counter(map(entity_key, added.entities)) == Counter(map(entity_key, members)), name


def mark_purchased_post(comp, aluminum):
    comp.name = f"C10 Cassette post - RAF {C10_MPN}"
    comp.partNumber = C10_MPN
    comp.material = aluminum
    comp.bRepBodies.item(0).material = aluminum
    comp.description = (
        "BUY 12 total; four per C07/C08/C09 tray. RAF plain aluminum, 1/2 in OD x 3 3/4 in, "
        "#8-32 female both ends, nominal 7/16 in blind thread depth. Simplified fit model. " + C10_VENDOR
    )
    comp.attributes.add("UGV_chasis", "PartID", "C10")
    comp.attributes.add("UGV_chasis", "Procurement", "Buy")


def set_materials(app, design, groups, audit):
    library = app.materialLibraries.itemByName("Fusion Material Library")
    alu = library.materials.itemByName("Aluminum")
    alloy = library.materials.itemByName("Aluminum 6061")
    petg = design.materials.itemByName(PRINT_MATERIAL)
    if not petg:
        petg = design.materials.addByCopy(library.materials.itemByName("PET Plastic"), PRINT_MATERIAL)
    density = petg.materialProperties.itemById("structural_Density")
    assert density.units == "KilogramPerCubicMeter"
    density.value = 1280
    petg.materialProperties.itemById(
        "structural_source"
    ).value = "Solid PETG HF density only. Other properties are the Fusion PET template; not a printed-part simulation material."
    petg.materialProperties.itemById("structural_sourceURL").value = PETG_TDS
    assert isclose(density.value, 1280)
    visited = set()
    for occ in groups[ALUMINIUM] + groups[PRINTED]:
        comp = occ.component
        if comp.entityToken in visited:
            continue
        visited.add(comp.entityToken)
        code = comp.name.split(" ", 1)[0]
        if code == "C10":
            mark_purchased_post(comp, alu)
            continue
        is_print = any(comp == p.component for p in groups[PRINTED])
        material = petg if is_print else (alloy if code in PART_LABELS else alu)
        body = comp.bRepBodies.item(0)
        comp.material = material
        body.material = material
        if code in PART_LABELS:
            comp.name = f"{code} {PART_LABELS[code]}"
            comp.partNumber = code
        if code == "C01":
            comp.description = DECK_DESCRIPTION
        if is_print:
            comp.description = "3D printed equipment support. Bambu PETG HF reference build."
            if code in ("C07", "C09"):
                mass = audit["cad_checks"]["parts"][code]["mass_g"]
                comp.description += (
                    f" Installed P1S slicer estimate {mass:.2f} g. CAD volume represents solid material."
                )
    web_component = groups[ALUMINIUM_WEBS][-1].component
    web_component.material = alu
    for body in web_component.bRepBodies:
        body.material = alu


def camera_for(viewport, look, members):
    """Frame the requested assembly extent in Fusion's centimetre coordinate system."""
    direction = ac.Vector3D.create(*look)
    direction.normalize()
    up_hint = ac.Vector3D.create(0, 1, 0) if abs(direction.z) > 0.98 else ac.Vector3D.create(0, 0, 1)
    right = up_hint.crossProduct(direction)
    right.normalize()
    up = direction.crossProduct(right)
    axes = (right.asArray(), up.asArray(), direction.asArray())
    projected = [[], [], []]
    for member in members:
        box = member.boundingBox
        for point in product(*zip(box.minPoint.asArray(), box.maxPoint.asArray())):
            for axis, values in zip(axes, projected):
                values.append(sum(a * b for a, b in zip(axis, point)))
    spans = [max(values) - min(values) for values in projected]
    mid = [(min(values) + max(values)) / 2 for values in projected]
    target = [sum(axis[i] * m for axis, m in zip(axes, mid)) for i in range(3)]
    camera = viewport.camera
    camera.cameraType = ac.CameraTypes.OrthographicCameraType
    camera.target = ac.Point3D.create(*target)
    camera.eye = ac.Point3D.create(*(p + 3 * hypot(*spans) * u for p, u in zip(target, axes[2])))
    camera.upVector = up
    camera.isFitView = False
    camera.isSmoothTransition = False
    aspect = viewport.width / viewport.height
    height = 1.16 * max(spans[1], spans[0] / aspect)
    if not camera.setExtents(height * aspect, height):
        raise RuntimeError("Fusion could not set the orthographic view dimensions.")
    return camera


def verify(design, audit=None):
    audit = audit or release()
    tag = design.rootComponent.attributes.itemByName("UGV_chasis", "Q2B_STEP_SHA256")
    assert tag and tag.value == audit["step_sha256"]
    leaf, groups = inventory(design, audit)
    for name, members in groups.items():
        saved = design.selectionSets.itemByName(name)
        assert saved and Counter(map(entity_key, saved.entities)) == Counter(map(entity_key, members)), name
    for name, (look, _) in VIEWS.items():
        view = design.namedViews.itemByName(name)
        assert view, name
        camera = view.camera
        actual = camera.target.vectorTo(camera.eye)
        actual.normalize()
        assert sum(a * b for a, b in zip(actual.asArray(), look)) / hypot(*look) > 0.9999, name
        assert camera.cameraType == ac.CameraTypes.OrthographicCameraType
    for occ in groups[PRINTED]:
        assert occ.bRepBodies.item(0).material.name == PRINT_MATERIAL
    for occ in groups[ALUMINIUM_WEBS]:
        assert all(body.material.name.startswith("Aluminum") for body in occ.bRepBodies)
    post = groups["C10 - Cassette post"][0].component
    assert post.name == f"C10 Cassette post - RAF {C10_MPN}"
    assert post.attributes.itemByName("UGV_chasis", "Procurement").value == "Buy"
    assert post.attributes.itemByName("UGV_chasis", "PartID").value == "C10"
    # Fusion resolves the standard Part Number and Description fields against a saved cloud document.
    if design.parentDocument.isSaved:
        assert post.partNumber == C10_MPN and C10_VENDOR in post.description
    assert post.material.name == post.bRepBodies.item(0).material.name == "Aluminum"
    # Native geometry uses centimetres. Check both blind ends and the twelve lower deck seats after exchange.
    bore_spans = sorted(
        (f.boundingBox.minPoint.z, f.boundingBox.maxPoint.z)
        for f in post.bRepBodies.item(0).faces
        if ac.Cylinder.cast(f.geometry) and isclose(f.geometry.radius, 0.17272, abs_tol=1e-5)
    )
    assert len(bore_spans) == 2
    for pair, target in zip(bore_spans, ((0, 1.11125), (8.41375, 9.525))):
        assert all(isclose(value, wanted, abs_tol=1e-5) for value, wanted in zip(pair, target)), bore_spans
    deck = groups["C01 - Chassis deck"][0].component.bRepBodies.item(0)
    bores = []
    for face in deck.faces:
        cyl = ac.Cylinder.cast(face.geometry)
        if cyl:
            bores.append((cyl.origin.x, cyl.origin.y, cyl.radius, face.boundingBox.maxPoint.z - face.boundingBox.minPoint.z))
    for station, xy in {**wire.SADDLES, **wire.DROPS}.items():
        expected = (xy[0]*2.54, xy[1]*2.54, (.5 if station in wire.DROPS else .068)*2.54,
                    (3/16 if station in wire.DROPS else .5)*2.54)
        assert any(max(abs(a-b) for a,b in zip(row,expected)) < .0002 for row in bores), station
    found = set()
    for occ in groups[wire.WIRE_SET]:
        positioned = occ.bRepBodies.item(0).boundingBox
        # Fusion's exact cylinder extents can be loose after rotation, but retain their center.
        x = (positioned.minPoint.x + positioned.maxPoint.x)/2
        y = (positioned.minPoint.y + positioned.maxPoint.y)/2
        expected = wire.DROPS if occ.component.name.startswith("Heyco") else wire.SADDLES
        key = min(expected, key=lambda k: hypot(x-2.54*expected[k][0], y-2.54*expected[k][1]))
        assert hypot(x-2.54*expected[key][0], y-2.54*expected[key][1]) < .025, (key,x,y)
        found.add(key)
    assert found == set(wire.SADDLES) | set(wire.DROPS)
    subgroup = next(o.component for o in design.rootComponent.occurrences if o.component.name == wire.WIRE_GROUP)
    for group_name, family in (("Power", wire.ROUTES), ("Signal", wire.ROUTES), ("Under", wire.LOCAL_ROUTES)):
        sketch = subgroup.sketches.itemByName(group_name + " cable routes")
        count = sum(len(route)-1 for name, route in family.items() if name.startswith(group_name))
        assert sketch and sketch.sketchCurves.sketchLines.count == count, group_name
    assert (
        sum(
            1
            for f in deck.faces
            if ac.Cone.cast(f.geometry)
            and isclose(f.boundingBox.minPoint.z, deck.boundingBox.minPoint.z, abs_tol=1e-5)
        )
        == 12
    )
    assert all(o.isVisible for o in leaf)
    assert (
        sum(b.isVisible for o in design.rootComponent.allOccurrences for b in o.bRepBodies)
        == audit["cad_checks"]["reopened_solids"]
    )
    return {
        "occurrences": len(leaf),
        "solids": audit["cad_checks"]["reopened_solids"],
        "sets": {name: len(members) for name, members in groups.items()},
        "views": list(VIEWS) + ([CAM_CLOSE] if design.namedViews.itemByName(CAM_CLOSE) else []),
        "step_sha256": audit["step_sha256"],
    }


def prepare(design):
    """Configure the imported Q2B tab. The caller saves it in the chosen cloud project."""
    app = ac.Application.get()
    audit = release()
    assert any(o.component.name.startswith("C07 Compute tray") for o in design.rootComponent.allOccurrences)
    organize_wheel_webs(design)
    add_route_sketches(design)
    _, groups = inventory(design, audit)
    set_materials(app, design, groups, audit)
    leaf, groups = inventory(design, audit)
    update_sets(design, groups)
    viewport = app.activeViewport
    existing_views = {v.name: v for v in design.namedViews}
    for name, (look, full) in VIEWS.items():
        camera = camera_for(viewport, look, leaf if full else groups["Chassis without NERO"])
        view = existing_views.get(name)
        if view:
            view.camera = camera
        else:
            if not design.namedViews.add(camera, name):
                raise RuntimeError(f"Fusion could not create the named view {name}.")
    design.rootComponent.attributes.add("UGV_chasis", "Q2B_STEP_SHA256", audit["step_sha256"])
    app.userInterface.activeSelections.clear()
    home = design.namedViews.itemByName("01 Assembly isometric").camera
    home.isSmoothTransition = False
    viewport.camera = home
    viewport.refresh()
    if not viewport.setCurrentAsHome(False):
        raise RuntimeError("Fusion could not set the assembly isometric as the Home view.")
    return verify(design, audit)
