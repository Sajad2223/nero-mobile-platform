"""Compare two pre-CAD chassis concepts and draw the review PDF. Dimensions are mm.

Run from the project root with Python and ReportLab: python compact_study.py
The current baseline is the November advisor edition. The study writes only its own PDF.
"""

from dataclasses import dataclass, replace
from math import cos, pi, radians, sqrt, tan
from pathlib import Path

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import landscape, letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.lib.utils import simpleSplit

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "results" / "compact_base_review.pdf"
AL_KG_MM3 = 2.70e-6
LB_PER_IN_TO_KG_PER_M = 0.45359237 / 0.0254
SIDE80, BEAM40, MAST20 = (w * LB_PER_IN_TO_KG_PER_M for w in (0.1480, 0.0868, 0.0428))
ARM_KG, END_LOAD_KG = 4.8, 3.0
ARM_CG_RADIUS, END_LOAD_RADIUS = 260.0, 660.0
LOADED_CG_HEIGHT = 400.0
TRAIL, CASTER_SWEEP = 40.0, 105.0
CG_Y_TOL, REQUIRED_MARGIN = 12.0, 25.0
MIN_BASE, MASS_ALLOWANCE = 22.0, 1.5
WIDTH_NOW, LENGTH_NOW = 644.6, 983.0
UPPER_START, NOSE_EXTENSION = -149.0, 101.0
LOWER_LENGTH, TYRE_WIDTH = 240.0, 44.6
PARKED = (0.5, 0.0)
CREEP = (1.0, 0.10)


@dataclass(frozen=True)
class Layout:
    name: str
    wheelbase: float
    rear_track: float
    caster_half_track: float
    arm_x: float
    cg_bounds: tuple[float, float]

    @property
    def upper_length(self):
        return self.wheelbase + NOSE_EXTENSION - UPPER_START

    @property
    def size(self):
        # Direct-mounted 3 mm rear panel with 18 mm of control projection.
        rear_limit = UPPER_START - 3 - 18
        return self.wheelbase + CASTER_SWEEP - rear_limit, self.rear_track + TYRE_WIDTH


PROPOSED = [Layout("A", 565, 550, 0, 150, (145, 182)), Layout("B", 500, 550, 110, 150, (145, 182))]
CURRENT = [Layout(p.name, 610, 600, p.caster_half_track, 170, (170, 225)) for p in PROPOSED]
CURRENT_MASS = {"A": 28.3767345, "B": 29.3605372}


def component_budget(layout):
    """Net reductions vs the current parts and a component-based longitudinal CG estimate."""
    sheet_saving = (670 * 520 - 535 * 470) * 3 * AL_KG_MM3
    rib_area = 2 * 25.4 * 3.175 - 3.175**2
    one_rib_saving = 50 * rib_area * AL_KG_MM3
    one_tray_saving = (210 * 500 - 200 * 460) * 3 * AL_KG_MM3
    panel_saving = (510 - 460) * 76 * 3 * AL_KG_MM3
    two_ties = 2 * (130 * 70 - 6 * pi * 4.5**2) * 6 * AL_KG_MM3
    upper = 2 * layout.upper_length / 1000 * BEAM40
    lower = 2 * LOWER_LENGTH / 1000 * BEAM40
    extra_fasteners, mast_adapters = 0.26, 0.11
    savings = {
        "Side rails and hub ties": 2 * 0.885 * SIDE80 - upper - lower - two_ties,
        "Belly and two angle ribs": sheet_saving + 2 * one_rib_saving,
        "Four crossmembers": 4 * (0.440 - 0.390) * BEAM40,
        "Two lift-off trays": 2 * one_tray_saving,
        "GNSS and UWB masts": 0.360 * (BEAM40 - MAST20) - mast_adapters,
        "Rear operator panel": panel_saving,
        "Extra fixings and sleeves": -extra_fasteners,
    }
    # Finished part masses come from the current CAD. Electronics locations are
    # planning centroids. Reusing the full 2.45 kg fit-out line gives no savings
    # credit for deleting the four rear standoffs.
    length = layout.wheelbase
    casters = 1 if layout.name == "A" else 2
    floor_ties = 4 * pi * (7**2 - 4.5**2) * 40 * AL_KG_MM3 + 0.20
    mass_stations = [
        (2.570730 - sheet_saving, 117.5),
        (2 * (0.202635 - one_rib_saving), 142.5),
        (floor_ties, 150),
        (upper, UPPER_START + layout.upper_length / 2),
        (lower, UPPER_START + LOWER_LENGTH / 2),
        (two_ties, -65),
        (extra_fasteners, 65),
        *((0.390 * BEAM40, x) for x in (70, 230, length - 37.5, length + 37.5)),
        (1.391128, 150),  # bridge
        (0.360 * MAST20 + mast_adapters, 150),
        (0.095 * MAST20 + 0.050613, length + 37.5),  # camera mast and foot
        (casters * 0.80, length - 20),
        (casters * (0.143803 + 0.04), length),
        (0.842640 - one_tray_saving, 355),
        (0.842442 - one_tray_saving, -60),
        (2 * 0.453884, 0),  # hangers
        (0.302233 - panel_saving, -150.5),
        (0.351252, 150),  # steel antenna plate
        (4.4, 0),  # both hub drives
        (0.713, 320),  # one installed 4S pack
        (2.45, 170),  # cases, gussets and fasteners
        (0.36, 0),  # drives, resistors and adapters
        (0.52, -60),  # computers and carriers
        (0.45, -13),  # arm shunt
        (0.50, 330),  # converter
        (0.33, 230),  # sensors and camera
        (0.98, 355),  # power enclosure
        (0.75, 130),  # switches and harness
    ]
    mass = CURRENT_MASS[layout.name] - sum(savings.values())
    station_total = sum(m for m, _ in mass_stations)
    if abs(station_total - mass) > 0.01:
        raise ValueError("The complete mass ledger and changes from the baseline disagree.")
    cg = sum(m * x for m, x in mass_stations) / station_total
    return savings, mass, cg


