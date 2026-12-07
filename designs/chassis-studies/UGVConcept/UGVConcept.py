"""Build a UGV packaging concept in Fusion; run standalone for layout checks.

All dimensions below are millimetres. This is a direct-solid concept, not a
manufacturing model or a fully constrained parametric assembly. Rebuild after
editing dimensions. Fusion's run(context) creates a NEW document every time.
"""

from datetime import datetime
from html import escape
import json
from pathlib import Path
import traceback


ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
PARAMETERS = {
    "frame_length": 650.0,
    "frame_width": 460.0,
    "wheelbase": 500.0,
    "track": 580.0,
    "wheel_diameter": 250.0,
    "wheel_width": 70.0,
    "ground_clearance": 90.0,
    "frame_section": 30.0,
    "upper_frame_bottom": 215.0,
    "arm_plate_thickness": 10.0,
    "arm_reach": 580.0,
}
COLORS = {
    "frame": "#8d9aa8", "plate": "#c8d2dc", "wheel": "#273442",
    "battery": "#e4a338", "reserve": "#badde8", "pi": "#509c73",
    "arm": "#d96d43", "antenna": "#a68bc7",
}


def make_layout() -> list[dict]:
    """Define the same solids used by Fusion, the drawing and fit checks."""
    p = PARAMETERS
    length, width, rail = p["frame_length"], p["frame_width"], p["frame_section"]
    bottom, upper = p["ground_clearance"] + 6, p["upper_frame_bottom"]
    parts = []

    def box(name, group, center, size, role="physical"):
        parts.append(dict(name=name, group=group, shape="box", center=center,
                          size=size, role=role))

    def cylinder(name, group, start, end, radius, role="physical"):
        parts.append(dict(name=name, group=group, shape="cylinder", start=start,
                          end=end, radius=radius, role=role))

    box("Lower tray - 6 mm concept", "plate", (0, 0, bottom - 3), (length, width, 6))
    for level, z in (("Lower", bottom), ("Upper", upper)):
        for side in (-1, 1):
            box(f"{level} side rail {side}", "frame", (0, side * (width-rail)/2, z+rail/2),
                (length, rail, rail))
            box(f"{level} end rail {side}", "frame", (side * (length-rail)/2, 0, z+rail/2),
                (rail, width-2*rail, rail))
    for x in (-length/2+rail/2, length/2-rail/2):
        for y in (-width/2+rail/2, width/2-rail/2):
            height = upper-bottom-rail
            box(f"Corner post {x:g} {y:g}", "frame", (x, y, bottom+rail+height/2),
                (rail, rail, height))
    for x in (-75, 75):
        box(f"Arm crossmember {x}", "frame", (x, 0, upper+rail/2),
            (rail, width-2*rail, rail))
    deck = upper+rail
    plate_thickness = p["arm_plate_thickness"]
    box("Arm adapter BLANK - holes pending drawing", "plate", (0, 0, deck+plate_thickness/2),
        (220, 220, plate_thickness))
    for side in (-1, 1):
        cover_length = length/2-115
        box(f"Removable access cover {side}", "plate", (side*(115+cover_length/2), 0, deck+1.5),
            (cover_length, width, 3))
    for side in (-1, 1):
        box(f"Battery tray {side}", "plate", (0, side*60, bottom+1.5), (220, 65, 3))
        box(f"Zeee 4S battery {side} - verified body size", "battery",
            (0, side*60, bottom+5+21), (169, 48, 42))
        box(f"Battery service volume {side}", "reserve", (10, side*60, bottom+3+30),
            (210, 65, 60), "battery_clearance")
    for x in (-p["wheelbase"]/2, p["wheelbase"]/2):
        for side in (-1, 1):
            y = side*p["track"]/2
            cylinder(f"Wheel envelope {x:g} {side}", "wheel",
                     (x, y-p["wheel_width"]/2, p["wheel_diameter"]/2),
                     (x, y+p["wheel_width"]/2, p["wheel_diameter"]/2),
                     p["wheel_diameter"]/2, "wheel_envelope")
            box(f"Drive module bay {x:g} {side}", "reserve", (x, side*140, 166),
                (120, 120, 80), "equipment_clearance")
    box("Pi 5 cooling and connector bay", "reserve", (-235, 0, 162.5),
        (140, 140, 65), "equipment_clearance")
    box("Raspberry Pi 5 PCB outline only", "pi", (-235, 0, 141), (85, 56, 2))
    box("Motor driver bay", "reserve", (235, 0, 162.5), (140, 140, 65), "equipment_clearance")
    box("DC converters and protection bay", "reserve", (0, -155, 162.5),
        (170, 90, 85), "equipment_clearance")
    box("Future electronics bay", "reserve", (0, 155, 166), (170, 90, 80), "equipment_clearance")
    box("Rigid IMU mounting tray - support TBD", "plate", (0, 0, 167.5), (60, 60, 3))
    box("IMU bay", "reserve", (0, 0, 184), (60, 60, 30), "equipment_clearance")
    # This base and the three links ONLY identify the arm location visually.
    # They do not represent NERO geometry, joints, swept volume or its CG.
    cylinder("NERO base PROXY - replace with OEM CAD", "arm", (0, 0, deck+plate_thickness),
             (0, 0, deck+80), 65, "illustration")
    points = [(0, 0, deck+80), (40, 0, deck+280), (220, 0, deck+390), (285, 0, deck+390)]
    for i in range(3):
        cylinder(f"NERO illustrative link {i+1}", "arm", points[i], points[i+1],
                 26 if i < 2 else 20, "illustration")
    cylinder("Optional rear RTK mast - collision review required", "antenna",
             (-290, 0, deck+3), (-290, 0, deck+353), 10, "illustration")
    cylinder("RTK antenna envelope", "antenna", (-290, 0, deck+353),
             (-290, 0, deck+388), 60, "illustration")
    return parts


