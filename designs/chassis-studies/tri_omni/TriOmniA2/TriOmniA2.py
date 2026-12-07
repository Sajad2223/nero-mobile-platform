"""Run from Fusion's Scripts and Add-Ins dialog to rebuild the local native A2 archive."""

from hashlib import sha256
from pathlib import Path
import json
import traceback

import adsk.core as ac
import adsk.fusion as af


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/tri_omni_A2"
LOG = ROOT / "tmp/triangular_A2/fusion_import.json"
LOAD_DATUMS = "3 kg tool and object - load center references"


def inventory(design):
    components = [design.rootComponent] + [o.component for o in design.rootComponent.allOccurrences]
    return {
        "solids": sum(c.bRepBodies.count for c in components),
        "meshes": sum(c.meshBodies.count for c in components),
        "arm_visibility": {
            o.component.name: o.isLightBulbOn
            for o in design.rootComponent.allOccurrences
            if o.component.meshBodies.count
        },
        "load_center_datums_mm": {
            p.name: [round(v * 10, 3) for v in p.geometry.asArray()]
            for c in components
            if c.name == LOAD_DATUMS
            for p in c.constructionPoints
        },
    }


def run(context):
    state = {}
    LOG.parent.mkdir(parents=True, exist_ok=True)
    try:
        app = ac.Application.get()
        manager = app.importManager
        step_path = OUT / "Tri_Omni_A2.step"
        state["input_STEP_sha256"] = sha256(step_path.read_bytes()).hexdigest()
        document = manager.importToNewDocument(manager.createSTEPImportOptions(str(step_path)))
        if not document:
            raise RuntimeError("Fusion could not open the A2 STEP file.")
        document.activate()
        document.name = "NERO - Triangular Omni Base - A2"
        design = af.Design.cast(app.activeProduct)
        design.designType = af.DesignTypes.DirectDesignType
        root = design.rootComponent
        for filename, name, visible in [
            ("NERO_reference_at_assembly_origin_mm.stl", "AgileX NERO - service pose", False),
            ("NERO_full_reach_mm.stl", "AgileX NERO - full horizontal reach", True),
        ]:
            occurrence = root.occurrences.addNewComponent(ac.Matrix3D.create())
            occurrence.component.name = name
            meshes = occurrence.component.meshBodies.add(str(OUT / filename), af.MeshUnits.MillimeterMeshUnit)
            if not meshes or meshes.count != 1:
                raise ValueError(f"Unexpected mesh count in {name}")
            occurrence.isLightBulbOn = visible

        # Construction points are references only. Fusion's internal length unit is cm.
        reference = root.occurrences.addNewComponent(ac.Matrix3D.create())
        reference.component.name = LOAD_DATUMS
        reference_points = reference.component.constructionPoints
        checks = json.loads((OUT / "design_checks.json").read_text())
        wrist_height_cm = checks["CAD_checks"]["extended_pose"]["joint5_wrist_xyz_mm"][2] / 10
        for key in ("parked_nominal", "parked_tool_offset"):
            radius = checks["engineering"][key]["payload_radius_mm"]
            point_input = reference_points.createInput()
            point_input.setByPoint(ac.Point3D.create(-radius / 10, 0, wrist_height_cm))
            point = reference_points.add(point_input)
            point.name = f"{radius:.0f} mm radial load center"
        reference.isLightBulbOn = False

        state["imported"] = inventory(design)
        viewport = app.activeViewport
        camera = viewport.camera
        camera.eye = ac.Point3D.create(68, -190, 120)
        camera.target = ac.Point3D.create(-8, 0, 23)
        camera.upVector = ac.Vector3D.create(0, 0, 1)
        camera.isSmoothTransition = False
        viewport.camera = camera
        viewport.fit()
        output = OUT / "Tri_Omni_A2.f3d"
        if not design.exportManager.execute(design.exportManager.createFusionArchiveExportOptions(str(output))):
            raise RuntimeError("Fusion archive export failed.")
        reopened = manager.importToNewDocument(manager.createFusionArchiveImportOptions(str(output)))
        if not reopened:
            raise RuntimeError("Fusion could not reopen the exported archive.")
        reopened.activate()
        state["reopened"] = inventory(af.Design.cast(app.activeProduct))
        if state["reopened"] != state["imported"]:
            raise RuntimeError("Reopened assembly inventory differs.")
        state["success"] = True
    except Exception:
        state["error"] = traceback.format_exc()
    LOG.write_text(json.dumps(state, indent=2) + "\n")
