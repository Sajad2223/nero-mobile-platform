"""Build the fixed-arm chassis reference geometry for Clemson's phase-one quote."""

import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "tmp/fixed_chassis_q2b_wiring"
PACK = WORK / "quote"
OUT = ROOT / "results/fixed_chassis"
PDF = OUT / "Fixed_Chassis_Q2B_Imperial_Build_Guide.pdf"
ZIP = OUT / "Fixed_Chassis_Q2B_Imperial_Shop_Quote.zip"
ROUTING_DRAWING = OUT / "Q2B_Wiring_Layout_in.dxf"
STEP = "01_Fixed_Chassis_Q2B_Imperial.step"
C10_MPN = "1920-832-AL"
C10_VENDOR = "https://www.mwcomponents.com/shop/1920-832-al"
C10_THREADS = "https://info.mwcomponents.com/hubfs/MWC%20Catalogs/MW-Ind_RAF_Catalog.pdf#page=18"
C10_TAP_DEPTH_IN = 7 / 16
PURCHASED_DIR = "09_Purchased_parts_reference_only"

# Each ID identifies the same part in the guide, the STEP assembly and the quote archive.
PARTS = [
    ("C01", "T01", "Chassis_deck", 1),
    ("C02", "T02", "Fixed_NERO_plate", 1),
    ("C03", "post", "Arm_pillar", 4),
    ("C04", "hanger", "Motor_hanger", 3),
    ("C05", "flange", "Wheel_flange_FIT_REFERENCE_ONLY", 3),
    ("C06", "rib", "Deck_rib", 6),
    ("C07", "T04", "Compute_tray_PETG", 1),
    ("C08", "T05", "Arm_power_plate", 1),
    ("C09", "T08", "Navigation_tray_PETG", 1),
    ("C10", "module_post", f"Cassette_post_RAF_{C10_MPN}", 12),
    ("C11", "T06", "Battery_sled", 1),
    ("C12", "gate", "Sled_keeper", 2),
    ("C13", "disc_spacer", "GNSS_spacer_allowance", 1),
    ("C14", "contactor_post", "Contactor_spacer", 4),
    ("C15", "foot_plates", "Parking_foot_extension", 3),
    ("C16", "holder", "Parking_foot_holder", 3),
    ("C17", "pack_stop", "Battery_end_angle", 2),
    ("C18", "contactor_carrier", "Contactor_transfer_plate", 2),
]
PRINTS = [
    ("sensor_bridge.stl", 2),
    ("UWB_short_bridge.stl", 1),
    ("ESP_carrier.stl", 1),
    ("UWB_upright.stl", 1),
]
REF = ROOT / "results/tri_omni_A2"
TRAY_STLS = {"C07": "C07_Q2B_Compute_Tray_P1S_mm.stl", "C09": "C09_Q2B_Navigation_Tray_P1S_mm.stl"}
FLAT_IDS = {"C01", "C02", "C08", "C11", "C15", "C18"}


def export_profiles(profiles):
    from fixed_chassis_imperial import write_profile

    for code, _, name, _ in PARTS:
        if code not in FLAT_IDS:
            continue
        for folder, suffix, metric in (
            ("03_Flat_profiles_inch", "_in", False),
            ("05_Flat_profiles_mm", "_mm", True),
        ):
            directory = PACK / folder
            directory.mkdir(parents=True, exist_ok=True)
            write_profile(directory / f"{code}_{name}_Q2B{suffix}.dxf", profiles[code], metric)