def support_edges(layout):
    """Return axis-to-edge and worst base-CG-to-edge inward normal distances."""
    half = layout.rear_track / 2
    taper = half - layout.caster_half_track
    length = layout.wheelbase
    squared = length**2 + taper**2
    # Tangent normal to a 40 mm contact-uncertainty circle at the front pivot.
    nx = (length * TRAIL + taper * sqrt(squared - TRAIL**2)) / squared
    ny = sqrt(1 - nx**2)
    virtual_front = length - TRAIL / nx
    low, high = layout.cg_bounds
    edges = {
        "rear axle": (layout.arm_x, low),
        "diagonal": (half * ny - layout.arm_x * nx, (half - CG_Y_TOL) * ny - high * nx),
    }
    if layout.caster_half_track:
        edges["front"] = (virtual_front - layout.arm_x, virtual_front - high)
    return virtual_front, edges


def load_shift(condition):
    angle, acceleration = condition
    slope = radians(angle)
    return LOADED_CG_HEIGHT * (tan(slope) + acceleration / (9.81 * cos(slope)))


def tipping(layout, base_mass, condition):
    """Worst-direction clearance in mm from the combined load line to a tipping edge."""
    _, edges = support_edges(layout)
    mass = base_mass + ARM_KG + END_LOAD_KG
    moment = ARM_KG * ARM_CG_RADIUS + END_LOAD_KG * END_LOAD_RADIUS
    margins = {
        edge: (base_mass * d_base + (ARM_KG + END_LOAD_KG) * d_arm - moment) / mass
        - load_shift(condition)
        for edge, (d_arm, d_base) in edges.items()
    }
    edge = min(margins, key=margins.get)
    return margins[edge], edge


def tipping_mass_floor(layout, condition):
    required = REQUIRED_MARGIN + load_shift(condition)
    _, edges = support_edges(layout)
    return max(
        (ARM_KG * (required - axis + ARM_CG_RADIUS) + END_LOAD_KG * (required - axis + END_LOAD_RADIUS))
        / (base - required)
        for axis, base in edges.values()
    )


def beam_screen(span):
    """Simple-support stress in MPa and elastic deflection in mm at a 661 N centre load."""
    force, inertia, modulus = 661, 8.7059e4, 68950
    return force * span * 20 / (4 * inertia), force * span**3 / (48 * modulus * inertia)


PAGE = landscape(letter)
W, H = PAGE
LEFT, RIGHT = 36, W - 36
INK, MUTED, TEAL, RUST = "#1C3039", "#465D65", "#056A6B", "#974523"
RULE, LIGHT, WASH, WARM = "#B9C8CC", "#E8EEF0", "#E7F3F0", "#F3E1D4"
TIRE, METAL = "#394B53", "#A5B5BB"


