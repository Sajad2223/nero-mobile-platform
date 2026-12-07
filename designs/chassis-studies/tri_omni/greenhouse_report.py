"""Generate the advisor review, plates illustration and Fusion exchange package."""

from pathlib import Path
from math import cos, sin
import json
from zipfile import ZipFile, ZIP_DEFLATED

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/greenhouse_lift"
TMP = ROOT / "tmp/greenhouse"
FONTS = Path("/System/Library/Fonts/Supplemental")
PDF = OUT / "NERO_Greenhouse_Lift_Advisor_Report.pdf"
TEAL = "#136962"
INK = "#183530"
GRAY = "#4d635c"
RULE = "#cedad3"
LIGHT = "#f0f5f1"
RUST = "#a25b38"
WHITE = "#ffffff"
SLATE = "#687c83"
W, H = landscape(letter)
L = 38
R = W - L
for name, file, native in [("AR", "Arial.ttf", "Helvetica"), ("AB", "Arial Bold.ttf", "Helvetica-Bold")]:
    if (FONTS / file).exists():
        pdfmetrics.registerFont(TTFont(name, str(FONTS / file)))
    else:
        pdfmetrics.registerFont(pdfmetrics.Font(name, native, "WinAnsiEncoding"))


def colour(s):
    return HexColor(s)


class Report:
    def __init__(self):
        self.c = canvas.Canvas(str(PDF), pagesize=(W, H), pageCompression=1)
        self.c.setTitle("NERO greenhouse mobile manipulator | Vertical lift design")
        self.c.setAuthor("Mobile robotics design review")
        self.page = 0

    def rect(self, x, y, w, h, fill, stroke=None):
        c = self.c
        c.setFillColor(colour(fill))
        c.setStrokeColor(colour(stroke or fill))
        c.rect(x, y, w, h, fill=1, stroke=int(bool(stroke)))

    def line(self, x, y, xx, yy, color=RULE, width=1):
        c = self.c
        c.setStrokeColor(colour(color))
        c.setLineWidth(width)
        c.line(x, y, xx, yy)

    def text(self, x, y, t, size=10, font="AR", color=INK, align="left"):
        c = self.c
        c.setFont(font, size)
        c.setFillColor(colour(color))
        {"left": c.drawString, "right": c.drawRightString, "center": c.drawCentredString}[align](x, y, str(t))

    def p(self, x, top, w, t, size=10.4, lead=15, color=INK):
        style = ParagraphStyle("body", fontName="AR", fontSize=size, leading=lead, textColor=colour(color))
        p = Paragraph(t, style)
        _, height = p.wrap(w, 600)
        p.drawOn(self.c, x, top - height)
        return top - height

    def source(self, x, y, title, url):
        self.text(x, y, title, 8.5, "AB", TEAL)
        width = pdfmetrics.stringWidth(title, "AB", 8.5)
        self.c.linkURL(url, (x, y - 3, x + width, y + 9), relative=0, thickness=0)

    def page_start(self, title, sub):
        if self.page:
            self.c.showPage()
        self.page += 1
        c = self.c
        c.bookmarkPage("p" + str(self.page))
        c.addOutlineEntry(title, "p" + str(self.page), 0, False)
        self.rect(0, 0, W, H, WHITE)
        self.text(L, H - 30, "MOBILE ROBOTICS   /   GREENHOUSE MANIPULATION", 8, "AB", TEAL)
        self.text(R, H - 30, "A2 LIFT DESIGN     •     3 DECEMBER 2026", 8, "AB", GRAY, "right")
        self.line(L, H - 41, R, H - 41)
        self.text(L, H - 81, title, 28, "AB")
        self.text(L, H - 104, sub, 10.4, "AR", GRAY)
        self.line(L, 33, R, 33)
        self.text(L, 18, "NERO mobile manipulator   /   Prototype design review", 8, "AR", GRAY)
        self.text(R, 18, f"{self.page}  /  8", 8, "AB", TEAL, "right")

    def section(self, x, y, t):
        self.text(x, y, t, 13, "AB")

    def img(self, file, x, y, w, h, fill="#f5f7f5"):
        self.rect(x, y, w, h, fill)
        with Image.open(file) as im:
            iw, ih = im.size
        scale = min(w / iw, h / ih)
        self.c.drawImage(
            str(file), x + (w - iw * scale) / 2, y + (h - ih * scale) / 2, iw * scale, ih * scale, mask="auto"
        )

    def dot(self, x, y, r, fill):
        self.c.setFillColor(colour(fill))
        self.c.circle(x, y, r, fill=1, stroke=0)


