"""Render the mechanical review views or build the six-page guided lift advisor supplement."""

import argparse
import json
from math import cos, radians, sin

import guided_lift as model

PDF = model.OUT / "NERO_Guided_Lift_Advisor_Review.pdf"


def render_views():
    from packet import render_views as render

    for folder, name, view, mode, width, height in (
        ("raised", "raised_view", (0.62, -1.8, 0.38), "extended", 950, 1280),
        ("foundation", "base_view", (1.22, -1.63, 1.45), "base", 1180, 830),
    ):
        render(
            model.TMP / folder,
            model.ROOT / "tmp/greenhouse/low",
            [(model.TMP / (name + ".png"), view, mode, width, height)],
        )


def side_views():
    """Project the parked chassis and the full-reach NERO mesh onto the X-Z plane."""
    import numpy as np
    from PIL import Image, ImageDraw

    def project(parts, bounds):
        xmin, zmin, xmax, zmax = bounds
        pixels_per_mm = 1.5
        im = Image.new("RGBA", (round((xmax - xmin) * pixels_per_mm), round((zmax - zmin) * pixels_per_mm)))
        draw = ImageDraw.Draw(im)
        faces, tones = [], []
        for tris, tint in parts:
            normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
            normal /= np.maximum(np.linalg.norm(normal, axis=1)[:, None], 1e-12)
            normal[normal[:, 1] > 0] *= -1
            shade = 0.69 + 0.31 * np.clip(normal @ [-0.35, -0.55, 0.76], 0, 1)
            rgb = bytes.fromhex(tint.lstrip("#"))
            tones.append((shade[:, None] * list(rgb)).astype("uint8"))
            faces.append(tris)
        tris, colors = np.concatenate(faces), np.concatenate(tones)
        xy = (tris[:, :, [0, 2]] - [xmin, zmax]) * [pixels_per_mm, -pixels_per_mm]
        for i in np.argsort(-tris[:, :, 1].mean(axis=1)):
            draw.polygon(xy[i].flatten().tolist(), fill=tuple(colors[i]))
        return im

    folder = model.TMP / "foundation"
    parts = []
    with np.load(folder / "meshes.npz") as meshes:
        for key, _, color, matrix, group in json.loads((folder / "scene.json").read_text()):
            if group == "Lift foundation":
                continue
            tf = np.asarray(matrix)
            bodies = (
                [("wheel_metal", "#a5b4bc"), ("wheel_rubber", "#333d47")]
                if key == "wheel"
                else [(key, color)]
            )
            for body, tint in bodies:
                parts.append((meshes[body] @ tf[:3, :3].T + tf[:3, 3] + [0, 0, 2], tint))
    chassis = project(parts, (-450, 0, 450, 450))
    facet = np.dtype([("normal", "<f4", 3), ("vertices", "<f4", (3, 3)), ("attribute", "<u2")])
    source = model.ROOT / "results/tri_omni_A2/NERO_full_reach_mm.stl"
    arm = np.frombuffer(source.read_bytes(), dtype=facet, offset=84)["vertices"] - [0, 0, 267]
    return chassis, project([(arm, "#9aa9b1")], (-620, 0, 60, 190))