def label(pdf, x, y, value, size=10, *, bold=False, color=INK, align="left"):
    pdf.setFont("StudyBold" if bold else "StudySans", size)
    pdf.setFillColor(HexColor(color))
    method = {"left": pdf.drawString, "center": pdf.drawCentredString, "right": pdf.drawRightString}
    method[align](x, y, value)


def paragraph(pdf, x, y, width, value, size=10, leading=14, color=INK):
    for line in simpleSplit(value, "StudySans", size, width):
        label(pdf, x, y, line, size, color=color)
        y -= leading
    return y


def rule(pdf, x0, y0, x1, y1, color=RULE, width=0.65, dash=None):
    pdf.saveState()
    pdf.setStrokeColor(HexColor(color))
    pdf.setLineWidth(width)
    if dash:
        pdf.setDash(dash)
    pdf.line(x0, y0, x1, y1)
    pdf.restoreState()


def shape(pdf, fill=None, stroke=None, width=0.8):
    if fill:
        pdf.setFillColor(HexColor(fill))
    if stroke:
        pdf.setStrokeColor(HexColor(stroke))
    pdf.setLineWidth(width)
    return {"fill": int(bool(fill)), "stroke": int(bool(stroke))}


def page_header(pdf, page, section, title, subtitle):
    label(pdf, LEFT, H - 30, "NERO   /   MOBILE MANIPULATOR", 8.5, bold=True, color=TEAL)
    label(
        pdf,
        RIGHT,
        H - 30,
        "PRELIMINARY DESIGN REVIEW     /     30 NOV 2026",
        8,
        color=MUTED,
        align="right",
    )
    rule(pdf, LEFT, H - 40, RIGHT, H - 40)
    label(pdf, LEFT, H - 76, title, 26, bold=True)
    label(pdf, LEFT, H - 98, subtitle, 10.1, color=MUTED)
    rule(pdf, LEFT, 35, RIGHT, 35)
    label(pdf, LEFT, 19, section, 8, color=MUTED)
    label(pdf, RIGHT, 19, f"{page} / 3", 8, bold=True, color=TEAL, align="right")


def plan(pdf, layout, left, mass):
    x0, y0, scale = left + 114, 341, 0.265
    length = layout.wheelbase
    label(pdf, left + 8, 477, f"UGV {layout.name}", 16, bold=True)
    caster_label = "One front caster" if layout.name == "A" else "Two front casters"
    label(pdf, left + 74, 478, caster_label, 10.5, color=MUTED)
    label(
        pdf, left + 8, 451, f"{layout.size[0]:.0f} × {layout.size[1]:.0f} mm", 17, bold=True, color=TEAL
    )
    label(pdf, left + 341, 453, f"{mass:.1f} kg base", 12, bold=True, color=TEAL, align="right")

    def xy(x, y):
        return x0 + x * scale, y0 + y * scale

    def rect(x, y, dx, dy, fill, stroke=None, width=0.7):
        pdf.rect(*xy(x, y), dx * scale, dy * scale, **shape(pdf, fill, stroke, width))

    def circle(x, y, radius, fill, stroke=None, width=0.75):
        pdf.circle(*xy(x, y), radius * scale, **shape(pdf, fill, stroke, width))

    pdf.saveState()
    pdf.setDash(4, 3)
    rect(-268, -WIDTH_NOW / 2, LENGTH_NOW, WIDTH_NOW, None, "#748890", 0.85)
    pdf.restoreState()
    rect(-150, -235, 535, 470, "#F1F5F5", "#CFD9DB")
    for cy in (-215, 215):
        rect(UPPER_START, cy - 20, layout.upper_length, 40, METAL)
    for cx in (70, 230, length - 37.5, length + 37.5):
        rect(cx - 20, -195, 40, 390, METAL)
    for cx in (-60, 355):
        rect(cx - 100, -230, 200, 460, "#DCE5E7", "#93A6AE")
        for xbolt in (cx - 80, cx + 80):
            for ybolt in (-215, 215):
                circle(xbolt, ybolt, 3.8, MUTED)
    rect(-152, -230, 3, 460, MUTED)
    rect(-170, -160, 18, 40, RUST)
    rect(50, -130, 200, 260, WARM, "#BA815D")
    for cy in (-275, 275):
        pdf.roundRect(
            *xy(-85.5, cy - TYRE_WIDTH / 2), 171 * scale, TYRE_WIDTH * scale, 2.2, **shape(pdf, TIRE)
        )
        for xmark in (-56, -29, 29, 56):
            rule(pdf, *xy(xmark, cy - 11), *xy(xmark, cy + 11), "#7B8C93", 0.55)
    caster_ys = (0,) if not layout.caster_half_track else (-110, 110)
    for cy in caster_ys:
        pdf.saveState()
        pdf.setDash(1.7, 2.0)
        circle(length, cy, CASTER_SWEEP, None, "#526C74")
        pdf.restoreState()
        rect(length - 40 - 62.5, cy - 16, 125, 32, TIRE)
        circle(length, cy, 7, "#FFFFFF", MUTED)
    virtual_front, _ = support_edges(layout)
    vertices = [(0, -275), (virtual_front, -layout.caster_half_track)]
    if layout.caster_half_track:
        vertices.append((virtual_front, layout.caster_half_track))
    vertices.append((0, 275))
    path = pdf.beginPath()
    path.moveTo(*xy(*vertices[0]))
    for v in vertices[1:]:
        path.lineTo(*xy(*v))
    path.close()
    pdf.drawPath(path, **shape(pdf, None, TEAL, 1.8))
    circle(layout.arm_x, 0, 14, "#FFFFFF", RUST, 1.3)
    circle(layout.arm_x, 0, 5, RUST)
    # Dimension endpoints use the equipment envelope, including the front caster sweep.
    start, end = xy(-170, 0)[0], xy(length + 105, 0)[0]
    y = 243
    rule(pdf, start, y, end, y, MUTED)
    for dx in (start, end):
        rule(pdf, dx, y - 2.8, dx, y + 2.8, MUTED)
    label(
        pdf,
        (start + end) / 2,
        y - 13,
        f"{layout.size[0]:.0f} mm overall",
        8.3,
        color=MUTED,
        align="center",
    )


