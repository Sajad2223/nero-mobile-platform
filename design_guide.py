"""Produce the printable design guide, including parametric load and stability screens."""

from html import escape
from pathlib import Path

import reportlab
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, Table, TableStyle

from figures import COVER_POSE, arm_reference
from chassis import (
    ARM_X,
    ARM_BEAMS,
    FRONT_HALF_TRACK,
    WHEELBASE,
    TRAY_CENTERS,
    NOSE_OVERHANG,
    PANEL_X,
    ESTOP_PROJECTION,
    RAIL_START,
    RESULTS,
    ROOT,
    WHEEL_RADIUS,
    cut_parts,
    base_envelope,
    nose_beams,
)

from sizing import (
    ARM_KG,
    TOOL_KG,
    CREEP,
    PARKED,
    STOWED,
    MAX_GROSS_KG,
    MIN_BASE_KG,
    margin,
    mass_totals, mass_budget, support_polygon, HUB_PAIR_KG, PACK_KG,
)

WIDTH, HEIGHT = letter
MARGIN, CONTENT = 43, WIDTH - 86
INK, TEAL, DIM, HAIR, PALE, WARM = (
    "#20343a",
    "#17687a",
    "#4b636c",
    "#b8c9ca",
    "#edf3f2",
    "#955424",
)
REVISION = "680fa925cd00db7e2628563d2edc5540963045de"
SOURCES = {
    "AgileX NERO": "https://global.agilex.ai/products/nero-7-dof-humanoid-robot-arm",
    "NERO user manual": "https://autodiscovery.co.uk/documents/nero.html",
    "NERO inertial model": f"https://github.com/agilexrobotics/agx_arm_urdf/blob/{REVISION}/nero/urdf/nero_description.urdf",
    "AgileX arm SDK": "https://github.com/agilexrobotics/pyAgxArm",
    "Zeee pack listing": "https://www.amazon.com/dp/B0B58BRGL8",
    "ESP32 board listing": "https://www.amazon.com/dp/B0GVSD9LJB",
    "BotWheel + S1 kit": "https://shop.odriverobotics.com/products/botwheel-and-odrive-s1-kit",
    "Wheel drawing": "https://cdn.shopify.com/s/files/1/0580/2904/7878/files/BotWheel_Drawng.png?v=1738951877",
    "BotWheel ratings": "https://shop.odriverobotics.com/products/botwheels",
    "Motor constants": "https://docs.odriverobotics.com/v/latest/hardware/odrive-motors.html",
    "S1 datasheet": "https://docs.odriverobotics.com/v/latest/hardware/s1-datasheet.html",
    "ODrive power configuration": "https://docs.odriverobotics.com/v/latest/manual/hardware-config.html",
    "CANSimple": "https://docs.odriverobotics.com/v/latest/can-protocol.html",
    "S1 CAN wiring": "https://docs.odriverobotics.com/v/latest/guides/can-guide.html",
    "Blickle caster": "https://www.blickle.com/product/lkpa-tpa-126kf-575316",
    "20 × 40 mast": "https://8020.net/20-2040.html",
    "Rear switch drawing": "https://www.chmarine.com/content/Blue%20Sea/BS6007200_Drawing.pdf",
    "E-stop dimensions": "https://www.se.com/us/en/product/XB5AS8444/",
    "UL crossmember": "https://8020.net/40-4040-ul.html",
    "Aluminum angle": "https://www.onlinemetals.com/en/buy/aluminum/1-x-1-x-0-125-aluminum-angle-6061-t6-extruded-structural/pid/971",
    "Pi 5 drawing": "https://pip-assets.raspberrypi.com/categories/892-raspberry-pi-5/documents/RP-008347-DS-1-raspberry-pi-5-mechanical-drawing.pdf",
    "Orion datasheet": "https://www.victronenergy.com/upload/documents/Datasheet-Orion-DC-DC-converters-high-power%2C-non-isolated-latest-models-EN.pdf",
    "Pi regulator": "https://geekworm.com/products/yb-mpp01",
    "Arm shunt manual": "https://www.maxongroup.com/medias/sys_master/root/8834319024158/235811-DSR-70-30-Operating-Instructions-En.pdf",
    "NERO ROS driver": "https://github.com/agilexrobotics/agx_arm_ros",
    "RTK kit": "https://www.ardusimple.com/product/simplertk2b-basic-starter-kit-ip65/",
    "UWB hardware": "https://www.qorvo.com/products/ek/DWM1001-DEV",
    "PANS deployment": "https://store.qorvo.com/datasheets/qorvo/mdek1001systemusermanual-1.1.pdf",
    "RealSense D435": "https://www.realsenseai.com/products/stereo-depth-camera-d435/",
    "RealSense Linux build": "https://github.com/realsenseai/librealsense/blob/master/doc/installation.md",
    "ZED compute": "https://docs.stereolabs.com/docs/development/zed-sdk/specifications",
    "BNO085 breakout": "https://www.adafruit.com/product/4754",
    "ROS state estimation": "https://index.ros.org/p/robot_localization/",
}


def register_fonts():
    local = Path("/System/Library/Fonts/Supplemental")
    fallback = Path(reportlab.__file__).resolve().parent / "fonts"
    for short, system, bundled in (
        ("Guide", "Arial.ttf", "Vera.ttf"),
        ("GuideB", "Arial Bold.ttf", "VeraBd.ttf"),
    ):
        path = local / system if (local / system).exists() else fallback / bundled
        pdfmetrics.registerFont(TTFont(short, str(path)))
    pdfmetrics.registerFontFamily("Guide", normal="Guide", bold="GuideB")


def style(size=10, leading=None, face="Guide", color=INK):
    return ParagraphStyle(
        "text",
        fontName=face,
        fontSize=size,
        leading=leading or size * 1.4,
        textColor=colors.HexColor(color),
        spaceAfter=0,
    )


