"""Install and verify both Q2B camera options inside the existing Fusion assembly."""

import json
from hashlib import sha256
from math import cos, radians, sin
from pathlib import Path
from time import sleep
from zipfile import ZipFile

import adsk
import adsk.core as ac
import adsk.fusion as af

import fixed_chassis_fusion as f

WORK = Path(__file__).resolve().parents[1] / "tmp/fixed_chassis_q2b_camera"
META = json.loads((WORK / "native.json").read_text())
BASE = "Fixed_Chassis_Q2B_Imperial"
OLD_SHA = "fdaccfc89362f325b9880aee1a8451676bce6f521b040873c2fd391ddd13140d"
PAN_J = "Pan - left and right (25 deg each)"
TILT_J = "Tilt - down 15 to up 10 deg"


def proof():
    with ZipFile(WORK / "baseline" / (BASE + "_Shop_Quote.zip")) as z:
        data = json.loads(z.read("08_Connection_audit.json"))
    assert data["step_sha256"] == OLD_SHA
    data["step_sha256"] = sha256((WORK / (BASE + ".step")).read_bytes()).hexdigest()
    data["occurrences"] += len(META["parts"]) - 5
    data["cad_checks"]["reopened_solids"] += len(META["parts"]) - 5
    return data


def import_bodies(document):
    app = ac.Application.get()
    im = app.importManager
    manager = af.TemporaryBRepManager.get()
    data = {}
    for key, _, _, _ in META["parts"]:
        ref = im.importToNewDocument(im.createSTEPImportOptions(str(WORK / "native_bodies" / (key + ".step"))))
        try:
            ref.activate()
            root = af.Design.cast(app.activeProduct).rootComponent
            solids = list(root.bRepBodies) + [b for o in root.allOccurrences for b in o.bRepBodies]
            assert len(solids) == 1, key
            data[key] = (manager.copy(solids[0]), solids[0].volume)
        finally:
            ref.close(False)
            document.activate()
    return data


def new_component(parent, name, offset=None):
    matrix = ac.Matrix3D.create()
    if offset:
        matrix.translation = ac.Vector3D.create(*(v / 10 for v in offset))
    occ = parent.occurrences.addNewComponent(matrix)
    occ.component.name = name
    return occ


def revolute(parent, fixed, moving, name, height, axis, limits):
    fc = fixed.component
    p = fc.constructionPlanes.createInput()
    assert p.setByOffset(fc.xYConstructionPlane, ac.ValueInput.createByReal(height / 10))
    plane = fc.constructionPlanes.add(p)
    plane.name = name.split(" -")[0] + " pivot level"
    sketch = fc.sketches.add(plane)
    sketch.name = name.split(" -")[0] + " pivot center"
    point = sketch.originPoint.createForAssemblyContext(fixed)
    geometry = af.JointGeometry.createByPoint(point)
    inp = parent.asBuiltJoints.createInput(moving, fixed, geometry)
    assert inp.setAsRevoluteJointMotion(axis)
    joint = parent.asBuiltJoints.add(inp)
    joint.name = name
    motion = af.RevoluteJointMotion.cast(joint.jointMotion)
    bounds = motion.rotationLimits
    bounds.minimumValue, bounds.maximumValue = map(radians, limits)
    bounds.isMinimumValueEnabled = True
    bounds.isMaximumValueEnabled = True
    plane.isLightBulbOn = False
    sketch.isLightBulbOn = False
    joint.isLightBulbOn = False
    return joint