def comparison_page(pdf, budgets):
    page_header(
        pdf,
        1,
        "Footprint comparison",
        "A smaller base for the NERO arm",
        "UGV B fits the full-reach load case in the shorter footprint. UGV A needs more wheelbase to protect its diagonal edge.",
    )
    rule(pdf, 396, 228, 396, 489)
    for layout, x in zip(PROPOSED, (36, 407)):
        plan(pdf, layout, x, budgets[layout.name][1])
    key_y = 207
    rule(pdf, 45, key_y + 2, 64, key_y + 2, MUTED, 0.9, [4, 3])
    label(pdf, 69, key_y, "Current 983 × 645 mm envelope", 8.7)
    rule(pdf, 242, key_y + 2, 261, key_y + 2, TEAL, 1.8)
    label(pdf, 266, key_y, "Conservative tipping boundary", 8.7)
    pdf.circle(461, key_y + 3, 3.4, **shape(pdf, "#FFFFFF", RUST, 1.1))
    label(pdf, 471, key_y, "Arm axis", 8.7)
    pdf.circle(552, key_y + 3, 5, **shape(pdf, None, MUTED, 0.65))
    label(pdf, 563, key_y, "Caster swivel clearance", 8.7)
    cols = (44, 126, 245, 362, 481, 627)
    pdf.rect(LEFT, 169, RIGHT - LEFT, 20, **shape(pdf, LIGHT))
    for x, s in zip(
        cols,
        ("Layout", "Wheelbase", "Length saved", "Plan area saved", "Base mass saved", "Parked margin"),
    ):
        label(pdf, x, 176, s, 8.3, bold=True, color=MUTED)
    for i, p in enumerate(PROPOSED):
        kg = budgets[p.name][1]
        long, wide = p.size
        area_saving = 100 * (1 - long * wide / (LENGTH_NOW * WIDTH_NOW))
        saved = CURRENT_MASS[p.name] - kg
        y = 150 - 25 * i
        fields = (
            f"UGV {p.name}",
            f"{p.wheelbase:.0f} mm",
            f"{LENGTH_NOW - long:.0f} mm",
            f"{area_saving:.1f}%",
            f"{saved:.2f} kg  ({100 * saved / CURRENT_MASS[p.name]:.1f}%)",
            f"{tipping(p, kg, PARKED)[0]:.1f} mm",
        )
        for x, s in zip(cols, fields):
            label(pdf, x, y, s, 9.6, bold=x in (cols[0], cols[-1]))
        rule(pdf, LEFT, y - 9, RIGHT, y - 9)
    paragraph(
        pdf,
        LEFT,
        97,
        RIGHT - LEFT,
        "The rear wheel track narrows from 600 to 550 mm. The arm axis moves from 170 to 150 mm ahead of the rear axle, at the existing 219 mm mount height. The envelope includes rear controls, tyres and caster sweep, excluding arm reach and loose cables. Rolling mass includes one battery, both drives and electronics, with a ±1.5 kg build allowance.",
        9.3,
        13,
    )
    label(
        pdf,
        LEFT,
        51,
        "Current bases   A 28.38 kg    /    B 29.36 kg    /    610 mm wheelbase",
        8.6,
        bold=True,
        color=MUTED,
    )
    label(
        pdf,
        RIGHT,
        51,
        "Top views at the same scale. Front is to the right.",
        8.5,
        color=MUTED,
        align="right",
    )
    pdf.showPage()