def build():
    import numpy as np
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.Interface import Interface_Static
    from OCP.STEPControl import STEPControl_Writer
    import greenhouse as g
    import fixed_chassis_imperial as q
    import fixed_chassis_wiring as wiring
    from greenhouse import base as b

    custom = PACK / "02_Machined_parts"
    purchased = PACK / PURCHASED_DIR
    prints = PACK / "04_Print_mm"
    drafts = WORK / "legacy_equipment_profiles"
    scene = WORK / "render_scene"
    for path in (custom, purchased, prints, drafts, scene, OUT):
        path.mkdir(parents=True, exist_ok=True)
    g.OUT = drafts
    sh, installed = g.engineering_shapes()
    profiles = q.inches_profiles()
    designs = q.machine_solids(profiles)
    export_profiles(profiles)
    ids = {k: f"{code} {name.replace('_', ' ')}" for code, k, name, _ in PARTS}
    sh.update({k: designs[code] for code, k, _, _ in PARTS})
    q.installed_accessories(sh)
    items = q.assemble(sh, installed, ids)
    hardware = wiring.build_hardware(sh, q.DECK_TOP, q.DECK_BOTTOM)
    items.extend(hardware)
    deck = profiles["C01"]
    wiring_folder = PACK / "10_Wiring_installation_reference"
    wiring_folder.mkdir(exist_ok=True)
    wiring.routing_dxf(wiring_folder / "Cable_routes_top_view_in_REFERENCE_ONLY.dxf", deck)
    (WORK / "deck_view.json").write_text(
        json.dumps(
            {
                "outline": deck.outline,
                "pockets": deck.pockets,
                "bores": [(x, y, d / 2) for x, y, d, _ in deck.holes],
                "sinks": [
                    (x, y, q.SINKS[layer][0] / 2)
                    for x, y, _, layer in deck.holes
                    if layer in q.SINKS and layer != q.C10_LOWER
                ],
                "lower_sinks": [
                    (x, y, q.SINKS[layer][0] / 2) for x, y, _, layer in deck.holes if layer == q.C10_LOWER
                ],
                "switch_relief": [*b.xy(q.STOP_R, q.STOP_T, 240), q.STOP_RELIEF_D / 2],
                "added": [b.xy(q.FOOT_R + x, q.FOOT_ROOT[0], a) for a in b.ANGLES for x in q.FOOT_BOLTS],
            }
        )
    )
    foot = profiles["C15"]
    (WORK / "foot_view.json").write_text(json.dumps({"outline": foot.outline, "holes": foot.holes}))
    # OpenCascade stores lengths in mm internally. Write actual inch units to every STEP.
    STEPControl_Writer()
    assert Interface_Static.SetCVal_s("write.step.unit", "INCH")
    for key, filename in (("harness_saddle", "Panduit_TM2S8-C0"), ("drive_bushing", "Heyco_3108")):
        writer = STEPControl_Writer()
        assert writer.Transfer(sh[key], b.STEPControl_AsIs) == b.IFSelect_RetDone
        assert writer.Write(str(wiring_folder / f"{filename}_FIT_REFERENCE.step")) == b.IFSelect_RetDone
    optional = PACK / "06_Optional_module_blank"
    optional.mkdir(exist_ok=True)
    blank = b.Profile("Q2B modular blank", 1 / 8, b.clipped(10, 5.25, 1 / 4))
    blank.drill(q.rectangle(9, 4.25), q.EIGHT_CLEAR, "CLR_8")
    for metric, suffix in ((False, "in"), (True, "mm")):
        q.write_profile(optional / f"Q2B_Universal_tray_{suffix}.dxf", blank, metric)
    blank_writer = STEPControl_Writer()
    blank_solid = q.plate_solid(blank)
    assert blank_writer.Transfer(blank_solid, b.STEPControl_AsIs) == b.IFSelect_RetDone
    blank_path = optional / "Q2B_Universal_tray.step"
    assert blank_writer.Write(str(blank_path)) == b.IFSelect_RetDone
    assert abs(b.volume(b.read_step(blank_path)) - b.volume(blank_solid)) < 0.01
    first_article = PACK / "07_First_drive_fit_blank"
    first_article.mkdir(exist_ok=True)
    stock = q.spindle_flange(wheel_side_finished=False)
    rough = STEPControl_Writer()
    assert rough.Transfer(stock, b.STEPControl_AsIs) == b.IFSelect_RetDone
    stock_path = first_article / "C05_Q2B_Lot_A_wheel_side_UNDRILLED.step"
    assert rough.Write(str(stock_path)) == b.IFSelect_RetDone
    assert abs(b.volume(b.read_step(stock_path)) - b.volume(stock)) < 0.01
    qty = Counter(item[0] for item in items)
    solids = {}
    for code, k, name, count in PARTS:
        assert qty[k] == count, (code, qty[k], count)
        part = sh[k]
        assert BRepCheck_Analyzer(part).IsValid() and sum(1 for _ in b.parts_of(part, b.TopAbs_SOLID)) == 1, (
            name
        )
        writer = STEPControl_Writer()
        assert writer.Transfer(part, b.STEPControl_AsIs) == b.IFSelect_RetDone
        directory = purchased if code == "C10" else prints if code in TRAY_STLS else custom
        path = directory / f"{code}_{name}_Q2B_x{count}.step"
        assert writer.Write(str(path)) == b.IFSelect_RetDone
        reopened = b.read_step(path)
        assert abs(b.volume(reopened) - b.volume(part)) < 0.1 and np.allclose(
            b.bounds(reopened), b.bounds(part), atol=0.001, rtol=0
        ), name
        solids[code] = {
            "qty": count,
            "source": "buy" if code == "C10" else "print" if code in TRAY_STLS else "machine",
            "mm": np.round(np.ptp(b.bounds(part), axis=0), 6).tolist(),
            "inch": np.round(np.ptp(b.bounds(part), axis=0) / q.IN, 7).tolist(),
            "material": "PETG HF" if code in TRAY_STLS else "Aluminum",
            "volume_mm3": round(b.volume(part), 3),
            "mass_g": round(b.volume(part) * (q.PETG_G_MM3 if code in TRAY_STLS else 0.0027), 2),
        }
        if code == "C10":
            solids[code].update(
                manufacturer="RAF Electronic Hardware / MW Components",
                manufacturer_part_number=C10_MPN,
                supplier_url=C10_VENDOR,
                catalog_thread_depth_url=C10_THREADS,
                thread="#8-32 UNC female at both ends",
                catalog_tap_depth_in=C10_TAP_DEPTH_IN,
                geometry_basis="Nominal fit model with smooth blind tap envelopes. Drill tips, thread forms and chamfers omitted.",
                price_for_12_usd=None,
            )
        if code in TRAY_STLS:
            # A proper 180-degree rotation places the board face on the print bed at Z=0.
            mesh = b.triangle_mesh(part) * np.array([1.0, -1.0, -1.0])
            mesh[:, :, 2] += q.SHELF_T["Compute"] * q.IN
            name = TRAY_STLS[code]
            b.write_stl(prints / name, mesh)
            with (prints / name).open("r+b") as stream:
                stream.write(
                    f"Fixed chassis Q2B | {code} PETG | mm | board face down".encode().ljust(80, b" ")
                )
            copyfile(prints / name, OUT / name)
    printable_shapes = {
        "sensor_bridge.stl": "saddle",
        "UWB_short_bridge.stl": "short_saddle",
        "UWB_upright.stl": "uwb_stand",
    }
    for source, _ in PRINTS:
        if source in printable_shapes:
            b.write_stl(prints / source, b.triangle_mesh(sh[printable_shapes[source]]))
        else:
            copyfile(REF / source, prints / source)
        with (prints / source).open("r+b") as stream:
            stream.write(f"Fixed chassis Q2B | {source} | mm".encode("ascii").ljust(80, b" "))
    with np.load(g.TMP / "high/meshes.npz") as ref_mesh:
        cache = {k: ref_mesh[k] for k in ("wheel_metal", "wheel_rubber")}
    cache.update({k: b.triangle_mesh(sh[k]) for k in qty})
    g.save_scene(sh, items, cache, scene)
    surface = sh["T02"].Moved(b.loc(b.xyz(z=q.ARM_BOTTOM * q.IN)))
    base_parts = [(name, sh[k].Moved(b.loc(tf))) for k, name, c, tf, group in items if k != "T02"]
    geometry = [(n, s, b.bounds(s)) for n, s in base_parts]

    def overlaps(shape):
        bb = b.bounds(shape)
        return [
            (n, round(v, 1))
            for n, s, box in geometry
            if min(np.minimum(bb[1], box[1]) - np.maximum(bb[0], box[0])) > 0.02
            and (v := b.volume(b.BRepAlgoAPI_Common(shape, s).Shape())) > 0.8
        ]

    conflicts = {"fixed_plate": overlaps(surface)}
    face = q.ARM_FACE * q.IN
    with np.load(g.TMP / "arm_hulls.npz") as source:
        hulls = {k: g.hull_solid(v) for k, v in source.items()}
    geometry.append(("Fixed arm plate", surface, b.bounds(surface)))
    near_arm = []
    for label, angles, filename in (
        ("upright", {}, "NERO_reference_at_assembly_origin_mm.stl"),
        ("horizontal", b.EXTENDED_POSE, "NERO_full_reach_mm.stl"),
    ):
        mesh, poses = b.posed_arm(angles)
        mesh[:, :, 2] += face - b.ARM_Z
        b.write_stl(scene / filename, mesh)
        hits = []
        for k, part in hulls.items():
            tf = poses[k].copy()
            tf[:3, 3] *= 1000
            tf[2, 3] += face - b.ARM_Z
            hits.extend((k, n, v) for n, v in overlaps(part.Moved(b.loc(tf))))
            if label == "upright":
                sh["nero_" + k] = part
                near_arm.append(("nero_" + k, "NERO envelope " + k, "nero", tf, "Owned arm / reference"))
        conflicts[label] = hits
    step = b.export_step(
        sh,
        items + near_arm,
        PACK / STEP,
        "Clemson fixed chassis Q2B - wire management - inch design",
    )
    reopened = b.read_step(step)
    expected = b.compound([sh[k].Moved(b.loc(tf)) for k, _, _, tf, _ in items + near_arm])
    # Compare each solid's placed bounding box, including all wheel rollers and arm links.
    original_boxes = np.array([b.bounds(s).ravel() for s in b.parts_of(expected, b.TopAbs_SOLID)])
    actual_boxes = np.array([b.bounds(s).ravel() for s in b.parts_of(reopened, b.TopAbs_SOLID)])
    nsolids = len(actual_boxes)
    assert len(original_boxes) == nsolids
    remaining = np.ones(nsolids, dtype=bool)
    placement_error = 0.0
    for original in original_boxes:
        error = np.max(np.abs(actual_boxes - original), axis=1)
        error[~remaining] = np.inf
        j = int(np.argmin(error))
        if error[j] > 0.002:
            raise ValueError(f"STEP placement error {error[j]} mm: {actual_boxes[j]} versus {original}")
        placement_error = max(placement_error, float(error[j]))
        remaining[j] = False
    inspection = q.inspection(sh, items, profiles)
    assert inspection["centered_rotation_diameter_in"] < 36, inspection["centered_rotation_diameter_in"]
    assert all(not h for h in conflicts.values()), conflicts
    assert all(row[0] > 0.1 for row in inspection["services_mm"].values()), inspection["services_mm"]
    assert len(inspection["pair_intersections_mm3"]) == 3 and all(
        {r[0], r[1]} == {"stud", "holder"} for r in inspection["pair_intersections_mm3"]
    ), inspection["pair_intersections_mm3"]
    ledger = json.loads((ROOT / "results/guided_lift/design_study.json").read_text())["mass_ledger"]
    screen = q.engineering_checks(sh, items, solids, ledger)
    assert screen["tilt_and_8Nm_ratio"] >= 1.5, screen
    # Fit the two retained legacy interfaces to the new assembly with the fixed plate removed.
    retrofit = {}
    for key, height in (("bridge", q.ARM_BOTTOM * q.IN), ("guide_base", q.DECK_TOP * q.IN)):
        candidate = sh[key].Moved(b.loc(b.xyz(z=height)))
        retrofit[key] = [hit for hit in overlaps(candidate) if hit[0] != "Fixed arm plate"]
    assert all(not h for h in retrofit.values()), retrofit
    metadata = {
        "parts": solids,
        **inspection,
        "mating_axes": q.mounting_checks(sh, items),
        "screen": screen,
        "lift_saddle_and_mast_foot_intersections": retrofit,
        "phase1_occurrences": len(items + near_arm),
        "reopened_solids": nsolids,
        "reimport_bbox_max_error_mm": placement_error,
        "checks_mm3": conflicts,
        "nominal_wheel_face_mm": face,
        "battery_top_mm": (q.DECK_TOP + q.SLED_T) * q.IN + 3 + 42,
        "pocket_count": len(deck.pockets),
    }
    (WORK / "cad_checks.json").write_text(json.dumps(metadata, indent=2))
    if any(
        "'INCH'" not in p.read_text()
        for p in [
            step,
            blank_path,
            stock_path,
            *custom.glob("*.step"),
            *purchased.glob("*.step"),
            *prints.glob("*.step"),
        ]
    ):
        raise ValueError("STEP length units must be inches.")
    copyfile(step, OUT / STEP.removeprefix("01_"))
    print(json.dumps(metadata), flush=True)