class Guide:
    def __init__(self, path):
        self.c = Canvas(str(path), pagesize=letter)
        self.c.setTitle("Modular UGV A and B | NERO mobile base design")
        self.c.setAuthor("Mobile robot 2 engineering project")
        self.number = 0

    def start(self, section, title, subtitle=""):
        if self.number:
            self.end()
        self.number += 1
        c = self.c
        c.bookmarkPage(f"p{self.number}")
        c.addOutlineEntry(section + " / " + title, f"p{self.number}", 0)
        c.setFillColor(TEAL)
        c.setFont("GuideB", 8.3)
        c.drawString(MARGIN, 751, "MOBILE ROBOT 2    /    ENGINEERING DESIGN")
        c.setFillColor(DIM)
        c.setFont("Guide", 8.3)
        c.drawRightString(WIDTH - MARGIN, 751, section.upper())
        c.setStrokeColor(HAIR)
        c.line(MARGIN, 740, WIDTH - MARGIN, 740)
        self.y = 721
        self.p(title, 26, ink=INK, face="GuideB", lead=30, space=7)
        if subtitle:
            self.p(subtitle, 11.5, ink=DIM, lead=15.7, space=13)

    def end(self):
        if self.y < 44:
            raise ValueError(f"Page {self.number} extends into the footer ({self.y:.1f} pt)")
        c = self.c
        c.setStrokeColor(HAIR)
        c.line(MARGIN, 36, WIDTH - MARGIN, 36)
        c.setFont("Guide", 8.1)
        c.setFillColor(DIM)
        c.drawString(MARGIN, 23, "UGV A / B     •     Prototype design     •     30 Nov 2026")
        c.drawRightString(WIDTH - MARGIN, 23, str(self.number))
        c.showPage()

    def p(self, txt, size=10, ink=INK, face="Guide", lead=None, space=7):
        p = Paragraph(txt, style(size, lead, face, ink))
        _, h = p.wrap(CONTENT, 700)
        self.y -= h
        p.drawOn(self.c, MARGIN, self.y)
        self.y -= space

    def h(self, txt):
        self.y -= 3
        self.p(txt, 13, ink=TEAL, face="GuideB", lead=16, space=4)

    def links(self, *keys):
        self.p(
            "  ·  ".join(
                f'<a href="{escape(SOURCES[k], quote=True)}" color="{TEAL}"><u>{escape(k)}</u></a>'
                for k in keys
            ),
            8.1,
            ink=TEAL,
            lead=11.8,
            space=9,
        )

    def table(self, rows, widths, fs=9.1, pad=5):
        cells = []
        for i, row in enumerate(rows):
            cells.append(
                [
                    Paragraph(
                        v,
                        style(
                            fs,
                            fs * 1.27,
                            "GuideB" if i == 0 else "Guide",
                            "#ffffff" if i == 0 else INK,
                        ),
                    )
                    for v in row
                ]
            )
        t = Table(cells, colWidths=widths)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2e5660")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(PALE)]),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), pad),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), pad),
                    ("LINEBELOW", (0, -1), (-1, -1), 0.45, colors.HexColor(HAIR)),
                ]
            )
        )
        _, h = t.wrap(CONTENT, 700)
        self.y -= h
        t.drawOn(self.c, MARGIN, self.y)
        self.y -= 10

    def image(self, name, height, caption):
        self.c.drawImage(
            str(ROOT / "tmp" / "pdfs" / name),
            MARGIN,
            self.y - height,
            CONTENT,
            height,
            preserveAspectRatio=True,
            anchor="c",
            mask="auto",
        )
        self.y -= height + 4
        self.p(caption, 8.4, DIM, lead=11.2, space=9)


def plan_drawing(g):
    """Dimension the two actual frames at the same scale in the rear-axle datum."""
    c = g.c
    scale = 0.268
    for i, variant in enumerate(("A", "B")):
        pivot = WHEELBASE[variant]
        base_x, base_y = MARGIN + 53 + 271 * i, g.y - 113

        def pt(x, y):
            return base_x + x * scale, base_y + y * scale

        def rect(x, y, w, h, fill, stroke=HAIR):
            c.setFillColor(fill)
            c.setStrokeColor(stroke)
            c.rect(*pt(x, y), w * scale, h * scale, stroke=1, fill=1)

        c.setFont("GuideB", 11)
        c.setFillColor(TEAL)
        c.drawString(MARGIN + 271 * i, g.y - 12, f"UGV {variant}")
        c.setLineWidth(0.6)
        rect(-150, -235, 535, 470, "#edf2f1")
        for y in (-235, 195):
            rect(RAIL_START, y, pivot + NOSE_OVERHANG - RAIL_START, 40, "#869ba0")
        for x in (*ARM_BEAMS, *nose_beams(variant)):
            rect(x - 20, -195, 40, 390, "#b5c1c2")
        for x in TRAY_CENTERS:
            rect(x - 100, -230, 200, 460, "#daeaeb")
        rect(50, -130, 200, 260, "#efddce")
        for y in (-275, 275):
            rect(-85.5, y - 22.3, 171, 44.6, "#40565c")
        for y in (0,) if variant == "A" else (-FRONT_HALF_TRACK, FRONT_HALF_TRACK):
            c.setStrokeColor(DIM)
            c.setDash(2, 2)
            c.circle(*pt(pivot, y), 105 * scale)
            c.setDash()
            rect(pivot - 102.5, y - 16, 125, 32, "#40565c")
            c.setFillColor(WARM)
            c.circle(*pt(pivot, y), 2.1, fill=1, stroke=0)
        c.setStrokeColor(TEAL)
        c.setLineWidth(1.25)
        c.setDash(4, 2)
        line = c.beginPath()
        poly = support_polygon(variant)
        line.moveTo(*pt(*poly[0]))
        for v in poly[1:]:
            line.lineTo(*pt(*v))
        line.close()
        c.drawPath(line)
        c.setDash()
        c.setFillColor(WARM)
        c.circle(*pt(ARM_X, 0), 3, fill=1, stroke=0)
        c.setStrokeColor(DIM)
        c.setLineWidth(0.55)
        for x in (0, pivot):
            c.line(*pt(x, -323), *pt(x, -347))
        c.line(*pt(0, -335), *pt(pivot, -335))
        c.setFillColor(INK)
        c.setFont("GuideB", 8.5)
        c.drawCentredString(*pt(pivot / 2, -387), f"{pivot:.0f} mm wheelbase")
    g.y -= 232
    g.p("Top views at the same scale, front to the right. The teal lines mark the conservative tipping edges for all caster headings. Dotted circles show swivel clearance. The orange dot on the bridge locates the arm axis.",8.8,DIM,lead=12)

def power_drawing(g):
    c = g.c
    x = MARGIN
    y = g.y

    def node(dx, dy, w, h, top, sub, fill):
        xx, yy = x + dx, y + dy
        c.setFillColor(fill)
        c.setStrokeColor(HAIR)
        c.roundRect(xx, yy - h, w, h, 4, fill=1, stroke=1)
        c.setFillColor(INK)
        c.setFont("GuideB", 9)
        c.drawCentredString(xx + w / 2, yy - 13, top)
        c.setFont("Guide", 8)
        c.drawCentredString(xx + w / 2, yy - 25, sub)

    def line(points):
        c.setStrokeColor(TEAL)
        c.setLineWidth(1.3)
        p = c.beginPath()
        p.moveTo(x + points[0][0], y + points[0][1])
        for dx, dy in points[1:]:
            p.lineTo(x + dx, y + dy)
        c.drawPath(p)

    line([(110, -16), (133, -16)])
    line([(253, -16), (270, -16), (270, -90), (290, -90)])
    line([(270, -16), (290, -16)])
    line([(385, -16), (398, -16), (398, -48), (412, -48)])
    line([(398, -16), (412, -16)])
    line([(385, -90), (398, -90), (398, -125), (412, -125)])
    line([(398, -90), (412, -90)])
    node(0, 0, 110, 31, "Zeee 4S / EC5", "13.6–16.8 V design", PALE)
    node(133, 0, 120, 31, "40 A main + master", "Short fused feeder", PALE)
    node(290, 0, 95, 32, "K1 motion bus", "Manual enable", "#f5ebe1")
    node(412, 0, 114, 31, "Fused S1 × 2", "Diode + dump each", PALE)
    node(412, -33, 114, 31, "Orion / NERO", "Regulated 24.0 V", PALE)
    node(290, -74, 95, 32, "7.5 A logic latch", "ESP shutdown", "#e4eff1")
    node(412, -74, 114, 31, "Geekworm / Pi", "5 V, 5 A USB-C", PALE)
    node(412, -109, 114, 31, "Powered USB hub", "Sensors / interfaces", PALE)
    c.setFillColor(DIM)
    c.setFont("Guide", 8)
    c.drawString(x, y - 58, "Negative returns share an insulated bus.")
    c.drawString(x, y - 71, "K1 coil and precharge have their own fuses.")
    g.y -= 150