def side_view(pdf):
    """Side elevation of the proposed B frame, including the stepped hub support."""
    ox, oy, s = 124, 335, 0.54

    def xy(x, z):
        return ox + s * x, oy + s * z

    def box(x, z, dx, dz, fill, stroke=None):
        pdf.rect(*xy(x, z), dx * s, dz * s, **shape(pdf, fill, stroke))

    rule(pdf, 36, oy, 472, oy)
    for x, z, radius in ((0, 85.5, 85.5), (460, 62.5, 62.5)):
        pdf.circle(*xy(x, z), s * radius, **shape(pdf, "#F5F7F7", "#6D7E85", 1.25))
        pdf.circle(*xy(x, z), s * radius * 0.73, **shape(pdf, None, "#C4CED1"))
    box(-150, 126, 535, 3, TEAL)
    box(-149, 129, 240, 40, "#9DC8C1", TEAL)
    box(-149, 169, 750, 40, METAL, "#738B94")
    box(-130, 134, 130, 70, WARM, RUST)
    for x in (-113, -65, -17):
        for z in (149, 189):
            pdf.circle(*xy(x, z), 1.2, **shape(pdf, RUST))
    for x in (70, 230, 462.5, 537.5):
        box(x - 20, 169, 40, 40, "#C5CFD3", MUTED)
    for x in (70, 230, 355):
        box(x - 4, 129, 8, 40, TEAL)
    for x in (-60, 355):
        box(x - 100, 209, 200, 3, TEAL)
    box(50, 209, 200, 10, WARM, RUST)
    box(452, 161, 96, 8, WARM, RUST)
    rule(pdf, *xy(500, 159), *xy(460, 62.5), MUTED, 2)
    pdf.circle(*xy(460, 62.5), 2.5, **shape(pdf, MUTED))
    pdf.circle(*xy(0, 85.5), 3.2, **shape(pdf, MUTED))
    label(pdf, 35, 491, "UGV B    /    SIDE ELEVATION", 8.2, bold=True, color=TEAL)
    for text, x, z, tx, ty in (
        ("Hub tie plate", -64, 204, 67, 467),
        ("Arm bridge", 150, 219, 205, 474),
        ("Upper rail", 320, 196, 292, 467),
        ("Caster pad", 528, 165, 422, 468),
    ):
        ex, ey = xy(x, z)
        rule(pdf, ex, ey + 1, tx, ty - 4, MUTED, 0.55)
        label(pdf, tx, ty, text, 8.4, color=MUTED, align="center")
    rule(pdf, *xy(0, 0), *xy(0, -16), MUTED)
    rule(pdf, *xy(500, 0), *xy(500, -16), MUTED)
    rule(pdf, *xy(0, -12), *xy(500, -12), MUTED)
    label(pdf, xy(250, 0)[0], oy - 19, "500 mm axle to caster pivot", 8, color=MUTED, align="center")