def pictures():
    import numpy as np

    from packet import render_views

    scene = WORK / "render_scene"
    render_views(
        scene,
        scene,
        [
            (WORK / "base.png", (0.82, -1.5, 1.49), "base", 1200, 720),
            (WORK / "fixed_arm.png", (0.8, -1.5, 0.91), "full", 1120, 850),
            (WORK / "underside.png", (0.08, -0.25, -1.8), "base", 1020, 740),
        ],
    )
    for code, filename in TRAY_STLS.items():
        photo = WORK / "tray_views" / code
        photo.mkdir(parents=True, exist_ok=True)
        dtype = np.dtype([("normal", "<f4", 3), ("tri", "<f4", (3, 3)), ("attr", "<u2")])
        triangles = np.frombuffer((OUT / filename).read_bytes(), dtype=dtype, offset=84)["tri"]
        np.savez_compressed(photo / "meshes.npz", **{code: triangles})
        (photo / "scene.json").write_text(json.dumps([[code, code, "#4f9289", np.eye(4).tolist(), code]]))
        render_views(photo, scene, [(WORK / f"{code}_tray.png", (0.24, -1.35, 1.5), "base", 840, 455)])


def final_checks():
    """Use retained filament for installed mass and the separate conservative bounds for tipping."""
    from math import hypot

    cad = json.loads((WORK / "cad_checks.json").read_text())
    fit = json.loads((WORK / "connection_audit.json").read_text())
    slices = json.loads((WORK / "tray_slices.json").read_text())
    prior_path = OUT / "Fixed_Chassis_Q2A_Imperial_Shop_Quote.zip"
    with ZipFile(prior_path) as archive:
        prior_cad = json.loads(archive.read("08_Connection_audit.json"))["cad_checks"]
    prior = prior_cad["screen"]
    screen = cad["screen"]
    base = screen["base_kg"]
    pair_g = sum(s["part_g"] for s in slices.values())
    old_g = sum(row["previous_g"] for row in fit["printed_trays"].values())
    base["kg"] = screen["base_without_prints_kg"]["kg"] + pair_g / 1000
    assert base["low"] <= base["kg"] <= base["high"]
    carrier = fit["orion_carrier"]
    carrier_removed_g = prior_cad["parts"]["C08"]["mass_g"] - cad["parts"]["C08"]["mass_g"]
    spacer_g = screen["purchased_orion_spacers_kg"] * 1000
    c10_gain_g = (cad["parts"]["C10"]["mass_g"] - prior_cad["parts"]["C10"]["mass_g"]) * cad["parts"]["C10"][
        "qty"
    ]
    deck_gain_g = cad["parts"]["C01"]["mass_g"] - prior_cad["parts"]["C01"]["mass_g"]
    net_g = old_g - pair_g + carrier_removed_g - deck_gain_g - spacer_g - c10_gain_g
    assert abs(prior["base_kg"]["kg"] - base["kg"] - net_g / 1000) < 0.0001
    first_moment = [0.0, 0.0]
    # Include the 210 g Orion moving to the aluminum tray, the two spacers and the C08 taps.
    ledger = json.loads((ROOT / "results/guided_lift/design_study.json").read_text())["mass_ledger"]
    bms_g = 1000 * next(row["kg"] for row in ledger if row["name"] == "Orion Jr 2 battery management unit")
    for axis in (0, 1):
        first_moment[axis] += bms_g * (carrier["installed_bms_mm"][axis] - carrier["previous_bms_mm"][axis])
        first_moment[axis] += spacer_g / 2 * sum(p[axis] for p in carrier["spacer_centers_mm"])
        first_moment[axis] += (
            cad["parts"]["C01"]["mass_g"] * carrier["deck_center_mm"][axis]
            - prior_cad["parts"]["C01"]["mass_g"] * carrier["previous_deck_center_mm"][axis]
        )
        first_moment[axis] += (
            cad["parts"]["C08"]["mass_g"] * carrier["carrier_mm"][axis]
            - prior_cad["parts"]["C08"]["mass_g"] * carrier["previous_carrier_mm"][axis]
        )
    for code, filename in TRAY_STLS.items():
        tray, result = fit["printed_trays"][code], slices[code]
        digest = sha256((PACK / "04_Print_mm" / filename).read_bytes()).hexdigest()
        assert digest == result["stl_sha256"] == tray["sha256"]
        assert 0 < result["part_g"] < cad["parts"][code]["mass_g"]
        cad["parts"][code]["solid_material_g"] = cad["parts"][code]["mass_g"]
        cad["parts"][code]["mass_g"] = result["part_g"]
        for axis in (0, 1):
            first_moment[axis] += (
                result["part_g"] * tray["center_mm"][axis]
                - tray["previous_g"] * tray["previous_center_mm"][axis]
            )
    cad["tray_revision"] = dict(
        slices=slices,
        previous_screen=prior,
        previous_pair_g=old_g,
        retained_pair_g=pair_g,
        tray_pair_saving_g=round(old_g - pair_g, 2),
        net_robot_saving_g=round(net_g, 2),
        centered_base_cg_shift_estimate_mm=hypot(*first_moment) / (1000 * base["kg"]),
        low_mass_above_adverse_min_kg=base["low"] - screen["adverse_minimum_base_kg"],
        c10_nominal_gain_g=round(c10_gain_g, 2),
        c10_deck_net_gain_g=round(deck_gain_g, 2),
        mass_basis="Retained PETG from P1S G-code. Lower restoring bound omits printed trays and BMS spacers. Twelve RAF posts are modeled symmetrically, with a conditional 0.360–0.420 kg lot mass. Weigh them at receipt. Estimated CG shift assumes a previously centered base. Cable-management hardware and cut harness use the existing remaining-equipment-and-fittings allowance. Verify dressed mass and CG.",
    )
    return cad