def check_layout(parts: list[dict]) -> dict:
    """Check box reserves and a conservative level-ground tipping scenario.

    This is a packaging check, not CAD interference or structural validation.
    The tipping screen treats the entire arm plus 3 kg payload at 580 mm.
    """
    p = PARAMETERS
    for part in parts:
        if part["shape"] == "box":
            assert min(part["size"]) > 0, part["name"]
        else:
            assert part["radius"] > 0 and part["start"] != part["end"], part["name"]
    reserves = [s for s in parts if s["role"] in ("equipment_clearance", "battery_clearance")]
    for i, a in enumerate(reserves):
        for b in reserves[i+1:]:
            overlap = all(abs(a["center"][k]-b["center"][k]) <
                          (a["size"][k]+b["size"][k])/2-1e-6 for k in range(3))
            assert not overlap, f"Reserved bays overlap: {a['name']} / {b['name']}"
        for structure in (s for s in parts if s["group"] in ("frame", "plate")):
            overlap = all(abs(a["center"][k]-structure["center"][k]) <
                          (a["size"][k]+structure["size"][k])/2-1e-6 for k in range(3))
            assert not overlap, f"Bay intersects structure: {a['name']} / {structure['name']}"
    for side in (-1, 1):
        body = next(s for s in parts if s["name"] == f"Zeee 4S battery {side} - verified body size")
        bay = next(s for s in parts if s["name"] == f"Battery service volume {side}")
        assert all(abs(body["center"][k]-bay["center"][k])+body["size"][k]/2 <=
                   bay["size"][k]/2 for k in range(3)), "Battery does not fit its reserved bay"
    lateral_gap = (p["track"]-p["wheel_width"]-p["frame_width"])/2
    assert lateral_gap >= 20, "Insufficient wheel/frame gap for this concept"
    base_mass, extended_mass, target_ratio = 18.0, 4.8+3.0, 1.5
    reach = p["arm_reach"]/1000
    tipping = {}
    for name, half_span in (("front_rear", p["wheelbase"]/2000), ("side", p["track"]/2000)):
        overturning = extended_mass*9.81*(reach-half_span)
        restoring = base_mass*9.81*half_span
        tipping[name] = {
            "restoring_Nm": round(restoring, 2), "overturning_Nm": round(overturning, 2),
            "static_moment_ratio": round(restoring/overturning, 3),
            "min_centered_base_mass_kg_for_ratio_1_5": round(target_ratio*extended_mass*(reach-half_span)/half_span, 2),
        }
    return {
        "status": "PASS: reserve boxes disjoint, clear of represented structure, battery fit and wheel gap",
        "solid_count": len(parts), "frame_mm": [p["frame_length"], p["frame_width"]],
        "wheel_envelope_mm": [p["wheelbase"]+p["wheel_diameter"], p["track"]+p["wheel_width"]],
        "wheel_to_frame_gap_mm": lateral_gap, "battery_pair_mass_kg": 1.426,
        "nominal_battery_energy_Wh": 296, "assumed_centered_base_mass_kg": base_mass,
        "tipping_screen": tipping,
        "limitations": ["Base mass is assumed, not measured or calculated from CAD.",
                        "Tipping calculation is stationary on level ground with all four wheels supported.",
                        "3 kg at 580 mm is a design stress case, not a verified arm load rating at that pose.",
                        "No slope, acceleration, joint torque, impact, flexure or fastener validation.",
                        "No arm/mast sweep, wheel deformation or actual motor interface checks.",
                        "Bay checks exclude intended nested component envelopes and illustrative geometry."]}