def parts_page(pdf, budgets):
    page_header(
        pdf,
        2,
        "Aluminium parts and packaging",
        "Where the aluminium changes",
        "Keep the arm loads in the fixed bridge and crossmembers. Shorten the rails and use full-depth support locally at each hub.",
    )
    side_view(pdf)
    rule(pdf, 484, 321, 484, 492)
    label(pdf, 502, 480, "What sets the dimensions", 13, bold=True)
    y = paragraph(
        pdf,
        502,
        458,
        248,
        "A 240 mm lower block supports each rear hub. A 6 mm inner tie plate and the 10 mm outer hanger join the two bolt rows.",
        9.4,
        13.3,
    )
    y = paragraph(
        pdf,
        502,
        y - 7,
        248,
        "At the nose, the upper rail starts 169 mm above the floor. The caster top is at 161 mm. The 8 mm pad fills this gap at its mount.",
        9.4,
        13.3,
    )
    paragraph(
        pdf,
        502,
        y - 7,
        248,
        "The 470 mm frame fits 460 mm trays at the existing hub offset. B has 10 mm between caster sweeps and 10 mm to the belly.",
        9.4,
        13.3,
    )
    columns = [36, 199, 379, 660, 707, 756]
    pdf.rect(LEFT, 284, RIGHT - LEFT, 19, **shape(pdf, LIGHT))
    for x, h in zip(
        (43, 205, 385, 693, 745), ("Aluminium part", "Current (mm)", "Proposed (mm)", "A (kg)", "B (kg)")
    ):
        label(pdf, x, 291, h, 8.3, bold=True, color=MUTED, align="right" if x > 660 else "left")
    data = [
        (
            "Side rails and hub ties",
            ["2 × 885 in 40 × 80 UL"],
            ["2 × 815 (A) or 750 (B) in 40 × 40 UL", "2 × 240 blocks and 2 × 130 × 70 × 6 ties"],
        ),
        (
            "Belly and two angle ribs",
            ["670 × 520 × 3 + 500 mm ribs"],
            ["535 × 470 × 3 with 450 mm ribs"],
        ),
        ("Four crossmembers", ["440 each, 40 × 40 UL"], ["390 each, same section"]),
        ("Two lift-off trays", ["210 × 500 × 3 each"], ["200 × 460 × 3 each, 430 mm mount spacing"]),
        (
            "GNSS and UWB masts",
            ["40 × 40, heights 200 and 160"],
            ["20 × 40 at both original heights, with adapters"],
        ),
        ("Rear operator panel", ["510 × 76 × 3 on standoffs"], ["460 × 76 × 3 direct to rail ends"]),
        (
            "Extra fixings and sleeves",
            ["Existing hardware budget"],
            ["Additional bolts and belly spacers"],
        ),
    ]
    y = 270
    for part, old, new in data:
        label(pdf, 43, y, part, 8.8, bold=True)
        for x, lines in ((205, old), (385, new)):
            for j, ln in enumerate(lines):
                label(pdf, x, y - j * 11, ln, 8.6)
        for name, x in (("A", 693), ("B", 745)):
            value = budgets[name][0][part]
            label(pdf, x, y, f"{value:+.2f}", 9, color=TEAL if value > 0 else RUST, align="right")
        y -= 11 * (max(len(old), len(new)) - 1)
        rule(pdf, columns[0], y - 7, columns[-1], y - 7)
        y -= 20
    label(pdf, 43, y, "Net mass saved", 9.4, bold=True)
    for name, x in (("A", 693), ("B", 745)):
        label(
            pdf,
            x,
            y,
            f"{sum(budgets[name][0].values()):+.2f}",
            9.4,
            bold=True,
            color=TEAL,
            align="right",
        )
    paragraph(
        pdf,
        LEFT,
        94,
        RIGHT - LEFT,
        "Retain the 10 mm arm bridge and hub hangers, 8 mm caster pads, 160 mm arm-beam spacing, Ø171 mm drives and Ø125 mm casters. Keep the Pi and ESP32 on the removable rear tray. Place the battery and converter low, centred 320 and 330 mm ahead of the rear axle.",
        9,
        13,
    )
    paragraph(
        pdf,
        LEFT,
        60,
        RIGHT - LEFT,
        "The estimate preserves the total belly cutout area and includes 0.11 kg for mast adapters and 0.26 kg for extra fixings. The former rear standoffs stay in the hardware allowance. Totals use unrounded values.",
        8.1,
        11,
        MUTED,
    )
    pdf.showPage()


URLS = {
    "AgileX NERO": "https://global.agilex.ai/products/nero-7-dof-humanoid-robot-arm",
    "NERO inertial model": "https://github.com/agilexrobotics/agx_arm_urdf/blob/680fa925cd00db7e2628563d2edc5540963045de/nero/urdf/nero_description.urdf",
    "Blickle caster": "https://www.blickle.com/product/lkpa-tpa-126kf-575316",
    "40 × 80 UL": "https://8020.net/40-4080-ul.html",
    "40 × 40 UL": "https://8020.net/40-4040-ul.html",
    "20 × 40 mast": "https://8020.net/20-2040.html",
}