def paired_illustration():
    bg = (245, 247, 245)
    im = Image.new("RGB", (1640, 835), bg)
    draw = ImageDraw.Draw(im)
    font = (
        ImageFont.truetype(str(FONTS / "Arial Bold.ttf"), 31)
        if (FONTS / "Arial Bold.ttf").exists()
        else ImageFont.load_default()
    )
    for path, label, x, w in [
        ("retracted", "Assembly with NERO and lift", 0, 600),
        ("foundation", "Base with removable electronics plates", 614, 1026),
    ]:
        with Image.open(TMP / (path + ".png")) as src:
            src.thumbnail((w - 30, 725), Image.Resampling.LANCZOS)
            im.paste(src, (x + (w - src.width) // 2, 85 + (720 - src.height) // 2))
        draw.text((x + 24, 24), label, font=font, fill="#203e39")
    draw.line((605, 22, 605, 805), fill="#c7d3d1", width=2)
    im.save(OUT / "Assembly_and_modular_base.png", optimize=True)


def build_report(data):
    q = Report()
    s = data["stability"]
    u = data["sources"]
    rows = data["mass_ledger"]
    q.page_start(
        "A lifting base for the NERO arm",
        "An omnidirectional mobile manipulator for bench-grown crops in a US greenhouse equipment aisle.",
    )
    q.img(TMP / "extended.png", 38, 93, 339, 398)
    q.text(50, 76, "Raised work position", 10, "AB", TEAL)
    q.text(50, 60, "Parked on three feet with the wrist at full horizontal reach.", 8.7, "AR", GRAY)
    q.text(403, 469, "35.4 in", 32, "AB", TEAL)
    q.text(404, 448, "Added vertical travel  /  900 mm", 12, "AB")
    q.p(
        404,
        430,
        340,
        "A three-stage column raises the arm along the centre of the triangular chassis. The installed lift stack is 30.2 in (768 mm) tall when retracted. The arm keeps its 580 mm horizontal reach.",
    )
    q.line(404, 369, R, 369)
    q.section(404, 348, "Estimated installed mass")
    for i, (label, value) in enumerate(
        [
            ("Complete robot, including arm and batteries", s["unloaded"]),
            ("Robot with 3.00 kg total wrist load", s["loaded"]),
            ("Mobile base and lift, without arm", s["base_nominal"]),
            ("NERO arm", 4.8),
            ("Two installed Zeee batteries", 1.426),
            ("Custom aluminium parts, installed", s["custom_al"]),
        ]
    ):
        y = 323 - i * 24
        if i < 2:
            q.rect(399, y - 6, 355, 22, LIGHT)
        q.text(405, y, label, 9.5, "AB" if i < 2 else "AR")
        q.text(R - 5, y, f"{value:.2f} kg", 10, "AB", TEAL if i < 2 else INK, "right")
    q.p(
        404,
        178,
        343,
        f"Component rows overlap the robot totals. The loaded planning range is {s['loaded_min']:.1f}–{s['loaded_max']:.1f} kg. Its largest uncertainty is the selected column, budgeted at 16 kg pending a supplier weight.",
        9.5,
        13,
        GRAY,
    )
    q.line(404, 126, R, 126)
    q.p(
        404,
        116,
        345,
        "The base travels with the column down. At a work station, the operator levels three screw feet, raises the centred arm, then extends it toward the crop.",
        10,
        14,
    )
    q.source(405, 52, "AgileX NERO ratings", u["arm"])
    q.source(563, 52, "LINAK LC1 column", u["column"])

    q.page_start(
        "The lift and the removable base",
        "The original three-wheel geometry carries a new lift foundation, two electrical shelves and three parking feet.",
    )
    q.img(OUT / "Assembly_and_modular_base.png", 38, 229, 716, 269)
    q.line(L, 218, R, 218)
    q.section(L, 197, "Load path through the chassis")
    q.section(408, 197, "Access to the onboard modules")
    q.p(
        L,
        182,
        336,
        "The NERO mounts on a 12 mm 6061-T6 cap. Four spacers leave 32 mm below it for the moving motor plug. The factory plates transfer moment into a 14 mm saddle, four 60 mm pillars and the 10 mm aluminium deck. The parking-foot and guide mounts sit on full-depth lands.",
        9.9,
        14,
    )
    q.p(
        408,
        182,
        346,
        "The Pi 5 and specified ESP32-S3 share the compute plate. The other two cassettes carry the positioning and BMS hardware, lift controller, and separate arm and lift converters. Captive fasteners and disconnects allow each loaded cassette to lift out.",
        9.9,
        14,
    )
    v = data["service_mm"]
    q.p(
        L,
        110,
        336,
        "The three Ø50 mm swivel pads stow with 22 mm nominal floor clearance. For work, lower and lock each M12 foot until it carries load and the wheels clear the floor by about 2 mm.",
        9.6,
        13,
    )
    q.p(
        408,
        110,
        345,
        f"The 100 mm vertical service sweep leaves {v['Compute'][0]:.1f} mm at compute, {v['Arm power'][0]:.1f} mm at power and {v['Modules'][0]:.1f} mm at navigation. The loaded battery sled has {v['battery_plan_clearance'][0]:.0f} mm nominal lateral clearance over 420 mm of withdrawal. Allow for insulation and wiring.",
        9.6,
        13,
    )
    q.text(
        L,
        47,
        "Right view shows the saddle with the lift and tall cable guide removed for visibility.",
        8.4,
        "AR",
        GRAY,
    )

    q.page_start(
        "Working beside a greenhouse bench",
        "Reach is measured to the wrist centre. Tool length, orientation and foliage determine the actual grasp position.",
    )
    # Elevation in millimetres, facing the bench on the chassis −X side.
    q.rect(38, 135, 346, 358, LIGHT)
    sc = 0.127
    x0 = 143
    y0 = 155

    def x(a):
        return x0 + a * sc

    def y(a):
        return y0 + a * sc

    q.line(52, y(0), 370, y(0), GRAY, 1)
    q.rect(x(-390), y(42), 680 * sc, 122 * sc, "#adbbb5")
    for xx in (-275, 250):
        q.dot(x(xx), y(60), 7, SLATE)
    q.rect(x(-65), y(165), 130 * sc, 850 * sc, "#69908a")
    q.rect(x(-43), y(1015), 86 * sc, 900 * sc, "#a9c2ba")
    q.rect(x(364), y(883), 162, 31 * sc, "#9d8369")
    q.rect(x(405), y(0), 5, 883 * sc, "#bbac93")
    q.text(212, y(914) - 17, "0.914 m bench", 8.4, "AB", GRAY)
    for face, style in [(1015, "#24776d"), (1915, "#ad673d")]:
        shoulder = face + 138
        q.line(x(-40), y(face), x(45), y(face), style, 3)
        q.line(x(0), y(face), x(0), y(shoulder), style, 3.1)
        q.line(x(0), y(shoulder), x(580), y(shoulder), style, 3)
        q.dot(x(0), y(shoulder), 3.2, style)
        q.dot(x(310), y(shoulder), 3.2, style)
        q.dot(x(580), y(shoulder), 3.8, style)
        q.text(x(580) + 9, y(shoulder) - 3, ("1.153" if face == 1015 else "2.053") + " m", 9.2, "AB", style)
    example = data["positions"]["samples"][1]
    a = example["joints"][1]
    ex = 310 * sin(a)
    ez = example["face"] + 138 + 310 * cos(a)
    q.line(x(0), y(1153), x(ex), y(ez), TEAL, 1.3)
    q.line(x(ex), y(ez), x(363.74 + example["depth"]), y(example["height"]), TEAL, 1.3)
    q.dot(x(363.74 + example["depth"]), y(example["height"]), 3, TEAL)
    q.text(52, 472, "PARKED SIDE ELEVATION", 8, "AB", GRAY)
    q.text(52, 452, "Wrist at full horizontal reach", 11, "AB")
    q.text(53, 142, "Floor", 8, "AR", GRAY)
    q.section(404, 476, "Aisle and overhead clearance")
    q.p(
        404,
        463,
        350,
        "Kansas State reports 32–36 in benches, 18 in local aisles and 3–12 ft traffic aisles. This design assumes a dry, firm 36 in (914 mm) equipment aisle. It cannot enter an 18 in passage.",
        10,
        14,
    )
    q.p(
        404,
        393,
        350,
        "Allow 691 mm across the rollers and 798 mm along the aisle. Two 75 mm side margins require 841 mm of clear width. Travel along the aisle at fixed yaw. Keep the swept path clear of hoses, leaves and bench legs.",
        10,
        14,
    )
    q.p(
        404,
        322,
        350,
        "With the near wheel envelope 75 mm from the bench, the mast axis is 364 mm from its edge. At shoulder height, the wrist can reach about 216 mm (8.5 in) over the near edge. Access to deep benches requires another approach.",
        10,
        14,
    )
    q.p(
        404,
        248,
        350,
        "The upright bare arm tops out at 1.75 m in travel and 2.66 m when the lift is raised on its feet. Allow at least 2.76 m overhead for the raised bare arm, then add the gripper and its measured clearance.",
        10,
        14,
    )
    q.text(404, 167, "Arm mounting face on feet   1.015–1.915 m", 9.6, "AB", TEAL)
    q.text(404, 149, "Lift stack   768 mm retracted  /  1,668 mm extended", 9.1, "AR", GRAY)
    q.text(38, 122, "Joint-limited example poses", 11, "AB")
    columns = [38, 196, 375, 557]
    for xx, label in zip(
        columns, ["Bench top (mm)", "Wrist height (mm)", "Depth over edge (mm)", "Arm above bench (mm)"]
    ):
        q.text(xx, 106, label, 8.5, "AB", GRAY)
    for i, pose in enumerate(data["positions"]["samples"]):
        for xx, val in zip(
            columns, [pose["bench"], pose["height"], pose["depth"], round(pose["clearance_mm"])]
        ):
            q.text(xx, 92 - 12 * i, f"{val:,}", 9.3, "AB", TEAL)
    q.text(
        38,
        55,
        "Clearance uses the bare arm above an empty bench. Check the installed tool, foliage and approach trajectory on site.",
        8.1,
        "AR",
        GRAY,
    )
    q.source(38, 42, "Kansas State greenhouse guide · p. 12", u["crop"])
    q.source(296, 42, "AgileX joint model and collision geometry", u["urdf"])

    q.page_start(
        "Stability at full extension",
        "Parked calculation with 3.00 kg total at the wrist, including the gripper, adapter and carried object.",
    )
    q.section(38, 473, "The least favourable support edge")
    q.p(
        38,
        458,
        345,
        "The three foot centres lie on a 325 mm radius. The design uses a 157 mm effective tipping edge after a 5 mm contact allowance. It credits the minimum base mass and assumes its projected centre of gravity lies within 20 mm of the mast axis at every lift height.",
        10,
        14,
    )
    q.p(
        38,
        375,
        345,
        f"The model locates the three proximal links using the AgileX inertial data, puts the remaining {s['arm_distal_kg']:.2f} kg at a 700 mm radius, and places the 3 kg wrist load at 680 mm (580 mm reach plus 100 mm to its centre of mass). Gravity supplies {s['restore_Nm']:.1f} N·m restoring and {s['overturn_Nm']:.1f} N·m overturning moment on level ground.",
        10,
        14,
    )
    q.p(
        38,
        291,
        345,
        f"For tilt, the upper mass and height bounds give Σ(mz) ≤ {s['hsum_kgm']:.1f} kg·m. Tilt adds g Σ(mz) tan θ to the overturning moment. A horizontal tool force adds Fh / cos θ. The adverse force height is bounded at 2.80 m across arm postures.",
        10,
        14,
    )
    q.section(38, 200, "How to release the parked work pose")
    q.p(
        38,
        184,
        345,
        "Weigh the base at several lift heights on three scales. Verify the 20 mm centre-of-gravity limit and at least 42.5 kg for the fitted base and lift without NERO. Level and load all feet, inhibit drive power, then test one edge at a time with a tethered dummy load. Record pad reactions, tip deflection and motor current.",
        10,
        14,
    )
    q.p(
        38,
        92,
        345,
        "Repeat with the real gripper, its centre of mass and measured crop forces. Weigh each pad and verify floor grip. Joint and flange load limits require confirmation for the installed tool.",
        9.5,
        13,
        GRAY,
    )
    q.section(407, 473, "Restoring / overturning moment")
    cases = s["scenarios"]

    def ratio(angle, force):
        return next(x["ratio"] for x in cases if x["deg"] == angle and x["side_N"] == force)

    table = [
        ("Level, no side load", ratio(0, 0)),
        ("0.2° tilt, 8 N·m combined disturbance", s["contact_ratio_at_point2_deg_8Nm"]),
        ("0.5° tilt, no side load", ratio(0.5, 0)),
        ("0.5° tilt, 3 N side load", ratio(0.5, 3)),
        ("1.0° tilt, no side load", ratio(1.0, 0)),
    ]
    for i, (label, val) in enumerate(table):
        yv = 447 - i * 31
        q.rect(404, yv - 9, 350, 27, LIGHT if i % 2 == 0 else WHITE)
        q.text(411, yv, label, 9.6, "AR")
        q.text(747, yv, f"{val:.2f}", 12, "AB", TEAL if val >= 1.5 else RUST, "right")
    q.text(409, 293, "Prototype acceptance target ≥ 1.50", 9.5, "AB", TEAL)
    q.section(407, 263, "Crop-contact limit")
    q.p(
        407,
        246,
        345,
        "For light contact, the vector tilt plus its measurement uncertainty must be ≤0.2°. Bound the combined disturbance from arm acceleration and tool contact to 8 N·m. At 2 N and 2.80 m, the contact consumes 5.60 N·m and leaves about 2.40 N·m for dynamics. Validate these limits with a force sensor or calibrated estimator.",
        10,
        14,
    )
    q.p(
        407,
        145,
        345,
        "A 5 N snag at 0.5° gives a ratio near "
        + f"{ratio(0.5, 5):.2f}. Stop and release a snag. Firm pulling tasks need bracing or a wider verified support arrangement. Parked results assume firm support, static gravity and no wheel motion.",
        10,
        14,
    )
    q.source(407, 56, "AgileX arm and joint data", u["urdf"])

    q.page_start(
        "Lift power and operating sequence",
        "Separate 24 V branches allow the arm to hold its centred posture while the lift moves.",
    )
    q.section(L, 475, "From the battery to the lift motor")
    q.p(
        L,
        458,
        344,
        "Two 14.8 V, 10 Ah Zeee packs in series supply an 8S bus, 29.6 V nominal, 33.6 V full and 296 Wh nominal. The BMS, main fuse and motion contactor feed separate fused branches for the wheel drives, existing arm converter and new lift converter.",
        10,
        14,
    )
    q.p(
        L,
        375,
        344,
        "Use an SD-350B-24 (20–36 V input, 24 V / 14.6 A output) and a reversible Pololu 24v21 bridge with current feedback. The lift motor is rated at 7 A typical full load, 10.3 A maximum. At 24 V battery input and 80% conversion efficiency, 10.3 A at the motor draws about 12.9 A from the battery before the arm and computers.",
        10,
        14,
    )
    q.p(
        L,
        277,
        344,
        "A full 900 mm stroke takes roughly 41–60 seconds at catalog speed. Set a 15 mm/s trial cap and enforce the 10% duty cycle (up to 2 minutes running followed by 18 minutes idle). At 10.3 A for 60 seconds, allow about 5.2 Wh from the pack. Record actual travel time, current and temperature.",
        10,
        14,
    )
    q.p(
        L,
        190,
        344,
        "Provide a 24 V descent energy clamp and resistor on the lift branch. Verify supply derating and simultaneous arm demand, DC fuse interrupt ratings, wire protection and enclosure heat rejection. The lift controller must maintain a short across the isolated motor terminals at rest and on power loss for the catalog holding performance.",
        9.65,
        13.7,
    )
    q.source(L, 61, "LINAK duty, self-lock and motor data", u["lcdoc"])
    q.source(242, 61, "MEAN WELL data", "https://www.meanwell.com/Upload/PDF/SD-350/SD-350-SPEC.PDF")
    q.section(408, 475, "Permissives for each motion")
    items = [
        (
            "Travel",
            "Require bottom limit, all feet stowed and the arm centred. With the D435 facing +Y, use observed forward aisle travel only. Blind directions require additional coverage. Use an independent protective stop wherever people can enter the robot’s path.",
        ),
        (
            "Park and lift",
            "Disable wheel drive. Verify three loaded, locked pads, wheel clearance, level and overhead clearance. Move the lift only with the arm upright, empty of workpiece, and the measured combined head-load eccentricity ≤50 mm. Confirm the operating point with LINAK.",
        ),
        (
            "Work and recover",
            "Hold height before extending. The ESP32 monitors both Hall channels, end limits, current, pad states and tilt. A persistent fault or E-stop isolates motion. Monitored, break-before-make contacts disconnect the bridge before shorting its motor poles. Require deliberate reset and height re-homing. Mechanically prop the head for service.",
        ),
        (
            "Greenhouse conditions",
            "LINAK specifies 5–40°C and 20–80% RH, non-condensing. Monitor temperature, humidity and dew point at the mast. Inhibit operation during misting, condensation or out-of-range conditions. Fit drip shields, bellows, glands and ventilated or heat-sunk protected electronics. Validate complete-system exposure and pinch guarding.",
        ),
    ]
    yy = 455
    for h, t in items:
        q.text(408, yy, h, 10.5, "AB", TEAL)
        yy = q.p(408, yy - 6, 343, t, 9.4, 13.2) - 17
    q.source(408, 49, "UMass greenhouse humidity guidance", u["humidity"])

    q.page_start(
        "Parts to order and verify",
        "US procurement references for one prototype. Hardware and environmental acceptance precede fabrication release.",
    )
    q.section(L, 475, "Lift and parking hardware")
    q.section(409, 475, "Drive, sensing and computing")

    def entry(x, top, title, detail, url, w=338):
        q.source(x, top, title, url)
        y = q.p(x, top - 6, w, detail, 9.15, 12.6, GRAY)
        return y - 16

    yy = 453
    for title, detail, url in [
        (
            "1 × LINAK LC1-S, request a configured quotation",
            "Specify 700 mm built-in dimension, 900 mm stroke, 10 mm pitch, 2,500 N version, 24 V type G, top-up T000, dual digital Hall (0H), E1 switched end stops. Obtain mass, connector drawing and approval for the moving load and parked moment.",
            u["column"],
        ),
        (
            "1 × LINAK 1053W8012 plate kit + 1053W8011 cable lock",
            "Order the matching six-way motor/Hall cable. Use the factory Ø8 × 40 mm profile screws and the specified kit torque. Confirm plug bend clearance and minimum moving-cable radius.",
            u["lcdoc"],
        ),
        (
            "3 × JW Winco GN 343.2 feet, 12N100M83/RB",
            "Ø50 mm rubber-capped base and M12 × 100 stud. Fit locknuts and gauges on each machined carrier. Calibrate all three load signals against scales and test floor grip. <a href='https://www.digikey.com/en/products/detail/micro-measurements-division-of-vishay-precision-group/CEA-13-125UN-350/2503707' color='#136962'>Foil gauge option</a>.",
            u["feet"],
        ),
        (
            "1 × MEAN WELL SD-350B-24 lift converter",
            "Retain the existing SD-200B-24 for NERO. Feed the two converters from independently fused branches.",
            u["converter"],
        ),
        (
            "1 × Pololu G2 24v21, item 2995",
            "Add DC motor-rated monitored changeover/brake contacts, independent end switches and an energy clamp rated for descent. Select the relay and resistor from measured motor behaviour.",
            u["driver"],
        ),
        (
            "1 × moving cable carrier and flex-rated bundle",
            "Route a 63 mm centreline bend radius in a 34 mm-wide reserved path. Nominal guided length is 1.35 m plus terminations. Have the supplier verify fill, hanging travel and motor / Hall / arm CAN cable radii.",
            u["chain"],
        ),
    ]:
        yy = entry(L, yy, title, detail, url)
    yy = 453
    for title, detail, url in [
        (
            "3 × CubeMars AK70-10 with integrated drive",
            "Encoder and current feedback support torque control. Verify continuous torque, 8S voltage, gearbox radial load and the wheel overhang with CubeMars.",
            u["motor"],
        ),
        (
            "3 × Nexus 14125, 203 mm double omni wheels",
            "For hard, continuous aisle floors. Wet friction, grate openings, cable crossings and wheel bearing loads require testing.",
            u["wheel"],
        ),
        (
            "2 × specified Zeee 4S 10 Ah packs, EC5",
            "Keep the packs matched, with per-cell BMS supervision and a balance-charging procedure for the two 4S packs.",
            u["packs"],
        ),
        (
            "1 × specified ESP32-S3 N16R8 board",
            "With the Pi 5, isolated or properly translated Hall inputs, CAN transceivers, RTK receiver and DWM1001 tag. Check GPIO levels and Hall counts over the measured 900 mm stroke.",
            u["esp"],
        ),
        (
            "1 × Hammond 1554J2GY enclosure",
            "Control-cassette fit candidate, 160 × 90 × 60 mm. Confirm internal relay volume, glands, lid access and heat rise.",
            "https://www.hammfg.com/part/1554J2GY",
        ),
        (
            "1 × Murata SCL3300 inclinometer board",
            "Mount on a rigid deck datum. Calibrate against a reference level across the operating temperatures. Set a trip margin for measurement error.",
            "https://www.murata.com/products/sensor/design-development/scl3300-d01-pcb",
        ),
        (
            "6061-T6 plate and round stock",
            "CNC the deck, saddle, head adapter and foot carriers. Use printed parts for low-load board carriers and cable guards. Confirm tapped depths on the delivered arm before cutting the final adapter.",
            "https://www.onlinemetals.com/en/buy/aluminum",
        ),
    ]:
        yy = entry(409, yy, title, detail, url)
    q.line(L, 80, R, 80)
    q.source(L, 60, "Raspberry Pi 5", "https://www.raspberrypi.com/products/raspberry-pi-5/")
    q.source(151, 60, "BNO085 IMU", "https://www.adafruit.com/product/4754")
    q.source(250, 60, "ZED-F9P RTK", "https://www.sparkfun.com/sparkfun-gps-rtk-sma-kit.html")
    q.source(359, 60, "DWM1001-DEV", "https://store.qorvo.com/products/detail/dwm1001dev-qorvo/681950/")
    q.source(469, 60, "RealSense D435", "https://www.realsenseai.com/products/stereo-depth-camera-d435/")
    q.source(607, 60, "NERO arm, owned", u["arm"])

    q.page_start(
        "Mechanical fit and prototype trials",
        "The analytical checks identify what the builder can verify before placing the prototype beside a crop.",
    )
    q.section(38, 474, "Column and bolted connections")
    q.p(
        38,
        457,
        343,
        "The 700 mm closed column and 900 mm stroke select LINAK overlap curve B. For the 2,500 N version at 1,600 mm total length, the catalog gives 320 N·m dynamic bending in X. Apply the 0.8 factor in Y (256 N·m). Weigh the moving head and measure its eccentricity. Plot this point in the chart’s ideal region before lifting.",
        10,
        14,
    )
    q.p(
        38,
        371,
        343,
        "The gravity-only upper bound about the mast is 36.2 N·m from arm and wrist load. For a preliminary 150 N·m foundation case, two tension-side fasteners at 114 mm row spacing carry about 0.66 kN each, before preload and prying. Check saddle bending, post threads, deck deflection and vibration under the assembled arm.",
        10,
        14,
    )
    q.p(
        38,
        270,
        343,
        "G01 has 6 mm blind pockets under a 10 mm blank. G02 has four M8-pilot holes on 175 × 150 mm centres for the factory bottom plate and four counterbored holes on 114 × 156 mm centres over the pillars. The 32 mm head spacers are tapped from both ends. Confirm G03’s four M5 positions, tool access and thread depth against the purchased NERO.",
        10,
        14,
    )
    q.p(
        38,
        155,
        343,
        "The cable return moves 450 mm during the 900 mm stroke. Retain a separate strain relief at the moving head and fixed mast. Cycle a real harness through both endpoints with the tool fitted and keep loops clear of the arm’s elbow and bench edge.",
        10,
        14,
    )
    q.source(38, 61, "LINAK interface drawings and off-centre chart · pp. 11, 14, 21–24", u["lcdoc"])
    q.section(408, 474, "Drivetrain, localization and trial release")
    q.p(
        408,
        457,
        343,
        f"At the {s['loaded_max']:.1f} kg upper planning mass and a 40 mm travel centre-of-gravity offset, the largest wheel reaction is about {s['wheel_quasistatic_kg']:.1f} kg equivalent. A 2× bump case gives {s['shock_wheel_N']:.0f} N and {s['shock_bending_Nm']:.1f} N·m at 28.5 mm overhang. Obtain wheel and actuator bearing acceptance for this combination.",
        10,
        14,
    )
    q.p(
        408,
        371,
        343,
        f"At 0.20 m/s² acceleration, 1° grade and assumed rolling resistance 0.03, the ideal three-omni distribution needs up to {s['estimated_drive_torque_Nm']:.1f} N·m per wheel before losses. Start at ≤0.20 m/s on a clear floor. Verify traction, stopping distance, encoders, motor-current calibration and thermal limits under load.",
        10,
        14,
    )
    q.p(
        408,
        271,
        343,
        "Survey UWB anchors in the greenhouse, align the tag and IMU to the base frame, and fuse these with wheel odometry. Outdoors, accept RTK only with valid corrections and a fixed solution. Check radio visibility and metal-frame multipath at both mast heights. Verify the +Y camera’s field of view and independent protective stop over the entire chassis width.",
        10,
        14,
    )
    q.p(
        408,
        155,
        343,
        "Measure the actual aisle, overhead services, low/high grasp points, gripper reach and contact forces. Fit covers and a hard service prop. Prove terminal braking, limit switches, pad-load feedback and safe hold of every arm joint during power loss before a supervised dummy-load trial.",
        10,
        14,
    )
    q.source(408, 61, "CubeMars actuator", u["motor"])
    q.source(559, 61, "Nexus wheel", u["wheel"])

    q.page_start(
        "Installed mass, highest to lowest",
        "Quantities show the pieces on one robot. Each mass is the installed line total in kilograms.",
    )
    entries = rows + [dict(name="Gripper, adapter and carried object", qty=1, kg=3, kind="Wrist load")]
    entries = sorted(entries, key=lambda r: -r["kg"])
    half = (len(entries) + 1) // 2
    for col, group in enumerate((entries[:half], entries[half:])):
        x = 38 + col * 364
        q.rect(x, 468, 351, 24, TEAL)
        q.text(x + 6, 477, "Item", 8.7, "AB", WHITE)
        q.text(x + 241, 477, "Qty", 8.2, "AB", WHITE, "right")
        q.text(x + 284, 477, "kg", 8.2, "AB", WHITE, "right")
        q.text(x + 295, 477, "Basis", 8.2, "AB", WHITE)
        for i, row in enumerate(group):
            y = 453 - i * 14.55
            if i % 2 == 0:
                q.rect(x, y - 4.2, 351, 14.55, LIGHT)
            name = row["name"]
            fontsize = 8.1
            while pdfmetrics.stringWidth(name, "AR", fontsize) > 220:
                fontsize -= 0.15
            q.text(x + 6, y, name, fontsize)
            q.text(x + 240, y, str(row["qty"]), 8, "AR", GRAY, "right")
            q.text(x + 285, y, f"{row['kg']:.3f}", 8.05, "AB", TEAL, "right")
            kind = {
                "CAD aluminium": "CAD",
                "A2 inventory": "A2",
                "A2 allowance": "Allowance",
                "Catalog": "Catalog",
                "Estimate": "Estimate",
                "Allowance": "Allowance",
                "Wrist load": "External",
            }[row["kind"]]
            q.text(x + 296, y, kind, 7, "AR", GRAY)
    q.line(L, 100, R, 100)
    q.text(
        L,
        84,
        f"Robot {s['unloaded']:.2f} kg     +     total wrist load 3.00 kg     =     loaded robot {s['loaded']:.2f} kg",
        11.8,
        "AB",
        TEAL,
    )
    q.p(
        L,
        74,
        711,
        "CAD uses 2,700 kg/m³ for custom aluminium. Supplier wheel, arm, converter and column assemblies each count once. The A2 equipment allowance includes the Pi, ESP32, UWB, small brackets and wiring. Catalogue and A2 masses are planning values. Column sensitivity is 12–20 kg and factory kit sensitivity is 2–6 kg. Rounded line items can differ slightly from the unrounded total.",
        8.55,
        11.5,
        GRAY,
    )
    q.c.save()


def package(data):
    s = data["stability"]
    readme = f"""NERO greenhouse mobile manipulator | A2 lift concept | 3 December 2026

Open either STEP in Fusion 360 using File > Open > Open from my computer. Units are mm.
Travel shows an upright NERO on a retracted column with parking feet stowed.
Raised Work shows 900 mm travel and 3 pad centres 2 mm below the nominal wheel ground plane.
Use the pad bottoms as the physical floor in that configuration. STEP assemblies contain
static poses. Lift tubes, electronics, feet and NERO link envelopes are fit references.
The report images use AgileX collision meshes. The three-wheel layout is retained.
No model of the wrist fixture or carried object is supplied. Their combined allowance is 3 kg.

G01 is the 10 mm pocketed chassis deck. DXF is top view. Underside pockets are 6 mm deep
with a 4 mm residual floor. Mirror about the validated flip datum for the underside setup.
G02 is the 14 mm lower saddle. The 14 mm diameter counterbores are 8.5 mm deep on top.
G03 is the 12 mm upper NERO adapter. Verify the 70 mm square M5 pattern and engagement.
G04 (4 mm) is the lift-converter shelf. G05 (3 mm) is the controls shelf. G06 (3 mm) is the
navigation cassette. Confirm supplier fasteners and cable exits on all purchased parts.
DXFs are nominal review contours, not released machining programs. The stepped slide
profiles and commercial assemblies use simplified shapes. See supplier drawings.
Confirm hardware, guards, environmental and structural tests, including arm-plate stiffness,
fastener preload, column mounting moment, assembly tolerances, and complete swept paths.

The mass record contains the quantity, installed mass, lower/upper estimates and height
bounds for each entry. Estimated unloaded mass {s["unloaded"]:.2f} kg with a separate 3 kg wrist-load allowance.
The parking case assumes a level, measured chassis, all three feet loaded and the wheels free.
Travel only on a firm dry floor with the column down. Deploy the feet for raised work.
The existing mobile robot components and purchasing links are listed in the report.
"""
    (OUT / "CAD_notes.txt").write_text(readme)
    files = (
        sorted(OUT.glob("*_review.dxf"))
        + sorted(OUT.glob("*.step"))
        + [OUT / "design_data.json", OUT / "CAD_notes.txt", OUT / "Assembly_and_modular_base.png", PDF]
    )
    with ZipFile(OUT / "NERO_Greenhouse_Lift_CAD.zip", "w", compression=ZIP_DEFLATED, compresslevel=5) as z:
        for file in files:
            z.write(file, file.name)
        z.write(ROOT / "references/NERO_LICENSE", "NERO_LICENSE.txt")
    with ZipFile(OUT / "NERO_Greenhouse_Lift_CAD.zip") as z:
        assert z.testzip() is None
        assert len(z.namelist()) == len(files) + 1


def main():
    data = json.loads((OUT / "design_data.json").read_text())
    paired_illustration()
    build_report(data)
    package(data)


if __name__ == "__main__":
    main()