def write_preview(parts: list[dict]) -> Path:
    """Write a dependency-free vector drawing from the concept geometry."""
    RESULTS.mkdir(parents=True, exist_ok=True)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="1080" viewBox="0 0 1440 1080">',
           '<style>text{font-family:Arial,sans-serif;fill:#213246} .small{font-size:17px} .note{font-size:18px}</style>',
           '<rect width="1440" height="1080" fill="#f4f7fa"/>',
           '<text x="55" y="58" font-size="30" font-weight="bold">NERO mobile base / concept 01</text>',
           '<text x="55" y="90" font-size="19">Mixed indoor + outdoor use · 4WD skid steer · all dimensions in mm</text>',
           '<rect x="45" y="115" width="1350" height="835" rx="16" fill="white"/>']
    def text(x, y, value, size=17, anchor="start"):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}">{escape(value)}</text>')
    def rect(x, y, w, h, color, opacity=1, dashed=False):
        dash = ' stroke-dasharray="5 4"' if dashed else ''
        svg.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{color}" '
                   f'fill-opacity="{opacity}" stroke="#34495d" stroke-width="1.2"{dash}/>')
    # Top view: covers and arm links suppressed to expose packaging.
    cx, cy, scale = 405, 448, 0.79
    text(75, 153, "TOP / covers removed", 23)
    for part in parts:
        if part["shape"] != "box" or part["group"] == "arm" or "cover" in part["name"]:
            continue
        x,y,z = part["center"]
        l,w,h = part["size"]
        if part["group"] == "plate" and "Arm adapter" not in part["name"] and "Lower tray" not in part["name"]:
            continue
        if part["group"] == "frame" and ("Lower" in part["name"] or "Corner" in part["name"]):
            continue
        rect(cx+(x-l/2)*scale, cy-(y+w/2)*scale, l*scale,w*scale,COLORS[part["group"]],
             0.35 if part["group"] in ("reserve", "plate") else 0.9, part["group"]=="reserve")
    p=PARAMETERS
    for x in (-p["wheelbase"]/2,p["wheelbase"]/2):
        for y in (-p["track"]/2,p["track"]/2):
            rect(cx+(x-p["wheel_diameter"]/2)*scale,cy-(y+p["wheel_width"]/2)*scale,
                 p["wheel_diameter"]*scale,p["wheel_width"]*scale,COLORS["wheel"])
    text(cx, cy-4, "ARM / IMU", 16, "middle")
    text(cx, cy-48, "Battery 1", 14, "middle")
    text(cx, cy+52, "Battery 2", 14, "middle")
    text(cx-235*scale, cy+8, "Pi 5", 17, "middle")
    text(cx+235*scale, cy+8, "Driver", 17, "middle")
    text(cx,cy-155*scale+6,"Expansion",15,"middle")
    text(cx,cy+155*scale+6,"Power",15,"middle")
    for x in (-250,250):
        for y in (-140,140):
            text(cx+x*scale,cy-y*scale+5,"Drive bay",14,"middle")
    text(cx, 180, "750 overall length / 500 wheelbase",18,"middle")
    text(cx, 752, "650 overall width / 580 track",18,"middle")
    text(cx, 781, "Frame: 650 × 460 / wheel-to-frame gap: 25",17,"middle")
    text(680, 448, "FRONT →",17)
    # Side view: geometric arm illustration, not an OEM model.
    sx, ground, side_scale = 1060, 710, 0.67
    text(815,153,"SIDE / schematic arm",23)
    for part in parts:
        group=part["group"]
        if part["shape"]=="box":
            if group=="reserve" or "Pi" in part["name"]:
                continue
            x,y,z=part["center"]
            l,w,h=part["size"]
            rect(sx+(x-l/2)*side_scale,ground-(z+h/2)*side_scale,
                 l*side_scale,h*side_scale,COLORS[group],0.8)
        elif group=="wheel":
            if part["start"][1]<0:
                continue
            x,y,z=part["start"]
            svg.append(f'<circle cx="{sx+x*side_scale}" cy="{ground-z*side_scale}" r="{part["radius"]*side_scale}" fill="{COLORS[group]}"/>')
        elif part["start"][0] == part["end"][0]:
            a,b=part["start"],part["end"]
            rect(sx+(a[0]-part["radius"])*side_scale,ground-max(a[2],b[2])*side_scale,
                 2*part["radius"]*side_scale,abs(b[2]-a[2])*side_scale,COLORS[group])
        else:
            a,b=part["start"],part["end"]
            svg.append(f'<line x1="{sx+a[0]*side_scale}" y1="{ground-a[2]*side_scale}" '
                       f'x2="{sx+b[0]*side_scale}" y2="{ground-b[2]*side_scale}" '
                       f'stroke="{COLORS[group]}" stroke-width="{2*part["radius"]*side_scale}" stroke-linecap="round"/>')
    svg.append(f'<path d="M790 {ground} H1360" stroke="#8d9aa8" stroke-width="2"/>')
    text(1060,750,"250 Ø tires / 90 ground clearance",17,"middle")
    arm_surface=p["upper_frame_bottom"]+p["frame_section"]+p["arm_plate_thickness"]
    text(1060,780,f"Arm mounting surface: {arm_surface:g} above ground",17,"middle")
    text(820,185,"Rear antenna position is provisional",17)
    text(820,211,"Check arm sweep before locating mast",17)
    text(820,237,"Orange links show placement only",17)
    text(820,263,"NERO CAD and bolt pattern pending",17)
    legend=[("battery","Fixed battery bodies"),("reserve","Reserved module space"),("arm","Arm location only"),("antenna","RTK option")]
    for i,(group,label) in enumerate(legend):
        x=80+i*325
        rect(x,846,22,22,COLORS[group])
        text(x+34,864,label,17)
    text(80,913,"Concept packaging only. Motor interfaces, retention, weather protection and structural sizing remain open.",18)
    text(55,994,"Stability screen: assume an 18 kg centered base, excluding arm + payload. This mass is NOT yet established.",18)
    text(55,1026,"Verify mass, center of gravity, slopes and arm motion before fabrication. Drawing is not a load or terrain rating.",18)
    svg.append('</svg>')
    output=RESULTS/"UGV_concept_layout.svg"
    output.write_text("\n".join(svg),encoding="utf-8")
    return output


