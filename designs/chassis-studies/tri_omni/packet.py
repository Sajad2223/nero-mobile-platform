"""Produce engineering views, the linked purchasing guide and the review packet."""

from pathlib import Path
from math import cos, sin, pi
from html import escape
import json
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/tri_omni_A2"
TEMP = ROOT / "tmp/triangular_A2"
DATE = "28 November 2026"


def render_views(scene_dir=None, pose_dir=None, requested_views=None):
    """Rasterize the actual CAD triangles in fixed, repeatable publication views."""
    from PIL import Image, ImageDraw, ImageFont
    from numba import njit

    @njit
    def raster(tris, colors, pixels, depth):
        h, w = depth.shape
        for i in range(len(tris)):
            a, b, c = tris[i]
            area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            if abs(area) < 0.0001:
                continue
            xmin = max(0, int(np.floor(min(a[0], b[0], c[0]))))
            xmax = min(w - 1, int(np.ceil(max(a[0], b[0], c[0]))))
            ymin = max(0, int(np.floor(min(a[1], b[1], c[1]))))
            ymax = min(h - 1, int(np.ceil(max(a[1], b[1], c[1]))))
            for y in range(ymin, ymax + 1):
                for x in range(xmin, xmax + 1):
                    dx = x + 0.5 - a[0]
                    dy = y + 0.5 - a[1]
                    u = (dx * (c[1] - a[1]) - dy * (c[0] - a[0])) / area
                    v = ((b[0] - a[0]) * dy - (b[1] - a[1]) * dx) / area
                    if u < 0 or v < 0 or u + v > 1:
                        continue
                    z = a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2])
                    if z > depth[y, x]:
                        depth[y, x] = z
                        pixels[y, x] = colors[i]

    scene_dir = TEMP if scene_dir is None else scene_dir
    pose_dir = OUT if pose_dir is None else pose_dir
    data = np.load(scene_dir / "meshes.npz")
    scene = json.loads((scene_dir / "scene.json").read_text())
    dt = np.dtype([("n", "<f4", 3), ("t", "<f4", (3, 3)), ("a", "<u2")])
    arm = np.frombuffer((pose_dir / "NERO_reference_at_assembly_origin_mm.stl").read_bytes(), dtype=dt, offset=84)["t"]
    extended = np.frombuffer((pose_dir / "NERO_full_reach_mm.stl").read_bytes(), dtype=dt, offset=84)["t"]

    def make_view(filename, look, mode, width, height):
        direction = np.array(look, dtype=float)
        direction /= np.linalg.norm(direction)
        right = np.cross([0, 0, 1], direction)
        right /= np.linalg.norm(right)
        up = np.cross(direction, right)
        basis = np.array([right, -up, direction])
        geometry = []
        surfaces = []

        def add(tris, col, tf):
            tris = tris @ tf[:3, :3].T + tf[:3, 3]
            normals = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
            normals /= np.maximum(np.linalg.norm(normals, axis=1)[:, None], 1e-20)
            normals[np.dot(normals, direction) < 0] *= -1
            light = (
                0.60
                + 0.33 * np.clip(normals @ np.array([-0.35, -0.45, 0.82]), 0, 1)
                + 0.12 * np.clip(normals @ direction, 0, 1)
            )
            rgb = np.array([int(col[k : k + 2], 16) for k in (1, 3, 5)])
            surfaces.append(np.uint8(np.clip(light[:, None] * rgb, 0, 255)))
            geometry.append((tris @ basis.T).astype(np.float32))

        for k, n, col, tf, group in scene:
            if mode == "underside" and k != "T01":
                continue
            if mode == "service" and (
                group in ("Compute", "Arm power", "Modules") or k in ("antenna", "gnss_disc")
            ):
                continue
            tf = np.array(tf)
            if mode == "underside":
                triangles = data[k]
                pocket_floor = np.isclose(triangles[:, :, 2], 5.0).all(axis=1)
                add(triangles[pocket_floor], "#55aba6", tf)
                add(triangles[~pocket_floor], "#d0d9d9", tf)
            elif k == "wheel":
                add(data["wheel_metal"], "#a5b4bc", tf)
                add(data["wheel_rubber"], "#333d47", tf)
            else:
                add(data[k], col, tf)
        if mode == "full":
            add(arm, "#d6d9dc", np.eye(4))
        elif mode == "extended":
            add(extended, "#d6d9dc", np.eye(4))
        tr = np.concatenate(geometry)
        co = np.concatenate(surfaces)
        lo = tr.min(axis=(0, 1))
        hi = tr.max(axis=(0, 1))
        aa = 2
        w = width * aa
        h = height * aa
        scale = min((w * 0.91) / (hi[0] - lo[0]), (h * 0.89) / (hi[1] - lo[1]))
        tr[:, :, :2] = (tr[:, :, :2] - (lo + hi)[:2] / 2) * scale + [w / 2, h / 2]
        depth = np.full((h, w), -1.0e6, np.float32)
        background = (245, 247, 245)
        im = np.empty((h, w, 3), np.uint8)
        im[:] = background
        raster(tr, co, im, depth)
        # A narrow edge on depth discontinuities improves legibility of contacting bodies.
        active = depth > -1.0e5
        edges = np.zeros_like(active)
        for axis in (0, 1):
            neigh = np.roll(depth, 1, axis=axis)
            edges |= active & (depth - neigh > 3.5)
        im[edges] = (im[edges] * 0.67).astype(np.uint8)
        picture = Image.fromarray(im)
        picture.resize((width, height), Image.Resampling.LANCZOS).save(filename)

    if requested_views is not None:
        for view in requested_views:
            make_view(*view)
        return

    make_view(OUT / "assembly.png", (1.38, -1.75, 0.98), "full", 1250, 1400)
    make_view(TEMP / "service.png", (-1.7, -1.0, 1.8), "service", 1450, 910)
    make_view(TEMP / "base.png", (1.28, -1.60, 1.52), "base", 1450, 950)
    make_view(TEMP / "extended.png", (0.23, -1.75, 0.66), "extended", 1080, 725)
    make_view(TEMP / "underside.png", (0.07, -0.35, -1.75), "underside", 850, 740)

    overview = Image.new("RGB", (1120, 536), (245, 247, 245))
    draw = ImageDraw.Draw(overview)
    font_path = Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")
    label_font = ImageFont.truetype(str(font_path), 21) if font_path.exists() else ImageFont.load_default()
    for file, label, left, width in [
        (OUT / "assembly.png", "Assembly with NERO", 12, 440),
        (TEMP / "base.png", "Base with removable electronics plates", 462, 646),
    ]:
        with Image.open(file) as view:
            view.thumbnail((width, 454), Image.Resampling.LANCZOS)
            overview.paste(view, (left + (width - view.width) // 2, 50 + (457 - view.height) // 2))
        draw.text((left + 18, 19), label, font=label_font, fill="#243c45")
    draw.line((456, 19, 456, 507), fill="#c7d3d1", width=1)
    overview.save(OUT / "overview.png")
    revision = Image.new("RGB", (1200, 540), (245, 247, 245))
    draw = ImageDraw.Draw(revision)
    for filename, label, x, width in [
        ("extended.png", "NERO at full horizontal reach", 12, 625),
        ("underside.png", "Underside of the aluminum deck", 655, 533),
    ]:
        with Image.open(TEMP / filename) as view:
            view.thumbnail((width, 435), Image.Resampling.LANCZOS)
            revision.paste(view, (x + (width - view.width) // 2, 50 + (435 - view.height) // 2))
        draw.text((x + 10, 18), label, font=label_font, fill="#243c45")
    draw.line((645, 18, 645, 509), fill="#c7d3d1", width=1)
    draw.text((22, 493), "580 mm wrist reach", font=label_font, fill="#37575c")
    draw.text((665, 493), "Teal = 5 mm deep pockets", font=label_font, fill="#266c68")
    revision.save(OUT / "weight_revision.png")


LINK = {
    "wheel": "https://www.nexusrobot.com/product/8-inch-203mm-double-aluminum-omni-wheel-wbearing-rollers-14125.html",
    "wheelbuy": "https://ozrobotics.com/shop/double-aluminum-omni-wheel-with-bearing-rollers-14125/",
    "wheelprint": "https://www.nexusrobot.com/wp-content/uploads/2026/10/14125-aluminum-double-omni-wheel.pdf",
    "motor": "https://www.cubemars.com/goods-1031-AK7010.html",
    "motorbuy": "https://store.cubemars.com/products/ak70-10?variant=41060280959070",
    "motorprint": "https://www.cubemars.com/data/cms/202602/ak70-10-robotic-actuator-2d-drawing.pdf",
    "protocol": "https://www.cubemars.com/data/cms/202605/ak-series-driver-manual-v1-0-18-for-ak-2-0-robotic-actuator.pdf",
    "arm": "https://global.agilex.ai/products/nero-7-dof-humanoid-robot-arm",
    "armmanual": "https://cdn.shopify.com/s/files/1/0551/0630/6141/files/NERO_USER_MANUAL_2732ff89-040d-4b89-9b02-a09019f21b18.pdf?v=1792486598",
    "mesh": "https://github.com/agilexrobotics/agx_arm_urdf/tree/680fa925cd00db7e2628563d2edc5540963045de/nero",
    "inertias": "https://github.com/agilexrobotics/agx_arm_urdf/blob/680fa925cd00db7e2628563d2edc5540963045de/nero/urdf/nero_description.urdf",
    "packs": "https://www.amazon.com/dp/B0B58BRGL8",
    "esp": "https://www.amazon.com/dp/B0GVSD9LJB",
    "pi": "https://www.raspberrypi.com/products/raspberry-pi-5/",
    "cool": "https://www.raspberrypi.com/products/active-cooler/",
    "can": "https://www.adafruit.com/product/5708",
    "imu": "https://www.adafruit.com/product/4754",
    "twai": "https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/api-reference/peripherals/twai.html",
    "gnss": "https://www.sparkfun.com/sparkfun-gps-rtk-sma-kit.html",
    "uwb": "https://www.qorvo.com/products/ek/DWM1001-DEV",
    "uwbbuy": "https://store.qorvo.com/products/detail/dwm1001dev-qorvo/681950/",
    "uwbguide": "https://store.qorvo.com/datasheets/qorvo/mdek1001systemusermanual-1.1.pdf",
    "cam": "https://www.realsenseai.com/products/stereo-depth-camera-d435/",
    "lidar": "https://www.slamtec.com/en/s2/",
    "camsoft": "https://github.com/realsenseai/librealsense",
    "zed": "https://support.stereolabs.com/articles/7166665108-can-i-use-the-zed-without-cuda",
    "ground": "https://www.sparkfun.com/gps-antenna-ground-plate.html",
    "armdc": "https://www.digikey.com/en/products/detail/mean-well-usa-inc/SD-200B-24/7706495",
    "dcspec": "https://www.meanwell.com/Upload/PDF/SD-200/SD-200-SPEC.PDF",
    "aux": "https://www.pololu.com/product/4095",
    "pd": "https://geekworm.com/products/rpi5-5v5a-pd",
    "pddoc": "https://wiki.geekworm.com/Pi5-5V5APD",
    "bms": "https://www.orionbms.com/products/orion-jr-2-bms/",
    "bmswire": "https://www.orionbms.com/manuals/pdf/jr2_wiring_manual.pdf",
    "bmskit": "https://www.orionbms.com/manuals/pdf/jr2_purchasing_guide.pdf",
    "bmscase": "https://www.orionbms.com/downloads/drawings/orionbms_jr_mechanical.pdf",
    "clamp": "https://shop.odriverobotics.com/products/odrive-regeneration-clamp",
    "clampdoc": "https://docs.odriverobotics.com/v/latest/hardware/regen-clamp-datasheet.html",
    "charger": "https://www.skyrc.com/d200neo",
    "contactor": "https://www.te.com/en/product-1618002-7.html",
    "stop": "https://shop.se.com/pro/us/en/product/emergency-stop-switching-off-harmony-xb5-plastic-red-mushroom-40mm-22mm-trigger-latching-turn-to-release-1nc",
    "isolator": "https://www.bluesea.com/products/6006/m-Series_Mini_On-Off_Battery",
    "metal": "https://www.onlinemetals.com/en/buy/aluminum",
    "screws": "https://www.mcmaster.com/products/screws/",
    "filament": "https://us.polymaker.com/products/polylite-asa",
    "strap": "https://www.mcmaster.com/products/hook-and-loop-straps/",
    "wire": "https://www.digikey.com/en/products/category/cable-assemblies/21",
    "fuse": "https://www.littelfuse.com/assetdocs/mxm-series-mega-midi-fuse-holder-datasheet?assetguid=87bab506-b709-4fae-a336-7813f1593842",
    "branch": "https://www.mouser.com/c/circuit-protection/fuses/",
    "pre": "https://www.digikey.com/en/products/filter/chassis-mount-resistors/54",
    "storage": "https://www.raspberrypi.com/products/sd-cards/",
    "standoffs": "https://www.mcmaster.com/products/standoffs/",
    "logic": "https://www.se.com/us/en/product-range/664-harmony-xb5/",
    "heat": "https://www.mcmaster.com/products/heat-sinks/",
    "rubik": "https://www.cubemars.com/technical-support-and-software-download.html",
}
# Quantities are for one complete prototype unless the note explicitly says otherwise.
SHOP = [
    (
        "Mechanical",
        "3",
        "Nexus 14125, 203 mm double omni wheel",
        "wheelbuy",
        "Order one for the first drive module. Bearing rollers, 39 mm catalog width, 50 kg catalog load per wheel. Listed USD 135 each.",
    ),
    (
        "Mechanical",
        "3",
        "CubeMars AK70-10 KV100 with driver",
        "motorbuy",
        "Select “Driver Board YES” (USD 498.90 each). Specify the 18–52 V AK-DRV-V2.1 for 8S operation. Confirm board ID and overhung load with CubeMars before ordering. Include one V2 R-LINK and matching CAN leads.",
    ),
    (
        "Mechanical",
        "1",
        "6061-T6 stock for T01, T02 and drives",
        "metal",
        "T01 blank 650 × 760 × 10 mm, second face pocketed 5 mm. Order aluminum only. T02 blank 190 × 190 × 12. Three hanger blanks 65 × 116 × 116. Six ribs 169 × 12 × 45 finish. Three Ø65 × 24 flange blanks.",
    ),
    (
        "Mechanical",
        "1 lot",
        "Sheet and round stock for removable modules",
        "metal",
        "Use 6061-T6 or 5052-H32 sheet. Order four 255 × 140 × 4 cassette blanks including spare T03, one 225 × 125 × 3 sled blank, and 6061 round stock Ø26 × 400 and Ø12 × 1000. Use offcuts for keepers.",
    ),
    (
        "Mechanical",
        "1 lot",
        "Metric socket screws, washers, shoulder hardware",
        "screws",
        "See hardware schedule. Use corrosion-compatible fasteners and retained hardware for service plates. Purchase drive screws after testing the first stack.",
    ),
    (
        "Mechanical",
        "1 lot",
        "Printed supports and cushioned retention",
        "filament",
        "Three sensor bridges, one UWB upright and one ESP carrier. ASA or PETG, metal washers, vented covers and wire strain relief. Keep load-bearing arm and wheel components metal.",
    ),
    (
        "Mechanical",
        "4 + pad",
        "20 mm hook-and-loop straps and closed-cell pads",
        "strap",
        "Two straps per pack. Shared center passages take two layers. Add compliant end stops and line cable exits.",
    ),
    (
        "Mechanical",
        "1 lot",
        "Board standoffs, insulating adapter coupons",
        "standoffs",
        "Order M2.5 Pi hardware, M3 nylon standoffs, insulating sheet and M4 hardware for measured module brackets.",
    ),
    (
        "Fixed and compute",
        "1 owned",
        "AgileX NERO 7-DOF arm",
        "arm",
        "Use the delivered base, power connector and Ethernet/USB-CAN equipment. Verify thread depth and tool mass.",
    ),
    (
        "Fixed and compute",
        "1 two-pack",
        "Zeee 4S 10 Ah softcase, EC5",
        "packs",
        "Fixed ASIN B0B58BRGL8. Both packs installed in series, individually removable and balance-charged off robot.",
    ),
    (
        "Fixed and compute",
        "1 board",
        "ESP32-S3 N16R8 with IPEX antenna",
        "esp",
        "Fixed ASIN B0GVSD9LJB is a three-board listing. Fit one. Check PCB, antenna and the exposed native-USB/UART port on receipt.",
    ),
    (
        "Fixed and compute",
        "1",
        "Raspberry Pi 5, 8 GB design choice",
        "pi",
        "8 GB is a suggested starting configuration. Existing Pi 5 memory variants share the mounting pattern.",
    ),
    (
        "Fixed and compute",
        "1 + 1",
        "Pi 5 Active Cooler and boot storage",
        "cool",
        "Order active cooler and a 64 GB or larger A2 microSD if needed. Leave the fan inlet open.",
    ),
    (
        "Fixed and compute",
        "1",
        "Adafruit CAN Pal, 5708",
        "can",
        "3.3 V logic to the S3 TWAI peripheral. Use one 120 ohm termination at each physical bus end.",
    ),
    (
        "Position and vision",
        "1",
        "Adafruit BNO085, 4754",
        "imu",
        "Rigid body IMU, 3.3 V SPI to ESP32 with interrupt and reset. Keep away from phase wiring.",
    ),
    (
        "Position and vision",
        "1",
        "SparkFun GPS-RTK-SMA kit, KIT-18292",
        "gnss",
        "USD 315.95 for one ZED-F9P rover, antenna and ground plane. Supply RTCM corrections over NTRIP or from a second surveyed base. Budget for data, a subscription or a second kit as needed.",
    ),
    (
        "Position and vision",
        "5 total",
        "Qorvo DWM1001-DEV",
        "uwbbuy",
        "One moving tag and four surveyed, powered fixed anchors. Add four USB power supplies/cables and anchor mounts, or use existing infrastructure.",
    ),
    (
        "Position and vision",
        "1",
        "RealSense D435 USB depth camera",
        "cam",
        "Forward USB 3 stereo depth. One USB 3 data cable and a short 1/4-20 screw with controlled engagement.",
    ),
    (
        "Power and protection",
        "1",
        "MEAN WELL SD-200B-24",
        "armdc",
        "19–36 V input, 24 V / 8.4 A output for NERO only. Add terminal cover, chassis mount and keyed arm cable.",
    ),
    (
        "Power and protection",
        "1",
        "Pololu D36V50F12, 4095",
        "aux",
        "50 V maximum input, 12 V / 4.5 A typical. Feed the Pi PD board and check thermal derating.",
    ),
    (
        "Power and protection",
        "1",
        "Geekworm Pi5-5V5APD terminal version",
        "pd",
        "Feed from regulated 12 V. Use the 5 V/5 A PD output and a 5 A e-marked USB-C cable.",
    ),
    (
        "Power and protection",
        "1 kit",
        "Orion Jr 2 J2BMS16C and harnesses",
        "bms",
        "Configure for eight series LiPo cells. Include CS134200 Hall sensor, current-sensor lead, CAN-enabled main I/O harness, cell-tap harness, two pack thermistors and setup lead.",
    ),
    (
        "Power and protection",
        "2",
        "KILOVAC EV200AAANA contactors",
        "contactor",
        "K0 protects all loads on a BMS trip. K1 independently removes arm and drive power. Both have a 9–36 V economized coil.",
    ),
    (
        "Power and protection",
        "1 + 1",
        "Schneider XB5AS8442 stop and manual reset",
        "stop",
        "Latching NC stop. Add a momentary NO enable and appropriately rated interposing relay/coil drivers for a hardwired seal-in circuit.",
    ),
    (
        "Power and protection",
        "1",
        "Blue Sea 6006 service disconnect",
        "isolator",
        "48 V DC maximum. Isolate before servicing. Provide a labeled accessible release outside the arm sweep.",
    ),
    (
        "Power and protection",
        "1 kit",
        "ODrive Regen Clamp with 2 ohm / 50 W resistor",
        "clamp",
        "Drive branch only. Mount the resistor to metal away from packs and plastic. Size thermal plate and verify forward/regen current and duty.",
    ),
    (
        "Power and protection",
        "1 + spares",
        "DC-rated main fuse and covered holder",
        "fuse",
        "58 V BF1 family and matching holder. Start fuse coordination at 30 A. Verify the DC interrupt rating against battery fault current before selection.",
    ),
    (
        "Power and protection",
        "1 set",
        "Branch fuses, blocks and precharge components",
        "branch",
        "Protect each drive, each converter, BMS READY and control circuits. See single-line and current budget. Specify at least 58 V DC for raw-bus devices.",
    ),
    (
        "Power and protection",
        "2 stages",
        "Pulse-rated precharge resistors and relays",
        "pre",
        "Size separately for the downstream capacitance at K0 and K1. Verify resistor pulse energy and relay DC ratings before ordering.",
    ),
    (
        "Power and protection",
        "1 lot",
        "Harnesses, connectors and strain relief",
        "wire",
        "EC5 mates, series jumper, shrouded cell-tap interface, XT30 leads, lockable sensor connectors, ferrules, cable glands, twisted CAN and Ethernet/USB leads.",
    ),
    (
        "Power and protection",
        "1",
        "SkyRC D200neo dual balance charger",
        "charger",
        "Use two EC5-to-charger leads with the correct polarity and separate balance leads. Fully detach both 4S packs from the robot before charging.",
    ),
]


def make_packet():
    """Lay out the dimensioned shop drawings, control architecture and linked parts."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas
    from reportlab.platypus import Paragraph
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.colors import HexColor
    from PIL import Image

    fonts = Path("/System/Library/Fonts/Supplemental")
    for style, filename in [("Body", "Arial.ttf"), ("Bold", "Arial Bold.ttf")]:
        if (fonts / filename).exists():
            pdfmetrics.registerFont(TTFont(style, str(fonts / filename)))
    body = "Body" if "Body" in pdfmetrics.getRegisteredFontNames() else "Helvetica"
    bold = "Bold" if "Bold" in pdfmetrics.getRegisteredFontNames() else "Helvetica-Bold"
    if body == "Body":
        pdfmetrics.registerFontFamily(body, normal=body, bold=bold)
    c = canvas.Canvas(str(OUT / "Tri_Omni_design_guide.pdf"), pagesize=(792, 612), pageCompression=1)
    c.setTitle("Triangular omni-directional mobile robot | NERO base A2")
    c.setAuthor("NERO mobile base project")
    ink = "#172e39"
    muted = "#4a626a"
    accent = "#066d71"
    line = "#c4d2d2"
    pale = "#eaf3ef"
    gold = "#9a5624"
    profiles = json.loads((TEMP / "profiles.json").read_text())
    pmap = {p["name"].split()[0]: p for p in profiles}
    checks = json.loads((OUT / "design_checks.json").read_text())
    eng = checks["engineering"]
    cad = checks["CAD_checks"]
    weights = cad["weights"]
    nominal, extended, coarse = (eng[k] for k in ("parked_nominal", "parked_tool_offset", "parked_coarse_check"))
    pages = 0
    bottoms = []

    def txt(x, y, s, size=10, font=None, color=ink):
        c.setFillColor(HexColor(color))
        c.setFont(font or body, size)
        c.drawString(x, y, s)

    def para(x, y, w, s, fs=10, lead=None, color=ink):
        st = ParagraphStyle(
            "p",
            fontName=body,
            fontSize=fs,
            leading=lead or fs * 1.40,
            textColor=HexColor(color),
            spaceBefore=0,
            spaceAfter=0,
        )
        pp = Paragraph(s, st)
        _, h = pp.wrap(w, 1000)
        pp.drawOn(c, x, y - h)
        bottoms.append((pages, round(y - h, 1)))
        return y - h

    def rect(x, y, w, h, fill, stroke=None):
        c.setFillColor(HexColor(fill))
        c.setStrokeColor(HexColor(stroke or fill))
        c.rect(x, y, w, h, fill=1, stroke=int(bool(stroke)))

    def seg(x1, y1, x2, y2, color=line, width=1):
        c.setLineWidth(width)
        c.setStrokeColor(HexColor(color))
        c.line(x1, y1, x2, y2)

    def start(title, kicker):
        nonlocal pages
        if pages:
            c.showPage()
        pages += 1
        rect(0, 0, 792, 612, "#ffffff")
        txt(34, 577, "NERO   /   MOBILE ROBOTICS", 9, bold, accent)
        c.setFont(body, 9)
        c.setFillColor(HexColor(muted))
        c.drawRightString(758, 577, "TRIANGULAR BASE   /   A2   /   28 NOV 2026")
        seg(34, 565, 758, 565)
        txt(34, 529, title, 24, bold)
        txt(35, 506, kicker, 10, body, muted)
        seg(34, 34, 758, 34)
        txt(34, 18, "Prototype design review    /    dimensions in mm unless shown", 8, body, muted)
        c.drawRightString(758, 18, f"TRI OMNI A2    /    {pages:02d}")

    def h(x, y, s):
        txt(x, y, s, 13, bold, accent)

    def notes(x, y, w, rows, fs=10):
        for label, s in rows:
            h(x, y, label)
            y = para(x, y - 9, w, s, fs) - 24
        return y

    def reflinks(x, y, pairs):
        for label, key in pairs:
            w = pdfmetrics.stringWidth(label, bold, 8)
            txt(x, y, label, 8, bold, accent)
            c.linkURL(LINK[key], (x, y - 2, x + w, y + 10), relative=0)
            x += w + 15

    def pic(path, x, y, w, h):
        with Image.open(path) as im:
            iw, ih = im.size
        scale = min(w / iw, h / ih)
        ww = iw * scale
        hh = ih * scale
        c.drawImage(str(path), x + (w - ww) / 2, y + (h - hh) / 2, ww, hh, mask="auto")

    def table(x, y, widths, rows, fs=9):
        for i, row in enumerate(rows):
            style = ParagraphStyle(
                "table",
                fontName=bold if i == 0 else body,
                fontSize=fs if i else fs - 0.2,
                leading=fs * 1.32,
                textColor=HexColor("#ffffff" if i == 0 else ink),
            )
            cells = [Paragraph(str(v), style) for v in row]
            hs = [cell.wrap(ww - 14, 900)[1] for cell, ww in zip(cells, widths)]
            rh = max(hs) + 11
            rect(x, y - rh, sum(widths), rh, accent if not i else ("#f0f5f3" if i % 2 else "#ffffff"))
            xx = x
            for cell, ww, hh in zip(cells, widths, hs):
                cell.drawOn(c, xx + 7, y - 5.5 - hh)
                xx += ww
            seg(x, y - rh, x + sum(widths), y - rh, line, 0.5)
            y -= rh
        bottoms.append((pages, round(y, 1)))
        return y

    def path(points, stroke, fill=None, lw=1, closed=True):
        p = c.beginPath()
        p.moveTo(*points[0])
        for a in points[1:]:
            p.lineTo(*a)
        if closed:
            p.close()
        c.setLineWidth(lw)
        c.setStrokeColor(HexColor(stroke))
        if fill:
            c.setFillColor(HexColor(fill))
        c.drawPath(p, stroke=1, fill=int(bool(fill)))

    def circ(x, y, r, stroke, fill=None):
        c.setStrokeColor(HexColor(stroke))
        c.setLineWidth(0.8)
        if fill:
            c.setFillColor(HexColor(fill))
        c.circle(x, y, r, stroke=1, fill=int(bool(fill)))

    def profile(code, x, y, w, hh):
        p = pmap[code]
        outline = np.array(p["outline"])
        lo = outline.min(axis=0)
        hi = outline.max(axis=0)
        mid = (lo + hi) / 2
        scale = min(w / (hi[0] - lo[0]), hh / (hi[1] - lo[1]))

        def pt(a, b):
            return (x + w / 2 + (a - mid[0]) * scale, y + hh / 2 + (b - mid[1]) * scale)

        path([pt(*v) for v in outline], muted, "#e6eeed")
        for a, b, d, layer in p["holes"]:
            col = gold if layer.startswith("HOLD") else (accent if layer.startswith("TAP") else muted)
            circ(*pt(a, b), max(0.65, d * scale / 2), col, "#ffffff")
        for a, b, l, ww in p["windows"]:
            xx, yy = pt(a - l / 2, b - ww / 2)
            c.setStrokeColor(HexColor(muted))
            c.setFillColor(HexColor("#ffffff"))
            c.roundRect(xx, yy, l * scale, ww * scale, ww * scale / 2, fill=1, stroke=1)

    def metric(x, y, val, label):
        txt(x, y, val, 18, bold, accent)
        txt(x, y - 16, label, 8.5, body, muted)

    start(
        "Triangular omni-directional mobile robot",
        "Lightweight A2 chassis for full-reach, stationary manipulation on level ground",
    )
    pic(OUT / "assembly.png", 34, 55, 371, 427)
    notes(
        429,
        463,
        317,
        [
            (
                "Three driven omni wheels",
                "Each wheel rolls under motor torque in one direction and freely across its rollers. Together the three drives translate the arm sideways, diagonally or forward and turn about the chassis center.",
            ),
            (
                "A fixed arm, removable electronics",
                "The central arm pedestal stays on the load-bearing deck. Three perimeter plates lift off independently. A low rear-draw sled carries both Zeee packs.",
            ),
            (
                "Operating surface",
                "Design basis is a clean indoor floor or dry, smooth pavement. Grass, loose gravel, thresholds and drops require separate mobility testing. A single front camera covers the forward sector.",
            ),
            (
                "Start with one drive",
                "Fit the delivered wheel, actuator and arm before releasing their adapter features. A restrained first-module test and a three-scale stability check precede a full-reach arm test.",
            ),
        ],
        10,
    )
    metric(431, 83, f"{weights['saved_kg']:.2f} kg", "removed from A1")
    metric(553, 83, "21 kg", "minimum fitted base")
    start(
        "Design brief and dimensions",
        "Body coordinates use +X forward through wheel 1, +Y left and +Z up. The origin is at floor level under the arm.",
    )
    para(
        34,
        481,
        724,
        "<b>Refined brief.</b> Design a three-wheel holonomic aluminum carrier for the purchased NERO arm, specified Zeee packs and ESP32-S3. Provide exchangeable plates for a Pi 5 and positioning, inertial and depth sensors. Specify encoder and torque feedback, electrical protection, purchasable parts, CNC and print files, load calculations and prototype acceptance tests. Reduce the base mass while supporting the extended arm with 3 kg total at the wrist.",
        10.5,
    )
    # Plan with the front at the top.
    ox, oy, k = 223, 240, 0.42

    def plan(x, y):
        return (ox - k * y, oy + k * x)

    def rad(r, t, ang):
        a = ang * pi / 180
        return (r * cos(a) - t * sin(a), r * sin(a) + t * cos(a))

    path([plan(*v) for v in pmap["T01"]["outline"]], muted, "#dde8e9", 1)
    for ang, num in zip((0, 120, 240), ("1", "2", "3")):
        wheelxy = [
            rad(400 + rr, tt, ang) for rr, tt in [(-19.5, -101.6), (19.5, -101.6), (19.5, 101.6), (-19.5, 101.6)]
        ]
        path([plan(*v) for v in wheelxy], ink, "#556672")
        dot = plan(*rad(400, 0, ang))
        circ(*dot, 3, accent, "#ffffff")
        xx, yy = plan(*rad(345, 0, ang))
        txt(xx - 5, yy - 4, "D" + num, 9, bold)
    for ang, tag in [(180, "PI / S3"), (60, "24 V"), (-60, "BMS / RTK")]:
        pts = [rad(185 + v, -u, ang) for u, v in [(-125, -66), (125, -66), (125, 66), (-125, 66)]]
        path([plan(*v) for v in pts], accent, "#c8ded8")
        xx, yy = plan(*rad(185, 0, ang))
        txt(xx - 19, yy - 3, tag, 8, bold, accent)
    path([plan(*v) for v in pmap["T02"]["outline"]], gold, "#edd0aa")
    txt(ox - 14, oy - 3, "NERO", 9, bold)
    txt(198, 424, "+X  FRONT", 9, bold, accent)
    txt(36, 66, "D1–D3 are drive stations. Wheel long edges follow the driven tangent.", 8, body, muted)
    table(
        425,
        406,
        [151, 182],
        [
            ("Dimension", "Nominal value"),
            ("Wheel contact radius", "400 from the arm axis"),
            ("Contact points (X, Y)", "D1 (+400, 0), D2 (−200, +346.41), D3 (−200, −346.41)"),
            ("Contact triangle", "692.82 side, 200 inradius"),
            (
                "Swept wheel envelope",
                "Allow at least 718 X × 829 Y, before cables or guards. Measure the finished door clearance.",
            ),
            ("Machined deck", "619.61 X × 715.47 Y × 10"),
            ("Ground / arm interface", "Axles Z 101.6, hanger bottom Z 49, deck Z 161–171, arm seat Z 267."),
            (
                "Parked model",
                "About 442 high at horizontal reach and 925 in the service pose, before end tooling.",
            ),
        ],
        9,
    )
    start(
        "Service access and module interfaces",
        "The arm pedestal, high-current wiring and battery sled each have their own attachment points.",
    )
    pic(TEMP / "service.png", 38, 193, 385, 285)
    para(
        39,
        183,
        375,
        "Perimeter cassettes removed. The two packs sit in the center beneath the orange arm adapter. The three pairs of underside ribs connect the deck to the wheel stations.",
        9,
        13,
        muted,
    )
    para(
        39,
        109,
        375,
        "<b>Fabrication datums.</b> Each cassette is 250 × 132 × 4. Hole centers form a 230 × 106 rectangle, four Ø4.5. The cassette underside is Z 245. Match-drill any additional module holes on a spare T03.",
        10,
    )
    notes(
        440,
        467,
        313,
        [
            (
                "Swap a plate",
                "In the illustrated service pose, J2 = −0.50 rad, J4 = +1.10 rad and the other joints are zero in the OEM URDF. Support the unloaded arm, isolate power, unplug the loom, remove four M4 screws and lift 100 mm. Swap T04, T05 or T08 for a matching T03.",
            ),
            (
                "Remove the batteries",
                "Open the service disconnect. De-energize, unplug the BMS cell-tap connector as directed in the wiring guide, then detach the main harness. Undo the two rear M5 retainers and pull the sled toward −X under T04. Provide 420 mm clear space behind the deck.",
            ),
            (
                "Mount the boards",
                "Pi 5 uses four M2.5 standoffs on a 58 × 49 pattern. Fit insulating pads to the ESP carrier. Measure the actual board and route the IPEX lead to a polymer edge with strain relief. The active cooler needs an open inlet.",
            ),
            (
                "Connect removable modules",
                "Use keyed, labeled power and signal leads with independent strain relief. Carry raw power only on a distinct high-current connector. Preserve CAN endpoint termination when a module is removed.",
            ),
        ],
        9.6,
    )
    start(
        "Arm stability and wheel loading",
        "The least favorable extension crosses the midpoint of an edge between two wheels.",
    )
    # Support polygon, worst-case edge, CG and load station along -X.
    ox, oy, k = 194, 281, 0.40

    def plan(x, y):
        return (ox + k * x, oy + k * y)

    p = [plan(*v) for v in eng["contact_points_mm"]]
    path(p, accent, "#e5f0ed", 1.6)
    for xx, yy in p:
        circ(xx, yy, 4, accent, "#ffffff")
    seg(*plan(-185, -210), *plan(-185, 210), gold, 1.3)
    cx, cy = plan(-eng["loaded_projected_cg_mm"], 0)
    circ(cx, cy, 4, accent, accent)
    circ(*plan(0, 0), 3, muted, "#ffffff")
    txt(44, 440, "Support polygon", 12, bold, accent)
    txt(42, 117, "Orange line = assumed effective tipping edge.", 9, body, muted)
    txt(42, 100, "Green dot = outer bound on the loaded center of gravity.", 8.5, body, muted)
    para(
        42,
        78,
        333,
        "The nominal support edge is 200 from the center. A 15 mm inward allowance represents roller contact uncertainty. Verify the actual contact envelope on the floor.",
        8.5,
        11,
    )
    notes(
        394,
        474,
        360,
        [
            (
                "Level, stationary screening case",
                "Use a weighed base of at least 21 kg with batteries, plates and electronics, centered to within 10 mm. Apply the 4.8 kg NERO and 3 kg total tool plus object. Evaluate the load center at both 580 mm and 680 mm. Park on level ground with no external force.",
            ),
            (
                "Restoring and overturning moments",
                f"The 185 mm edge and individual link bounds give {extended['restoring_Nm']:.1f} N·m restoring. At 580 mm the overturning moment is {nominal['overturning_Nm']:.1f} N·m (ratio <b>{nominal['ratio']:.2f}</b>). At 680 mm it is {extended['overturning_Nm']:.1f} N·m (ratio <b>{extended['ratio']:.2f}</b>). The design target is 1.50.",
            ),
            (
                "What the wheels carry",
                f"At the 21 kg floor the gross mass is {extended['gross_kg']:.1f} kg. Across headings, the ideal nominal contacts carry {extended['wheel_min_kg']:.2f}–{extended['wheel_max_kg']:.2f} kg equivalent. Actual roller contact can shift. Repeat the wheel-load calculation at the as-built mass.",
            ),
            (
                "Weigh the machine before using the arm",
                "With the arm removed, weigh D1, D2 and D3. For total W, base CG in mm is x = (400D1 − 200D2 − 200D3)/W, y = 346.41(D2 − D3)/W. Require radial offset ≤10 mm. If below 21 kg or off-center, relocate components or fit the necessary low trim and reweigh.",
            ),
        ],
        9.6,
    )
    start(
        "Weight removed from the chassis",
        "Revision A2 keeps the 400 mm contact radius and the 267 mm arm mounting height.",
    )
    pic(TEMP / "underside.png", 34, 240, 350, 240)
    h(38, 224, "Second face of the aluminum deck")
    para(
        38,
        209,
        340,
        "Teal marks the seven blind pockets in the underside of T01. The center pad is at least 152 × 190 mm. Three 122 mm-wide spokes carry loads from the arm posts through the ribs to the drive hangers. These areas retain the full 10 mm stock thickness.",
        9.6,
    )
    para(
        38,
        117,
        340,
        "Retain a 12 mm perimeter, three 14 mm ties and at least 9 mm of material around each bore at full thickness. The two battery packs and interchangeable electronics cassettes use the existing mounting pattern.",
        9.1,
    )
    low, high = weights["A2_estimated_complete_kg"]
    removed = weights["saved_kg"]
    h(406, 468, "Like-for-like weight comparison")
    table(
        406,
        452,
        [163, 89, 100],
        [
            ("Mass in kg", "A1", "A2"),
            ("T01 aluminum deck", f"{cad['A1_deck_mass_kg']:.2f}", f"{cad['deck_mass_kg']:.2f}"),
            ("Fitted steel plates", f"{weights['steel_removed_kg']:.2f}", "0.00"),
            ("Itemized base subtotal", f"{weights['A1_known_kg']:.2f}", f"{weights['A2_known_kg']:.2f}"),
            ("Complete base estimate", f"{low + removed:.2f}–{high + removed:.2f}", f"{low:.2f}–{high:.2f}"),
        ],
        9.2,
    )
    y = para(
        406,
        310,
        350,
        f"<b>{removed:.2f} kg removed.</b> Steel accounts for {weights['steel_removed_kg']:.2f} kg and the seven pockets account for {weights['pocket_removed_kg']:.2f} kg. Subtotals include custom metal, wheels, actuators and both batteries. Allow 3.5–5.5 kg for the electronics, converters, hardware, covers and wiring. Weigh the complete base without arm or payload.",
        9.5,
    )
    h(406, y - 24, "Two-sided CNC setup")
    para(
        406,
        y - 34,
        350,
        "Cut T01 through features per the top-side DXF. Flip about the body X-axis and re-establish the center datum. Compare three non-collinear, asymmetrically placed holes with T01B_underside.dxf. Zero Z on the underside. Pocket only the POCKET_5MM layer to 5.0 mm, leaving a 5.0 mm floor. Allow a 6 mm diameter end mill. Check stock thickness and pocket depth before releasing the plate.",
        9.3,
    )
    start(
        "Full reach with a 3 kg wrist load",
        "The manufacturer’s link masses distinguish the arm’s inboard weight from the weight carried at the wrist.",
    )
    pic(TEMP / "extended.png", 34, 270, 345, 204)
    para(
        36,
        259,
        341,
        "Full horizontal reach toward the rear support edge. In the OEM model, J2 = +90° and the six other joint angles are zero. The wrist is 580 mm from the pedestal. The gripper, adapter and object together count toward 3 kg. The 680 mm case checks the base. Verify the allowable tool-center offset and wrist moment with AgileX for the actual tool.",
        9.3,
    )
    h(36, 162, "Why the 21 kg floor is higher")
    para(
        36,
        146,
        341,
        f"A second model keeps only the base and first two moving links at their bounded positions. It puts every remaining gram of arm at 700 mm and the complete wrist load at 680 mm. It needs {coarse['minimum_base_kg_at_1p5']:.2f} kg to reach 1.50. Rounding up to 21 kg gives {coarse['ratio']:.2f}.",
        9.4,
    )
    reflinks(36, 61, [("AgileX NERO", "arm"), ("OEM link masses and joint geometry", "inertias")])
    h(401, 465, "Moment ratio at the worst edge")
    table(
        401,
        451,
        [184, 80, 93],
        [
            ("Model / wrist load center", "Base", "Ratio"),
            ("A1, entire arm at 580 mm", "28 kg", f"{eng['A1_original_all_tip']['ratio']:.2f}"),
            ("A2, link bounds / 580 mm", "21 kg", f"{nominal['ratio']:.2f}"),
            ("A2, link bounds / 680 mm", "21 kg", f"{extended['ratio']:.2f}"),
            ("A2, distal lump / 680 mm", "21 kg", f"{coarse['ratio']:.2f}"),
        ],
        9,
    )
    arm_links = eng["arm_link_bounds"]
    link_mass = sum(part["mass_kg"] for part in arm_links[:-1])
    y = para(
        401,
        309,
        354,
        f"The OEM link data sum to {link_mass:.3f} kg. Place the {arm_links[-1]['mass_kg']:.3f} kg difference from the 4.8 kg catalog mass at 700 mm. Sum joint-to-joint lengths to bound each moving link’s radial CG in any pose. The resulting whole-arm CG radius is at most {eng['arm_cg_radius_upper_mm']:.1f} mm under these assumptions.",
        9.4,
    )
    h(401, y - 23, "How to reproduce the calculation")
    y = para(
        401,
        y - 33,
        354,
        "For edge distance e = 0.185 m and outward base offset b = 0.010 m, use a restoring term Mbase × (e − b). For each arm or payload mass m at radial bound r, add m × (e − r) if inboard, or m × (r − e) to the overturning sum if outboard. Their ratio must reach 1.50. Gravity cancels.",
        9.2,
    )
    para(
        401,
        y - 12,
        354,
        "A 460 mm contact radius was also screened. It adds roughly 90 × 104 mm to the wheel envelope. The 400 mm design meets both A2 checks.",
        8.9,
    )
    start(
        "Structure and first wheel module",
        "Repeat the same cartridge at 0°, 120° and 240°. All radial stations are measured from the arm axis.",
    )
    h(34, 468, "Load path")
    para(
        34,
        455,
        720,
        "NERO → 12 mm adapter → four Ø26 aluminum pillars → 10 mm deck and six 45 mm-deep ribs → three machined hangers → actuator output bearings → metal wheel adapters → rollers. The sensor bridges and removable electronics plates carry accessory loads.",
        10,
    )
    h(34, 398, "Drive side section")
    txt(469, 398, "Axle center Z = 101.6", 9, body, muted)
    # Section through the wheel spindle. Independent scale for readability.
    X = lambda s: 52 + (s - 310) * 4.35
    zz = lambda z: 298 + (z - 101.6) * 0.58

    def block(r0, r1, z0, z1, col):
        rect(X(r0), zz(z0), X(r1) - X(r0), zz(z1) - zz(z0), col)

    block(321.25, 332.45, 66, 137, "#5c7180")
    block(332.45, 365, 57.1, 146.1, "#465c6a")
    block(365, 371, 63.1, 140.1, "#738790")
    block(371, 371.5, 86.6, 116.6, "#738790")
    for z0, z1 in [(49, 62.8), (140.4, 151)]:
        block(365, 373, z0, z1, "#9eb2b5")
    block(313, 373, 151, 161, "#9eb2b5")
    block(313, 364, 161, 171, "#becacc")
    block(371.5, 376, 86.6, 116.6, "#c8874e")
    block(376, 388.8, 71.6, 131.6, "#c8874e")
    block(388.8, 411.2, 73, 130, "#afbec1")
    for rr in (390.3, 409.7):
        block(rr - 8.7, rr + 8.7, 0, 20, "#465662")
        block(rr - 8.7, rr + 8.7, 183, 203.2, "#465662")
    seg(X(310), zz(101.6), X(424), zz(101.6), muted, 0.65)
    for rr, xx, label in [
        (321.25, 94, "321.25 back"),
        (365, 235, "365 case"),
        (371.5, 313, "371.5 output"),
        (388.8, 399, "388.8 web"),
        (400, 488, "400 contact"),
    ]:
        seg(X(rr), zz(85), X(rr), 241, muted, 0.45)
        seg(X(rr), 241, xx, 221, muted, 0.45)
        txt(xx - pdfmetrics.stringWidth(label, body, 8) / 2, 208, label, 8, body, muted)
    notes(
        577,
        388,
        176,
        [
            (
                "Actuator",
                "AK70-10 V2.0, 10:1, 14-bit encoder and internal FOC. Published output is 8.3 N·m rated and 24.8 N·m peak.",
            ),
            (
                "Wheel",
                "Nexus 14125, double-row rubber rollers, Ø203.2 drawing, 38.4 width. Catalog rounds these to 203 and 39.",
            ),
        ],
        9,
    )
    para(
        34,
        178,
        348,
        "<b>Hanger.</b> One-piece 6061-T6 angle from billet. Width 112, upright 8 thick, foot 60 radial × 10 thick. Upright bottom Z 49. Ø77.6 center relief and 8 × Ø3.4 on Ø83 at 45° steps. Clock the actuator for cable clearance. The four top M6 taps are at radial 327 and 351, tangent ±40.",
        9.3,
    )
    para(
        406,
        178,
        348,
        "<b>Ribs and local deck.</b> A 400 N radial screen split 60/40 gives 10.0 MPa, 0.061 mm for one 12 × 45 rib treated as a 169 mm cantilever, E = 69 GPa. A separate 80 × 10 deck strip across a 60 mm transition gives 18.0 MPa, 0.063 mm. Joint slip, fatigue, corner stresses and the full plate require testing.",
        9.3,
    )
    floor = cad["underside_pockets"]
    para(
        34,
        99,
        715,
        f"<b>Pocket floor.</b> A {floor['strip_width_mm']:.0f} × {floor['floor_mm']:.0f} mm simply supported strip spanning {floor['strip_check_span_mm']:.0f} mm under a centered 100 N accessory load gives {floor['strip_stress_MPa']:.1f} MPa and {floor['strip_deflection_mm']:.2f} mm deflection. Attach arm and drive loads to the full-depth lands. Proof-test the deck and inspect its flatness and joints under load.",
        9.0,
    )
    reflinks(
        35,
        55,
        [
            ("Wheel specification", "wheel"),
            ("Wheel drawing", "wheelprint"),
            ("Actuator technical drawing", "motorprint"),
        ],
    )
    start(
        "Machined parts and fit measurements",
        "Hold the wheel pilot, screw lengths and arm holes until the matching hardware is on the bench.",
    )
    table(
        34,
        477,
        [118, 322, 284],
        [
            ("Part / quantity", "Machine from the supplied CAD", "Fit and inspection"),
            (
                "Wheel flange × 3",
                "6061-T6. From the motor output face, turn Ø30 × 4.5 neck, then Ø60 × 12.8 flange. Add Ø19.94 × 1.4 male motor pilot and nominal Ø24.9 × 1.5 wheel pilot. Shoulder-to-shoulder 17.3.",
                "The wheel drawing shows Ø25, while the STEP mounting web has Ø28.5. Measure the received register and achieve 0.05–0.10 diametral clearance. Confirm contact face and shoulder spacing.",
            ),
            (
                "Motor-side fixing",
                "Drill 6 × Ø3.4 on Ø25, 60° spacing. Counterbore Ø6.2 from the wheel side to leave 4.0 of material above the motor face. Fit M3 × 10 socket screws from the wheel side before adding the wheel.",
                "Nominal 6 mm engagement against a 7 mm tapped-depth callout. Verify measured engagement, thread runout, screw-head diameter and bottom clearance.",
            ),
            (
                "Wheel-side fixing",
                "Tap 6 × M4 × 0.7 on Ø47.5, 60° spacing, phased 30° from the motor holes. Use a depth-controlled tap with 8 mm usable thread depth in the flange. Target ≥6 mm screw engagement.",
                "In the vendor STEP the two webs have staggered hole sets. Inspect the received stack for six continuous Ø4.5–5.0 passages with metal behind them. If staggered, confirm modification with Nexus and match-drill the opposite center web in a fixture. Preserve the roller structure.",
            ),
            (
                "Drive proof test",
                "Reference hardware is M4 × 30 with washers across the nominal 22.4 central stack. End length and preload depend on the received web. Confirm the adapter clears all stationary screw heads.",
                "400 N × 28.5 mm = 11.4 N·m at the output face. Internal offset and side load add moment. Confirm the combined rating with CubeMars. If it cannot support this load, redesign the wheel around a two-bearing spindle and torque coupling before machining.",
            ),
            (
                "NERO plate × 1",
                "T02, 6061-T6 × 12. Four nominal Ø5.5 through holes at X/Y ±35. Fasten from below before installing the plate on its pillars. Use all four pillar screws.",
                "Verify four M5 threads, allowed screw length and depth on your NERO. M5 × 18 would engage 6 mm across a bare 12 mm plate. Prefer the manufacturer-approved engagement and tool clearance.",
            ),
            (
                "Pillars / keepers",
                "Four Ø26 × 84 main pillars tapped M8 at both ends, 12 Ø12 × 74 cassette posts tapped M4 both ends. Sled keepers have a 3.6 mm underside step over the 3 mm sled.",
                "Face pillars in matched sets. Through pilot bores in CAD represent end taps. Select fastener length after measuring their usable thread depth.",
            ),
        ],
        8.7,
    )
    reflinks(
        35,
        55,
        [
            ("Nexus interface drawing", "wheelprint"),
            ("CubeMars interface drawing", "motorprint"),
            ("NERO base specification", "arm"),
            ("AgileX user manual", "armmanual"),
        ],
    )
    start(
        "Flat profiles for the CNC shop",
        "DXFs are 1:1 in mm. T01 has a second setup for its underside. Diagrams show orientation and hole groups.",
    )
    profile("T01", 48, 223, 310, 249)
    profile("T02", 104, 93, 108, 106)
    txt(46, 203, "T01  /  base deck", 10, bold)
    txt(84, 70, "T02  /  fixed arm adapter", 10, bold)
    table(
        384,
        475,
        [49, 111, 214],
        [
            ("File", "Finish stock", "Features / manufacturing action"),
            (
                "T01",
                "1 × 10 aluminum",
                "Flat-to-tip 619.61 × 715.47 bounding rectangle. Ø6.6 mounts the paired ribs and hangers. Arm holes Ø8.5. Locate all patterns from the arm axis.",
            ),
            (
                "T02",
                "1 × 12 aluminum",
                "180 square with 26 corner clips. Pillar attachment centers (±57, ±78). Arm square pitch 70, held until measured.",
            ),
            ("T03", "1 spare × 4", "Blank module plate with four service holes. Copy this for new hardware."),
            ("T04", "1 × 4", "Compute plate. Ø2.8 Pi pattern and Ø3.4 ESP carrier/expansion holes."),
            (
                "T05",
                "1 × 4",
                "24 V converter. Hold four Ø4.5 holes on the proposed 150 × 95 pattern. Check the selected case and allowable underside screw entry.",
            ),
            ("T06", "1 × 3", "220 × 120 sled. Six 21 × 4 obround strap passages. Two aft retainer holes."),
            (
                "T01B",
                "T01 underside",
                "Flip T01 about body X. Mill seven 5 mm blind pockets. Use DATUM_ONLY geometry for registration.",
            ),
            (
                "T08",
                "1 × 4",
                "BMS and navigation. 165.61 BMS flange pitch. Two carrier footprints on 36 × 24 pitch. Match smaller boards to insulating coupons.",
            ),
        ],
        8.4,
    )
    start(
        "Plate set and assembly hardware",
        "Use one module interface across the three sides and dedicate the center bolt pattern to NERO.",
    )
    for col, code in enumerate(("T03", "T04", "T05", "T08")):
        x = 35 + col * 184
        profile(code, x + 3, 368, 165, 85)
        txt(
            x + 4,
            354,
            code
            + "   /   "
            + {"T03": "spare", "T04": "compute", "T05": "arm converter", "T08": "BMS + navigation"}[code],
            9,
            bold,
        )
    profile("T06", 44, 245, 164, 78)
    txt(44, 232, "T06   /   sled", 9, bold)
    pic(TEMP / "underside.png", 218, 244, 184, 80)
    txt(218, 232, "T01B   /   underside", 9, bold)
    para(
        425,
        318,
        326,
        "<b>DXF layers.</b> PROFILE, THRU, SLOT and SWITCH are nominal finished geometry. TAP_M4, TAP_M5 and TAP_M8 are tap drills. HOLD_NERO and HOLD_CASE need inspection. All profiles use local center datums. The STEP includes flat and machined parts. Cut no tool compensation into the source DXF.",
        9.4,
    )
    table(
        34,
        211,
        [125, 180, 419],
        [
            ("Location", "Indicative fasteners", "Assembly detail"),
            (
                "Structure",
                "12 × M6 hanger, 18 × M6 rib",
                "M6 × 18 with washers is a trial length through the 10 mm deck. Tapped hanger feet and ribs retain the screws. Aim for qualified thread engagement with no protrusion into the motor envelope.",
            ),
            (
                "Pillars and cassettes",
                "8 × M8, 24 × M4, 4 × M2.5",
                "Eight M8 for upper and lower pillar faces. Twelve M4 at each end of the cassette posts. Captive top screws and four 8 mm Pi standoffs. Verify lengths in the actual stack.",
            ),
            (
                "Battery sled",
                "2 × M5, 2 × M4",
                "Fit rear retainers, keeper screws, padded end stops and four straps. The four legacy M8 trim points remain available. Standard A2 assembly uses zero ballast plates.",
            ),
            (
                "Drives and sensors",
                "24 × M3 case, 18 × M3 motor, 18 × M4 wheel",
                "Case screws through 8 mm cheek into 10 mm max thread, e.g. M3 × 16 if depth permits. Three sensor bridges use six M4. One 1/4-20 each for camera and GNSS, M3 for UWB/ESP carrier.",
            ),
        ],
        8.5,
    )
    start(
        "Power distribution and hardwired stop",
        "Two 4S packs in series deliver 29.6 V nominal, 33.6 V full and 10 Ah. Nominal stored energy is 296 Wh.",
    )

    def node(x, y, w, hh, title, detail, fill=pale):
        rect(x, y, w, hh, fill, line)
        txt(x + 8, y + hh - 15, title, 9, bold, ink)
        para(x + 8, y + hh - 19, w - 16, detail, 8.3, 10, muted)

    node(34, 435, 150, 45, "Zeee A + B / 8S", "EC5 series jumper, shielded taps")
    node(213, 435, 151, 45, "F0 and D0", "Main fuse and service disconnect")
    node(393, 435, 148, 45, "K0 / battery enable", "BMS trip drops all loads")
    node(581, 435, 177, 45, "Protected DC bus", "BMS Hall sensor on pack return")
    for x1, x2 in [(184, 213), (364, 393), (541, 581)]:
        seg(x1, 457, x2, 457, accent, 1.5)
    seg(671, 435, 671, 412, accent, 1.3)
    seg(155, 412, 671, 412, accent, 1.3)
    seg(155, 412, 155, 394, accent, 1.3)
    seg(524, 412, 524, 394, accent, 1.3)
    node(
        34,
        344,
        252,
        50,
        "Auxiliary / stays live at E-stop",
        "Fuse → 12 V buck → Geekworm 5 V / 5 A USB-C PD → Pi, ESP and USB-powered sensors",
    )
    node(
        348,
        344,
        365,
        50,
        "K1 / motion contactor",
        "Hardwired NC stop + manual reset/enable drop K1. BMS permission and precharge are required to energize.",
    )
    seg(530, 344, 530, 329, accent, 1.3)
    seg(342, 329, 639, 329, accent, 1.3)
    seg(342, 329, 342, 311, accent, 1.3)
    seg(639, 329, 639, 311, accent, 1.3)
    node(216, 258, 245, 53, "Arm branch", "Fuse → SD-200B-24 → regulated 24.0 V → OEM NERO power connector")
    node(
        490,
        258,
        268,
        53,
        "Traction branch",
        "ODrive Regen Clamp + resistor → three separately fused AK70-10 drives",
    )
    para(
        35,
        242,
        347,
        "<b>Per-cell protection.</b> Feed the Orion READY input upstream of K0 through a fuse ≤3 A after D0. Use a rated coil driver on its discharge-enable signal. Map eight cell taps in OEM sequence, sense both pack temperatures, and check each differential reading before plugging into the BMS. Never common the two packs’ balance negatives.",
        9.3,
    )
    para(
        407,
        242,
        349,
        "<b>Disconnect sequence.</b> The 4S-to-4S link lies inside one eight-cell Orion measurement group. Keep the string fuse and service switch at the outer string terminal. Isolate loads and remove the complete tap harness before separating the packs or their mid-link. On assembly, mate the series power path first, check all tap voltages, then mate the BMS harness.",
        9.3,
    )
    para(
        35,
        135,
        347,
        "<b>Precharge.</b> Each contactor has a separately switched, fused resistor bypass. Measure downstream capacitance C and precharge to ≥95% bus voltage before closing. Size for I₀ = V/R, E = ½CV² and approximately 3RC to 95%. Disable every precharge path whenever its contactor lacks permission.",
        9.3,
    )
    para(
        407,
        135,
        349,
        "<b>Stopping.</b> K1 directly removes energy from the arm supply and drives. The resistor path must remain connected on the drive side. Verify bus overshoot during contactor opening, resistor heating and possible coast or arm sag. Hold the arm during stop tests. Manual reset and a fresh motion command are required.",
        9.3,
    )
    reflinks(
        34,
        49,
        [
            ("BMS wiring and tap order", "bmswire"),
            ("Converter data", "dcspec"),
            ("Regeneration clamp limits", "clampdoc"),
            ("Pi 5 PD supply", "pddoc"),
        ],
    )
    start(
        "Power budget and drive control",
        "Torque control uses measured motor current in each actuator. A separate Hall sensor measures battery current.",
    )
    table(
        34,
        478,
        [151, 253, 320],
        [
            ("Function", "Design value", "Bench verification / protection basis"),
            (
                "Arm",
                "24 V. OEM manual gives ≤150 W max. That is 6.25 A at 24 V. SD output is rated 8.4 A.",
                "At 28 V and 85% conversion the 150 W example draws 6.3 A from the pack. Start fuse coordination with 10 A input. Check startup, the actual end-effector draw and arm-side regenerated power.",
            ),
            (
                "Auxiliary",
                "Budget 35 W at the 12 V output for PD, Pi and sensors. Pi USB-C needs the 5 V / 5 A contract.",
                "At 28 V and assumed 85% buck efficiency the budget is 1.47 A input. Start with 3 A input fuse. Confirm voltage at Pi, USB power, connector temperature and PD status under full load.",
            ),
            (
                "Three drives",
                "Provisional total draw allowance 15 A DC for all drives. Limit each phase-current command initially to a torque equivalent of 4 N·m or less.",
                "Drive bus current differs from phase Iq. Start coordination with three 7.5 A branch fuses. Bench-log acceleration/stall-limited current, motor temperature and bus voltage. Clamp is 20 A forward in free air at 25 °C.",
            ),
            (
                "Whole system",
                "Approx. 23 A at 28 V from the above budgets, before coil loads and margins. 30 A main fuse is provisional.",
                "Size wire, connectors, branch fuse time/current curves and DC interrupt capacity together. For short prototype runs, start with 10 AWG trunk, 16 AWG arm/drive and 20 AWG auxiliary wire. Verify ampacity, voltage drop and inrush on the built harness.",
            ),
            (
                "Energy and braking",
                "80% of 296 Wh at measured 150 W average battery input gives about 1.58 h. This is a scenario.",
                "Stock 2 ohm / 50 W brake resistor needs a heat sink. At 36 V its on-state power is 648 W. Verify pulse-energy and duty limits and motor OVP above measured peaks. Prevent charge into full packs.",
            ),
        ],
        9.1,
    )
    para(
        34,
        153,
        348,
        "<b>Control path.</b> Pi 5 sends timestamped body commands over USB serial. ESP32 runs the speed outer loop with saturation, integrator anti-windup and a stale-command timer. Each AK70-10 runs its inner FOC current loop. Use servo-mode Iq commands, encoder speed/position, measured current, temperature and fault replies.",
        9.3,
    )
    para(
        407,
        153,
        348,
        "<b>Torque calibration.</b> Initial estimate τwheel = Iq × 0.123 × 10 × η, with η = 0.8 assumed. At 3.27 N·m that implies about 3.32 A. Use a lever of known length and a load cell in both directions to establish the actual current-to-torque map. Gear friction and motor-side encoder readings affect low-speed estimates.",
        9.3,
    )
    reflinks(
        34,
        51,
        [
            ("AK70-10 V2 protocol", "protocol"),
            ("Actuator ratings", "motor"),
            ("ESP32-S3 CAN interface", "twai"),
            ("Pololu derating", "aux"),
        ],
    )
    start(
        "Holonomic motion and obstacle detection",
        "Travel limits and perception settings below are commissioning targets, subject to floor, payload and test results.",
    )
    h(34, 466, "Wheel mixing")
    para(
        34,
        451,
        350,
        "Let θ = 0°, 120°, 240° for D1–D3. Positive chassis yaw is counterclockwise viewed from above. Define positive wheel rotation by its driven tangent t = (−sin θ, cos θ). Map body velocity to wheel speed with",
        10,
    )
    rect(34, 341, 351, 36, pale)
    txt(44, 354, "ωᵢ = (−sin θᵢ vₓ + cos θᵢ vᵧ + R ωz) / r", 13, bold, ink)
    para(
        34,
        328,
        350,
        "Use R = 0.400 m, r = 0.1016 m. Forward gives [0, −, +], left gives [+, −, −], positive yaw gives [+, +, +]. Confirm signs on stands. For feedback, vx = (2r/3) Σ(−sin θᵢ)ωᵢ, vy = (2r/3) Σ(cos θᵢ)ωᵢ, yaw rate = rΣωᵢ/(3R). Estimated pose will drift as rollers slip.",
        9.6,
    )
    para(
        34,
        234,
        350,
        "<b>Sizing case.</b> At 40 kg gross, 0.30 m/s² acceleration, 3° grade and rolling coefficient 0.04, translation requires 48.2 N. With zero commanded yaw the worst station takes up to 2F/3, giving 3.27 N·m. At 0.5 m/s a station needs at most 47 rpm in pure translation. Simultaneous yaw consumes additional torque and speed.",
        9.6,
    )
    para(
        34,
        121,
        350,
        "<b>Initial motion.</b> Start at 0.10 m/s, arm stowed. Choose 100 Hz for the ESP speed loop and a 150 ms stale-command target. Configure and prove a drive-side timeout or a separate hardware watchdog that drops K1 if ESP communication fails. Test CAN-off and unplugged-host cases.",
        9.2,
    )
    notes(
        409,
        466,
        347,
        [
            (
                "Drive and arm networks",
                "Use unique drive CAN IDs, twisted CAN-H/L plus reference, short stubs and two 120 Ω terminators (about 60 Ω with power off). NERO connects to the Pi by Ethernet, or through its own USB-CAN adapter for the AgileX CAN SDK. The BMS uses hardwired fault outputs.",
            ),
            (
                "Depth camera",
                "Mount the USB 3 D435 facing +X. Its onboard processor suits the Pi 5. Depth field of view is 87° × 58°, with a 0.28 m minimum at maximum resolution. Start at 640 × 480, 15 Hz. A ZED 2i depth pipeline needs an NVIDIA CUDA host.",
            ),
            (
                "Blind zones",
                "The front D435 misses side, rear and near-floor obstacles. Reject autonomous motion into any unobserved swept area. For lateral navigation, add a 360° RPLIDAR S2 on a removable bracket. Validate arm shadows, scan height and the near field in every intended direction.",
            ),
            (
                "Stopping distance",
                "Measure latency and minimum deceleration. Use d ≥ v·t + v²/(2a) + clearance, including the swept body and arm. At 0.5 m/s, 0.20 s latency and 0.5 m/s² measured deceleration, distance is 0.35 m before extra clearance. Test invalid depth, glare and disconnects.",
            ),
        ],
        9.2,
    )
    reflinks(
        34,
        48,
        [
            ("RealSense D435", "cam"),
            ("RealSense SDK", "camsoft"),
            ("ZED compute requirements", "zed"),
            ("Optional 360° lidar", "lidar"),
        ],
    )
    start(
        "Positioning indoors and outdoors",
        "Keep continuous local odometry while absolute position sources change.",
    )
    notes(
        34,
        466,
        343,
        [
            (
                "Outdoor RTK",
                "Connect the ZED-F9P on T08 to Pi USB. Route its SMA cable to the antenna on the kit’s 101.6 mm ground plane at D2. Feed RTCM corrections from NTRIP via Wi-Fi/cellular, or from a surveyed base with a radio link. A single rover antenna provides position. Stationary yaw needs a separate reference.",
            ),
            (
                "Indoor UWB",
                "Install one DWM1001-DEV as the moving PANS tag on the D3 polymer upright, antenna clear of the metal. Place four externally powered anchors around the work area. Assign one initiator, survey their positions and choose heights with suitable geometry. Bring the tag API to the ESP on 3.3 V UART.",
            ),
            (
                "Body IMU",
                "Fit the BNO085 at X +96, Y 0 on a rigid insulating bracket, with its axes surveyed in body coordinates. Use short SPI with interrupt/reset. Estimate gyro bias from stationary data and test magnetic interference with traction and arm energized.",
            ),
        ],
        10,
    )
    notes(
        406,
        466,
        349,
        [
            (
                "Fuse measurements on the Pi",
                "Compute encoder body velocity on ESP, time-stamp IMU samples, and send both to the Pi. Fuse wheel velocities and gyro into continuous odom → base_link. Use lever-arm corrected GNSS or UWB positions to estimate map → odom. Keep source identity, age and covariance in the log.",
            ),
            (
                "Handle a doorway",
                "Survey an indoor-to-outdoor transform from common control points. Gate RTCM age, fix type, UWB geometry, innovation and timestamp. On RTK float, stale corrections or UWB loss, grow uncertainty and retain odometry for a bounded interval. Accept the other source only after consistent residuals.",
            ),
            (
                "Commission the antenna locations",
                "Record surveyed tag/antenna phase-center offsets. Rotate the parked base through 360° while comparing estimates to a marked reference. Survey indoor multipath and outdoor arm shadowing. Move the detachable sensor saddle if position bias follows arm orientation.",
            ),
        ],
        10,
    )
    reflinks(
        34,
        64,
        [
            ("ZED-F9P kit", "gnss"),
            ("DWM1001-DEV board", "uwb"),
            ("PANS system guide", "uwbguide"),
            ("BNO085", "imu"),
        ],
    )
    start(
        "Build order and acceptance tests",
        "Use an unloaded, restrained test rig first. Record measured values beside the calculations before expanding the operating envelope.",
    )
    table(
        34,
        481,
        [120, 346, 258],
        [
            ("Stage", "Build or test", "What to record before proceeding"),
            (
                "1 / Shop inspection",
                "Measure wheel OD, both mounting webs, bore, bolt paths and web-to-roller offset. Check motor output pilot, case clocking, screw depth and cable bend radius. Check the NERO pattern and the delivered arm’s pose and tool limits.",
                "Fix the flange pilot and stack to these measurements. Confirm the allowable overhung moment and wheel modification with the suppliers. Release one hanger and flange first.",
            ),
            (
                "2 / Drive fixture",
                "Build one complete station. Verify free rotation, radial and axial runout, screw seating and wheel-to-cheek clearance over a full revolution. After supplier load review apply radial load in increments to 400 N and reversing torque to the planned 4 N·m limit.",
                "Aim for ≤0.5 mm radial runout, ≥3 mm moving clearance and free rotation. Inspect for slip, loose fasteners, binding and permanent set after cycling.",
            ),
            (
                "3 / Chassis",
                "Deburr both faces of the pocketed deck. Install the rib pairs and matched pillars. Keep swarf away from the packs. Seat the padded sled under its keepers. Dry-fit service plates, trim harness loops and fit vented covers.",
                "Verify battery retention in all directions, connector pass-throughs, printed part fit and 100 mm lift clearance with the actual arm parked and isolated.",
            ),
            (
                "4 / Electrical bench",
                "Verify polarity, all eight cell taps, cutoffs, no-load rail settings and precharge with current-limited supply initially. Confirm 24.0 V at arm input and 5 A Pi PD detection. Test RTK/UWB, camera, bus current vs measured phase Iq and loss of feedback.",
                "Scope raw and motor bus voltage at full-charge braking. Trigger E-stop, BMS trip and link timeout. Confirm K1 drops, logs persist after E-stop, no unintended restart, and arm behavior is acceptable.",
            ),
            (
                "5 / Scales and arm",
                "Measure wheel reactions on level ground, starting with the base alone. Center equipment, measure CG height by restrained tilt, then fit the arm. On a level platform with a slack anti-tip tether, increase test load to 3 kg including fixture. Extend slowly toward all three edge midpoints. Record each scale after settling.",
                "Weighed base ≥21 kg, radial CG offset ≤10 mm, candidate tool CG ≤680 mm and parked ratio ≥1.50. Stop if a wheel unloads or reactions fall outside the as-built bounds. A ratio below target or a gross travel mass above 40 kg requires re-sizing or a smaller working envelope.",
            ),
            (
                "6 / Motion tests",
                "With arm stowed and supervised, run forward, lateral and yaw trials. Measure the worst stopping distance, directional grip, current, drive and resistor temperatures. Compare indoor/outdoor position tracks against known points.",
                "Full-reach travel, inclines with extended arm, soft ground, arm contact forces and unattended blind-direction operation each require a separate validated envelope.",
            ),
        ],
        8.45,
    )
    para(
        34,
        81,
        724,
        "<b>Open the assembly.</b> Fusion reopens with 545 solids and two NERO poses. Show one pose at a time. The load-center component marks 580 and 680 mm. With STEP, insert either NERO_full_reach_mm.stl or NERO_reference_at_assembly_origin_mm.stl at the origin in mm. Print sensor_bridge.stl × 3, UWB_upright.stl × 1 and ESP_carrier.stl × 1.",
        8.8,
        12,
    )
    start(
        "Mass budget and component checks",
        "Use the delivered hardware to close these items before committing to all three wheel stations.",
    )
    h(34, 467, "Where the base mass comes from")
    table(
        34,
        451,
        [201, 125],
        [
            ("Installed parts", "Approx. mass"),
            (
                "Custom aluminum, including three cassettes",
                f"{cad['custom_aluminium_mass_kg']:.2f} kg by CAD volume",
            ),
            ("Steel trim plates installed", "0"),
            ("Three wheels and three actuators", "3.90 + 1.86 kg"),
            ("Two 169 × 48 × 42 Zeee packs", "1.43 kg"),
            ("Subtotal before electronics, harness and fasteners", f"{weights['A2_known_kg']:.2f} kg"),
        ],
        9.1,
    )
    notes(
        34,
        234,
        332,
        [
            (
                "External forces at full reach",
                f"At the 21 kg floor and 680 mm payload radius, calculated level-ground CG clearance is {extended['edge_clearance_mm']:.1f} mm to the effective edge. The link model leaves {extended['extra_moment_at_1p5_Nm']:.1f} N·m above the 1.50 moment requirement. Evaluate pushing, braking and slopes separately.",
            ),
            (
                "Operating assumption",
                "Use chocks or a positive external restraint for first arm trials. Omni rollers allow the base to shift sideways even when the three motor axes hold position. Measure grip and drift on the actual floor.",
            ),
        ],
        9.4,
    )
    notes(
        392,
        467,
        361,
        [
            (
                "Match the driver revision to the battery",
                "Specify AK-DRV-V2.1 small, rated 18–52 V. The similar V2.2 small ends at 28 V, below a charged 8S pack. Verify the physical revision and its voltage window before connecting either pack.",
            ),
            (
                "Set and test the eight cell limits",
                "Zeee gives 3.2–4.2 V per cell. A prototype starting point is to warn at 3.6 V and stop discharge at 3.4 V on the lowest loaded cell. Set the charger to 4S LiPo balance, 4.20 V per cell maximum. Verify the limits and delays against the received packs and load sag.",
            ),
            (
                "Measure braking voltage",
                "The traction clamp can engage up to 2.50 V above its input, about 36.1 V on a full pack before wiring transients. Scope actual peaks during braking and E-stop. Check K1 opening and the protected 24 V arm rail separately.",
            ),
            (
                "Verify the current and encoder signals",
                "The V2 servo reply reports current and electrical rpm. With 21 pole pairs and a 10:1 gearbox, wheel rpm = electrical rpm / 210. Verify the scale and sign with a tachometer. Log actual drive current, battery Hall current and commanded torque separately.",
            ),
        ],
        9.5,
    )
    reflinks(
        34,
        49,
        [
            ("Zeee pack limits", "packs"),
            ("Wheel mass", "wheel"),
            ("Drive data", "motor"),
            ("V2 controller manual", "protocol"),
            ("Clamp data", "clampdoc"),
        ],
    )
    # Keep tables in compact groups. Product titles are active procurement links.
    batches = [
        ("Wheels, metal and shop materials", SHOP[:8]),
        ("Fixed components and positioning", SHOP[8:18]),
        ("Power conversion and protection", SHOP[18:26]),
        ("Protection, wiring and charging", SHOP[26:]),
    ]
    for title, partrows in batches:
        start(title, "Purchasing list for one prototype. Click a part name to open its supplier or specification.")
        out = [("Qty", "Part or shop supply", "Selection and ordering notes")]
        for cat, qty, part, key, detail in partrows:
            out.append(
                (
                    escape(qty),
                    f'<link href="{escape(LINK[key], quote=True)}" color="{accent}"><b>{escape(part)}</b></link>',
                    escape(detail),
                )
            )
        y = table(34, 480, [75, 223, 426], out, 9.2)
        if title.startswith("Wheels"):
            para(
                34,
                y - 17,
                724,
                "<b>US mechanical planning allowance.</b> Carry forward the A1 planning allowance of <b>USD 925–1,555</b> with university shop labor, before freight and tax. A2 uses the same aluminum blank and a second machining setup. Quote both faces and omit steel plates. The three actuators with drivers add USD 1,496.70 at the listed price. Electronics, batteries, arm, tooling and paid machining are additional.",
                9,
            )
        elif title.startswith("Fixed"):
            reflinks(
                35,
                max(51, y - 24),
                [
                    ("Pi boot storage", "storage"),
                    ("GNSS ground plane", "ground"),
                    ("Qorvo system guide", "uwbguide"),
                    ("RealSense SDK", "camsoft"),
                ],
            )
        elif title.startswith("Power"):
            reflinks(
                35,
                max(51, y - 24),
                [
                    ("Orion harness part numbers", "bmskit"),
                    ("BMS enclosure", "bmscase"),
                    ("Regen sizing", "clampdoc"),
                    ("NERO source", "arm"),
                ],
            )
        else:
            para(
                34,
                y - 20,
                715,
                "<b>Additional shop items.</b> Include a pulse-rated brake-resistor mounting plate, insulation, terminal shrouds, adhesive-backed compliant stops, a keyed series harness, a separately keyed tap connector, CAN terminators, cable labels and wire protection. Fit guards over wheel pinch points where they maintain the verified clearance.",
                9.7,
            )
            reflinks(
                35,
                y - 85,
                [
                    ("Wire and connectors", "wire"),
                    ("Thermal mounting parts", "heat"),
                    ("Control switches", "logic"),
                    ("Charger", "charger"),
                ],
            )
    c.save()
    (TEMP / "pdf_layout.json").write_text(
        json.dumps(
            {
                "pages": pages,
                "lowest_content": min(y for _, y in bottoms),
                "near_footer": [(p, y) for p, y in bottoms if y < 40],
            }
        )
    )
    if min(y for _, y in bottoms) < 36:
        raise ValueError(f"Content extends into footer: {[(p, y) for p, y in bottoms if y < 36]}")
    return pages


def shopping_page():
    """Write a locally usable, linked purchase list from the same rows as the PDF."""
    sections = []
    for cat in dict.fromkeys(row[0] for row in SHOP):
        rows = []
        for group, qty, part, key, note in SHOP:
            if group != cat:
                continue
            rows.append(
                f'<tr><td>{escape(qty)}</td><td><a href="{escape(LINK[key], quote=True)}">{escape(part)}</a></td><td>{escape(note)}</td></tr>'
            )
        sections.append(
            f"<section><h2>{escape(cat)}</h2><table><thead><tr><th>Quantity</th><th>Part / supplier</th><th>Selection and fit</th></tr></thead><tbody>{''.join(rows)}</tbody></table></section>"
        )
    html = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Triangular NERO base · Purchase list</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:1080px;margin:40px auto;padding:0 22px;color:#18343c}h1{font-size:2.15em;line-height:1.12}h2{font-size:1.4em;margin:34px 0 8px}a{color:#056b6b;text-underline-offset:3px}table{border-collapse:collapse;width:100%;font-size:.93em}td,th{text-align:left;vertical-align:top;border-bottom:1px solid #c7d7d3;padding:10px 9px}th{background:#e7f0ed}td:nth-child(1){width:11%}td:nth-child(2){width:33%}p{max-width:80ch}.meta{color:#547078}@media(max-width:620px){body{margin:20px auto;padding:0 12px}td,th{padding:6px 4px}table{font-size:.82em}}@media print{h2{break-after:avoid}tr{break-inside:avoid}body{margin:0}}</style>
<header><p class="meta">NERO mobile robotics · A2 · 28 November 2026</p><h1>Triangular base purchase list</h1><p>Quantities cover one prototype. Confirm the 18–52 V driver and axle load with CubeMars. Order one drive and wheel first to check the pilot and bolt paths. The arm is already owned. The battery and ESP32 links identify the requested variants.</p><p>Use the previous <strong>USD 925–1,555 mechanical planning allowance</strong> pending an A2 machining quote, before tax and freight. The aluminum blank needs two setups. The revised order omits the two steel ballast plates. Three wheels account for USD 405. Three actuators with drivers add USD 1,496.70. Batteries, positioning, controls and other electronics are additional. <a href="Tri_Omni_design_guide.pdf">Open the drawings and build guide</a>.</p></header>"""
    (OUT / "purchase_list.html").write_text(
        html
        + "".join(sections)
        + '<p><a href="https://www.raspberrypi.com/products/sd-cards/">Pi boot storage</a> · <a href="https://www.orionbms.com/manuals/pdf/jr2_purchasing_guide.pdf">BMS accessories and harness part numbers</a> · <a href="https://www.slamtec.com/en/s2/">Optional RPLIDAR S2 for side and rear coverage</a></p></html>'
    )


def make_package():
    """Bundle the checked shop files and the minimum sources for an independent rebuild."""
    import inspect
    from zipfile import ZIP_DEFLATED, ZipFile

    sys.path.insert(0, str(ROOT))
    from UGVConcept.detailed import pose_matrix

    deliverables = [
        "Tri_Omni_A2.f3d",
        "Tri_Omni_A2.step",
        "Tri_Omni_design_guide.pdf",
        "purchase_list.html",
        "overview.png",
        "assembly.png",
        "design_checks.json",
        "NERO_reference_at_assembly_origin_mm.stl",
        "NERO_full_reach_mm.stl",
        "weight_revision.png",
        "NERO_LICENSE.txt",
        "sensor_bridge.stl",
        "UWB_upright.stl",
        "ESP_carrier.stl",
    ]
    deliverables.extend(
        f"dxf/{code}.dxf" for code in ("T01", "T01B_underside", "T02", "T03", "T04", "T05", "T06", "T08")
    )
    source_files = [
        "tri_omni/design.py",
        "tri_omni/packet.py",
        "tri_omni/TriOmniA2/TriOmniA2.py",
        "tri_omni/TriOmniA2/TriOmniA2.manifest",
        "references/tri_omni/Nexus_14125.step",
        "references/tri_omni/AK70-10_V2.step",
        "references/tri_omni/nero_collision_meshes.zip",
    ]
    source_notes = """Rebuilding the triangular NERO base

The delivered Fusion archive opens directly and includes two independently selectable arm poses. For machining, use the PDF and full-scale DXFs.

For a geometry change, work from this source directory. With Python 3.12:

    python -m pip install numpy cadquery-ocp-novtk==7.9.3.1.1 ezdxf==1.4.5 shapely==2.1.2 pillow numba reportlab
    python tri_omni/design.py
    python tri_omni/packet.py --render
    python tri_omni/packet.py

Generated parts go under results/tri_omni_A2. Intermediate images and mesh data go under tmp/triangular_A2.
The small UGVConcept/detailed.py excerpt is the original project's shared arm pose transform. The vendor archive includes the joint description, eight collision meshes and the AgileX license.
In Fusion, add the tri_omni/TriOmniA2 folder through Scripts and Add-Ins and run TriOmniA2. It imports the freshly generated STEP, inserts both arm poses, creates the two load reference points and reopens the exported Tri_Omni_A2.f3d to verify its contents. A local verification record goes under tmp/triangular_A2. Run python tri_omni/packet.py --package after verification to refresh the distribution.
"""
    temporary = TEMP / "Tri_Omni_A2_package.zip"
    with ZipFile(temporary, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for filename in deliverables:
            archive.write(OUT / filename, filename)
        for filename in source_files:
            archive.write(ROOT / filename, f"source/{filename}")
        archive.writestr(
            "source/UGVConcept/detailed.py", "from math import sin, cos\n\n" + inspect.getsource(pose_matrix)
        )
        archive.writestr("source/README.txt", source_notes)
    with ZipFile(temporary) as archive:
        failed = archive.testzip()
        if failed:
            raise ValueError(f"Damaged archive member {failed}")
    result = OUT / temporary.name
    temporary.replace(result)
    return result


if __name__ == "__main__":
    if "--render" in sys.argv:
        render_views()
    elif "--package" in sys.argv:
        print(make_package())
    else:
        print(f"{make_packet()} pages")
        shopping_page()