def print_fit_templates(g):
    """Draw the CNC hole datums at true paper scale on a single US Letter page."""
    g.start(
        "Workshop template",
        "Full-scale mounting patterns",
        "Print this page on US Letter at Actual Size (100%). Measure both scale checks with a ruler or caliper before offering the paper to the hardware.",
    )
    c = g.c
    mm = 72 / 25.4
    plates = cut_parts()
    title_y = g.y - 6
    upper_y, lower_y = title_y - 120, title_y - 388
    left, right = 180, 440

    def caption(x, y, label, heading=False):
        c.setFillColor(TEAL if heading else INK)
        c.setFont("GuideB" if heading else "Guide", 11 if heading else 9)
        c.drawCentredString(x, y, label)

    def holes(x_center, y_center, pattern):
        c.setStrokeColor(INK)
        c.setLineWidth(0.65)
        for x, y, diameter in pattern:
            u, v = x_center + x * mm, y_center + y * mm
            c.circle(u, v, diameter * mm / 2, stroke=1, fill=0)
            c.setLineWidth(0.35)
            c.line(u - 3, v, u + 3, v)
            c.line(u, v - 3, u, v + 3)
            c.setLineWidth(0.65)

    caption(left, title_y, "NERO base • top view", True)
    holes(left, upper_y, [(x - ARM_X, y, d) for x, y, d in plates["bridge"].holes if d == 5.5])
    c.setStrokeColor(TEAL)
    c.line(left - 5, upper_y, left + 5, upper_y)
    c.line(left, upper_y - 5, left, upper_y + 5)
    caption(left, upper_y - 18, "Joint 1 axis")
    caption(left, upper_y - 125, "4 × Ø5.5 on 70 × 70 mm. Forward is right.")

    caption(right, title_y, "BotWheel hanger • side view", True)
    c.setDash(3, 3)
    c.setStrokeColor(HAIR)
    c.circle(right, upper_y, 18 * mm, stroke=1, fill=0)
    c.setDash()
    holes(
        right,
        upper_y,
        [(x, y - WHEEL_RADIUS, d) for x, y, d in plates["hanger"].holes if d in (6.6, 20)],
    )
    caption(right, upper_y - 76, "4 × Ø6.6 on Ø36 mm. Center passage Ø20.")
    caption(right, upper_y - 90, "Top of page is up. Check cable and hole clocking.")

    caption(left, lower_y + 110, "Caster top plate • spacer pattern", True)
    c.setLineWidth(0.45)
    c.setStrokeColor(HAIR)
    c.rect(left - 45 * mm, lower_y - 33 * mm, 90 * mm, 66 * mm)
    holes(
        left,
        lower_y,
        plates["caster_pad"].holes,
    )
    caption(left, lower_y - 103, "4 × Ø9 on 75 × 45 mm. Plate outline 90 × 66.")

    caption(right, lower_y + 110, "Print scale in both directions", True)
    c.setStrokeColor(TEAL)
    c.setLineWidth(0.65)
    c.rect(right - 25 * mm, lower_y - 25 * mm, 50 * mm, 50 * mm)
    caption(right, lower_y - 3, "50 × 50 mm")
    caption(right, lower_y - 103, "Measure between the centerlines of opposite sides.")
    y = 88
    x = (WIDTH - 100 * mm) / 2
    c.line(x, y, x + 100 * mm, y)
    for i in range(11):
        tick = 8 if i in (0, 5, 10) else 4
        c.line(x + i * 10 * mm, y - tick / 2, x + i * 10 * mm, y + tick / 2)
    caption(WIDTH / 2, y - 19, "100 mm between end ticks")
    g.y = 56


def weight_details(g, totals):
    """Separate additions from subtotals and identify the basis of every mass."""
    g.start(
        "Mass properties",
        "Component weights by platform",
        "Installed quantities for one complete robot. The rolling base includes its battery, drive wheels, controls and positioning equipment. All values are estimates in kilograms.",
    )
    budgets = [mass_budget(v) for v in ("A", "B")]
    rows = [["Component group", "Quantity or basis", "A (kg)", "B (kg)"]]
    for a, b in zip(*budgets, strict=True):
        rows.append([a.label, a.basis, f"{a.kg:.3f}", f"{b.kg:.3f}"])
    g.table(rows, [202, 178, 73, 73], 8.75, 2.4)
    g.h("Installed totals")
    base = [totals[v][1] for v in ("A", "B")]
    aluminium = [sum(r.kg for r in rows if r.aluminium) for rows in budgets]
    summary = [
        ("Fabricated aluminium subtotal (included in rolling base)", aluminium),
        ("Rolling base, battery installed", base),
        ("AgileX NERO arm", [ARM_KG, ARM_KG]),
        ("Robot with arm, empty flange", [b + ARM_KG for b in base]),
        ("Gripper, adapter and object at rated flange load", [TOOL_KG, TOOL_KG]),
        ("Robot with arm and rated flange load", [b + ARM_KG + TOOL_KG for b in base]),
    ]
    g.table(
        [
            ["Mass summary", "UGV A (kg)", "UGV B (kg)"],
            *[[name, f"{a:.2f}", f"{b:.2f}"] for name, (a, b) in summary],
        ],
        [342, 92, 92],
        9,
        2.5,
    )
    g.p(
        "Aluminium includes the first eight rows. Machined parts use net CAD volume at 2.70 g/cm³, steel at 7.85 g/cm³. Extrusions use supplier mass per length. Purchased drives, casters, arm and battery use listed values. Installed allowances cover electronics, fasteners and harnesses. Totals use unrounded values and zero optional ballast. Allow ±1.5 kg on the rolling base pending weigh-in.",
        9.2,
        lead=12.4,
    )
    g.links(
        "AgileX NERO",
        "BotWheel ratings",
        "Blickle caster",
        "Zeee pack listing",
        "UL crossmember",
        "20 × 40 mast",
    )