def stability_page(pdf, budgets):
    page_header(
        pdf,
        3,
        "Full-reach assumptions and prototype checks",
        "Stability at full extension",
        "Margin is the shortest distance from the effective gravity line to a tipping edge. The project requires at least 25 mm.",
    )
    label(pdf, LEFT, 482, "Worst-direction clearance to tipping", 13, bold=True)
    centers = [368, 467, 610, 707]
    for x, value in zip((417.5, 658.5), ("UGV A", "UGV B")):
        label(pdf, x, 483, value, 11, bold=True, color=TEAL, align="center")
        rule(pdf, x - 94, 476, x + 94, 476, TEAL, 0.8)
    pdf.rect(LEFT, 451, RIGHT - LEFT, 20, **shape(pdf, LIGHT))
    label(pdf, 44, 458, "Rolling-base loading", 8.8, bold=True)
    for x, h in zip(centers, ("Parked", "Straight creep", "Parked", "Straight creep")):
        label(pdf, x, 458, h, 9, bold=True, align="center")
    masses = [budgets[p.name][1] for p in PROPOSED]
    cases = [
        ("Current design at nominal mass", CURRENT, list(CURRENT_MASS.values())),
        ("Compact at nominal mass", PROPOSED, masses),
        ("Compact at nominal minus 1.5 kg", PROPOSED, [m - MASS_ALLOWANCE for m in masses]),
        ("Compact at the 22 kg commissioning floor", PROPOSED, [MIN_BASE] * 2),
    ]
    for i, (text, layouts, weights) in enumerate(cases):
        y = 436 - 21 * i
        if i == 1:
            pdf.rect(LEFT, y - 6, RIGHT - LEFT, 19, **shape(pdf, WASH))
        label(pdf, 44, y, text, 9.4, bold=i == 1)
        values = [
            tipping(p, m, condition)[0]
            for p, m in zip(layouts, weights)
            for condition in (PARKED, CREEP)
        ]
        for x, value in zip(centers, values):
            label(pdf, x, y, f"{value:.1f} mm", 9.5, bold=i == 1, align="center")
        rule(pdf, LEFT, y - 7.5, RIGHT, y - 7.5)
    short_a = replace(PROPOSED[0], wheelbase=PROPOSED[1].wheelbase)
    short_mass = component_budget(short_a)[1]
    short_margin = tipping(short_a, short_mass, CREEP)[0]
    short_light_parked = tipping(short_a, short_mass - MASS_ALLOWANCE, PARKED)[0]
    first_passing_wheelbase = next(
        length
        for length in range(int(short_a.wheelbase), int(PROPOSED[0].wheelbase) + 1)
        if tipping(replace(short_a, wheelbase=length), MIN_BASE, CREEP)[0] >= REQUIRED_MARGIN
    )
    paragraph(
        pdf,
        LEFT,
        352,
        RIGHT - LEFT,
        f"At a 500 mm wheelbase, A has {short_margin:.1f} mm in creep at nominal mass and {short_light_parked:.1f} mm parked at the light end of the build allowance. At 22 kg, A’s diagonal tipping edge requires about {first_passing_wheelbase} mm of wheelbase on a 550 mm track. On B, the rear axle sets the tipping limit and caster clearance sets the front length.",
        9.2,
        13,
    )
    rule(pdf, 394, 104, 394, 318)
    label(pdf, LEFT, 305, "What the model assumes", 13, bold=True)
    y = paragraph(
        pdf,
        LEFT,
        283,
        339,
        "AgileX specifies a 4.8 kg arm, 3 kg payload and 580 mm reach. The gripper, adapter and object together may weigh 3 kg. Their combined centre can reach 660 mm from the arm axis in this study. The arm’s own CG radius is bounded at 260 mm.",
        9.3,
        12.8,
    )
    y = paragraph(
        pdf,
        LEFT,
        y - 5,
        339,
        "The calculation covers all horizontal arm directions and independent caster headings with 40 mm trail. Loaded centre of gravity (CG) height must be at most 400 mm.",
        9.3,
        12.8,
    )
    y = paragraph(
        pdf,
        LEFT,
        y - 5,
        339,
        "Park on firm ground, chocked, at up to 0.5° grade. For straight creep, hold the arm still and limit speed to 0.10 m/s, grade to 1° and acceleration or braking to 0.10 m/s².",
        9.3,
        12.8,
    )
    floors = [tipping_mass_floor(p, CREEP) for p in PROPOSED]
    paragraph(
        pdf,
        LEFT,
        y - 5,
        339,
        f"Tipping alone gives a creep mass floor of {floors[0]:.1f} kg (A) and {floors[1]:.1f} kg (B). The project retains its 22 kg minimum.",
        9.3,
        12.8,
    )
    label(pdf, 413, 305, "What needs a physical check", 13, bold=True)
    cg_a, cg_b = (budgets[p.name][2] for p in PROPOSED)
    y = paragraph(
        pdf,
        413,
        283,
        342,
        f"Weigh at every wheel. The base CG must lie 145–182 mm ahead of the rear axle and within 12 mm of the centreline. Estimates are {cg_a:.0f} mm (A) and {cg_b:.0f} mm (B). Shim B so all four wheels bear load.",
        9.3,
        12.8,
    )
    stress, deflection = beam_screen(565)
    y = paragraph(
        pdf,
        413,
        y - 5,
        342,
        f"A 661 N centre load on a simply supported 565 mm upper rail gives {stress:.1f} MPa and {deflection:.2f} mm deflection. Proof-load the bolted hub joints and bridge in pitch and roll under restraint. Measure slip, twist and permanent set.",
        9.3,
        12.8,
    )
    y = paragraph(
        pdf,
        413,
        y - 5,
        342,
        "Mock up the 72 mm rear wiring cavity, trays and 360° caster swing. Verify the tool’s wrist moment and offset, loaded CG height and wheel loads. Test extended poses under restraint.",
        9.3,
        12.8,
    )
    paragraph(
        pdf,
        413,
        y - 5,
        342,
        f"With arm and end load, expect {masses[0] + ARM_KG + END_LOAD_KG:.1f} kg (A) and {masses[1] + ARM_KG + END_LOAD_KG:.1f} kg (B). Verify the frame against the project’s 42 kg gross design case.",
        9.3,
        12.8,
    )
    rule(pdf, LEFT, 102, RIGHT, 102)
    label(pdf, LEFT, 86, "Interpretation", 8.8, bold=True, color=TEAL)
    paragraph(
        pdf,
        120,
        86,
        636,
        "Figures are estimates for a held pose on firm ground. Arm acceleration, tool contact, floor steps and rough terrain require separate testing. Stow before turning.",
        8.8,
        12,
    )
    label(pdf, LEFT, 53, "Technical references", 8.4, bold=True, color=MUTED)
    x = 148
    for name, url in URLS.items():
        label(pdf, x, 53, name, 8.25, color=TEAL)
        width = pdfmetrics.stringWidth(name, "StudySans", 8.25)
        rule(pdf, x, 51, x + width, 51, "#75A6A4", 0.5)
        pdf.linkURL(url, (x, 49, x + width, 63), relative=0, thickness=0)
        x += width + 18
    pdf.showPage()