def report():
    from greenhouse_report import Report, W, H, L, R, TEAL, GRAY, WHITE, RUST, colour
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    from reportlab.pdfbase import pdfmetrics

    d = json.loads((model.OUT / "design_study.json").read_text())
    dim, force, tip = d["dimensions"], d["up_down"], d["proposed_stability"]
    rows = d["mass_ledger"]
    by_key = {row["key"]: row for row in rows}
    checks = d["cad_checks"]
    fabricated_al = checks[-1]["fabricated_aluminium_kg"]
    urls = d["sources"]
    paper = "#f5f7f5"
    gold = "#b77543"

    class Review(Report):
        def __init__(self):
            self.c = canvas.Canvas(str(PDF), pagesize=(W, H), pageCompression=1)
            self.c.setTitle("Guided lift for the NERO greenhouse robot")
            self.c.setAuthor("Greenhouse mobile manipulation project")
            self.page = 0

        def start(self, title, sub):
            if self.page:
                self.c.showPage()
            self.page += 1
            self.c.bookmarkPage(f"review-{self.page}")
            self.c.addOutlineEntry(title, f"review-{self.page}", 0)
            self.rect(0, 0, W, H, WHITE)
            self.text(L, 582, "GREENHOUSE MOBILE MANIPULATION", 8, "AB", TEAL)
            self.text(R, 582, "A2 DESIGN STUDY    /    3 DECEMBER 2026", 8, "AB", GRAY, "right")
            self.line(L, 571, R, 571)
            self.text(L, 533, title, 27, "AB")
            self.text(L, 510, sub, 11, "AR", GRAY)
            self.line(L, 34, R, 34)
            self.text(L, 18, "NERO guided lift   /   Prototype engineering review", 8, "AR", GRAY)
            self.text(R, 18, f"{self.page}  /  6", 8, "AB", TEAL, "right")

        def field(self, x, y, w, label, value):
            self.text(x, y + 33, value, 23, "AB", TEAL)
            self.p(x, y + 22, w, label.replace("\n", "<br/>"), 9.4, 12, GRAY)

        def path(self, pts, fill, stroke, width=1):
            p = self.c.beginPath()
            p.moveTo(*pts[0])
            for pt in pts[1:]:
                p.lineTo(*pt)
            p.close()
            self.c.setFillColor(colour(fill))
            self.c.setStrokeColor(colour(stroke))
            self.c.setLineWidth(width)
            self.c.drawPath(p, fill=1, stroke=1)

    p = Review()
    p.start(
        "A guided lift for the NERO",
        "A 0.900 m (35.4 in) vertical axis for a triangular omnidirectional robot working from a greenhouse aisle.",
    )
    p.rect(L, 179, 350, 311, paper)
    p.rect(396, 179, R - 396, 311, paper)
    p.text(52, 468, "NERO at full horizontal reach", 12, "AB")
    p.text(410, 468, "Base with removable electronics plates", 12, "AB")
    p.img(model.TMP / "raised_view.png", 60, 192, 308, 267, paper)
    p.img(model.TMP / "base_view.png", 402, 205, 343, 241, paper)
    p.text(52, 187, "Bare wrist at full reach on three parking feet.", 8, "AR", GRAY)
    p.text(410, 187, "Lift removed to show the cassette and battery layout.", 8, "AR", GRAY)
    p.field(40, 99, 170, "NERO and both batteries\ninstalled", f"{d['no_flange_payload_kg']:.2f} kg")
    p.field(220, 99, 162, "Robot with 3.00 kg total\nat the wrist", f"{d['loaded_kg']:.2f} kg")
    p.field(400, 99, 161, "Vertical travel\n35.43 inches", "0.900 m")
    p.field(580, 99, 165, "Mobile base footprint\n715 × 798 mm", "28.1 × 31.4 in")
    for x in (207, 386, 566):
        p.line(x, 97, x, 151)
    p.line(L, 90, R, 90)
    p.text(
        L,
        76,
        f"NERO  {by_key['arm']['kg']:.2f} kg      /      Two batteries  {by_key['a2_5']['kg']:.3f} kg      /      Fabricated aluminium  {fabricated_al:.2f} kg",
        9.5,
        "AB",
        TEAL,
    )
    p.p(
        L,
        67,
        R - L,
        "Three nested aluminium sections carry the bending load while the actuator raises the arm. "
        "Full reach assumes a leveled, parked base. The 3.00 kg wrist allowance includes the tool, adapter and object. "
        "Masses and operating margins are prototype estimates.",
        10.2,
        14,
    )

    p.start(
        "Arm reach with and without the lift",
        "Three side elevations show the same arm pose at 580 mm horizontal wrist reach.",
    )
    p.rect(L, 177, 325, 311, paper)
    p.text(49, 468, "Height from greenhouse floor", 12, "AB")
    p.text(49, 452, "Same scale and chassis. Height to the bare wrist.", 8.6, "AR", GRAY)
    floor_y, scale = 218, 0.082

    def z(height):
        return floor_y + height * scale

    p.text(62, 432, "m", 8.5, "AB", GRAY, "right")
    p.text(88, 432, "in", 8.5, "AB", GRAY, "right")
    p.line(94, floor_y, 94, z(2250), "#809893", 0.8)
    for h in range(0, 2251, 250):
        y_tick = z(h)
        major = h % 500 == 0
        p.line(91 if major else 92, y_tick, 355 if major else 97, y_tick, "#d1ddd8", 0.55)
        if major:
            p.text(62, y_tick - 2.5, f"{h / 1000:.2f}", 8, "AR", GRAY, "right")
            p.text(88, y_tick - 2.5, f"{h / 25.4:.1f}", 8, "AR", GRAY, "right")

    # Compare all poses on the guided chassis with the feet 2 mm below the wheel datum.
    fixed_face = 2 + 171 + 60 + 12  # deck top, greenhouse pillars and T02
    wrist_offset = dim["wrist_parked_mm"][0] - dim["face_parked_mm"][0]
    faces = [fixed_face, *dim["face_parked_mm"]]
    chassis, arm = map(ImageReader, side_views())
    for ax, face, label, stroke in zip(
        (153, 238, 322), faces, ("Fixed arm", "Lift lowered", "Lift raised"), (None, 0, 900)
    ):
        wrist = face + wrist_offset
        p.c.drawImage(chassis, ax - 450 * scale, floor_y, 900 * scale, 450 * scale, mask="auto")
        if stroke is not None:
            for dia, bottom, fill in zip(
                model.WIDTHS, (287, 295 + stroke / 2, 303 + stroke), ("#436c70", "#78a09c", "#b7c9bf")
            ):
                p.rect(ax - dia * scale / 2, z(bottom), dia * scale, 700 * scale, fill)
            p.line(ax + 6, z(314), ax + 6, z(984 + stroke), gold, 2)
        p.rect(ax - 8, z(face - 12), 16, 1.6, gold)
        p.c.drawImage(arm, ax - 620 * scale, z(face), 680 * scale, 190 * scale, mask="auto")
        p.text(ax - 580 * scale, z(wrist) + 7, f"{wrist / 1000:.3f} m / {wrist / 25.4:.1f} in", 8, "AB", TEAL)
        p.text(ax - 13, 199, label, 9.5, "AB", GRAY, "center")
    p.line(94, floor_y, 355, floor_y, "#9bb1ac", 0.8)
    p.text(49, 183, "Parked on three feet. Labels mark the bare wrist.", 8.2, "AR", GRAY)
    p.section(L, 157, "What the lift adds")
    p.p(
        L,
        144,
        323,
        "The fixed T02 plate on the greenhouse chassis puts the arm mount at 0.245 m (9.6 in). "
        "The guided lift puts it at 1.015 m (40.0 in) lowered and 1.915 m (75.4 in) raised. "
        "At the same reach, the wrist gains <b>0.770 m (30.3 in)</b> with the lift installed "
        "and <b>1.670 m (65.7 in)</b> with it fully raised, including 0.900 m (35.4 in) of travel. "
        "The retracted mast stack is 0.768 m (30.2 in). Gripper geometry determines grasp height. "
        "Fixed-arm fit and stability still require verification.",
        9.7,
        13,
    )

    X = 375
    p.section(X, 468, "Actuator and guide")
    y = p.p(
        X,
        456,
        R - X,
        "The 24 V GeMing HTA23 is catalogued at 2.7 kg and 600 N push for 0.900 m (35.4 in) stroke. "
        "At this stroke its larger tabulated configuration allows 16 N·m moving and 32 N·m static on the weaker axis. "
        f"The NERO and its wrist load alone can impose {d['arm_payload_moment_Nm']:.1f} N·m at the mount. "
        "Pinned ends transfer axial force to a separately guided head.",
        10,
        14,
    )
    p.source(X, y - 14, "GeMing stroke and moment table, p. 7", urls["sheet"])
    y -= 45
    p.section(X, y, "Guide geometry")
    y = (
        p.p(
            X,
            y - 10,
            R - X,
            "Use 700 mm lengths of 3½, 3 and 2½ in square 6061-T6 tube with ⅛ in walls. "
            "An opposed cable or belt synchronizer advances the middle stage by half the head travel. "
            "Each joint travels 450 mm. Stops at 455 mm leave at least 237 mm of overlap and a 200 mm shoe-center span. "
            "Adjustable four-face shoes carry bending and restrain rotation. A bolted outer socket and an internal head plug transfer load to both adapter plates.",
            10,
            14,
        )
        - 21
    )
    p.section(X, y, "Moving vertically with the joints held")
    y = (
        p.p(
            X,
            y - 10,
            R - X,
            "At 10 mm/s and 0.10 m/s² commanded acceleration, the sizing case uses 25 kg moving, "
            "a 55 N·m external guide moment before drive thrust, a 75 mm drive offset, 20 N auxiliary drag and 25–35 N "
            "from two downward return springs. Estimated upward thrust is "
            f"{force['up_N']:.0f} N and full-load descent maintains at least {force['descent_compression_floor_N']:.0f} N "
            "of compression. A full stroke takes about 90 s plus ramps.",
            10,
            14,
        )
        - 19
    )
    p.p(
        X,
        y,
        R - X,
        "Acceptance requires breakaway friction ≤0.12 on the installed surfaces and peak thrust ≤480 N. "
        "At friction 0.15, the estimate reaches 499 N and gravity return is no longer assured. Measure both directions.",
        9.5,
        13,
        TEAL,
    )

    p.start(
        "Parked stability and aisle access",
        "The limiting tip direction is perpendicular to the nearest line between two feet.",
    )
    p.rect(L, 166, 327, 322, paper)
    p.text(51, 467, "Plan view", 12, "AB")
    p.text(51, 451, "Foot centers define the support triangle.", 8.7, "AR", GRAY)
    cx, cy, sc = 202, 305, 0.305

    def pt(x, y):
        return (cx + x * sc, cy + y * sc)

    def rotate_point(r, t, a):
        return r * cos(radians(a)) - t * sin(radians(a)), r * sin(radians(a)) + t * cos(radians(a))

    outline = [pt(*rotate_point(346, t, a)) for a in (0, 120, 240) for t in (-90, 90)]
    p.path(outline, "#dee6e2", "#adbfba")
    for a in (0, 120, 240):
        wheel = [pt(*rotate_point(r, t, a)) for r, t in ((357, -93), (401.5, -93), (401.5, 93), (357, 93))]
        p.path(wheel, "#74898b", "#536c6c")
    feet = [pt(*point) for point in dim["foot_centres_mm"]]
    for a, b in zip(feet, feet[1:] + feet[:1]):
        p.line(*a, *b, TEAL, 1.8)
    for xx, yy in feet:
        p.dot(xx, yy, 25 * sc, TEAL)
        p.dot(xx, yy, 2.2, WHITE)
    p.dot(cx, cy, 3, gold)
    # Distance to the midpoint of one support edge approximates its effective tipping lever.
    a, b = feet[0], feet[1]
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    p.line(cx, cy, mx, my, gold, 1.25)
    p.text(cx + 9, (cy + my) / 2, "170 mm*", 8.2, "AB", RUST)
    p.text(51, 180, "*Effective edge distance includes a 5 mm allowance.", 8, "AR", GRAY)
    p.section(L, 139, "Working from a 36 in aisle")
    p.p(
        L,
        125,
        325,
        "With the robot aligned along the aisle, its 715 mm width leaves about 199 mm overall in a 914 mm aisle. "
        "Allow 75 mm on each side. At a 75 mm gap to the bench, the horizontal wrist reaches about 192 mm (7.6 in) past "
        "the bench edge. Survey foliage, pipes, doorways and headlands.",
        9.8,
        13.5,
    )

    p.section(386, 467, "Three parking-foot extensions")
    y = p.p(
        386,
        454,
        368,
        "Move each existing screw foot 76 mm along the local tangent. Fit three 12 mm aluminium brackets to the reinforced "
        "deck lands. The two bolt rows at each root sit 19 mm apart. Raise one contactor 16 mm and shift it 7 mm inward "
        "and 10 mm sideways for bracket and antenna clearance.",
        10,
        14,
    )
    y -= 18
    p.section(386, y, "Restoring moment / overturning moment")
    y -= 14
    for title, num in (
        ("Leveled, arm held at full reach", tip["hold"]),
        ("Leveled, moving the lift with arm extended", tip["moving"]),
    ):
        p.rect(386, y - 27, 368, 27, paper)
        p.text(396, y - 17, title, 9.2)
        p.text(R - 10, y - 18, f"{num:.2f}", 13, "AB", TEAL, "right")
        y -= 30
    y -= 5
    y = (
        p.p(
            386,
            y,
            368,
            "Project target ≥1.50 in every azimuth. All three feet carry load, wheels clear the ground and measured true tilt is ≤0.20°. "
            "The model uses a 20 mm non-arm center-of-mass offset, a 5 mm foot allowance, a total 8 N·m disturbance and a 2.80 m (110.2 in) force-height bound. "
            "An additional 10 mm covers horizontal arm and payload displacement from alignment or flex.",
            10,
            14,
        )
        - 18
    )
    y = (
        p.p(
            386,
            y,
            368,
            f"The conservative restoring moment is {tip['restore_Nm']:.1f} N·m. Destabilizing terms are "
            f"{tip['gravity_tip_Nm']:.1f} N·m from gravity, {tip['tilt_Nm']:.1f} N·m from tilt, {tip['compliance_Nm']:.2f} N·m from flex and 8.0 N·m for disturbances. "
            f"The moving case adds {tip['accel_Nm']:.2f} N·m. "
            "Travel between stations with the lift down and the arm stowed.",
            9.6,
            13,
        )
        - 12
    )
    p.p(
        386,
        y,
        368,
        "A 1 kN trial load on one extension gives 86 MPa nominal bending stress in the 12 mm plate. Proof-test the deck lands, bolts and foot holder together. "
        "Active harvesting forces, sudden stops and wheel-supported full reach require separate load cases.",
        9.6,
        13,
        TEAL,
    )

    p.start(
        "Installed mass by component",
        "Installed quantities are combined on each line and ranked by total mass, reading down the left column first.",
    )
    p.field(40, 451, 164, "Complete robot, bare flange", f"{d['no_flange_payload_kg']:.2f} kg")
    p.field(220, 451, 164, "NERO assembly", f"{by_key['arm']['kg']:.2f} kg")
    p.field(399, 451, 164, "Two battery packs together", f"{by_key['a2_5']['kg']:.3f} kg")
    p.field(577, 451, 165, "Fabricated aluminium¹", f"{fabricated_al:.2f} kg")
    # Include the wrist load in the ranking while keeping it outside the bare-flange subtotal.
    entries = sorted(
        rows + [{"key": "payload", "name": "Combined wrist load (removable)", "qty": 1, "kg": 3.0}],
        key=lambda v: -v["kg"],
    )
    split = (len(entries) + 1) // 2
    for group, x in ((entries[:split], 38), (entries[split:], 404)):
        p.rect(x, 425, 350, 19, "#e7efea")
        p.text(x + 5, 431, "Installed item", 8.5, "AB")
        p.text(x + 309, 431, "Qty", 8, "AB", GRAY, "right")
        p.text(x + 344, 431, "kg", 8.5, "AB", TEAL, "right")
        for i, row in enumerate(group):
            y = 412 - i * 12.3
            if i % 2 == 0:
                p.rect(x, y - 3.2, 350, 11.9, "#f5f7f5")
            label = row["name"]
            fontsize = 8.0
            if pdfmetrics.stringWidth(label, "AR", fontsize) > 288:
                fontsize = 7.3
            p.text(x + 5, y, label, fontsize, "AB" if row["key"] == "payload" else "AR")
            p.text(x + 307, y, row["qty"], 8, "AR", GRAY, "right")
            p.text(x + 344, y, f"{row['kg']:.3f}", 8, "AR", TEAL, "right")
    p.line(L, 75, R, 75)
    p.p(
        L,
        67,
        R - L,
        "¹ CAD volume covers fabricated chassis, guide, mount and foot hardware. Purchased assemblies can contain additional aluminium. The onboard equipment allowance includes the Pi 5, ESP32-S3 and UWB hardware. "
        f"The installed total with the removable wrist load is {d['loaded_kg']:.2f} kg. Rows are rounded independently. "
        "Supplier values, geometry and provisional hardware allowances are distinguished in the accompanying calculation file.",
        8.4,
        11,
    )

    p.start(
        "Prototype acceptance and sourcing",
        "Qualify the actuator, guide and three-foot stance with a representative test load before installing the NERO.",
    )
    X = 413
    p.section(L, 470, "Confirm the load at the flange")
    y = p.p(
        L,
        456,
        349,
        "AgileX specifies 4.8 kg arm mass, 580 mm reach and 3 kg payload. Weigh the tool, adapter and object together. "
        "The sizing model places their combined center of mass up to 100 mm beyond the wrist. Confirm the full-reach holding torque, "
        "tool inertia and holding duty with AgileX. Its manual warns that the arm drops on power loss. Assess arm fall and resulting base reactions independently of the mast brake.",
        10,
        14,
    )
    p.source(L, y - 14, "AgileX NERO specifications", urls["arm"])
    p.source(170, y - 14, "Link inertias", urls["inertias"])
    p.source(269, y - 14, "Manual, §11.3", urls["arm_manual"])
    y -= 45
    p.section(L, y, "Request the configured actuator drawing")
    y = p.p(
        L,
        y - 12,
        349,
        "Specify HTA23, 24 V, 0.900 m (35.4 in) travel, position feedback, internal end limits and pinned, self-aligning ends. "
        "Page 4 gives 670 mm between clevis pins at this stroke. The page 7 reference table lists 615 mm. "
        "Have GeMing confirm end fittings, mass, load curve, current, descent control, full-stroke duty and cycle life before ordering.",
        10,
        14,
    )
    p.source(L, y - 14, "Actuator quotation", urls["actuator"])
    p.source(153, y - 14, "Clevis drawing", urls["pins"])
    p.source(255, y - 14, "Stroke table", urls["sheet"])
    y -= 46
    p.section(L, y, "Source the guide materials")
    y = p.p(
        L,
        y - 12,
        349,
        "Specify straight 6061-T6 tubing, measured wall and corner radii, replaceable wear shoes and two return reels giving 25–35 N "
        "combined over 0.900 m (35.4 in). Quote the brake and both stage catches for their individual load paths, engagement speed and arrest energy.",
        10,
        14,
    )
    p.source(L, y - 14, "6061 square tube", urls["tube"])
    p.source(154, y - 14, "igus shoe material", urls["shoes"])
    p.source(270, y - 14, "Spring sizing", urls["springs"])
    p.line(396, 79, 396, 481)

    p.section(X, 470, "Prove the guided lift on a restrained fixture")
    y = (
        p.p(
            X,
            456,
            R - X,
            "Use an inert arm-and-payload substitute that reproduces mass, offset and inertia. With the guide clocked through critical "
            "azimuths, record axial load, current and tilt throughout the stroke. Verify arm and tool drift ≤10 mm. At full extension check ≥200 mm shoe spacing, "
            "≤55 N·m external guide moment before drive thrust and ≤480 N measured thrust. Confirm compression on descent, empty and loaded.",
            10,
            14,
        )
        - 18
    )
    p.section(X, y, "Prove holding and fault response")
    y = (
        p.p(
            X,
            y - 12,
            R - X,
            "Use an independent power-off brake, a catch for each telescoping interface, positive travel stops and a maintenance prop. "
            "Confirm that power loss or a synchronizer failure while moving arrests both stages. Verify catch energy, descent distance and peak "
            "base reaction under restraint. Exercise end limits and thermal duty with the final drive and power branch.",
            10,
            14,
        )
        - 18
    )
    p.section(X, y, "Verify stability on the greenhouse floor")
    y = (
        p.p(
            X,
            y - 12,
            R - X,
            "With the measured mass ledger and three foot scales, check the non-arm mass and center of mass at low, mid and high lift. "
            "Record minimum foot load, pad slip and true floor tilt while applying the specified moment in the weakest directions. Interlock drive motion "
            "against deployed feet and lift motion against unloaded feet, excessive tilt or arm movement. Use dry, firm flooring and a non-condensing atmosphere. Test representative dirt and floor joints "
            "before authorizing additional conditions.",
            10,
            14,
        )
        - 17
    )
    service = checks[0]["service_mm"]
    p.p(
        X,
        y,
        R - X,
        f"The study STEP reopened with {checks[-1]['solids']} solids. Three sampled stroke positions passed envelope checks. "
        f"The closest modeled electronics-cassette withdrawal clearance is {min(service[k][0] for k in ('Compute', 'Arm power', 'Modules')):.1f} mm. "
        "Guarding, sliders, brake, wiring, tool and fastener details require a prototype release drawing.",
        9.2,
        12.5,
        TEAL,
    )
    p.start(
        "Estimated parts cost",
        "One greenhouse robot with the guided lift, two battery packs and an existing NERO arm. Prices in US dollars.",
    )
    # Ranges are procurement allowances for one prototype. Each row covers its full quantity.
    base_costs = [
        ("CubeMars AK70-10 with drivers", "3", 1496.70, 1496.70),
        ("Nexus 14125 omni wheels", "3", 405, 405),
        ("Chassis stock, hardware and prints", "1 lot", 520, 1150),
        ("Orion Jr 2 CAN battery controller", "1", 440, 440),
        ("Orion Hall sensor and harnesses", "1 set", 160, 360),
        ("Arm converter, contactors, fuses and wiring", "1 lot", 500, 900),
        ("RealSense D435 camera", "1", 375, 375),
        ("Pi 5, ESP32, cooler, storage, IMU and CAN", "1 set", 220, 400),
        ("SparkFun GPS-RTK-SMA kit", "1", 315.95, 315.95),
        ("UWB tag, four anchors, mounts and power", "1 set", 190, 280),
        ("Zeee 4S 10 Ah battery packs", "2", 105, 155),
        ("Balance charger and charging leads", "1", 140, 240),
        ("Drive programming adapter and cables", "1 set", 50, 100),
        ("AgileX NERO arm, already owned", "1", 0, 0),
    ]
    lift_costs = [
        ("GeMing HTA23, 24 V with feedback", "1", 350, 850),
        ("Nested aluminium guide tubes", "3", 120, 280),
        ("Lift plates, sockets, pin yokes and fixings", "1 lot", 160, 350),
        ("Guide shoes and stage synchronizer", "1 set", 120, 350),
        ("Power-off brake, two catches and stops", "1 set", 300, 900),
        ("Return springs and reels", "2", 70, 200),
        ("Feet, extension brackets and load sensing", "3 sets", 180, 500),
        ("MEAN WELL SD-350B-24 lift converter", "1", 100, 190),
        ("Lift driver, interlocks, tilt sensor and enclosure", "1 set", 220, 600),
        ("Cable carrier, moving harness and guards", "1 lot", 120, 350),
    ]

    def price(low, high):
        return f"${low:,.0f}" if low == high else f"${low:,.0f}–${high:,.0f}"

    def cost_table(x, title, entries):
        width = 347
        p.section(x, 474, title)
        p.text(x, 455, "PURCHASE ITEM", 7.5, "AB", GRAY)
        p.text(x + 240, 455, "QTY", 7.5, "AB", GRAY, "center")
        p.text(x + width, 455, "LINE TOTAL", 7.5, "AB", GRAY, "right")
        for index, (name, qty, low, high) in enumerate(entries):
            y = 438 - index * 16
            if index % 2 == 0:
                p.rect(x - 2, y - 4, width + 4, 16, paper)
            p.text(x + 2, y, name, 8.5)
            p.text(x + 240, y, qty, 8.3, "AR", GRAY, "center")
            p.text(x + width - 2, y, price(low, high), 8.5, "AR", GRAY, "right")
        low, high = (sum(row[i] for row in entries) for i in (2, 3))
        y = 438 - len(entries) * 16 - 3
        p.line(x, y + 10, x + width, y + 10)
        p.text(x, y - 3, "Subtotal", 10, "AB", TEAL)
        p.text(x + width, y - 3, price(low, high), 10, "AB", TEAL, "right")
        return low, high

    base = cost_table(L, "Mobile base and positioning", base_costs)
    lift = cost_table(407, "Guided lift and parking hardware", lift_costs)
    low, high = base[0] + lift[0], base[1] + lift[1]
    p.rect(L, 128, R - L, 56, paper)
    p.text(L + 12, 158, "Estimated final parts cost", 13, "AB")
    p.text(L + 12, 140, "Before tax and freight. University CNC and printing labor assumed.", 9, "AR", GRAY)
    p.text(R - 12, 148, price(low, high), 22, "AB", TEAL, "right")
    p.p(
        L,
        114,
        R - L,
        "Single-price purchases use project supplier listings, rounded to the nearest dollar. Ranges are planning allowances. "
        "The actuator, brake and catches require supplier quotes. The estimate covers one build and excludes paid machining, tooling, gripper and RTK subscriptions.",
        9.4,
        13,
    )
    p.source(L, 63, "CubeMars actuator", "https://store.cubemars.com/products/ak70-10?variant=41060280959070")
    p.source(189, 63, "RTK kit", "https://www.sparkfun.com/sparkfun-gps-rtk-sma-kit.html")
    p.source(
        263, 63, "Depth camera", "https://store.realsenseai.com/buy-intel-realsense-depth-camera-d435.html"
    )
    p.source(380, 63, "Battery controller", "https://www.orionbms.com/products/orion-jr-2-bms/")
    p.source(511, 63, "Actuator quotation", urls["actuator"])
    p.source(644, 63, "Guide stock", urls["tube"])
    p.c.save()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("render", "report"))
    action = parser.parse_args().action
    if action == "render":
        render_views()
    else:
        report()


if __name__ == "__main__":
    main()