def draft(path):
    register_fonts()
    g = Guide(path)
    totals = {v: mass_totals(v) for v in ("A", "B")}
    g.start(
        "Design overview",
        "Mobile bases for the AgileX NERO arm",
        "Each differential-drive base carries the seven-axis NERO, shown here with its elbow raised. Both platforms have removable electronics trays, a depth camera and indoor and outdoor positioning.",
    )
    c = g.c
    arm = arm_reference(COVER_POSE)
    arm_low = [min(link["points"][:, :, i].min() for link in arm) for i in range(3)]
    arm_high = [max(link["points"][:, :, i].max() for link in arm) for i in range(3)]
    for variant, support in (("A", "One front caster"), ("B", "Two front casters")):
        c.setStrokeColor(HAIR)
        c.line(MARGIN, g.y, WIDTH - MARGIN, g.y)
        c.setFillColor(TEAL)
        c.setFont("GuideB", 14)
        c.drawString(MARGIN, g.y - 17, f"UGV {variant}")
        c.setFillColor(INK)
        c.setFont("Guide", 10.5)
        c.drawString(MARGIN + 57, g.y - 17, support)
        length, width, height = base_envelope(variant)
        rear = PANEL_X - ESTOP_PROJECTION
        low, high = (rear, -width / 2, 0), (rear + length, width / 2, height)
        posed = [max(b, d) - min(a, c0) for a, b, c0, d in zip(low, high, arm_low, arm_high)]
        c.setFont("GuideB", 12)
        c.drawRightString(
            WIDTH - MARGIN, g.y - 17, f"Base  {length:.0f} × {width:.0f} × {height:.0f} mm"
        )
        c.setFont("Guide", 9)
        c.drawRightString(
            WIDTH - MARGIN,
            g.y - 32,
            "With arm as shown  " + " × ".join(f"{d:.0f}" for d in posed) + " mm",
        )
        top = g.y - 23
        for name, x, w, h in (("assembly", MARGIN, 365, 162), ("caster", 427, 132, 89)):
            c.drawImage(
                str(ROOT / "tmp" / "pdfs" / f"{name}_{variant}.png"),
                x,
                top - 162 + (162 - h) / 2,
                w,
                h,
                preserveAspectRatio=True,
                anchor="c",
            )
        c.setFont("Guide", 8)
        c.setFillColor(DIM)
        c.drawCentredString(493, top - 140, "Front caster mount, underside")
        g.y = top - 166
    g.h("Principal component masses")
    alu = {v: sum(row.kg for row in mass_budget(v) if row.aluminium) for v in ("A", "B")}
    g.table(
        [
            ["Estimated installed mass", "UGV A", "UGV B"],
            ["Fabricated aluminium structure", f"{alu['A']:.2f} kg", f"{alu['B']:.2f} kg"],
            ["AgileX NERO arm", f"{ARM_KG:.2f} kg", f"{ARM_KG:.2f} kg"],
            [
                "Two rear wheel motors with encoders",
                f"{HUB_PAIR_KG:.2f} kg",
                f"{HUB_PAIR_KG:.2f} kg",
            ],
            ["One Zeee 4S battery", f"{PACK_KG:.3f} kg", f"{PACK_KG:.3f} kg"],
            [
                "Rolling base, including battery and electronics",
                *[f"{totals[v][1]:.2f} kg" for v in ("A", "B")],
            ],
            [
                "Complete robot with arm and 3 kg end load",
                *[f"{totals[v][1] + ARM_KG + TOOL_KG:.2f} kg" for v in ("A", "B")],
            ],
        ],
        [320, 103, 103],
        9.15,
        2.7,
    )
    g.p(
        "Dimensions are length × width × height, including caster swing, rear controls and fixed antenna. The illustrated arm has an empty flange. The 3 kg load includes the gripper, adapter and object. Page 5 covers full reach and page 11 itemises the masses.",
        9.1,
        lead=12.1,
        space=4,
    )
    g.links("AgileX NERO", "BotWheel ratings", "Zeee pack listing")

    g.start(
        "Mechanical layout",
        "Contact geometry and mounting datums",
        "Millimetres throughout. The floor rear edge is x = −150. The rear axle is x = 0. The centerline is y = 0 and the ground is z = 0. Positive x points forward and positive y left.",
    )
    plan_drawing(g)
    g.table(
        [
            ["Interface", "Assembly coordinates and dimensions"],
            [
                "Rolling contacts",
                "Rear tire centers (0, ±275, 85.5). Front pivots (565, 0) on A and (500, ±110) on B. Actual front contacts orbit their pivots at 40 mm radius.",
            ],
            [
                "Vertical stack",
                "Belly underside/top z = 126/129. Rib bottom 100.6. Caster top 161, spacer 161–169, crossmembers 169–209, trays 209–212 and structural arm face 219. Hanger bottom 53.",
            ],
            [
                "NERO base",
                "Joint-1 axis (150, 0). Four Ø5.5 clearance holes at x = 110 / 180 and y = ±35. Their midpoint is x = 145. The vendor mesh puts the axis 5 mm forward of the pattern center.",
            ],
            [
                "Frame and envelope",
                "Floor x = −150 to +385, y = ±235. Upper rails run from −149 to +666 (A) or +601 (B). Rear controls reach −170. Front sweep ends at +670 or +605. Rear tyres span 594.6 mm. Fixed antenna top is z = 433.5.",
            ],
            [
                "Swappable interface",
                "Plate centers x = −60 and +355. Each 200 × 460 mm plate uses four Ø9 holes on 160 × 430 mm centers into the top rail slots. Preserve this perimeter on new plates.",
            ],
        ],
        [116, 410],
        9.35,
    )
    g.p(
        "Reserve a 105 mm radius around each swivel pivot at wheel and fork height. B has 10 mm between caster sweeps and 10 mm to the belly. At the nose the upper rails begin at z = 169, above the 161 mm caster top. Check forks, shims and fasteners through independent 360° swivels.",
        9.3,
        DIM,
    )
    g.links("NERO user manual", "NERO inertial model", "Blickle caster", "Wheel drawing")

    g.start(
        "Fabrication",
        "Structure and machining",
        "The arm and casters bear directly on four crossmembers. The 3 mm belly sheet supports the battery and electronics.",
    )
    g.image(
        "open_frame.png",
        116,
        "UGV B under the service plates. The camera mast bolts to the forward beam. The orange battery and adjacent converter sit on the ribbed belly.",
    )
    g.table(
        [
            ["Part / quantity per base", "Finished stock (mm)", "Attachment"],
            [
                "Belly / 1 and ribs / 2",
                "6061-T6, 535 × 470 × 3. Two 25.4 × 25.4 × 3.175 angles, L = 450.",
                "Ten perimeter M8 at y = ±215. Ribs at x = −70 and 368 share four end bolts and use M5 at y = ±108. Ten 40 mm sleeves support the six forward perimeter bolts and the four arm-beam bolts at y = ±95.",
            ],
            [
                "Upper rails / 2, hub blocks / 2, beams / 4",
                "40-4040-UL. Upper rails 815 (A) or 750 (B), lower blocks 240, crossmembers 390.",
                "Arm beams at x = 70/230, two gussets per end. Nose beams at x = 527.5/602.5 (A) or 462.5/537.5 (B), one gusset per end on the outside face. All tops at z = 209.",
            ],
            [
                "Bridge / 1, hangers and hub ties / 2 each",
                "200 × 260 × 10 bridge, 116 × 151 × 10 hangers, 130 × 70 × 6 ties.",
                "Six M8 bridge bolts at x = 70/230, y = 0, ±105. Each outer hanger uses four M8 and four M6 on the Ø36 hub circle. Six M8 per inner tie connect both rail levels.",
            ],
            [
                "Caster / 1 or 2, one pad each",
                "Blickle 575316, Ø125 × 32. Pad 96 × 72 × 8.",
                "Face the 90 × 66 caster plate up. Use the 75 × 45 pattern. Pass four M8 up through each caster and full-face pad into the two downward-facing nose slots. Center pads at the page 2 pivots.",
            ],
            [
                "Camera mast / 1, identical feet / 3",
                "20-2040 × 95. Machine three 52 × 76 × 5 feet for camera, GNSS and UWB.",
                "End-tap both cores M5, both ends. Join foot to mast with two flush 90° M5 screws from below (Ø10.5 countersinks). Bolt foot to forward beam with two M8 at y = ±30.",
            ],
            [
                "RF masts / 2 and panel / 1",
                "20-2040 × 195/155 on 5 mm feet. Recessed panel 378 × 76 × 3.",
                "Rotate RF feet 90° onto side slots. Two short angles support the GNSS plate. Two 60 mm angles mount the operator panel at x = −130.5, using the aft hub-tie bolts. See the cut and drill details in the parts list.",
            ],
        ],
        [122, 137, 267],
        8.7,
        4,
    )
    g.h("CNC and assembly")
    g.p(
        "Cut plate DXFs at 1:1 in mm. Countersink all three mast feet from below. For angle stock, isolate one DRILL layer per face and zero at the outside corner and saw end. Use ±0.15 mm hole location, ±0.25 mm outline and a 0.3 mm edge break.",
        9.4,
    )
    g.p(
        "Load slide-in nuts first. Square the rails, fit the ties and seat hub bosses flush. Check cable exits, threads, slot-lip capacity, screw torque and full swivel before wiring.",
        9.4,
    )
    g.links("Wheel drawing", "Blickle caster", "UL crossmember", "20 × 40 mast", "E-stop dimensions", "Rear switch drawing")

    g.start(
        "Modularity",
        "Service plates and sensor interfaces",
        "The arm, camera mast, RF masts and IMU stay on the frame when either service plate lifts off.",
    )
    g.table(
        [
            ["Station", "Mechanical interface", "Installation and service"],
            [
                "Rear compute tray",
                "200 × 460 × 3 mm. Pi pattern 58 × 49, Ø2.8 for M2.5.",
                "Use 8 mm insulated standoffs and active cooling. Hub in center bank, Pi regulator outboard of Pi. The ESP sled has a 50 × 50 attachment pattern.",
            ],
            [
                "Front service tray",
                "Same four perimeter screws and M4 module grid as the rear. Use blank or Pi-pattern tray at either end.",
                "Reserve 180 × 185 × 105 for covered power distribution. Leave room around the receiver and service plugs. Start with ≤2.5 kg per tray and check sag.",
            ],
            [
                "Expansion grid",
                "Ø4.5 through-holes on 25 mm increments in three banks. Local x = -50 to +50. Local y = -175/-150/-125, -25/0/25, 125/150/175.",
                "Use M4 screws, back nuts or captive retainers. Mount boards on an adapter and keep at least 25 mm clear for cable bends, and more where plug makers specify.",
            ],
            [
                "Fixed belly",
                "Zeee body 169 × 48 × 42, long axis across the robot. Arm-trim bay beneath bridge.",
                "Pad the floor and ends. Two 20 mm straps pass through metal slots. Exit leads toward +y, away from caster hardware. Install trim only after weighing. Limit trim stack to 30 mm and clear beam underside.",
            ],
            [
                "Front camera",
                "20 × 40 mast at x = 602.5 (A) or 537.5 (B), y = 0. D435 bottom 1/4-20 thread and keyed shelf with Ø6.7 hole. Front optic at x = 647 or 582, z = 329.",
                "Fit washer and screw to actual thread depth. Point forward and level initially. Check the floor and near-field blind zone with real obstacles.",
            ],
            [
                "GNSS / UWB / IMU",
                "GNSS mast (150, +215), steel plate top z = 411. UWB mast (150, −215), sled top z = 373. Fixed IMU at (260, 0).",
                "Retain the magnetic GNSS patch on steel and coil coax with strain relief. Place the UWB antenna beyond the metal edge on insulated standoffs. Bolt the IMU down and record its pose.",
            ],
            [
                "Power and drive adapters",
                "Floor provides M4 adapter patterns for converter, drives, resistors and fixed IMU.",
                "Match-drill small metal adapter blanks to actual devices. Bond resistor housings to heat sinks on the metal frame, clear of LiPo and plastics. Guard hot surfaces.",
            ],
        ],
        [102, 192, 232],
        9,
        5,
    )
    g.h("Swap procedure")
    g.p(
        "Park, chock and support the arm in a service pose. Open the master, unplug EC5 and balance lead, then check the motion and 24 V buses are discharged. Unplug labeled module connectors, release the four tray screws, lift clear of the rails and slide the tray out. Reconnect and record mass and sensor offsets after a swap."
    )
    g.p(
        "Print the two battery stops flat, the module sleds flat and the camera shelf upside down on its broad face. Start with four walls and 35–45% infill. Through-bolt the carriers. Keep the arm, wheel and caster load paths in metal.",
        9.4,
    )
    g.links("Pi 5 drawing", "ESP32 board listing", "RealSense D435", "RTK kit", "UWB hardware")

    g.start(
        "Engineering checks",
        "Stability with the arm extended",
        "Distance to the nearest tipping edge is calculated in the floor plane. Positive values are inside the conservative support boundary.",
    )
    rows = [["Operating case", "Base limits", "A / B at 22 kg", "A / B as designed¹"]]
    for case, name, limits in [
        (PARKED, "Parked, full reach", "Chocked, grade ≤0.5°"),
        (CREEP, "Straight creep, full reach", "≤0.10 m/s, ≤1°, ≤0.10 m/s²"),
        (STOWED, "Travel, arm stowed", "≤0.35 m/s, ≤3°, ≤0.25 m/s²"),
    ]:
        at_floor = " / ".join(f"{margin(v, case, MIN_BASE_KG):.1f}" for v in ("A", "B"))
        nominal = " / ".join(f"{margin(v, case, totals[v][1]):.1f}" for v in ("A", "B"))
        rows.append([name, limits, at_floor + " mm", nominal + " mm"])
    g.table(rows, [129, 166, 111, 120], 9.6, 6)
    g.p(
        "¹ At the rolling-base masses on page 1. Each cell gives the worst projected center-of-pressure clearance across all tipping edges for A and B. The design target is ≥25 mm. Both slopes and accelerations act in the least favorable direction. Stowed travel includes turning. Full-reach creep assumes a held arm and straight-line motion.",
        9.4,
        DIM,
    )
    g.h("Mass and reach limits")
    g.p(
        f"Use a measured rolling base of at least {MIN_BASE_KG:.0f} kg. Its CG must lie at x = 145–182 mm, |y| ≤12 mm in the page 2 datum. For a 3 kg flange load, the {MAX_GROSS_KG:.0f} kg gross ceiling gives a {MAX_GROSS_KG - ARM_KG - TOOL_KG:.1f} kg upper base limit. Full extension assumes the loaded robot’s CG height ≤400 mm, arm CG radius ≤260 mm and load CG radius ≤660 mm (580 mm reach plus 80 mm tool offset). Stowed travel uses height ≤350 mm and both radii ≤150 mm."
    )
    g.p(
        f"The component model places the rolling base’s longitudinal center of gravity at x = {totals['A'][2]:.0f} mm for A and {totals['B'][2]:.0f} mm for B. Verify both coordinates on wheel scales with the battery and service modules installed. Page 10 describes the tilt test for the loaded robot.",
        9.7,
    )
    g.h("How caster swivel enters the result")
    g.p(
        "The rear tire contacts stay at (0, ±275). Each front contact follows a 40 mm circle. For each side, draw the inner tangent from the fixed rear contact to the corresponding front circle. Intersect the side with the line through that pivot parallel to x to obtain a conservative front vertex. B joins its two virtual vertices. This inner polygon holds for independent swivel headings while every wheel is loaded. At the design masses, A is most vulnerable about either diagonal side, with the load roughly 60° off forward. B is most vulnerable across its rear axle with the load behind the robot."
    )
    g.p(
        "For every edge, take the smallest inward distance d from the allowed base CG box. At the arm axis take distance D, then subtract the arm and tool radii. The effective margin is [b·d + 4.8(D − r<sub>a</sub>) + 3(D − r<sub>t</sub>)] / (b + 7.8) − h[tan θ + a/(9.81 cos θ)]. Here b is base mass in kg, h is loaded CG height in mm, θ is grade and a is acceleration in m/s². Take the smallest edge result. The AgileX link masses and offsets bound the horizontal mass moment at 1.067 kg·m for 4.581 kg. Assigning the remaining 0.219 kg to 0.70 m bounds the total arm CG radius to 0.254 m, rounded up to 0.260 m.",
        9.45,
    )
    g.p(
        "Park for arm movement. Enable extended creep only with a confirmed held arm pose and grade. Inhibit commanded yaw and test starts, braking and power loss. Stow before turning. Arm acceleration, floor gaps and tool contact introduce additional tipping moments. Verify the OEM load-center and wrist-moment limits for the actual gripper. A 0.5 kg gripper and adapter leave 2.5 kg for the object.",
        9.5,
        DIM,
    )
    g.links("NERO inertial model", "AgileX NERO", "Blickle caster")

    g.start(
        "Engineering checks",
        "Wheel torque and frame loading",
        "Sizing uses a 42 kg gross load. The calculations are preliminary hand checks. Measured grip, joint stiffness and temperature set the commissioned limits.",
    )
    g.h("Traction at the uphill operating point")
    g.p(
        "With rolling coefficient 0.03, 3° grade and 0.25 m/s² acceleration, required force F = 42[0.25 + 9.81(sin 3° + 0.03 cos 3°)] = 44.4 N. Allow 30% for load asymmetry and starting losses. With 85.5 mm radius wheels, each axis requires 1.3 F r / 2 = 2.47 N·m at 39.1 rpm for 0.35 m/s."
    )
    g.table(
        [
            ["Check", "Calculation or selection", "Commissioning criterion"],
            [
                "Motor current",
                "BotWheel Kt = 0.951 N·m/A. Demand 2.60 A Iq per side. 5 A continuous motor current gives about 4.76 N·m at low speed.",
                "Start at 5 A with thermal derating. The S1 minimum is 12 V and its typical range is 16–48 V. Prove 2.47 N·m at 39 rpm after the diode at the lowest permitted pack voltage.",
            ],
            [
                "Tire adhesion",
                "Assume measured tire/floor friction ≥0.40 and each rear wheel carries ≥20% of gross weight in transit. At 42 kg, available total pull ≥65.8 N versus 57.7 N demand.",
                "Measure left/right normal loads and test startup, braking and turns on the intended floor. Caster scrub in a pivot turn needs its own test.",
            ],
            [
                "Wheel loads",
                "Extreme screen of 1.5 × gross = 63 kg-equivalent on one contact. Caster rating 120 kg at 3 km/h. BotWheel radial rating 80 kg each.",
                "Screen covers slow rolling on smooth surfaces. For straight creep, test grip and tracking with the lightly loaded drive wheel in the worst arm poses.",
            ],
            [
                "Loaded mass",
                f"At 3.0 kg total tool and object, estimated gross masses are {totals['A'][1] + ARM_KG + TOOL_KG:.2f} kg (A) and {totals['B'][1] + ARM_KG + TOOL_KG:.2f} kg (B). Page 1 gives the rolling-base masses.",
                "The 42 kg structural design case covers additional modules within the measured CG and wheel-load limits. Check the scale readings after every module change.",
            ],
        ],
        [98, 210, 218],
        8.85,
        5,
    )
    g.h("Arm load path")
    g.p(
        "For a severe static screening case, place the entire 4.8 kg arm at 0.58 m and the 3 kg tool/load at 0.66 m. A factor of 2 gives a design moment of 93.5 N·m and vertical load of 153 N. Beam centers are 160 mm apart. Peak beam reaction is W/2 + M/0.16 = 661 N."
    )
    g.p(
        "For a 100 mm effective strip of 10 mm bridge, M + W L/4 gives 59.8 MPa nominal bending stress. At 661 N centered, a 390 mm crossmember with I = 8.7059 cm⁴ gives 14.8 MPa and 0.14 mm deflection. Upper 40-4040-UL rails on 565/500 mm spans give 21.4/19.0 MPa and 0.41/0.29 mm (A/B). Both assume simple supports and E = 68.95 GPa."
    )
    g.p(
        "At 1.5 × 42 kg on one caster, the 618 N load and 40 mm trail give a 24.7 N·m moment. Across the two nose beams, 75 mm apart, the larger reaction is 639 N. An 8 mm pad with a 50 mm effective strip gives about 68 MPa under that moment plus the center load. Verify pad seating and M8 joint uplift for all swivel angles.",
        9.5,
    )
    g.p(
        "The ideal lifting-side M5 arm bolt sees 0.67 kN before prying. The 3 mm belly carries local equipment. An ideal 40 mm net strip spanning 138 mm from the x = 230 ties to the front rib, with 1.5 kg at 2g, gives 16.9 MPa and 0.26 mm sag. Proof-load actual point mounts, holes and straps. Check joints, slot lips, torsion and all bolt rows with restrained fore/aft and side loads.",
        9.4,
        DIM,
    )
    g.links("BotWheel ratings", "Motor constants", "S1 datasheet", "UL crossmember", "20 × 40 mast")

    g.start(
        "Electrical architecture",
        "Power distribution from one 4S pack",
        "The RC pack supplies the wheel drives directly through protection. The arm and computer each receive their own regulated supply.",
    )
    power_drawing(g)
    g.table(
        [
            ["Branch", "Starting protection and wiring", "Connection"],
            [
                "Battery main",
                "40 A DC MRBF, shrouded holder, short 10 AWG copper feeder. Fit within 100 mm of the EC5 where practicable.",
                "Battery positive → fuse → accessible master isolator → distribution. Insulated return bus to pack negative. Bond exposed frame at one defined point if required by the final grounding design.",
            ],
            [
                "Left and right S1",
                "One 10 A fuse and 16 AWG input pair per controller, downstream of K1. Initial DC allocation 6 A each.",
                "Fit one reverse-blocking Schottky per positive input. S1 A/B/C to motor, Hall/AB/thermistor harness to matching S1. Wire one 2 Ω / 50 W resistor to each S1 brake-resistor terminal pair. Mount and cool resistors on metal.",
            ],
            [
                "24 V arm",
                "25 A input fuse, 12 AWG. Orion 12/24-10, 9–18 V input. A 15 A output fuse feeds a blocking diode, then the arm and parallel 25 V shunt. Use 14 AWG trunk and rated terminals.",
                "Target 24.0 V at the arm under nominal load. Verify across 0–10 A. Adjustable converters can ship at 26.4 V. Preserve the OEM harness. Orion remote-off during precharge.",
            ],
            [
                "Logic and USB",
                "7.5 A fuse / 16 AWG → Pololu 2813 latch, then 5 A Pi and 3 A hub subfuses / 18 AWG. Both remain live on a motion E-stop.",
                "Geekworm Pi 5 PD → 5 A USB-C cable → Pi. Feed StarTech hub from latched 4S. Power the ESP from one USB port. Feed the IMU and CAN Pal from the ESP board’s regulated 3.3 V.",
            ],
            [
                "Coil / precharge",
                "5 A coil fuse, 10 A precharge fuse and 16 AWG power wiring. Use low-current control contacts to drive the isolated DC precharge relay.",
                "Dual-NC mushroom interrupts the coil and precharge command. A 2.2 Ω pulse-rated resistor limits initial current to 7.64 A at 16.8 V. Insulate live studs and resistor tabs.",
            ],
        ],
        [92, 204, 230],
        8.9,
        5,
    )
    g.p(
        "Size wires for their actual length, bundle, insulation temperature and connector rating. Size fuse interrupt capacity to the available battery fault current. Check voltage drop at the far end and coordinate branch fuses with the main fuse. Route motor phases away from USB, IMU, GNSS and balance leads.",
        9.5,
    )
    g.links("Zeee pack listing", "S1 datasheet", "Orion datasheet", "Pi regulator")

    g.start(
        "Electrical architecture",
        "Enable, braking and battery limits",
        "The physical E-stop drops the traction and arm contactor. The separately fused computer branch can record the event.",
    )
    g.h("Enable circuit and restart")
    g.p(
        "K1 coil is fed through a 5 A fuse and a D1D20 DC relay. Route its control input through E-stop NC1 and [ENABLE pushbutton or K1 auxiliary NO]. Put 120 Ω / 5 W across the relay input for auxiliary wetting current. A default-off ESP gate switches its return. NC2 and PRECHARGE feed a second D1D20 input with its own default-off gate. Its output, 10 A fuse and 2.2 Ω / 100 W resistor form the bypass across K1."
    )
    g.p(
        "Keep drives idle and Orion remote-off. Limit precharge to 1 s with release and cooldown before retry. Initial resistor load is 128 W at 16.8 V. Confirm pulse energy and sense both sides of K1 with protected dividers. Require a fresh ENABLE press above 90% pack voltage and verify both S1 buses charge. Close the Orion remote contact only after K1 latches. Test that E-stop release alone cannot restart either branch."
    )
    g.h("Regenerated energy and loss of power")
    g.p(
        "Set both S1 brake resistances to their measured values, enable each brake chopper and DC bus voltage feedback, and commission overvoltage thresholds above the 16.8 V full-pack maximum but below the limits of every part on that isolated S1 bus. The blocking diodes prevent traction regeneration from charging a full pack. Scope hardest normal braking and power-off run-down. Heat-sink the diodes and dump resistors. Their continuous ratings depend on mounting."
    )
    g.p(
        "AgileX specifies a 24 V supply capable of at least 10 A and a 26 V maximum for a nonstandard supply. The Orion's 10 A rating must hold at the installed temperature. Put a third blocking diode after its output fuse. Wire a maxon DSR 70/30 directly across the downstream arm bus, close to the arm connector. Set its threshold to 25 V (DIP 2, 5, 6 ON). Verify the test points read about 2.50 V, then scope the actual connector under controlled reverse-energy injection, load release and stop."
    )
    g.p(
        "Require peaks below 26 V including measurement error. The shunt allows 25 W continuous at 25 °C in free air. Check pulse curves, log temperature and inhibit arm use before thermal shutdown. Support the arm for power-cut tests. Measure wheel coast distance and chock during manipulation."
    )
    g.h("Energy budget and per-cell shutdown")
    g.table(
        [
            ["Quantity", "Planning assumption and result"],
            [
                "Pack and peak draw",
                "4S, 10 Ah, 148 Wh at nominal 14.8 V. At 13.6 V allow 12 A drive DC, 40 W logic/USB and 4 W control. At 90% conversion the 150 W arm case draws ~28 A total. Allow ~35 A total at the 24 V/10 A rail rating, plus startup inrush. Verify wire and fuse temperatures.",
            ],
            [
                "Runtime",
                "80% usable energy = 118.4 Wh. At 55 W traction input, 25 W electronics / 0.90, 4 W auxiliaries and 60 W arm / 0.90, estimate 46 min. With the arm rail off, about 82 min. Measure Wh on the real duty cycle.",
            ],
            [
                "Per-cell interlock",
                "Read four cells from the balance connector via FLVS ADV S.Port. Proposed warning 3.60 V/cell, controlled stop at 3.50 V sustained, hard motion inhibit at any cell ≤3.40 V or lost telemetry. Check thresholds against the pack label and sag. Shut down Pi, then pulse the logic latch OFF on acknowledgement or timeout. Unplug main and balance leads for storage.",
            ],
        ],
        [102, 424],
        9,
        4,
    )
    g.links(
        "NERO user manual", "ODrive power configuration", "Arm shunt manual", "Zeee pack listing"
    )

    g.start(
        "Control and localization",
        "Feedback, perception and interfaces",
        "Each wheel closes its own current loop. The ESP32 handles deterministic commands and interlocks. The Pi runs perception, localization and arm coordination.",
    )
    g.table(
        [
            ["Connection", "Transport and role"],
            [
                "Pi ↔ ESP32-S3",
                "USB serial with sequence, timestamp and CRC. Pi sends velocity/yaw or bounded torque setpoints. ESP returns encoder, measured Iq, fault, pack and IMU samples. Reserve USB/boot and N16R8 memory pins when assigning GPIO.",
            ],
            [
                "ESP ↔ wheel drives",
                "ESP TWAI → CAN Pal → daisy-chain S1 left/right on classic CAN 500 kbit/s, IDs 1/2. Fit 120 Ω at each physical end, ~60 Ω between H/L power-off. Common power reference per S1 guide. Leave optional 12 V logic pin unused.",
            ],
            [
                "Pi ↔ NERO",
                "Use the arm's supplied or compatible USB-CAN adapter as a separate SocketCAN interface, OEM harness and SDK settings. Enable only a commissioned arm pose/duty envelope. Teach pendant or OEM emergency functions stay available.",
            ],
            [
                "ESP ↔ rigid IMU",
                "BNO085 over 3.3 V SPI, INT and reset. Align axes to base frame, log gyro bias and measure lever arm. Prefer gyro and acceleration near high-current wiring unless heading calibration supports magnetometer use.",
            ],
            [
                "Pi ↔ outdoor / indoor",
                "RTK rover via USB, RTCM3 downlink from NTRIP on Pi or surveyed radio base. One DWM1001-DEV PANS tag via USB/UART, four surveyed fixed anchors enclosing the working area, varied heights where feasible.",
            ],
            [
                "Pi ↔ scene",
                "D435 via powered USB 3 hub and librealsense. Start at 640 × 480, 30 Hz and measure dropped frames/latency on the chosen Pi OS. Save camera-to-base transform. ZED 2i SDK depth requires compatible NVIDIA compute.",
            ],
        ],
        [122, 404],
        9.0,
        4,
    )
    g.h("Torque and odometry")
    g.p(
        "Configure 15 pole pairs, 3,200 quadrature counts/rev, Kt 0.951 N·m/A, Hall commutation and incremental wheel feedback per the BotWheel setup. In torque mode send Set_Input_Torque in N·m, read Get_Iq (setpoint and measured), Get_Encoder_Estimates, temperatures and bus voltage/current. Explicitly enable cyclic Iq. Use the estimated wheel torque Kt × Iq and calibrate sign and scale with a reaction arm and scale. The estimate includes model error and tire losses."
    )
    g.p(
        "At 100 Hz, outer-loop wheel speeds are (v ± bω/2)/r with b = 0.550 m and r = 0.0855 m. Use measured effective radius and track after calibration. Ramp torque and apply overspeed, thermal and traction limits. A 150 ms stale command or lost wheel feedback requests a stop, then inhibits torque. Configure independent S1 command watchdogs and require manual re-enable after a fault."
    )
    g.h("Position quality and obstacle coverage")
    g.p(
        "Fuse wheel and IMU into continuous odom. Transform RTK ENU or surveyed UWB into map, compensate antenna/tag offsets and gate stale data, RTK status and UWB residuals. A single antenna/tag supplies position. Obtain heading through motion and IMU alignment. Mask the chassis/arm from depth and include masts in the arm collision scene."
    )
    g.p(
        "At 0.35 m/s, 0.15 s perception latency and 0.25 m/s² braking give 0.30 m before margin. Begin tests at a 0.50 m stop threshold. Measure wet/dark/bright targets, floor returns and blind zones. D435 min-Z is about 0.28 m at max resolution. Keep automatic reverse disabled until rear sensing or equivalent coverage is fitted.",
        9.4,
    )
    g.links(
        "CANSimple",
        "S1 CAN wiring",
        "BNO085 breakout",
        "PANS deployment",
        "RealSense D435",
        "ZED compute",
    )

    g.start(
        "Commissioning",
        "Measurements before releasing motion",
        "Start with B and an inert fixture. Record the as-built mass, wheel reactions, voltages, torque and sensor offsets for each configuration.",
    )
    g.table(
        [
            ["Stage", "What to do", "Acceptance evidence"],
            [
                "1  Bench fit",
                "Print the 1:1 arm, hub and caster templates. Match bolt spacing, hole clocking, cable pass-through, thread form/depth and direction, caster trail/height, pack leads, board dimensions and USB clearances.",
                "A screw in every required hole by hand. No bottoming, rubbing or crushed leads. Confirm switch cutout and actual included arm adapter. Revise DXF and STEP together if a part differs.",
            ],
            [
                "2  Frame and load",
                "Square the frame, witness-mark fasteners and load the arm bridge with a restrained dummy fixture. Increase vertical load and base moment separately up to the intended working envelope. Test in both fore/aft and lateral directions.",
                "No fastener slip, permanent set, wheel-hanger rub or plate cracking. Measure deck deflection under load and after unloading. Compare with prediction and tool accuracy needs.",
            ],
            [
                "3  Support geometry",
                "Weigh the bare base on equal-height scales. Record all contact coordinates as the casters swivel. Compute (x,y) = Σ F<sub>i</sub> (x<sub>i</sub>, y<sub>i</sub>) / Σ F<sub>i</sub>. Repeat with restrained arm and a 3 kg flange fixture. Estimate loaded CG height from measured shift vs tan θ.",
                "Meet page 5 mass/height limits and ≥25 mm normal-edge reserve. Each rear wheel ≥20% in stowed travel. On B require all four positive, repeatable reactions after shimming. Stop if it rocks or a contact unloads.",
            ],
            [
                "4  Power",
                "Use a current-limited supply first. Verify polarity, each cell and Pi voltage under camera load. Exercise the arm rail with a dummy load from 0 to 10 A and controlled reverse current. Test precharge, manual restart, low-cell fault and full-pack braking.",
                "Scope the arm connector below 26 V including overshoot. Verify NERO drop/holding behavior with restraint. Record coil inrush, bus transients, temperatures and absence of upstream USB backfeed.",
            ],
            [
                "5  Drive and sense",
                "Lift wheels. Calibrate both controllers, thermistors and encoders. Apply small positive/negative torque and verify signs. Ground-test 2.47 N·m at 39 rpm at low bus voltage. Check command loss, E-stop/coast, turning and stopping distance.",
                "Compare Iq-derived torque with measured force × lever length. Log slip, wheel temperatures and distance with margin. Register/map test targets and a surveyed indoor/outdoor path.",
            ],
            [
                "6  Arm integration",
                "Chock and restrain the base. Increase dummy load and reach in stages, including fore/aft, side and diagonal poses toward each tipping edge. Record wheel reactions and tool motion. Check mast and camera clearance.",
                "With fixed arm, test straight creep up to 0.10 m/s. Record starts, braking and power-cut peaks with restraint. Require ≥25 mm reserve and loaded contacts. Stow for turning. Repeat after tray/tool changes.",
            ],
        ],
        [91, 218, 217],
        9,
        5,
    )
    g.h("Files for the bench")
    g.p(
        "Open UGV_A.step or UGV_B.step in Fusion. Hide the orange footprint datum and insert NERO_reference_pose_mm.stl in millimetres at the assembly origin for an overlaid vendor reference. Keep the mesh in its original position. Use the 1:1 CNC files in results/cnc and the carriers in results/print. The linked purchase-list.html next to this guide gives A/B quantities, shared items and hardware options."
    )
    g.links("AgileX arm SDK", "NERO ROS driver", "RealSense Linux build", "ROS state estimation")
    weight_details(g, totals)
    print_fit_templates(g)
    g.end()
    g.c.save()


if __name__ == "__main__":
    RESULTS.mkdir(exist_ok=True)
    draft(RESULTS / "UGV_design_guide.pdf")