def migrate(design, bodies):
    root = design.rootComponent
    assert root.attributes.itemByName("UGV_chasis", "Q2B_STEP_SHA256").value == OLD_SHA
    assert all(o.component.name != f.CAM_POWER for o in root.occurrences)
    sensors = next(o for o in root.occurrences if o.component.name == "Sensors")
    x, y, _ = META["station_mm"]
    original = []
    for o in sensors.childOccurrences:
        pos = o.transform2.translation
        if o.component.name.startswith(("RealSense D435", "Optical window")) or (
            o.component.name.startswith("Sensor bridge ")
            and abs(pos.x * 10 - x) < 0.05
            and abs(pos.y * 10 - y) < 0.05
        ):
            original.append(o)
    assert len(original) == 5, [(o.name, o.transform2.asArray()) for o in sensors.childOccurrences]
    direct = new_component(root, f.CAM_DIRECT)
    direct.component.description = "Two M4 deck screws, 80 mm apart. Fixed D435 tripod mounting option."
    for old in original:
        direct.component.occurrences.addExistingComponent(old.component, old.transform2)
    for old in original:
        assert old.nativeObject.deleteMe()
    direct.isLightBulbOn = False
    powered = new_component(root, f.CAM_POWER, META["station_mm"])
    powered.isGroundToParent = True
    sub = powered.component
    stages = [new_component(sub, n) for n in META["stages"]]
    for index, stage in enumerate(stages):
        stage.isGroundToParent = index == 0
    printmat = design.materials.itemByName(f.PRINT_MATERIAL)
    examples = {
        "polymer": "ESP removable carrier",
        "board": "Raspberry Pi",
        "motor": "AK70-10",
        "hub": "C05 ",
        "sensor": "RealSense D435",
        "lens": "Optical window",
    }
    shades = {}
    for role, prefix in examples.items():
        obj = next(
            (o for o in root.allOccurrences if o.component.name.startswith(prefix) and o.bRepBodies.count), None
        )
        if obj:
            shades[role] = obj.component.bRepBodies.item(0).appearance
    for key, title, color, idx in META["parts"]:
        occ = new_component(stages[idx].component, title)
        comp = occ.component
        feature = comp.features.baseFeatures.add()
        assert feature.startEdit()
        try:
            assert comp.bRepBodies.add(bodies[key][0], feature)
        finally:
            feature.finishEdit()
        body = comp.bRepBodies.item(0)
        assert abs(body.volume - bodies[key][1]) < 0.001
        occ.isGroundToParent = True
        if key.startswith("CAM"):
            comp.material = printmat
            body.material = printmat
            comp.partNumber = key
            comp.description = "Print one in PETG HF. The camera kit contains the bed-oriented STL in millimeters."
        if color in shades:
            body.appearance = shades[color]
        comp.attributes.add("UGV_chasis", "Camera key", key)
    revolute(
        sub,
        stages[0],
        stages[1],
        PAN_J,
        META["pan_mm"],
        af.JointDirections.ZAxisJointDirection,
        META["limits"]["pan"],
    )
    revolute(
        sub,
        stages[1],
        stages[2],
        TILT_J,
        META["pitch_mm"],
        af.JointDirections.XAxisJointDirection,
        META["limits"]["tilt"],
    )
    audit = proof()
    _, groups = f.inventory(design, audit)
    f.update_sets(design, groups)
    viewport = ac.Application.get().activeViewport
    members = [o for stage in powered.childOccurrences for o in stage.childOccurrences]
    # Fusion can register a named view before the previous camera handle is usable.
    for attempt in range(8):
        adsk.doEvents()
        viewport.refresh()
        camera = f.camera_for(viewport, (0.72, 1.55, 0.68), members)
        try:
            view = design.namedViews.itemByName(f.CAM_CLOSE)
            if not view:
                design.namedViews.add(camera, f.CAM_CLOSE)
                view = design.namedViews.itemByName(f.CAM_CLOSE)
            if view and (
                view.camera.target.distanceTo(camera.target) > 0.01
                or view.camera.eye.distanceTo(camera.eye) > 0.01
            ):
                view.camera = camera
            if (
                view
                and view.camera.target.distanceTo(camera.target) < 0.01
                and view.camera.eye.distanceTo(camera.eye) < 0.01
            ):
                break
        except RuntimeError:
            if attempt == 7:
                raise
        sleep(0.1)
    else:
        raise RuntimeError("Fusion could not save the camera station view.")
    root.attributes.add("UGV_chasis", "Q2B_STEP_SHA256", audit["step_sha256"])
    return verify(design)


def verify(design, drive=True):
    """Exercise both native joints, verify the physical optical center and swap visibility."""
    audit = f.verify(design, proof())
    root = design.rootComponent
    direct = next(o for o in root.occurrences if o.component.name == f.CAM_DIRECT)
    powered = next(o for o in root.occurrences if o.component.name == f.CAM_POWER)
    assert powered.isVisible and not direct.isVisible
    js = powered.component.asBuiltJoints
    joints = {j.name: af.RevoluteJointMotion.cast(j.jointMotion) for j in js}
    assert len(joints) == 2 and set(joints) == {PAN_J, TILT_J}
    for key, limits in ((PAN_J, [-25, 25]), (TILT_J, [-15, 10])):
        r = joints[key].rotationLimits
        assert r.isMinimumValueEnabled and r.isMaximumValueEnabled
        assert max(abs(r.minimumValue - radians(limits[0])), abs(r.maximumValue - radians(limits[1]))) < 1e-5
        assert abs(joints[key].rotationValue) < 1e-5
    assert design.namedViews.itemByName(f.CAM_CLOSE)
    if drive:

        def lens():
            o = next(o for o in root.allOccurrences if o.component.name == "D435 Left IR window")
            p = o.bRepBodies.item(0).physicalProperties.centerOfMass
            return [v * 10 for v in p.asArray()]

        def expected(yaw, tilt):
            z = META["lens_mm"] - META["pitch_mm"]
            xx, yy = -17.5, 13 * cos(tilt) - z * sin(tilt)
            return [
                META["station_mm"][0] + xx * cos(yaw) - yy * sin(yaw),
                META["station_mm"][1] + xx * sin(yaw) + yy * cos(yaw),
                META["station_mm"][2] + META["pitch_mm"] + 13 * sin(tilt) + z * cos(tilt),
            ]

        for yaw, tilt in ((0, 0), (20, 0), (20, -12), (0, 0)):
            joints[PAN_J].rotationValue = radians(yaw)
            joints[TILT_J].rotationValue = radians(tilt)
            ac.Application.get().activeViewport.refresh()
            actual = lens()
            want = expected(radians(yaw), radians(tilt))
            assert max(abs(a - b) for a, b in zip(actual, want)) < 0.05, (yaw, tilt, actual, want)
        powered.isLightBulbOn = False
        direct.isLightBulbOn = True
        assert all(o.isVisible for o in direct.childOccurrences)
        assert not any(o.isVisible for stage in powered.childOccurrences for o in stage.childOccurrences)
        direct.isLightBulbOn = False
        powered.isLightBulbOn = True
    audit["direct_optional_occurrences"] = 5
    audit["camera_joints_deg"] = META["limits"]
    return audit