def run_concept_v1(context) -> None:
    """Fusion entry point: create editable grouped solids and local exports."""
    import adsk.core
    import adsk.fusion

    app=adsk.core.Application.get()
    ui=app.userInterface
    try:
        parts=make_layout()
        check_layout(parts)
        doc=app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design=adsk.fusion.Design.cast(app.activeProduct)
        design.designType=adsk.fusion.DesignTypes.DirectDesignType
        design.unitsManager.distanceDisplayUnits=adsk.fusion.DistanceUnits.MillimeterDistanceUnits
        root=design.rootComponent
        doc.name="UGV Concept 01 - packaging only"
        manager=adsk.fusion.TemporaryBRepManager.get()
        components={}
        for part in parts:
            group=part["group"]
            if group not in components:
                occurrence=root.occurrences.addNewComponent(adsk.core.Matrix3D.create())
                occurrence.component.name=group.upper()+" - concept"
                components[group]=occurrence.component
            component=components[group]
            if part["shape"]=="box":
                oriented=adsk.core.OrientedBoundingBox3D.create(
                    adsk.core.Point3D.create(*(v/10 for v in part["center"])),
                    adsk.core.Vector3D.create(1,0,0),adsk.core.Vector3D.create(0,1,0),
                    *(v/10 for v in part["size"]))
                temporary=manager.createBox(oriented)
            else:
                temporary=manager.createCylinderOrCone(
                    adsk.core.Point3D.create(*(v/10 for v in part["start"])),part["radius"]/10,
                    adsk.core.Point3D.create(*(v/10 for v in part["end"])),part["radius"]/10)
            body=component.bRepBodies.add(temporary)
            if not body:
                raise RuntimeError(f"Fusion failed to create {part['name']}")
            body.name=part["name"]
            body.attributes.add("UGVConcept","role",part["role"])
            if group=="reserve":
                body.opacity=0.25
        # The ring is a horizontal reference reach only, not a collision envelope.
        sketch=root.sketches.add(root.xYConstructionPlane)
        sketch.name="580 mm reach reference on ground - NOT swept volume"
        circle=sketch.sketchCurves.sketchCircles.addByCenterRadius(
            adsk.core.Point3D.create(0,0,0),PARAMETERS["arm_reach"]/10)
        circle.isConstruction=True
        sketch.isVisible=False
        app.activeViewport.fit()
        RESULTS.mkdir(parents=True,exist_ok=True)
        stamp=datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        stem=RESULTS/f"UGV_concept_{stamp}"
        exports=design.exportManager
        archive=exports.createFusionArchiveExportOptions(str(stem.with_suffix('.f3d')))
        step=exports.createSTEPExportOptions(str(stem.with_suffix('.step')))
        for options in (archive,step):
            if not exports.execute(options):
                raise RuntimeError("Fusion export failed; new document remains open.")
        ui.messageBox(f"Created {len(parts)} concept solids in a new design.\n\nSaved F3D and STEP in:\n{RESULTS}\n\nDirect solids; not a fabrication-ready assembly. See README.md.")
    except Exception:
        RESULTS.mkdir(parents=True,exist_ok=True)
        error=traceback.format_exc()
        (RESULTS/"fusion_error.log").write_text(error,encoding="utf-8")
        ui.messageBox("Concept generation did not finish.\n"+error)


def main() -> None:
    """Create a checked layout preview without requiring Fusion or packages."""
    parts=make_layout()
    report=check_layout(parts)
    output=write_preview(parts)
    (RESULTS/"concept_checks.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    print(report["status"])
    print(f"Drawing: {output}")
    print(json.dumps(report["tipping_screen"],indent=2))


def run(context) -> None:
    """Build the current revision through the already registered Fusion script."""
    import importlib.util
    path = Path(__file__).with_name("detailed.py")
    spec = importlib.util.spec_from_file_location("ugv_detailed", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.run(context)


if __name__=="__main__":
    main()