def main():
    """Create the design study and print the controlling margins for each candidate."""
    for name, filename in (("StudySans", "Vera.ttf"), ("StudyBold", "VeraBd.ttf")):
        path = Path(reportlab.__file__).parent / "fonts" / filename
        pdfmetrics.registerFont(TTFont(name, path))
    budgets = {p.name: component_budget(p) for p in PROPOSED}
    for p in PROPOSED:
        _, mass, cg = budgets[p.name]
        assert p.cg_bounds[0] <= cg <= p.cg_bounds[1]
        assert tipping(p, MIN_BASE, CREEP)[0] >= REQUIRED_MARGIN
        print(
            f"UGV {p.name}: base {mass:.3f} kg, CG x {cg:.1f} mm, "
            f"parked {tipping(p, mass, PARKED)[0]:.2f} mm, "
            f"creep {tipping(p, mass, CREEP)[0]:.2f} mm, "
            f"creep tipping-only mass floor {tipping_mass_floor(p, CREEP):.2f} kg"
        )
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(OUTPUT), pagesize=PAGE, pageCompression=1)
    pdf.setTitle("A smaller base for the NERO arm")
    pdf.setAuthor("Mobile robot 2 engineering project")
    pdf.setCreator("Mobile robot 2 design study")
    pdf.setSubject("UGV A and B | footprint, aluminium changes and full-reach stability")
    comparison_page(pdf, budgets)
    parts_page(pdf, budgets)
    stability_page(pdf, budgets)
    pdf.save()


if __name__ == "__main__":
    main()