def package():
    from pypdf import PdfReader, PdfWriter

    doc = PdfReader(WORK / "guide_pages.pdf")
    expected_inch = {f"{code}_{name}_Q2B_in.dxf" for code, _, name, _ in PARTS if code in FLAT_IDS}
    if {p.name for p in (PACK / "03_Flat_profiles_inch").glob("*.dxf")} != expected_inch:
        raise ValueError("Generate all six installed CNC profiles before packaging.")
    expected_cnc = {
        f"{code}_{name}_Q2B_x{qty}.step"
        for code, _, name, qty in PARTS
        if code not in TRAY_STLS and code != "C10"
    }
    if {p.name for p in (PACK / "02_Machined_parts").glob("*.step")} != expected_cnc:
        raise ValueError("The CNC folder must contain exactly the 15 quoted part references.")
    if len(list((PACK / PURCHASED_DIR).glob(f"C10_*{C10_MPN}*.step"))) != 1:
        raise ValueError("The purchased C10 fit reference is missing or ambiguous.")
    writer = PdfWriter()
    # The shop excerpt also includes the U.S. stock sizes and CAM unit checks.
    for number in (3, 7, 8, 9, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24):
        page = writer.add_page(doc.pages[number - 1])
        # Keep supplier and shop URLs in the excerpt; navigation targets belong to the full guide.
        if "/Annots" in page:
            from pypdf.generic import ArrayObject, NameObject

            refs = [a for a in page["/Annots"] if a.get_object().get("/A", {}).get("/S") == "/URI"]
            page[NameObject("/Annots")] = ArrayObject(refs)
    with (PACK / "00_Quote_scope_and_part_register.pdf").open("wb") as stream:
        writer.write(stream)
    copyfile(REF / "NERO_LICENSE.txt", PACK / "NERO_mesh_license.txt")
    audit = json.loads((WORK / "connection_audit.json").read_text())
    if audit["step_sha256"] != sha256((PACK / STEP).read_bytes()).hexdigest():
        raise ValueError("Run the connection audit on the exported STEP before packaging.")
    audit["cad_checks"] = final_checks()
    (PACK / "08_Connection_audit.json").write_text(json.dumps(audit, indent=2))
    with ZipFile(ZIP, "w", ZIP_DEFLATED, compresslevel=7) as z:
        for path in sorted(PACK.rglob("*")):
            if path.is_file() and not path.name.startswith("."):
                z.write(path, path.relative_to(PACK))
    with ZipFile(ZIP) as z:
        assert z.testzip() is None
    # Embed the same files in the guide so readers off the project drive can extract them.
    final = PdfWriter(clone_from=doc)
    final.add_attachment(ZIP.name, ZIP.read_bytes())
    complete_pdf = WORK / "assembled_guide.pdf"
    with complete_pdf.open("wb") as stream:
        final.write(stream)
    copyfile(complete_pdf, PDF)
    copyfile(PACK / "10_Wiring_installation_reference/Cable_routes_top_view_in_REFERENCE_ONLY.dxf", ROUTING_DRAWING)
    print(ZIP)


def package_camera():
    """Publish the verified cloud camera revision and retain the direct alternative for the shop."""
    import subprocess
    from shutil import which

    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import ArrayObject, NameObject

    work = WORK.parent / "fixed_chassis_q2b_camera"
    kit = work / "11_Modular_camera"
    stem = "Fixed_Chassis_Q2B_Imperial"
    native = json.loads((work / "fusion_review.json").read_text())
    fit = json.loads((work / "camera_checks.json").read_text())
    install = json.loads((work / "installation.json").read_text())
    service = json.loads((work / "camera_service.json").read_text())
    step = work / (stem + ".step")
    assert native["step_sha256"] == fit["step_sha256"] == sha256(step.read_bytes()).hexdigest()
    assert native["cloud_reopened"] and native["archive_verified"] and native["motion_and_swap_verified"]
    assert len(native["views"]) == 7 and native["solids"] == fit["solids"] == 602
    doc = PdfReader(work / "guide_pages.pdf")
    assert len(doc.pages) == 29

    def excerpt(path, numbers):
        writer = PdfWriter()
        for n in numbers:
            page = writer.add_page(doc.pages[n - 1])
            if "/Annots" in page:
                kept = [a for a in page["/Annots"] if a.get_object().get("/A", {}).get("/S") == "/URI"]
                page[NameObject("/Annots")] = ArrayObject(kept)
        with path.open("wb") as stream:
            writer.write(stream)

    excerpt(kit / "Camera_mounts_wiring_and_checks.pdf", (26, 27, 28))
    excerpt(work / "00_Quote_scope_and_part_register.pdf", (3, 7, 8, 9, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24))
    for part in ("CAM01", "CAM02", "CAM03"):
        copyfile(work / "native_bodies" / (part + ".step"), kit / (part + "_station_datum_in.step"))
    kitdata = dict(
        camera_checks=fit,
        installation=install,
        service=service["additional_service_clearances_mm"],
        pcb_allowed_top_above_deck_mm=service["pcb_allowed_top_above_deck_mm"],
        p1s=json.loads((work / "camera_slices.json").read_text()),
        floor_visibility=json.loads((work / "optics.json").read_text()),
        native=native,
    )
    (kit / "Camera_verification.json").write_text(json.dumps(kitdata, indent=2))
    camera_zip = work / "Q2B_Modular_Camera_Kit.zip"
    with ZipFile(camera_zip, "w", ZIP_DEFLATED, compresslevel=7) as pack:
        for path in sorted(kit.glob("*")):
            if path.is_file() and not path.name.startswith("."):
                pack.write(path, path.name)
    original = work / "baseline" / ZIP.name
    with ZipFile(original) as old, ZipFile(work / ZIP.name, "w", ZIP_DEFLATED, compresslevel=7) as new:
        audit = json.loads(old.read("08_Connection_audit.json"))
        assert audit["step_sha256"] == fit["direct_sha256"] == sha256(old.read(STEP)).hexdigest()
        new.writestr("11_Modular_camera/Direct_full_robot_in.step", old.read(STEP))
        new.writestr("11_Modular_camera/Direct_reference_audit.json", old.read("08_Connection_audit.json"))
        for entry in old.namelist():
            if entry not in (STEP, "08_Connection_audit.json", "00_Quote_scope_and_part_register.pdf"):
                new.writestr(entry, old.read(entry))
        audit.update(
            step_sha256=fit["step_sha256"],
            occurrences=fit["occurrences"],
            wiring=service["wiring"],
            hardware=service["hardware"],
            arm_samples=fit["neutral_arm"],
            camera=kitdata,
        )
        cad = audit["cad_checks"]
        cad.update(
            phase1_occurrences=fit["occurrences"],
            reopened_solids=fit["solids"],
            exchange_check="All 127 retained occurrences and 13 neutral camera occurrences reimported. Bounds tolerance 0.002 mm, volume tolerance 0.03 cubic mm per occurrence.",
        )
        cad.pop("reimport_bbox_max_error_mm", None)
        cad["screen"]["configuration"] = (
            "Direct camera on the fixed chassis. See powered_screen for the pan and tilt configuration."
        )
        cad["powered_screen"] = {
            "base_kg_nominal": install["nominal_base_kg"],
            "with_nero_kg_nominal": install["nominal_with_arm_kg"],
            "tilt_and_8Nm_ratio": install["powered_adverse_ratio"],
            "basis": "See camera.installation for all three support edges and the two equipment mass bounds.",
        }
        cad["mating_axes"]["new camera interfaces excluding two previously counted deck axes"] = (
            install["matched_axes"] - 2
        )
        cad["services_camera_mm"] = service["additional_service_clearances_mm"]
        new.writestr("08_Connection_audit.json", json.dumps(audit, indent=2))
        new.write(step, STEP)
        new.write(work / "00_Quote_scope_and_part_register.pdf", "00_Quote_scope_and_part_register.pdf")
        for p in sorted(kit.glob("*")):
            if p.is_file() and not p.name.startswith("."):
                new.write(p, "11_Modular_camera/" + p.name)
    report = PdfWriter(clone_from=doc)
    report.add_attachment(ZIP.name, (work / ZIP.name).read_bytes())
    with (work / PDF.name).open("wb") as handle:
        report.write(handle)
    fusion_archive = work / (stem + ".f3d")
    for archive in (camera_zip, work / ZIP.name, fusion_archive):
        try:
            with ZipFile(archive) as z:
                assert z.testzip() is None
        except NotImplementedError:
            # Fusion uses ZIP method 93 (Zstandard), supported by Python 3.14.
            checker = which("python3.14")
            if archive != fusion_archive or not checker:
                raise
            subprocess.run(
                [
                    checker,
                    "-c",
                    "from sys import argv, exit; from zipfile import ZipFile; "
                    "exit(1 if ZipFile(argv[1]).testzip() else 0)",
                    str(archive),
                ],
                check=True,
            )
    assert bytes(PdfReader(work / PDF.name).attachments[ZIP.name][0]) == (work / ZIP.name).read_bytes()
    for path in (step, work / (stem + ".f3d"), work / PDF.name, work / ZIP.name, camera_zip):
        temp = OUT / (path.name + ".publishing")
        copyfile(path, temp)
        temp.replace(OUT / path.name)
    print("Published verified cloud version", native["version"], "to", OUT)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("build", "pictures", "package", "package-camera"))
    args = p.parse_args()
    {"build": build, "pictures": pictures, "package": package, "package-camera": package_camera}[args.action]()
