"""Generate the phase-one shop and purchasing guide using the fixed chassis quote geometry."""

import json
from fractions import Fraction
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, Table, TableStyle

from fixed_chassis_packet import C10_THREADS, C10_VENDOR, OUT, WORK, final_checks
from packet import LINK
import fixed_chassis_wiring as wire

URL = dict(LINK)
URL.update(
    mts="https://www.clemson.edu/cecas/research/mts/services/",
    quote="https://www.cognitoforms.com/cecas2/machiningandtechnicalservicesquoterequestform",
    request="https://www.cognitoforms.com/cecas2/machiningandtechnicalservicesprojectrequestform",
    rates="https://www.clemson.edu/cecas/research/mts/services/rates.html",
    rapid="https://www.clemson.edu/cecas/research/mts/services/rapid-prototyping.html",
    me="https://www.clemson.edu/cecas/departments/me/research/equipment.html",
    medirectory="https://www.clemson.edu/cecas/departments/me/people/index.html",
    training="https://cecas.clemson.edu/mestudentshop/access/",
    buying="https://www.clemson.edu/procurement/how-to-buy-and-pay/physical-goods.html",
    batteries="https://www.clemson.edu/cusafety/cufd/safety/battery-safety.html",
    feet="https://www.jwwinco.com/en-us/products/3.4-Installing-Lifting-Damping-with-Leveling-Feet-Lifting-Gear-and-Rubber-Bumpers/Leveling-feet/GN-343.2-Stud-Type-Steel-Base-Leveling-Mounts-With-or-Without-Plastic-or-Rubber-Cap",
    bffuse="https://www.littelfuse.com/assetdocs/littelfuse-datasheet-142-bf1-58v?assetguid=837e42d2-ca5a-4d2e-8438-0342b74c753a",
    contactbuy="https://www.digikey.com/en/products/detail/te-connectivity-aerospace-defense-and-marine/EV200AAANA/1209930",
    # These email links open the reader's local mail app.
    mtsemail="mailto:CECASMTS@clemson.edu",
    meemail="mailto:robbiew@clemson.edu",
)
URL.update(
    superdroid="https://www.superdroidrobots.com/contacts",
    super_ship="https://www.superdroidrobots.com/Domestic-Orders-Quotes",
    robot_rfq="https://www.robotshop.com/pages/contact-us",
    wheel_alt="https://andymark.com/products/8-in-dualie-plastic-omni-wheel",
    wheel_14124="https://www.robotshop.com/products/203mm-omnidirectional-wheel-brass-bearing-rollers",
    pend_motor="https://pendulumrobotics.com/products/ak70-10",
    robot_motor="https://www.robotshop.com/products/cubemars-ak70-10-kv100-ak-series-robotic-actuator",
    pend_link="https://pendulumrobotics.com/products/r-link-v2",
    robot_link="https://www.robotshop.com/products/cubemars-r-link-v20-usb-to-serial-module-for-ak-series",
    robot_leads="https://www.robotshop.com/products/cubemars-ak-v20-motor-cables-can-wire-uart-wire-5-pcs-bag",
    robot_power="https://www.robotshop.com/products/cubemars-ak-v20-motor-power-cable-5pcs-bag",
    greer="https://www.metalsupermarkets.com/location/greenville-greer/",
    plates="https://www.onlinemetals.com/en/buy/aluminum-sheet-plate-6061-t6-t651",
    bolts="https://boltdepot.com/BrowseList?Category=Socket_screws&F_Units=Metric",
    screws="https://www.mcmaster.com/products/metric-socket-head-cap-screws/",
    board_fix="https://www.adafruit.com/product/3299",
    mc_foot="https://www.mcmaster.com/products/levels/thread-size~m12-3/",
    raf_post=C10_VENDOR,
    raf_threads=C10_THREADS,
    raf_quote="https://www.mwcomponents.com/request-quote",
    c10_lower_screw="https://boltdepot.com/Product-Details?product=4459",
    c10_upper_screw="https://boltdepot.com/Product-Details?product=16526",
    c10_washer="https://boltdepot.com/Product-Details?product=16016",
    grainger_straps="https://www.grainger.com/category/hardware/hook-loop-fasteners/hook-loop-straps",
    foam="https://www.mcmaster.com/products/neoprene-foam-sheets/",
    grainger_foam="https://www.grainger.com/product/Foam-Strip-Neoprene-EPDM-SBR-420C25",
    speed="https://www.speedzoneusa.com/product/skyrc-d200neo-ac-dc-multi-function-smart-charger/",
    fear_charger="https://fearlessrc.com/product/sk-100196-01/",
    ec5_charge="https://www.progressiverc.com/products/ec5-charge-cable",
    alt_charge="https://www.adrenalinercracing.com/products/progressive-rc-xt60-to-ec5-charge-cable",
    balance="https://www.progressiverc.com/products/balance-lead-extensions",
    alt_balance="https://rcaccessory.com/wiring-products/battery-balance-extensions/jst-xh-balance-wiring/",
    series="https://www.progressiverc.com/products/series-battery-harness",
    series_ic5="https://www.horizonhobby.com/product/series-harness-ic5-battery-with-4-wires-10-awg/SPMXCA506.html",
    evolve="https://evolveelectrics.com/products/bms-orion-jr-02",
    ecparts="https://www.electriccarpartscompany.com/Orion-Jr-2-BMS",
    te_mouser="https://www.mouser.com/en/ProductDetail/TE-Connectivity-Kilovac/EV200AAANA?qs=tpWFTnCUDEKGgTXTYtpAEg%3D%3D",
    fish_switch="https://www.fisheriessupply.com/blue-sea-systems-m-series-battery-switches/6006",
    west_switch="https://www.westmarine.com/blue-sea-systems-m-series-mini-single-circuit-on-off-battery-switch-with-removable-knob-7808835.html",
    dk_stop="https://www.digikey.com/en/products/detail/schneider-electric/XB5AS8442/17179244",
    nw_stop="https://www.newark.com/schneider-electric/xb5as8442/e-stop-sw-spst-nc-turn-to-release/dp/68X1010",
    dk_enable="https://www.digikey.com/en/products/detail/schneider-electric/XB5AA31/16614531",
    nw_enable="https://www.newark.com/schneider-electric/xb5aa31/pushbutton/dp/94B9969",
    mouser_fuses="https://www.mouser.com/en/c/circuit-protection/fuses/automotive-fuses/?current+rating=30+A&voltage+rating+dc=58+VDC",
    dk_fuses="https://www.digikey.com/en/products/filter/fuses/139",
    waytek="https://www.waytekwire.com/catalog/wire-and-cable/automotive-cross-link-wire",
    wire_copper="https://www.digikey.com/en/products/filter/single-conductor-cables-hook-up-wire/474",
    mouser_res="https://www.mouser.com/en/c/passive-components/resistors/chassis-mount-resistors/?features=Aluminum+Housed+Resistors",
    relay="https://www.digikey.com/en/products/filter/automotive-relays/962",
    dist="https://www.fisheriessupply.com/marine-electrical-supplies/wiring/blue-sea-systems",
    mean_mouser="https://www.mouser.com/en/ProductDetail/MEAN-WELL/SD-200B-24?qs=%252B6mEGs9UJHwLUsw5uk6rfw%3D%3D",
    aux_robot="https://www.robotshop.com/products/12v-45a-step-down-voltage-regulator-d36v50f12",
    pi_rfq="https://www.pishop.us/for-commercial-customers/",
    usb5a="https://www.adafruit.com/product/4199",
    usb5a_mouser="https://www.mouser.com/en/ProductDetail/Adafruit/4199?qs=PzGy0jfpSMsExGLAUH2kYA%3D%3D",
    bench_pi="https://www.adafruit.com/product/5814",
    spreader="https://shop.odriverobotics.com/products/heat-spreader-plate-for-odrive-s1",
    clamp_rfq="https://www.mouser.com/en/manufacturer/odrive-robotics/",
    pi_us="https://www.pishop.us/product/raspberry-pi-5-8gb/",
    pi_ada="https://www.adafruit.com/product/5813",
    cool_us="https://www.pishop.us/product/raspberry-pi-active-cooler/",
    cool_ada="https://www.adafruit.com/product/5815",
    sd_us="https://www.pishop.us/product/raspberry-pi-sd-card-64gb/",
    sd_ada="https://www.adafruit.com/product/6011",
    esp_mouser="https://www.mouser.com/en/ProductDetail/Espressif-Systems/ESP32-S3-DevKitC-1U-N16R8?qs=LnCj936TGbWl7g3zW1NUIA%3D%3D",
    can_dk="https://www.digikey.com/en/products/detail/adafruit-industries-llc/5708/18716420",
    can_term="https://www.digikey.com/en/products/detail/yageo/CFR-25JB-52-120R/389",
    imu_dk="https://www.digikey.com/en/products/detail/adafruit-industries-llc/4754/13426653",
    cam_dk="https://www.digikey.com/en/products/detail/realsense/82635AWGDVKPRQ/9926002",
    realstore="https://store.realsenseai.com/buy-intel-realsense-depth-camera-d435.html",
    camera_usb="https://www.mouser.com/en/ProductDetail/StarTech/USB31AC50CM?qs=PBDs2xEllI%2FBgY6FAknpGg%3D%3D",
    camera_usb_zones="https://www.zones.com/site/product/index.html?id=105444848&page_name=product_tech_spec",
    camera_screw="https://www.bhphotovideo.com/c/product/1509864-REG/niceyrig_219_1_4_20_stainless_steel_tripod.html",
    screw_quarter="https://www.mcmaster.com/products/screws/thread-size~1-4-20",
    rtk_mouser="https://www.mouser.com/en/ProductDetail/SparkFun/KIT-18292?qs=rQFj71Wb1eXchP6ix6sWeQ%3D%3D",
    uwb_dk="https://www.digikey.com/en/products/detail/decawave-limited/DWM1001-DEV/1479-1005-ND/7394533",
    uwb_mouser="https://www.mouser.com/en/c/?series=DWM1001",
    anchor_usb="https://www.adafruit.com/product/1995",
    anchor_pi="https://www.pishop.us/product/micro-usb-power-supply-5-1v-2-5a-ul-listed/",
    brackets="https://www.mcmaster.com/products/adjustable-mounts/",
    load_buttons="https://www.futek.com/store/load-cells/load-button",
    open_motor="https://openelab.com/products/cubemars-ak70-10-kv100-high?country=US&currency=USD&variant=56268032639300",
    robot_delivery="https://www.robotshop.com/pages/robotshop-marketplace-manual-vendor-account-set-up",
    geek_pd="https://geekworm.com/products/rpi5-5v5a-pd",
    geek_ship="https://geekworm.com/policies/shipping-policy",
    amazon_global="https://digprjsurvey.amazon.com/csad/help/node/G9UHGT37MYD2EJPL",
    dk_shipping="https://www.digikey.com/en/help-support/dk-marketplace/marketplace-shipping-options",
    half_plate="https://www.onlinemetals.com/en/buy/aluminum/0-5-aluminum-plate-6061-t651-domestic/pid/24273",
    inch="https://www.nist.gov/pml/owm/si-units-length",
    dxf_units="https://help.autodesk.com/cloudhelp/2026/ENU/AutoCAD-LT/files/GUID-A58A87BB-482B-4042-A00A-EEF55A2B4FD8.htm",
)
URL.update(
    unc_screws="https://www.mcmaster.com/products/socket-head-cap-screws/",
    inch_flat="https://boltdepot.com/Product-Details?product=15591",
    metric_flat="https://accu-components.com/us/countersunk-socket-head-screws/472029-SSK-M4-8-10-9",
    imu_pcb="https://github.com/adafruit/Adafruit-BNO08x-PCB",
    rtk_dims="https://cdn.sparkfun.com/assets/6/0/c/0/d/SparkFun-GPS-RTK-SMA-ZED-F9P_Board_Dimensions.png",
    antenna_plate="https://www.sparkfun.com/gps-antenna-ground-plate.html",
    aux_dims="https://www.pololu.com/file/0J1732/d36v50fx-step-down-voltage-regulator-dimensions.pdf",
    te_coil="https://www.te.com/en/product-1618002-7.html",
    stop_drawing="https://assets.alliedelec.com/v1584638350/Datasheets/d0e80274bddb105d76afb7ed6c53bae6.pdf",
    nexus_spacer="https://www.nexusrobot.com/product/10mm-new-aluminum-spacer-hub-with-key-18034.html",
    unc_bolts="https://boltdepot.com/Socket_cap_Alloy_steel_black_oxide_finish",
    drills="https://guhring.com/media/support/Decimal-Equivalents-drill-sizes-and-popular-tap-drill-sizes.pdf",
    ground_stock="https://www.onlinemetals.com/en/buy/aluminum/0-5-aluminum-6061-t651-precision-ground-blanks/pid/mp-00000212",
    petg_spec="https://store.bblcdn.com/s6/default/20423d7f839c4a66b9712508549c68b4/Bambu_PETG_HF_TDS.pdf",
    p1s_spec="https://cdn1.bambulab.com/documentation/quick-start-59b0cefdc0fc4/P1S/English%20version-Quick%20Start%20Guide%20for%20P1S.pdf#page=13",
    petg_matter="https://www.matterhackers.com/store/l/bambu-lab-petg-hf-filament-175mm-1kg/sk/MJ4HMHGD",
    petg_3du="https://shop3duniverse.com/products/bambu-lab-petg-hf-1-75mm-1kg?variant=49606078562624",
    orion_install="https://www.orionbms.com/manuals/pdf/jr2_wiring_manual.pdf#page=9",
)
URL.update(
    saddle="https://www.digikey.com/en/products/detail/panduit-corp/TM2S8-C0/2671108",
    saddle_alt="https://www.mouser.com/en/ProductDetail/Panduit/TM2S8-C0",
    bushing="https://www.mouser.com/en/ProductDetail/Heyco/3108?qs=sGAEpiMZZMv0DJfhVcWlK3JApMR62yQX1K%252BfBfUxpDY%2Fen0i%2FI55WQ%3D%3D",
    bushing_alt="https://us.rs-online.com/product/heyco/3108/72139849/",
    heyco="https://www.heyco.com/products/bushings-grommets-heycaps-plugs/tubing-caps-and-plugs/heyco-thick-panel-snap-bushings/",
    saddle_screw="https://boltdepot.com/Product-Details?product=16810",
    ties="https://www.digikey.com/en/products/detail/panduit-corp/PLT2S-C0/280063",
    sleeve_s="https://www.digikey.com/en/products/detail/techflex/F6N0-38BK25/6012585",
    sleeve_p="https://www.digikey.com/en/products/detail/techflex/F6N0-50BK25/6012586",
    sleeves="https://cdn.techflex.com/assets/pdfs/specification-sheets/f6n.pdf",
    wire_labels="https://www.digikey.com/en/products/detail/panduit-corp/PSWM-750Y/4578000",
    can_network="https://www.ti.com/lit/an/slla270/slla270.pdf",
)
# Merchandise, USD. Electrical budget already includes harness installation materials.
WIRE_CART = [
    ("Panduit TM2S8-C0 saddles", "22 fitted · buy 25", 17.86, "saddle", "DigiKey", "saddle_alt", "Mouser"),
    ("Heyco 3108 thick-panel snap bushings", "3 fitted · buy 4", .72, "bushing", "Mouser", "bushing_alt", "RS"),
    ("#8-32 × 3/8 in 316 SS pan heads, #16810", "22 fitted · buy 25", 4.50, "saddle_screw", "Bolt Depot", None, None),
    ("Panduit PLT2S-C0 weather-resistant ties", "one per saddle · buy 50", 16.21, "ties", "DigiKey", None, None),
    ("Techflex F6N0.38BK25 split wrap, 3/8 in", "buy 1 × 25 ft · signal", 25.22, "sleeve_s", "DigiKey", "sleeves", "data"),
    ("Techflex F6N0.50BK25 split wrap, 1/2 in", "buy 1 × 25 ft · power", 25.91, "sleeve_p", "DigiKey", "sleeves", "data"),
    ("Panduit PSWM-750Y wire-marker cards", "buy 4 cards · both ends", 15.16, "wire_labels", "DigiKey", None, None),
]
WIRE_TOTAL = round(sum(row[2] for row in WIRE_CART), 2)
PAGES = 29
CAMERA_WORK = WORK.parent / "fixed_chassis_q2b_camera"
CAMERA_KIT = (130.93, 175.93)
URL.update(
    cam_servo="https://robotis.us/products/dynamixel-xl330-m288-t",
    cam_manual="https://emanual.robotis.com/docs/en/dxl/x/xl330-m288/",
    cam_frame_drawing="https://en.robotis.com/service/download.php?no=1986",
    cam_reg="https://www.pololu.com/product/2851",
    cam_reg_alt="https://www.pololu.com/product/2851/distributors",
    cam_buf="https://www.digikey.com/en/products/detail/texas-instruments/SN74LVC1G125DBVR/385720",
    cam_buf_doc="https://www.ti.com/product/SN74LVC1G125",
    cam_pcb="https://www.adafruit.com/product/1230",
    cam_cable="https://www.newark.com/l-com/u3a00075-1m/usb-cbl-a-plug-90-c-plug-1m/dp/78AH1157",
    cam_cable_alt="https://us.rs-online.com/product/l-com/u3a00075-1m/72041244/",
    d435_dims="https://www.realsenseai.com/wp-content/uploads/2026/03/RealSense-D400-Series-Datasheet-Mar-2026.pdf#page=139",
    d435_fov="https://www.realsenseai.com/products/stereo-depth-camera-d435/",
)
W, H = letter
M = 42
BODY = W - 2 * M
INK = "#193331"
MUTED = "#496264"
TEAL = "#00665f"
PALE = "#eaf3f0"
BG = "#f5f7f5"
LINE = "#c7d8d3"
AMBER = "#92502a"
HOLD = "#fbf1e8"
FONTS = Path("/System/Library/Fonts/Supplemental")
for key, file in (("Body", "Arial.ttf"), ("Head", "Arial Bold.ttf"), ("Italic", "Arial Italic.ttf")):
    pdfmetrics.registerFont(TTFont(key, str(FONTS / file)))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="Head", italic="Italic", boldItalic="Head")


def a(key, label):
    url = URL.get(key, key)
    return f'<a href="{escape(url, quote=True)}" color="{TEAL}"><u>{escape(label)}</u></a>'


def pg(n, label):
    return a(f"#page{n}", label)


def ranked(*options):
    """Print the preferred sale or quote route first and number each alternative."""
    return " &nbsp;·&nbsp; ".join(
        a(key, f"{i}. {seller}") for i, (key, seller) in enumerate(options, start=1)
    )


def C(hexcode):
    return colors.HexColor(hexcode)


class Guide:
    def __init__(self):
        self.c = Canvas(str(CAMERA_WORK / "guide_pages.pdf"), pagesize=letter, pageCompression=1)
        self.c.setTitle("Q2B inch-designed fixed-arm chassis | Clemson shop and build guide")
        self.c.setAuthor("Greenhouse mobile manipulation project")
        self.n = 0
        self.y = 0
        self.heights = {}

    def label(self, x, top, txt, size=9, font="Body", color=INK, align="left"):
        self.c.setFillColor(C(color))
        self.c.setFont(font, size)
        method = {
            "left": self.c.drawString,
            "right": self.c.drawRightString,
            "center": self.c.drawCentredString,
        }[align]
        method(x, H - top - size, str(txt))

    def box(self, x, top, w, h, fill, stroke=None):
        self.c.setFillColor(C(fill))
        if stroke:
            self.c.setStrokeColor(C(stroke))
        self.c.rect(x, H - top - h, w, h, fill=1, stroke=bool(stroke))

    def line(self, x, y, xx, yy, color=LINE, width=0.7):
        self.c.setStrokeColor(C(color))
        self.c.setLineWidth(width)
        self.c.line(x, H - y, xx, H - yy)

    def section(self, section, title, sub):
        if self.n:
            self.finish_page()
            self.c.showPage()
        self.n += 1
        self.c.bookmarkPage(f"page{self.n}")
        self.c.addOutlineEntry(title, f"page{self.n}", 0)
        self.label(M, 25, "NERO   /   FIXED-ARM CHASSIS", 8, "Head", TEAL)
        self.label(W - M, 25, section.upper(), 8, "Head", MUTED, "right")
        self.line(M, 42, W - M, 42)
        self.label(M, 56, title, 24, "Head")
        self.y = self.par(sub, top=90, size=10.4, lead=14.4, color=MUTED) + 15

    def finish_page(self):
        if self.y > 739:
            raise ValueError(f"page {self.n} ends at {self.y:.1f}")
        self.heights[self.n] = round(self.y, 1)
        self.line(M, 751, W - M, 751)
        self.label(
            M,
            760,
            "Greenhouse mobile manipulation   /   Q2B   /   Modular camera   /   4 December 2026",
            8,
            color=MUTED,
        )
        self.label(W - M, 760, f"{self.n} / {PAGES}", 8.5, "Head", TEAL, "right")

    @staticmethod
    def para_obj(value, size=10, lead=14, font="Body", color=INK, align=TA_LEFT):
        return Paragraph(
            value,
            ParagraphStyle(
                "body",
                fontName=font,
                fontSize=size,
                leading=lead,
                textColor=C(color),
                alignment=align,
                spaceBefore=0,
                spaceAfter=0,
                splitLongWords=False,
            ),
        )

    def par(self, txt, x=M, top=None, w=BODY, size=10.4, lead=15, color=INK):
        own = top is None
        if own:
            top = self.y
        p = self.para_obj(txt, size, lead, color=color)
        _, height = p.wrap(w, 2000)
        p.drawOn(self.c, x, H - top - height)
        end = top + height
        if own:
            self.y = end + 8
        return end

    def h(self, title):
        self.label(M, self.y, title, 13.8, "Head", TEAL)
        self.y += 23

    def step(self, title, txt):
        self.h(title)
        self.par(txt)

    def note(self, title, txt, hold=False):
        col = AMBER if hold else TEAL
        p = self.para_obj(txt, 10, 14, color=INK)
        _, hh = p.wrap(BODY - 25, 900)
        self.box(M, self.y, BODY, hh + 36, HOLD if hold else PALE)
        self.box(M, self.y, 3, hh + 36, col)
        self.label(M + 12, self.y + 7, title, 10.7, "Head", col)
        p.drawOn(self.c, M + 12, H - self.y - 27 - hh)
        self.y += hh + 46

    def table(self, heads, rows, widths, size=9.4, pad=5):
        if abs(sum(widths) - BODY) > 0.1:
            raise ValueError(widths)
        data = [[self.para_obj(v, 8.15, 10, "Head", TEAL) for v in heads]]
        data += [[self.para_obj(str(v), size, size * 1.30) for v in row] for row in rows]
        table = Table(data, colWidths=widths, hAlign="LEFT")
        table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("BACKGROUND", (0, 0), (-1, 0), C(PALE)),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, C(BG)]),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), pad),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), pad),
                    ("LINEBELOW", (0, -1), (-1, -1), 0.6, C(LINE)),
                ]
            )
        )
        _, hh = table.wrap(BODY, 2000)
        table.drawOn(self.c, M, H - self.y - hh)
        self.y += hh + 12

    def img(self, file, x, top, w, h):
        self.c.drawImage(str(file), x, H - top - h, w, h, preserveAspectRatio=True, anchor="c", mask="auto")

    def save(self):
        self.finish_page()
        self.c.save()
        assert len(self.heights) == PAGES
        print(f"Page body bottoms / {H:.0f} pt: {self.heights}")


def inch_fraction(value):
    """Display the intended binary-inch design value; reject accidental rounding."""
    frac = Fraction(float(value)).limit_denominator(64)
    if abs(float(frac) - value) > 0.000001:
        raise ValueError(f"Non-fractional structural size: {value}")
    whole, rem = divmod(frac.numerator, frac.denominator)
    if not rem:
        return str(whole)
    return (str(whole) + " " if whole else "") + f"{rem}/{frac.denominator}"


def overview(p):
    check = json.loads((WORK / "cad_checks.json").read_text())
    x, y, _ = check["chassis_envelope_mm"]
    p.section(
        "Build sequence",
        "Build the chassis first",
        "A Clemson shop and purchasing guide for one triangular, three-wheel greenhouse robot.",
    )
    p.par(
        f"<b>Q2B inch design.</b> Build the mobile chassis around your NERO and two owned Zeee packs. The 23 1/2 × 27 1/4 in deck carries three removable trays and a fixed pedestal. With the feet fitted, the modeled base spans {x / 25.4:.1f} × {y / 25.4:.1f} in ({x:.0f} × {y:.0f} mm) along the drawing axes. Install the arm after testing the base."
    )
    top = p.y + 2
    p.box(M, top, BODY, 166, BG)
    p.img(WORK / "base.png", M + 3, top + 3, 310, 146)
    p.img(WORK / "fixed_arm.png", M + 315, top + 3, 206, 146)
    p.label(M + 14, top + 148, "Chassis and fixed arm plate", 8.4, "Head", MUTED)
    p.label(M + 330, top + 148, "NERO installed on short pillars", 8.4, "Head", MUTED)
    p.y = top + 180
    p.note(
        "Start here",
        "Request one exact Nexus 14125 from domestic stock or delivered with seller-managed import clearance. Get a separate Clemson machining quote. Confirm the motor driver and bearing loads, then prove the first drive station before buying the other two.",
    )
    p.table(
        ["BUILD ORDER", "WHAT YOU DO", "GUIDE"],
        [
            (
                "1  Scope the shop job",
                "Confirm funding, machine travel and who buys stock. Submit the estimate request.",
                pg(2, "2–3"),
            ),
            (
                "2  Buy the first station",
                "Start with the first-ranked seller. Confirm part numbers, delivery terms and physical fit.",
                pg(4, "4–6"),
            ),
            (
                "3  Machine and print",
                "Prove one drive cartridge, then cut the deck and duplicate the other two stations.",
                pg(7, "7–9") + ", " + pg(15, "15–18") + ", " + pg(22, "22"),
            ),
            (
                "4  Assemble and test",
                "Roll the chassis first. Bring up power and controls, then install the fixed arm.",
                pg(10, "10–12") + ", " + pg(19, "19–21") + ", " + pg(23, "23"),
            ),
            (
                "5  Track the budget",
                "Special orders, accessories and the remaining cash budget after owner-supplied parts.",
                pg(13, "13–14") + ", " + pg(24, "24–29"),
            ),
        ],
        [127, 345, 56],
        size=9.4,
        pad=4.5,
    )
    p.par(
        "<b>Shop files.</b> Folder 02 has 15 CNC part references. Buy twelve RAF 1920-832-AL posts. Folder 10 contains the wiring overlay. For the D435 choose the direct bridge or the powered pan–tilt kit in folder 11. Pages 26–28 show the camera swap, shopping list and operating limits.",
        size=9.3,
        lead=13.1,
    )


def clemson(p):
    p.section(
        "Campus contacts",
        "Where to ask at Clemson",
        "Use the research machine shop for a quote. Ask the student shop about supervised work you want to do yourself.",
    )
    p.h("1  Request a quote from Machining and Technical Services")
    p.par(
        f"<b>B-1 Freeman Hall, Clemson campus</b>  ·  864-656-5546  ·  {a('mtsemail', 'CECASMTS@clemson.edu')}<br/>Open {a('quote', 'MTS Project Quote')}, identify yourself as an internal research user and attach the shop ZIP or offer a Clemson shared-folder link if the form limits uploads. Ask for a design consultation, separate lot prices, stock sourcing, lead time and machine travel. The {a('request', 'MTS Request Services')} form is the route when you are ready to start an agreed job. Both forms appear on the {a('mts', 'official services page')}."
    )
    p.note(
        "How to budget shop time",
        f"Clemson lists <b>$60/hour</b> for internal design, machining and fabrication. For example, 10 billed hours add $600 before stock or other charges. Hours for this chassis are unquoted. Ask whether programming, setup, first-piece inspection and material are included. {a('rates', 'Published internal rates')}",
    )
    p.h("2  Choose the department or student-shop route if appropriate")
    p.table(
        ["ROUTE", "CONTACT AND WHAT TO ASK"],
        [
            (
                "ME departmental technicians",
                "<b>G09 Fluor Daniel Engineering Innovation Building.</b> Clemson asks for a written request. "
                + a("meemail", "Robbie Wilbanks, robbiew@clemson.edu")
                + " · 864-656-4435. Ask about milling the deck and turning the wheel pilots. "
                + a("me", "Shop information")
                + " · "
                + a("medirectory", "ME staff directory"),
            ),
            (
                "ME Student Shop",
                "<b>Cook Engineering Laboratory, basement.</b> Ask staff which mill, lathe and saw you may use, how to complete the relevant training, and whether the deck fits. The student route is especially practical for spacers and a first flange. "
                + a("training", "Student shop access and machine training"),
            ),
            (
                "3D printing",
                "Use your P1S for the prints on pages 4, 22 and 26. For a campus quote or material advice, ask the MTS Rapid Prototyping Shop in Freeman Hall. "
                + a("rapid", "Clemson rapid prototyping"),
            ),
        ],
        [134, 394],
    )
    p.h("3  Arrange the university purchase")
    p.par(
        f"Give your advisor or lab manager the seller links, quantities, funding source and delivery location. Your NERO and both battery packs are owner-supplied. Ask the buyer about the Amazon ESP32 offer, Workday requisition and seller-cleared deliveries to Clemson. Agree who buys the aluminium before placing an order. {a('buying', 'Clemson purchasing guidance')}"
    )
    p.par(
        f"Use the message on {pg(3, 'page 3')} for either machine shop. Request the quote first. Award the work after scope, cost and pilot dimensions are agreed.",
        size=9.5,
        lead=13,
        color=MUTED,
    )


def request_page(p):
    p.section(
        "Shop handoff",
        "Request for a staged machining quote",
        "Copy the message into the MTS Project Quote form or send it to your departmental technician.",
    )
    p.par(
        "<b>Subject</b>  ·  Internal quote request for a triangular mobile robot chassis and one drive pilot"
    )
    p.par("Hello Clemson Machining Team,")
    p.par(
        "I am building a three-wheel greenhouse research robot for [lab / advisor]. We own the NERO arm and both battery packs. Please quote the fixed chassis with its future lift mounting holes. Q2B is designed in inches. The assembly STEP, part STEPs and primary flat DXFs declare inches. Matching metric DXFs are included."
    )
    p.par(
        "<b>Lot A — first drive station.</b> Please quote one C04 hanger, the undrilled C05 blank in folder 07 and two C06 ribs. The complete C05 in folder 02 is a fit reference. Please hold final cuts for a fit appointment with our wheel and actuator, the hub maker’s attachment method and CubeMars’ bearing-load review."
    )
    p.par(
        "<b>Lot B — balance of one chassis.</b> Quote the deck, fixed pedestal including four C03 pillars, C08 power tray, battery sled and keepers, remaining drive parts and parking hardware. We supply twelve finished RAF 1920-832-AL posts for C10 and print C07/C09. Exclude C10 stock and labor. Count Lot A toward the quantities. Itemize C15/C16 and the custom spacers."
    )
    p.par(
        "The finished deck is 23 1/2 × 27 1/4 × 1/2 in (596.9 × 692.15 × 12.7 mm). Cut six underside pockets, twelve C10 seats, 22 #8-32 harness taps and three Ø1 in bushing holes (pages 8 and 24). Can you fixture a 25 × 29 in blank? Quote nominal 1/2 in plate meeting flatness and thickness, or thicker stock to face. Please propose datums and tolerances."
    )
    p.par(
        "Please itemize material, CAM/setup, milling, turning, deburring, inspection and outsourced work. For purchased parts, include the exact part number and a price from U.S. stock or delivered to Clemson with the seller handling import clearance and duties. I can bring the sample wheel, motor, arm drawing and our packs. Target date [date]. Contact [name / phone / Clemson email].<br/>Thank you, [name]"
    )
    p.note(
        "Attach to the quote request",
        "Use Q2B throughout. Enclosed are the Q2B register, setup sheets, stock list, dimensioned plan and joint schedule. Release machining against signed drawings with dated fit measurements, thread depths and approved tolerances.",
    )
    p.par(
        "<b>Requested deliverables from the shop</b>  ·  A drawing revision with datum and thread callouts, identified parts by C-number, a first-article inspection record for C04/C05, and the two-lot quote. Keep the supplier drawings and the measured wheel and motor revision with the job.",
        size=9.7,
        lead=14,
    )
    p.par(
        a("quote", "Open Clemson MTS Project Quote")
        + "   ·   "
        + a("mts", "MTS service desk and submission options"),
        size=9.4,
        color=MUTED,
    )


def mechanics(p):
    p.section(
        "Purchasing  /  mechanical",
        "Buy one drive station first",
        "Supplier 1 is the preferred route. A quote request means the exact item still needs written sourcing confirmation.",
    )
    p.table(
        ["ITEM AND BUILD QUANTITY", "PREFERRED SOURCE FIRST / DELIVERY TO CLEMSON"],
        [
            (
                "3 × Nexus 14125 wheels",
                "203 × 39 mm, double aluminium, ball-bearing rollers. Exact SKU needs a quote from U.S. stock or with seller-managed import. Request one sample. "
                + ranked(
                    ("robot_rfq", "RobotShop U.S. · special order"),
                    ("superdroid", "SuperDroid Robots, NC · request quote"),
                    ("wheel", "Nexus · request duty-paid delivery"),
                )
                + ". See "
                + pg(13, "wheel sourcing and alternatives")
                + ".",
            ),
            (
                "3 × CubeMars AK70-10 KV100",
                "Specify the 18–52 V AK-DRV-V2.1 with encoder. Confirm leads and allowable bearing loads. "
                + ranked(
                    ("pend_motor", "Pendulum · LA stock, select With Driver"),
                    ("robot_motor", "RobotShop · RB-Cbe-68, U.S. tariffs included"),
                    ("open_motor", "OpenELAB · duty-inclusive, check stock"),
                ),
            ),
            (
                "1 × R-LINK V2.0 + drive leads",
                "Order the V2 USB adapter and three sets of power and CAN/UART leads matched to the received motor revision. "
                + ranked(("pend_link", "Pendulum Robotics"), ("robot_link", "RobotShop U.S."))
                + ". Lead links on "
                + pg(14, "page 14")
                + ".",
            ),
            (
                "1 lot × aluminium",
                "Stock for deck, arm plate, motor hangers, flanges, ribs and parking brackets. Obtain the shop-approved blank sizes before paying for cutting. "
                + ranked(
                    ("greer", "Metal Supermarkets Greenville/Greer · local pickup"),
                    ("plates", "OnlineMetals · cut-to-size 6061"),
                )
                + ".",
            ),
            (
                "12 × C10 cassette standoffs",
                a("raf_post", "RAF 1920-832-AL")
                + " · "
                + a("raf_quote", "request a 12-piece quote")
                + ". Round plain aluminum, Ø1/2 × 3 3/4 in, #8-32 female both ends. Four per tray. Confirm alloy, lead time and delivered price.",
            ),
            (
                "1 lot × UNC and metric hardware",
                "Order both 82° flat-head and socket-head 1/4-20 screws, #8-32 and #10-24 screws. Page 10 gives joint counts and retained metric components. "
                + ranked(("unc_screws", "McMaster-Carr · UNC"), ("unc_bolts", "Bolt Depot · UNC"))
                + ". For OEM metric, use "
                + a("screws", "McMaster-Carr")
                + ". Source standoffs from "
                + ranked(("standoffs", "McMaster-Carr"), ("board_fix", "Adafruit · M2.5 set"))
                + ".",
            ),
            (
                "3 × M12 parking feet",
                "JW Winco 12N100M83/RB, type KR, has a non-skid rubber cap, Ø50 mm pad and 100 mm stud. Check pitch, pad grip, load rating and stowed fit. Recheck those dimensions for any alternate. "
                + ranked(
                    ("feet", "JW Winco U.S. · select KR"), ("mc_foot", "McMaster-Carr · M12 alternatives")
                ),
            ),
            (
                "2 pads + 4 battery straps",
                "Fit two 20 mm straps per pack and compliant end stops. Order straps from "
                + ranked(("strap", "McMaster-Carr"), ("grainger_straps", "Grainger"))
                + ". Source 3 mm closed-cell pads from "
                + ranked(("foam", "McMaster-Carr"), ("grainger_foam", "Grainger · foam strip"))
                + ".",
            ),
        ],
        [143, 385],
        size=9.8,
        pad=5.1,
    )
    p.h("Print the trays and the selected camera mount")
    p.par(
        "Use unfilled Bambu PETG HF for C07, C09 and the mounts. Print one sensor bridge for GNSS and one each of the short UWB bridge, ESP carrier and UWB upright. Add one direct camera bridge or three pan–tilt prints (page 26). STLs use mm. "
        + ranked(("petg_3du", "3D Universe · PETG HF"), ("petg_matter", "MatterHackers · PETG HF"))
        + ". "
        + pg(22, "P1S setup and inspection")
        + "."
    )
    p.h("Stock and first-article appointment")
    p.par(
        "Ask Clemson to approve a 25 × 29 × 1/2 in blank for the deck and a 7 1/2 × 7 1/2 × 1/2 in blank for the arm plate (oversize thickness if facing). Bring the actual wheel, motor, leads and drawings to the first fit appointment. "
        + pg(7, "Finished inch dimensions and metric references")
        + " · "
        + pg(15, "U.S. stock sizes and printing material"),
        size=9.8,
        lead=13.8,
    )


def power_cart(p):
    p.section(
        "Purchasing  /  electrical",
        "Buy the power and protection parts",
        "Match each ordered connector and controller to the lab-reviewed one-line diagram on page 11.",
    )
    p.table(
        ["QUANTITY AND ITEM", "SPECIFICATION AND RANKED SOURCES"],
        [
            (
                "2 Zeee packs · owned",
                "<b>Buy 0 · $0.</b> Use your 4S, 10 Ah, 14.8 V softcase EC5 packs. Check the actual pack, leads and strain-relief length in the sled. Nominal body 169 × 48 × 42 mm (6.65 × 1.89 × 1.65 in). "
                + a("packs", "ASIN B0B58BRGL8 · identity reference")
                + ".",
            ),
            (
                "1 dual charger",
                "SkyRC D200neo with U.S. AC cord, two independent 4S balance channels. "
                + ranked(("speed", "Speedzone · $129.95"), ("fear_charger", "Fearless RC, NY · $129.99"))
                + ". Get two XT60-to-EC5 leads and two 4S balance extensions on "
                + pg(14, "page 14")
                + ".",
            ),
            (
                "1 Orion Jr 2 BMS kit",
                "Specify J2BMS16C with CAN, metal enclosure with mounting ears, CS134200 Hall sensor and lead, cell taps, main I/O, two thermistors and a setup cable. "
                + ranked(
                    ("evolve", "EVolve Electrics · select 200 A and setup option"),
                    ("ecparts", "Electric Car Parts Co. · configured quote"),
                )
                + ". "
                + a("bmskit", "Orion parts guide")
                + ".",
            ),
            (
                "2 EV200 contactors + 1 battery switch",
                "K0 and K1 use EV200AAANA, 9–36 V coil. "
                + ranked(("te_mouser", "Mouser"), ("contactbuy", "DigiKey"))
                + ". For the Blue Sea 6006 service isolator, use "
                + ranked(("fish_switch", "Fisheries Supply"), ("west_switch", "West Marine"))
                + ".",
            ),
            (
                "1 stop + 1 enable",
                "Order the Schneider XB5AS8442 latching NC stop from "
                + ranked(("dk_stop", "DigiKey"), ("nw_stop", "Newark"))
                + ". For its XB5AA31 momentary NO enable, use "
                + ranked(("dk_enable", "DigiKey"), ("nw_enable", "Newark"))
                + ". Choose the interposing relay from the approved circuit.",
            ),
            (
                "1 main fuse + branches",
                "Buy covered DC-rated holders, matched fuses and spares after cable sizing and interrupt-rating review. A 58 V BF1 is a main-fuse candidate. "
                + ranked(
                    ("mouser_fuses", "Mouser · 58 V candidates"), ("dk_fuses", "DigiKey · select DC rating")
                )
                + ". "
                + a("bffuse", "BF1 ratings")
                + ".",
            ),
            (
                "1 set / precharge + loom",
                "K0 and K1 each need a fused precharge path. Select pulse-rated resistors from measured capacitance. "
                + ranked(("pre", "DigiKey"), ("mouser_res", "Mouser"))
                + ". Wire, covers and connectors on "
                + pg(14, "page 14")
                + ".",
            ),
            (
                "1 arm + 2 logic converters",
                "Source the 24 V MEAN WELL SD-200B-24 from "
                + ranked(("armdc", "DigiKey"), ("mean_mouser", "Mouser"))
                + ". For the 12 V Pololu D36V50F12 #4095, use "
                + ranked(("aux", "Pololu"), ("aux_robot", "RobotShop U.S."))
                + ". For the Pi USB-C PD stage see "
                + ranked(
                    ("geek_pd", "Geekworm · terminal version, conditional"), ("pi_rfq", "PiShop U.S. · quote")
                )
                + " and the delivery terms on "
                + pg(13, "page 13")
                + ".",
            ),
            (
                "1 braking assembly",
                "PWR-CLMP1-ST screw-terminal clamp includes its 2 Ω / 50 W resistor. "
                + ranked(
                    ("clamp", "ODrive Robotics U.S. · exact kit"),
                    ("clamp_rfq", "Mouser · distributor inquiry"),
                )
                + ". Order the "
                + a("spreader", "optional heat spreader")
                + " or machine a suitable mount. "
                + a("clampdoc", "Clamp ratings")
                + ".",
            ),
        ],
        [138, 390],
        size=10.1,
        pad=5.5,
    )
    p.par(
        "Ask the lab electronics lead to review the connector pinout, fuse coordination, precharge and disconnect order. Verify the pair is physically disconnected from the robot and from each other before charging each pack on its own 4S channel. "
        + a("batteries", "Clemson battery guidance")
        + ".",
        size=9.5,
        lead=13.4,
    )


def instruments(p):
    p.section(
        "Purchasing  /  controls",
        "Buy the controller and sensing modules",
        "Order the drives and stop circuit first. The depth camera, RTK receiver and indoor network can follow driving tests.",
    )
    p.table(
        ["QUANTITY AND DEVICE", "ORDER DETAILS AND RANKED SOURCES"],
        [
            (
                "1 Raspberry Pi 5, 8 GB",
                "SC1112. Add active cooling, a 64 GB or larger A2 microSD and M2.5 standoffs. "
                + ranked(("pi_us", "PiShop U.S. · board"), ("pi_ada", "Adafruit · board"))
                + ". Exact cooler and storage links on "
                + pg(14, "page 14")
                + ".",
            ),
            (
                "1 ESP32-S3 N16R8",
                "Keep the exact external-antenna board where possible. "
                + ranked(
                    ("esp", "Amazon · requested ASIN B0GVSD9LJB"),
                    ("pi_rfq", "PiShop U.S. · exact-board quote"),
                    ("esp_mouser", "Mouser · Espressif fit-check alternative"),
                )
                + ". Select a domestic Amazon offer or one with seller-managed import. Check the carrier and pin mapping before substituting. See "
                + pg(13, "page 13")
                + ".",
            ),
            (
                "1 CAN transceiver",
                "Adafruit CAN Pal #5708 for the ESP32 TWAI. A linear bus needs two 120 Ω end terminators in total, including installed ones. "
                + ranked(("can", "Adafruit"), ("can_dk", "DigiKey"))
                + ". "
                + a("twai", "Controller documentation")
                + ".",
            ),
            (
                "1 chassis IMU",
                "Adafruit BNO085 #4754. Mount rigidly near the body centre, mark the axes and use 3.3 V-compatible SPI. "
                + ranked(("imu", "Adafruit"), ("imu_dk", "DigiKey"))
                + ".",
            ),
            (
                "1 RealSense D435",
                "D435 single camera, 961448 / 82635AWGDVKPRQ. "
                + ranked(
                    ("cam_dk", "DigiKey · $411.05, listed stock"),
                    ("realstore", "RealSense · $375, posted 6–8 weeks"),
                )
                + ". For a direct camera, include a short USB 3 lead and a length-checked ¼-20 screw. The powered mount uses the parts on page 27. "
                + a("camsoft", "SDK")
                + ".",
            ),
            (
                "1 outdoor RTK kit",
                "SparkFun KIT-18292, ZED-F9P rover, matched antenna, ground plate and USB cable. Arrange NTRIP access or a surveyed base separately. "
                + ranked(("gnss", "SparkFun · $315.95"), ("rtk_mouser", "Mouser · same complete kit"))
                + ".",
            ),
            (
                "5 indoor UWB boards",
                "Qorvo DWM1001-DEV, one tag and four surveyed anchors. Buy five development boards together with four USB power leads, wall supplies and mounts. "
                + ranked(
                    ("uwb_dk", "DigiKey"),
                    ("uwb_mouser", "Mouser · select -DEV, check lead time"),
                    ("uwbbuy", "Qorvo store · check quantity"),
                )
                + ". "
                + a("uwbguide", "System setup")
                + ".",
            ),
            (
                "1 NERO, already owned",
                "Use the delivered arm, power connector and supported communications adapter. Obtain accessory part numbers from AgileX if anything is missing. "
                + a("armmanual", "NERO manual")
                + ".",
            ),
        ],
        [141, 387],
        size=10.1,
        pad=5.5,
    )
    p.note(
        "Which marketplace offers qualify",
        "Choose a U.S.-stock Amazon offer or domestic stock shipped by DigiKey. For DigiKey Marketplace, check the shipping terms shown in the cart. For overseas dispatch, confirm the seller or its agent handles import entry, duties and brokerage. Some Amazon Global Store orders name the buyer as importer even with a duty deposit. "
        + a("amazon_global", "Amazon Global Store terms")
        + " · "
        + a("dk_shipping", "DigiKey Marketplace shipping")
        + ".",
    )


def register(p):
    p.section(
        "Shop handoff  /  part register",
        "Q2B finished part sizes",
        "Inches govern. Folder 02 contains the 15 CNC references, folder 04 the printed trays, and folder 09 the purchased C10 fit reference. Metric values are conversions.",
    )
    parts = json.loads((WORK / "cad_checks.json").read_text())["parts"]
    descriptions = [
        ("C01", "Structural deck", "Six pockets, E-stop relief, 42 countersinks, 22 harness taps and three cable passages."),
        ("C02", "Fixed arm plate", "1 in corner clips. Check the four NERO M5 positions before drilling."),
        ("C03", "Arm pillar", "Matched lengths. M8 ends for the interchangeable lift saddle."),
        ("C04", "Motor hanger", "5/16 in cheek, 3/8 in foot. Four 1/4-20 tapped roots. Lot A ×1."),
        ("C05", "Wheel flange", "Fit reference. Use the separate undrilled Lot A blank."),
        ("C06", "Drive rib", "Three 1/4-20 tapped roots in each rib. Lot A ×2."),
        ("C07", "Compute tray", "Owner print in PETG HF. Pi and ESP carrier holes. Page 22."),
        ("C08", "Power tray", "SD-200B above. Two M4-0.7 thru taps for Orion below, 6.52 in apart."),
        ("C09", "Navigation tray", "Owner print in PETG HF. RTK, Pi PD and spare module positions."),
        ("C10", "Buy · cassette post", "RAF 1920-832-AL, #8-32 female both ends. Four per tray."),
        ("C11", "Battery sled", "Two underside channels. Six strap slots. Four end-angle taps."),
        ("C12", "Sled keeper", "9/32 in keeper opening over the 1/4 in sled."),
        ("C13", "GNSS spacer", "Ø7 mm thru. Ø11/16 in top recess, 9/32 in deep."),
        ("C14", "Contactor spacer", "Ø4.5 mm through. Match the carrier to the delivered contactor."),
        ("C15", "Foot extension", "Four top 82° countersinks at the deck roots."),
        ("C16", "Foot holder", "M12 lower thread. Two 1/4-20 attachments in upper flange."),
        ("C17", "Pack end angle", "Two #8-32 screws per angle. Pad the upright against the cell."),
        ("C18", "Contactor carrier", "Four 90° flush M4 screws. Transfer the actual relay foot pattern."),
    ]
    rows = []
    for code, name, operation in descriptions:
        part = parts[code]
        dims = part["inch"]
        prefix = ""
        if code in {"C03", "C05", "C10", "C13", "C14"}:
            dims = [dims[0], dims[2]]
            prefix = "Ø"
        inches = prefix + " × ".join(inch_fraction(x) for x in dims)
        metric = prefix + " × ".join(f"{x * 25.4:.5f}".rstrip("0").rstrip(".") for x in dims)
        rows.append((code + " × " + str(part["qty"]), name, "<b>" + inches + "</b>", metric, operation))
    p.table(
        ["ID × QTY", "PART", "FINISHED / in", "METRIC REF / mm", "SHOP OPERATION"],
        rows,
        [51, 76, 115, 126, 160],
        size=8.4,
        pad=2.8,
    )
    p.par(
        "Round parts show diameter × length. Other entries show the part STEP’s X × Y × Z bounds. Structural stock is 6061-T6 or shop-approved T651 plate. All three trays share a 9 × 4 1/4 in four-hole pattern. Approve flatness, usable thread depths and fit tolerances before cutting.",
        size=9.5,
        lead=13.3,
    )


def deck_page(p):
    p.section(
        "Shop handoff  /  deck and pedestal",
        "Cut the lift-ready deck once",
        "C01 is the shared structural interface. C02 mounts the NERO now. The future lift saddle uses the same four pillar centers.",
    )
    d = json.loads((WORK / "deck_view.json").read_text())
    top = p.y
    p.box(M, top, BODY, 226, BG)
    sc = 7.0
    cx = M + 109
    cy = top + 113

    def xy(q):
        return cx + q[0] * sc, H - cy + q[1] * sc

    def poly(points, fill, stroke, sw):
        path = p.c.beginPath()
        path.moveTo(*xy(points[0]))
        for point in points[1:]:
            path.lineTo(*xy(point))
        path.close()
        p.c.setLineWidth(sw)
        p.c.setFillColor(C(fill))
        p.c.setStrokeColor(C(stroke))
        p.c.drawPath(path, fill=1, stroke=1)

    poly(d["outline"], "#dce5e1", "#829893", 0.8)
    for points in d["pockets"]:
        poly(points, "#85b9b1", "#518980", 0.35)
    for x, y, r in d["bores"]:
        p.c.setFillColor(colors.white)
        p.c.setStrokeColor(C("#5e7477"))
        p.c.setLineWidth(0.35)
        p.c.circle(*xy((x, y)), r * sc, fill=1, stroke=1)
    for x, y, r in d["sinks"]:
        p.c.circle(*xy((x, y)), r * sc, fill=0, stroke=1)
    x, y, r = d["switch_relief"]
    p.c.setDash(1, 1)
    p.c.circle(*xy((x, y)), r * sc, fill=0, stroke=1)
    for x, y, r in d["lower_sinks"]:
        p.c.circle(*xy((x, y)), r * sc, fill=0, stroke=1)
    p.c.setDash()
    for q in d["added"]:
        p.c.setStrokeColor(C(AMBER))
        p.c.setLineWidth(0.85)
        p.c.circle(*xy(q), 2.4, fill=0, stroke=1)
    p.label(M + 14, top + 207, "C01 plan, top-view coordinates · schematic", 8.1, "Head", MUTED)
    p.label(281, top + 17, "Two-sided setup", 13, "Head", TEAL)
    p.par(
        "<b>Full-depth lands 1/2 in (12.7 mm).</b> Cut six underside pockets 5/16 in (7.9375 mm) deep. Keep a 3/16 in floor and at least 0.35 in of solid land between each C10 countersink rim and the nearest pocket. Measure after unclamping.",
        281,
        top + 42,
        272,
        9.8,
        14,
    )
    p.par(
        "<b>Foot mounting holes.</b> Rings mark the inner row. Each root has four Ø17/64 in clearance holes for 1/4-20 through-bolts. The two rows clear the motor hanger below.",
        281,
        top + 105,
        272,
        9.8,
        14,
    )
    p.par(
        "Dashed rings are underside features. E-stop relief: Ø2 1/4 × 3/8 in deep. At all twelve C10 holes, countersink Ø23/64 in × 82° from below for flush #8 heads.",
        281,
        top + 168,
        272,
        9.6,
        13.4,
    )
    p.y = top + 240
    p.step(
        "1  Establish datums before CAM",
        "Use the upper face for Z and the pillar-pattern center for XY. Mark drive 1 before flipping. The finished outline is 23 1/2 × 27 1/4 in (596.9 × 692.15 mm). Allow travel for clamps around the 25 × 29 in rough blank. If two indexed positions are needed, inspect bores across both setups.",
    )
    p.step(
        "2  Confirm the fixed-arm stack",
        "Four Ø1 × 2 3/8 in pillars support the 7 × 7 × 1/2 in C02 plate. Keep the existing lift saddle’s 114 × 156 mm pattern and four Ø8.5 mm bores. The NERO uses a nominal 70 mm square and four Ø5.5 mm clearances. Match the delivered arm, threads, engagement and connector access.",
    )
    p.step(
        "3  Inspect the first deck",
        "Record overall size, stock thickness, pocket depth at several points and remaining floor. Check flatness after unclamping, the three 120° drive stations, the pillar rectangle, screw seating and actual bracket alignment. Ask the shop to propose datum, flatness and position tolerances on a controlled drawing before cutting.",
    )
    p.par(
        "<b>CAM selection.</b> Use C01_Chassis_deck_Q2B_in.dxf in top-view XY. TOP_CSINK_82_DEG marks 30 top rims. UNDERSIDE_CSINK_82_DEG marks 12 lower C10 rims above Ø11/64 in through-holes. Flip for these seats. Gauge the C10 seats flush. Page 24 identifies the cable holes and the faces for mounting saddles.",
        size=9.5,
        lead=13.3,
        color=MUTED,
    )


def drive_page(p):
    screen = json.loads((WORK / "cad_checks.json").read_text())["screen"]
    center, outer = screen["wheel_center_and_outer_offsets_mm"]
    p.section(
        "Shop handoff  /  single drive",
        "Prove one wheel interface",
        "Bring the purchased Nexus 14125 and driver-equipped AK70-10 to the machinist before finalizing C04 and C05.",
    )
    p.note(
        "The wheel register needs a physical measurement",
        "The supplier drawing gives Ø25 mm at the center. Its STEP shows Ø28.5 mm at the mounting web. Measure the seat on the delivered 14125. The six holes on the second web are 30° out of phase. All six straight M4 installation paths from the outer face are blocked in the supplier STEP. Keep the production flange on hold.",
        True,
    )
    top = p.y
    p.box(M, top, BODY, 120, BG)
    # Axial section looking through the adapter, width exaggerated to reveal both seating faces.
    p.label(M + 12, top + 9, "C05 axial section", 10.3, "Head", TEAL)
    cx = M + 132
    yy = top + 66
    for dx, w, h, col in [
        (-76, 8, 22, "#bc824c"),
        (-68, 29, 36, "#839da0"),
        (-39, 76, 60, "#839da0"),
        (37, 8, 30, "#bc824c"),
    ]:
        p.box(cx + dx, yy - h / 2, w, h, col)
    p.line(cx - 88, yy, cx + 61, yy, "#455e60", 0.6)
    p.label(M + 8, top + 101, "Motor side", 8.4, "Head", MUTED)
    p.label(M + 163, top + 101, "Wheel side", 8.4, "Head", MUTED)
    p.par(
        "<b>C05 shoulders, Ø × length</b><br/>Motor pilot Ø19.94 mm × 1/16 in (verify depth)<br/>Neck Ø1 3/16 × 3/16 in<br/>Body Ø2 3/8 × 1/2 in",
        M + 241,
        top + 17,
        274,
        9.6,
        13.7,
    )
    p.par(
        "Fit reference only. Lot A leaves a Ø1 1/4 in pilot blank and omits the wheel-side taps. Output face to seat is 11/16 in.",
        M + 241,
        top + 83,
        270,
        9,
        12.4,
        MUTED,
    )
    p.y = top + 132
    p.step(
        "1  Ask the actuator and wheel suppliers",
        f"Send CubeMars the wheel and C05 STEP. At 400 N radial, the wheel midplane is {center / 25.4:.2f} in ({center:.1f} mm) from the output face, giving {0.4 * center:.1f} N·m. Bounding roller contact at the outer wheel face gives {outer / 25.4:.2f} in ({outer:.1f} mm) and {0.4 * outer:.1f} N·m. Ask CubeMars to include the internal bearing offset, side load and duty cycle. Use a separately supported spindle if the combined load exceeds its rating.",
    )
    p.step(
        "2  Measure and machine Lot A",
        "C04 has a 5/16 in cheek and a 3/8 in foot. Keep the OEM case relief Ø77.6 mm and eight Ø3.4 mm holes on Ø83 mm, clocked 22.5°. Tap four 1/4-20 UNC roots. Measure both wheel web bores, thickness, spacing, bolt paths, pilot and motor thread depth. At the measured register, propose 0.05–0.10 mm diametral clearance for approval. Check gearbox runout on its own datum.",
    )
    p.step(
        "3  Assemble and inspect",
        "C05 motor side uses six Ø3.4 mm holes on Ø25 mm with Ø6.2 mm counterbores, floor 5/32 in from the output face. Folder 07 contains the undrilled wheel-side blank. Nexus lists a "
        + a("nexus_spacer", "10 mm keyed spacer hub, 18034")
        + " for this wheel. Ask for its installation sequence. It accepts a keyed shaft, so a supported spindle or a rated adapter would also be needed with the AK70’s face output. Prove access and retention on one station before issuing C05.",
    )
    p.par(
        "<b>Release Lot B</b> after manufacturer approval of attachment and combined bearing loads, plus first-article rotation, fastener engagement and clearance over 360°. Prototype targets are ≤0.020 in radial runout and ≥1/8 in moving clearance. "
        + a("wheelprint", "Wheel drawing")
        + " · "
        + a("motorprint", "Motor drawing")
        + " · "
        + a("motor", "CubeMars contact"),
        size=9.5,
        lead=13.5,
    )


def assembly(p):
    p.section(
        "Assembly  /  mechanical",
        "Assemble the rolling chassis",
        "Keep both packs and the NERO off the assembly bench until the relevant fit checks are complete.",
    )
    p.step(
        "1  Dry-fit the deck and three drives",
        "After the single station passes page 9, support the deck on blocks. Install all twelve C10 posts on the top face and seat their flat heads from below. Check all heads with a straightedge. Then fit two C06 ribs and one C04 per station. Mount the actuators, cables and approved wheel hardware. Rotate each wheel by hand.",
    )
    p.table(
        ["CONNECTION", "PLANNED HARDWARE FOR ONE ROBOT"],
        [
            (
                "Deck to three drives",
                "Use 30 flush 82° 1/4-20 heads in C01 for the 12 hanger and 18 rib roots. Flat heads seat directly in their countersinks. The cases use 24 × M3 and outputs 18 × M3. Wheel retention is on hold. Verify screw length against the Q2B shoulder stack and measured OEM blind-thread depth.",
            ),
            (
                "Pedestal and cassettes",
                "8 × M8 at C03 and 4 × nominal M5 at NERO. Fit C10 before the ribs. Use twelve #8-32 × 3/4 in 82° flat heads below and twelve #8-32 × 1/2 in socket heads with washers above (page 19). Fit four M2.5 Pi standoffs. Assemble C08 off the robot (page 22).",
            ),
            (
                "Sled, sensors and feet",
                "2 × #10-24 sled retainers, 2 × #8-32 keeper screws, 6 × M4 sensor bridge screws and the GNSS fastener. Choose D435 fasteners on page 26. C15 uses 12 flush 82° 1/4-20 bolts, washers and locknuts. C16 takes 6 × 1/4-20 screws. Include three M12 foot locknuts. Check socket access.",
            ),
        ],
        [133, 395],
        size=9.5,
        pad=4.7,
    )
    p.step(
        "2  Fit the removable plates and sled",
        "Fit C03 and dry-fit C02 without the arm. Attach C07/C08/C09 to the installed C10 posts. Slide the padded C11 under the pedestal and secure C12. With disconnected packs or dummies, check both straps per pack, end retention and 16 1/2 in (419.1 mm) of rear withdrawal. Fit both C17 padded stops. The model leaves 0.35 in (8.98 mm) above each bare pack. Keep buckles and leads outside the under-plate path.",
    )
    p.step(
        "3  Fit the parking hardware and print mounts",
        "Attach C15, C16 and the M12 foot. Four C14 spacers support the raised C18. Each C18 bolts to four M4 deck taps. Transfer each contactor’s own flange pattern to its removable plate and check terminal covers, lug access and the underside. Retract the feet for travel and lock them for work.",
    )
    p.step(
        "4  Check servicing on the physical assembly",
        "Fit the print mounts, trays and keyed leads with slack to disconnect. With the arm supported or removed, unplug and lift each cassette 4 in (101.6 mm). With the arm removed, the loaded sled’s plan sweep clears the nearest pillar by about 0.20 in (5 mm). Check it again with the harness installed. Keep contactor leads and plugs clear of that path.",
    )
    p.par(
        "Record the approved torque for each joint from its drawing or component supplier and note thread condition, washer stack and engagement. The CAD contains nominal tap drills and component envelopes. Verify lengths in the real stack before buying the final screw lot. Verify tab thickness and bearing surfaces wherever a foot bracket projects beyond the deck.",
        size=9.5,
        lead=13,
        color=MUTED,
    )


def electric(p):
    p.section(
        "Assembly  /  electrical",
        "Wire and bring up the base",
        "Use a current-limited supply for initial tests. Have the lab electronics lead review the pack harness and protective devices.",
    )
    top = p.y
    p.box(M, top, BODY, 125, BG)
    p.label(M + 12, top + 9, "Power distribution", 11, "Head", TEAL)
    for x, w, line1, line2 in [
        (M + 9, 98, "Two 4S packs", "8S series"),
        (M + 122, 123, "Main fuse + isolator", "F0 / service switch"),
        (M + 260, 110, "Master contactor", "K0 / BMS permit"),
        (M + 385, 131, "Protected DC bus", "29.6 V nominal"),
    ]:
        p.box(x, top + 31, w, 30, PALE, LINE)
        p.label(x + w / 2, top + 33, line1, 8.7, "Head", INK, "center")
        p.label(x + w / 2, top + 46, line2, 8.1, "Body", MUTED, "center")
    for x in (M + 108, M + 246, M + 371):
        p.label(x, top + 37, "→", 11, "Head", TEAL)
    p.label(M + 12, top + 73, "Logic branch", 9.4, "Head", TEAL)
    p.label(M + 107, top + 73, "Fused 12 V regulator → USB-C PD 5 V → Pi, ESP32 and sensors", 9.2)
    p.label(M + 12, top + 94, "Motion branch", 9.4, "Head", TEAL)
    p.label(M + 107, top + 94, "K1 → fused 24 V arm converter and separate clamped drive branches", 9.2)
    p.y = top + 138
    p.step(
        "1  Make and inspect the harness with the battery disconnected",
        "An 8S string of two 4S, 10 Ah packs is 29.6 V nominal and 33.6 V full. Use one eight-cell BMS mapping with a common reference, correctly ordered cell taps, pack thermistors and the Hall sensor on the pack return. Have a second person verify connector pin numbers and polarity against the Orion manual. Protect and key the midpoint and tap harness. Disconnect the tap plug at the BMS before separating the series power path. Verify all eight cell voltages before reconnecting per the Orion manual. See " + pg(24, "page 24 for cable routing") + ".",
    )
    p.step(
        "2  Check protection and logic on a bench supply",
        "Verify continuity and insulation, then energize low-voltage branches separately. Set and measure the arm, auxiliary and Pi rails under their planned loads (24 V, 12 V and 5 V respectively). Match DC fuse interrupt ratings to available fault current and wire ampacity. Use the meter to verify 24 V before attaching the arm. Scope precharge and size each bypass for the measured capacitance, peak charging current and resistor pulse energy. Leave the drive clamp and resistor on the drive side of K1. The project uses a 30 A main fuse and 7.5 A drive branches only as starting points for coordination.",
    )
    p.step(
        "3  Verify the hardwired stop before coupling an arm",
        "Use a DC coil driver between the BMS discharge-enable and K0. Review pull-in current for both contactors. Wire the latching NC stop and manual enable to release K1 and inhibit its precharge path. Test E-stop, BMS inhibit, command timeout and restart separately with motors unloaded. K1 must drop motion power, the drive-side regeneration path must remain effective, and reset must require a fresh enable and command. Support the NERO before any later power-loss test because its joints can drop.",
    )
    p.step(
        "4  Install the packs and check load behavior",
        "With a reviewed harness, connect the two matched packs and BMS in the supplier-directed sequence. Log cell voltages, pack current, lowest rail voltage, bus transients, and resistor and connector temperatures during controlled acceleration and braking. For charging, isolate the robot, follow the BMS disconnection sequence and remove the two packs for separate 4S balance charging.",
    )
    p.par(
        a("bmswire", "Orion wiring manual")
        + "   ·   "
        + a("clampdoc", "Regeneration clamp ratings")
        + "   ·   "
        + a("dcspec", "24 V supply data")
        + "   ·   "
        + a("armmanual", "NERO manual, §11.3")
        + "   ·   "
        + a("batteries", "Clemson battery safety"),
        size=9.1,
        lead=12,
    )


def accept(p):
    p.section(
        "Commissioning",
        "Drive first. Install the arm last.",
        "Complete these checks with the as-built hardware and log the results against the robot serial number.",
    )
    p.step(
        "1  Commission each drive with the wheels raised",
        "Assign unique CAN IDs, set the installed driver’s voltage, temperature, current and speed limits, and check the bus with power isolated. Two 120 Ω end resistors in parallel should read about 60 Ω between CAN-H and CAN-L. From the ESP32, command one wheel at a time at low speed. Check direction, encoder sign, measured motor current and fault response. Compare reported rpm against a tachometer before closing the speed loop. Calibrate current-to-wheel torque using a known lever and load cell.",
    )
    p.step(
        "2  Test chassis motion and the sensors",
        "Provide a Pi-to-ESP32 command stream with timestamps and a watchdog that requests a stop on stale commands. Test forward, sideways and yaw motions on a dry, level floor with a spotter and reachable stop. Record stopping distance and wheel slip. Verify IMU axes, D435 USB frames and obstacle stopping. Survey the UWB anchors, test against known indoor points, then check the RTK fixed-solution flag and outdoor position against a known point.",
    )
    p.step(
        "3  Mount the NERO on the stationary base",
        "Isolate power and deploy and lock the feet. Support the arm with a helper or fixture as specified by your lab. Measure its actual mating face and bolts, attach it from below C02 and reinstall the plate on all four C03 pillars. Route strain-relieved power and data loops. Check the forearm, wrist tool, cables and connectors through the intended motion range first at low speed and with no carried object.",
    )
    p.step(
        "4  Establish a fixed-arm operating envelope",
        "Weigh the assembled base, batteries, arm and tooling. Use a horizontal, restrained rig and one calibrated scale per loaded foot. Record reactions with the arm tucked, then across working azimuths toward each support edge using a supported dummy load in increments. Use measured wheel or foot reactions to calibrate the model. Have the lab engineer recompute restoring and overturning moments with measured foot locations, CG, tool offset and intended accelerations. Confirm the ≥1.50 project target for each authorized parked case.",
    )
    p.note(
        "Height and payload on the fixed pedestal",
        "With the modeled feet deployed, the NERO mounts at <b>9 7/8 in (0.251 m)</b>. Its bare wrist is approximately <b>15.3 in (0.389 m)</b> high in the 0.580 m (22.8 in) horizontal-reach pose. The nominal 3 kg allowance includes tool, adapter and object. Confirm the allowed load on the as-built fixed chassis before carrying an object.",
        True,
    )
    p.par(
        "<b>Record before floor use</b>  ·  wheel runout and clearances  /  fastener inspection  /  voltage and current logs  /  stop distance and reset test  /  individual foot reactions  /  permitted arm poses and tool mass. Keep full-reach operation parked. For later lift installation, retain C01 and swap the C02 fixed plate for the guided assembly after its own review.",
        size=9.5,
        lead=13.3,
    )
    p.par(
        a("protocol", "Drive protocol")
        + "   ·   "
        + a("twai", "ESP32 CAN controller")
        + "   ·   "
        + a("armmanual", "AgileX commissioning")
        + "   ·   "
        + a("uwbguide", "UWB setup"),
        size=9.1,
        lead=13,
    )


def special_orders(p):
    p.section(
        "Purchasing  /  seller and import terms",
        "Which offers to place on the PO",
        "Use U.S. stock or a written quote that puts import clearance, duties and brokerage with the seller or its agent through delivery to Clemson.",
    )
    p.h("1   Request one exact Nexus 14125")
    p.par(
        "Ask "
        + a("robot_rfq", "1. RobotShop U.S. special orders")
        + " for one sample and an option for two more. Its "
        + a("robot_delivery", "marketplace vendor rules")
        + " specify duty-paid U.S. delivery. The exact wheel is off catalog, so ask for the terms on the quote. "
        + a("superdroid", "2. SuperDroid Robots")
        + " ships domestic stock from North Carolina. "
        + a("wheel", "3. Nexus, manufacturer")
        + " can be asked to quote seller-cleared delivery. Availability and a qualifying price for 14125 are unconfirmed."
    )
    p.par(
        "Specify 203 × 39 mm, double aluminium, ball-bearing rollers, SKU 14125. The "
        + a("wheel_14124", "Nexus 14124")
        + " uses brass bearings. The "
        + a("wheel_alt", "AndyMark Dualie")
        + " has a different wheel body and mount. Either change requires hub, clearance and load checks before CNC.",
        size=9.7,
        lead=13.3,
    )
    p.h("2   Order the CubeMars motor with its driver")
    p.par(
        a("pend_motor", "1. Pendulum Robotics")
        + " identifies Los Angeles inventory and prepaid duties. Select <b>With Driver</b> and request its variant price. "
        + a("robot_motor", "2. RobotShop RB-Cbe-68")
        + " lists the driver at $563.76, U.S. tariffs included. "
        + a("open_motor", "3. OpenELAB CubeMars-AK70-10D")
        + " lists $605.99 with clearance fees and duties included from its China warehouse. It flagged the variant sold out. Confirm availability, who handles entry, driver revision and bearing loads before issuing the PO."
    )
    p.h("3   Select the exact ESP32 offer")
    p.par(
        a("esp", "1. Amazon B0GVSD9LJB")
        + " showed QIQIAZI Shops as seller and Amazon as fulfiller. Use the U.S.-inventory offer, or get seller-managed import in writing for an overseas shipment. "
        + a("amazon_global", "Amazon Global Store terms")
        + " can name the purchaser as importer. "
        + a("pi_rfq", "2. PiShop U.S.")
        + " can quote the exact PCB. "
        + a("esp_mouser", "3. Mouser’s Espressif 1U-N16R8")
        + " is an alternate PCB. Verify antenna, pinout, headers, USB openings and carrier fit."
    )
    p.h("4   Specify the Pi’s USB-C PD converter")
    p.par(
        a("geek_pd", "1. Geekworm Pi5-5V5APD")
        + " offers a 9–24 V, 3.81 mm two-pin terminal version. Its "
        + a("geek_ship", "shipping policy")
        + " includes U.S. duties with YunExpress and assigns them to the buyer with DHL Express. Use YunExpress only after confirmation that the seller or agent handles entry. "
        + a("pi_rfq", "2. PiShop U.S.")
        + " can quote the same terminal module. Verify the 5 V / 5 A PD profile. "
        + a("bench_pi", "Official Pi wall supply for bench tests")
        + "."
    )
    p.note(
        "Wording for an overseas or marketplace quote",
        "Please quote [part number, revision, quantity] delivered to Clemson, SC [ZIP], with your company or agent responsible for U.S. import entry, duties and brokerage (DDP). Please confirm the buyer has no broker paperwork or carrier charges at delivery. List unit price, freight, sales tax, lead time and returns separately.",
    )


def small_parts(p):
    p.section(
        "U.S. sourcing  /  accessories",
        "Buy the leads, fixings and test supplies",
        "Add accessories to the main order where possible. Check what each kit includes before buying individual pieces.",
    )
    p.table(
        ["BUY / QUANTITY", "PREFERRED SOURCE, THEN ADDITIONAL OPTIONS"],
        [
            (
                "1 series harness",
                "Select the EC5 version. "
                + ranked(
                    ("series", "ProgressiveRC · series EC5"), ("series_ic5", "Horizon Hobby · IC5 variant")
                )
                + ". Confirm the battery and load ends, mating fit, polarity and current rating if using the IC5 variant. Keep the BMS midpoint accessible.",
            ),
            (
                "2 charge + 2 balance leads",
                "Source XT60-to-EC5 charge leads from "
                + ranked(("ec5_charge", "ProgressiveRC · choose XT60"), ("alt_charge", "Adrenaline RC"))
                + ". For 4S JST-XH extensions, use "
                + ranked(("balance", "ProgressiveRC"), ("alt_balance", "RC Accessory"))
                + ". Verify plug orientation against both packs.",
            ),
            (
                "3 motor wiring sets",
                "Ask "
                + a("pend_link", "1. Pendulum Robotics")
                + " to include each motor’s matched set. "
                + a("robot_leads", "2. RobotShop CAN/UART")
                + " and "
                + a("robot_power", "V2 power lead packs")
                + " are alternatives. Match wire generation and keyed pinout. Count "
                + a("can_term", "two 120 Ω terminations")
                + " across the installed bus.",
            ),
            (
                "1 loom + protection set",
                "Source flexible power wire from "
                + ranked(("waytek", "Waytek · automotive wire"), ("wire_copper", "DigiKey · hook-up wire"))
                + ". Include keyed crimp connectors, twisted CAN pair, glands, grommets, heat shrink, labels and spares. "
                + a("dist", "Fisheries Supply · covered distribution hardware")
                + " and "
                + a("relay", "DigiKey · control relay family")
                + ".",
            ),
            (
                "1 Pi cooler + 1 microSD",
                "Buy the official active cooler SC1148 from "
                + ranked(("cool_us", "PiShop U.S."), ("cool_ada", "Adafruit"))
                + ". For a blank 64 GB A2 microSD, use "
                + ranked(("sd_us", "PiShop U.S."), ("sd_ada", "Adafruit"))
                + ".",
            ),
            (
                "USB power and data cables",
                "Use an e-marked 5 A C-to-C lead for Pi power. "
                + ranked(("usb5a", "Adafruit"), ("usb5a_mouser", "Mouser · same cable"))
                + ". The D435 can use one short USB 3 A-to-C lead, StarTech USB31AC50CM. "
                + ranked(("camera_usb", "Mouser"), ("camera_usb_zones", "Zones"))
                + ". Add one data-capable lead for the actual ESP board and check the RTK kit contents.",
            ),
            (
                "1 direct-mount screw + 4 anchor kits",
                "Use a length-checked ¼-20 screw. "
                + ranked(
                    ("camera_screw", "B&H · camera screws"),
                    ("screw_quarter", "McMaster-Carr · ¼-20 screws"),
                )
                + ". Each UWB anchor needs a Micro-USB supply and surveyed mount. "
                + ranked(("anchor_pi", "PiShop U.S. supply"), ("anchor_usb", "Adafruit supply"))
                + ". Choose "
                + a("brackets", "anchor brackets")
                + " to suit the mounting surface"
                + ".",
            ),
            (
                "3 foot loads / test equipment",
                "Borrow three scales, a restrained test fixture, a torque driver, indicator and load cell from the lab first. For permanent load instrumentation, "
                + a("load_buttons", "FUTEK U.S. · compression sensor quote")
                + " can size the sensors. Confirm full-scale range, calibration and bracket fit. Instrument-grade sensors require their own quote.",
            ),
        ],
        [143, 385],
        size=10.1,
        pad=5.5,
    )
    p.par(
        "Buy the cable saddles, bushings, ties, sleeves and labels on " + pg(25, "page 25") + ". Check substitute mechanical hardware against the plate, drive and foot dimensions on pages 7–9 and 16–18.",
        size=9.7,
        lead=13.8,
    )


def us_stock(p):
    p.section(
        "Shop handoff  /  stock and CAM",
        "Buy stock in inch sizes",
        "Dimensions below are inches. Quantities include the drive pilot. Buy the twelve finished C10 standoffs on page 4. The shop supplies stock only for the machined parts.",
    )
    p.table(
        ["PART / QTY", "ROUGH STOCK PER PIECE / in", "FINISHED STOCK OR SHOP CHOICE"],
        [
            (
                "C01 × 1",
                "25 × 29 × 1/2 plate",
                "Finish at 1/2. Quote suitable flat plate. Use 5/8 stock if facing is required to meet an agreed flatness and thickness.",
            ),
            (
                "C02 × 1",
                "7 1/2 × 7 1/2 × 1/2 plate",
                "Finish at 1/2. Use deck offcut if the shop can nest it, or quote separate stock.",
            ),
            (
                "C03 × 4",
                "Ø1 round × 2 1/2",
                "Face paired ends to 2 3/8. Use oversize bar if a turned OD is specified.",
            ),
            (
                "C04 × 3",
                "2 1/2 × 4 3/4 × 4 3/4 block",
                "Mill integral L-sections. Agree the motor register before making all three.",
            ),
            (
                "C05 × 3",
                "Ø2 1/2 round × 1",
                "Turn OD to 2 3/8 and total length to 13/16. Fit the pilot on Lot A.",
            ),
            (
                "C06 × 6",
                "1/2 × 1 3/4 flat × 6 1/4 long",
                "Length finishes at 6. Confirm straightness and matching deck faces.",
            ),
            (
                "C07, C09 × 1 each",
                "1.75 mm PETG HF filament",
                "Owner prints both. Finished 9 3/4 × 5 × 1/2 in including ribs. Settings and first-article checks on page 22.",
            ),
            (
                "C08 × 1",
                "10 1/2 × 5 1/2 × 3/16 sheet",
                "Finish 10 × 5 1/4. Tap two M4-0.7 through for the Orion. Buy two 3/8 in long aluminum clearance spacers for M4.",
            ),
            (
                "C11 × 1",
                "9 × 5 × 1/4 plate",
                "Machine two 1/8-deep underside strap passages before profiling.",
            ),
            ("C12 × 2", "1 1/8 × 7/8 × 1/2 block", "Finish to 7/16 high with a 9/32 lip opening."),
            (
                "C17 × 2",
                "1/2 × 1/2 × 1/16 angle, 3 1/2 long",
                "Cut to 3 1/4 long and drill two Ø11/64 holes.",
            ),
            (
                "C18 × 2",
                "3 1/2 × 2 3/4 × 3/16 plate",
                "Finish 3 1/4 × 2 1/2. Transfer relay holes from delivered flange.",
            ),
            ("C13 × 1 / C14 × 4", "Ø7/8 × 1/2 / Ø3/8 × 3/4", "Face C13 to 3/8 long and C14 to 5/8 long."),
            (
                "C15 × 3",
                "5 3/4 × 4 3/4 × 1/2 plate",
                "Finish to 5 1/2 × 4 1/2 × 1/2. Nest the diagonal profiles if practical.",
            ),
            (
                "C16 × 3",
                "2 1/4 × 1 1/4 × 4 1/8 block",
                "Finish to 2 × 1 1/8 × 3 7/8. Check the ordered M12 feet.",
            ),
        ],
        [95, 174, 259],
        size=8.7,
        pad=2.9,
    )
    p.par(
        "<b>Material orders.</b> Specify thickness and flatness tolerances on nominal-size stock, including sheet and bar. For the deck and foot plates, use thicker stock if the mill must skim both faces. "
        + ranked(
            ("greer", "Metal Supermarkets Greenville/Greer"), ("half_plate", "OnlineMetals 1/2 in plate")
        )
        + ".",
        size=9.5,
        lead=13.1,
    )
    p.h("Fusion and CAM import")
    p.par(
        "Use folder 07 for the first wheel-side blank. Import STEP in its declared inches. Select <b>03_Flat_profiles_inch</b> or <b>05_Flat_profiles_mm</b> for CNC. Check C01 at 23 1/2 × 27 1/4 in. Use folder 04 for the six STL designs in mm. Folder 06 is an optional 10 × 5 1/4 in sheet tray for custom modules.",
        size=9.7,
        lead=13.2,
    )
    p.par(
        a("inch", "NIST length units") + " · " + a("dxf_units", "Autodesk DXF insertion units") + ".",
        size=9.2,
        lead=13,
    )


def shop_layout(p):
    p.section(
        "Shop handoff  /  nominal dimensions",
        "Deck layout and mounting stations",
        "Q2B top view. Origin O is the lift-saddle center. X points toward drive 1. Local r points outward and t points counterclockwise from r. Dimensions on this sheet are inches except where marked mm.",
    )
    d = json.loads((WORK / "deck_view.json").read_text())
    top = p.y
    p.box(M, top, BODY, 208, BG)
    scale = 5.55
    cx = M + 101
    cy = top + 97

    def xy(x, y):
        return cx + x * scale, cy - y * scale

    def poly(points, color):
        path = p.c.beginPath()
        x, y = xy(*points[0])
        path.moveTo(x, H - y)
        for x, y in points[1:]:
            x, y = xy(x, y)
            path.lineTo(x, H - y)
        path.close()
        p.c.setFillColor(C(color))
        p.c.setStrokeColor(C(MUTED))
        p.c.setLineWidth(0.45)
        p.c.drawPath(path, fill=1, stroke=1)

    poly(d["outline"], "#e0e8e6")
    for x, y, rad in d["bores"]:
        x, y = xy(x, y)
        p.c.setFillColor(colors.white)
        p.c.circle(x, H - y, max(0.4, rad * scale), fill=1, stroke=1)
    p.line(*xy(0, 0), *xy(8.8, 0), TEAL, 1)
    p.line(*xy(0, 0), *xy(0, 7), TEAL, 1)
    p.label(cx - 10, cy + 2, "O", 8, "Head", TEAL)
    p.label(cx + 42, cy + 3, "+X", 8, "Head", TEAL)
    p.label(cx + 4, cy - 44, "+Y", 8, "Head", TEAL)
    xmin, xmax = cx - 9.875 * scale, cx + 13.625 * scale
    ymin, ymax = cy - 13.625 * scale, cy + 13.625 * scale
    p.line(xmin, ymax + 11, xmax, ymax + 11, MUTED)
    p.line(xmin, ymax + 7, xmin, ymax + 15)
    p.line(xmax, ymax + 7, xmax, ymax + 15)
    p.label((xmin + xmax) / 2, ymax + 13, "23 1/2", 9, "Head", TEAL, "center")
    p.line(xmin - 14, ymin, xmin - 14, ymax, MUTED)
    p.line(xmin - 18, ymin, xmin - 10, ymin)
    p.line(xmin - 18, ymax, xmin - 10, ymax)
    p.label(xmin - 17, cy - 3, "27 1/4", 8.6, "Head", TEAL, "right")
    p.par(
        "<b>Outline vertices (X, Y)</b><br/>(13 5/8, −3 1/2) · (13 5/8, 3 1/2)<br/>(−3 3/4, 13 5/8) · (−9 7/8, 10)<br/>(−9 7/8, −10) · (−3 3/4, −13 5/8)",
        M + 233,
        top + 17,
        276,
        10,
        15,
    )
    p.par(
        "<b>Repeating stations</b><br/>Drive and foot stations rotate 0°, 120°, 240°. Tray centers are 7 1/4 in out at 180°, 60° and −60°. Tray long axis runs perpendicular to its station radius. See the inch DXFs for the rotated coordinates.",
        M + 233,
        top + 100,
        277,
        9.8,
        14,
    )
    p.y = top + 219
    p.table(
        ["FEATURE", "GOVERNING LOCATION OR SIZE / in", "TOOL OR MATING PART"],
        [
            (
                "C04 hanger roots",
                "r = 12, 13 · t = ±1 1/2",
                "Four Ø17/64 thru, 82° top countersinks in C01. C04 taps 1/4-20.",
            ),
            (
                "C06 ribs",
                "r = 6, 8 3/4, 10 3/4 · t = ±1 7/8",
                "Six Ø17/64 thru, 82° top countersinks in C01. Tap C06.",
            ),
            (
                "C15 foot roots",
                "r = 11 3/8, 12 5/8 · t = 2 3/4, 3 1/2",
                "Four Ø17/64 thru, 82° top countersinks in C15. Nuts below.",
            ),
            (
                "C16 foot center",
                "r = 15 1/2 · t = 6 · holder holes ±5/8 along r",
                "Ø9/16 center relief in C15. Upper holder taps 1/4-20.",
            ),
            (
                "C07–C10 cassettes",
                "C07/C09 9 3/4 × 5. C08 10 × 5 1/4. All use 9 × 4 1/4 centers.",
                "Ø11/64 clearance. C01 only: 12 underside Ø23/64 × 82° seats. Buy the #8-32 posts.",
            ),
            (
                "C11 / C12 sled",
                "Sled center X = −1 1/4. Retainers X = −5, Y = ±1 7/8. Keepers X = 1 1/8, Y = ±2 3/4.",
                "#10-24 retainers and #8-32 keepers. Slots 7/8 × 5/32.",
            ),
            (
                "C02 / lift saddle",
                "C02 has 1 in corner clips, a 114 × 156 mm pillar rectangle and a 70 mm square NERO pattern.",
                "Use M8 at pillars and verify the NERO M5 pattern on the received arm.",
            ),
        ],
        [113, 218, 197],
        size=9.2,
        pad=4,
    )
    p.par(
        "Datums apply to the nominal Q2B model. Outline corners and station rotations set the exact geometry. Use the DXF for pockets and nonrepeating OEM holes. Verify the finished deck, all full-thickness mounting lands and the first assembled station before duplicating parts.",
        size=9.3,
        lead=13,
    )


def parking_drawing(p):
    checks = json.loads((WORK / "cad_checks.json").read_text())
    foot = json.loads((WORK / "foot_view.json").read_text())
    p.section(
        "Shop handoff  /  parking-foot assembly",
        "Parking foot and turning clearance",
        "Make three identical C15 plates. The four-bolt end sits on the upper deck. The outboard end carries C16 beneath the plate. The M12 stud supports the stationary robot through its pad.",
    )
    top = p.y
    p.box(M, top, BODY, 214, BG)
    sc = 34
    xx = M + 75
    yy = top + 273

    def xy(x, y):
        return xx + sc * x, yy - sc * y

    path = p.c.beginPath()
    for idx, (x, y) in enumerate(foot["outline"]):
        X, Y = xy(x, y)
        if idx:
            path.lineTo(X, H - Y)
        else:
            path.moveTo(X, H - Y)
    path.close()
    p.c.setFillColor(C("#b8d8d2"))
    p.c.setStrokeColor(C(TEAL))
    p.c.setLineWidth(1)
    p.c.drawPath(path, fill=1, stroke=1)
    for x, y, d, layer in foot["holes"]:
        X, Y = xy(x, y)
        p.c.setFillColor(colors.white)
        p.c.circle(X, H - Y, sc * d / 2, stroke=1, fill=1)
        if layer == "CLR_1_4_FLAT":
            p.c.circle(X, H - Y, sc * 17 / 64, stroke=1, fill=0)
    xmin, xmax = min(xy(x, y)[0] for x, y in foot["outline"]), max(xy(x, y)[0] for x, y in foot["outline"])
    ymin, ymax = xy(0, 6.75)[1], xy(0, 2.25)[1]
    p.line(xmin, ymin - 11, xmax, ymin - 11)
    p.line(xmin, ymin - 15, xmin, ymin - 7)
    p.line(xmax, ymin - 15, xmax, ymin - 7)
    p.label((xmin + xmax) / 2, ymin - 26, "5 1/2 in", 9, "Head", TEAL, "center")
    p.line(xmin - 8, ymin, xmin - 8, ymax)
    p.line(xmin - 12, ymin, xmin - 4, ymin)
    p.line(xmin - 12, ymax, xmin - 4, ymax)
    p.label(xmin - 11, (ymin + ymax) / 2 - 5, "4 1/2", 8, "Head", TEAL, "right")
    p.par(
        "<b>C15 · top view</b><br/>1/2 in 6061 plate<br/>4 × Ø17/64 + top 82° countersinks at the deck<br/>2 × Ø17/64 at the holder<br/>1 × Ø9/16 stud relief",
        M + 305,
        top + 24,
        200,
        10.4,
        15.6,
    )
    p.par(
        "In this view +r points right and +t points up. The center relief is 3 1/2 in outboard of the root bolt rectangle’s radial centerline.",
        M + 305,
        top + 131,
        196,
        9.8,
        14,
    )
    p.y = top + 227
    p.table(
        ["FEATURE", "LAYOUT FROM ROBOT ORIGIN AT STATION 1 / in"],
        [
            (
                "Deck root",
                "r = 11 3/8 and 12 5/8. t = 2 3/4 and 3 1/2. Four flat-head bolts. Put washers and locknuts below.",
            ),
            (
                "Outer holder",
                "Center r = 15 1/2, t = 6. Two holder bolts at r = 14 7/8 and 16 1/8, t = 6. Upper tap 1/4-20. Repeat full station at 120° and 240°.",
            ),
            (
                "C16 section",
                "2 × 1 1/8 × 3/8 in flange with 1/4 in corner clips. Ø1 in body, 3 7/8 in overall. Lower M12 thread is 1 in long. Match the purchased stud before tapping.",
            ),
            (
                "Shop inspection",
                "Seat C15 flat and try the selected socket on all four nuts. The parked pad sits 1/8 in below the wheel plane. Raise it 1/2 in for 3/8 in travel clearance. Test the locknut, thread engagement and wheel clearance.",
            ),
        ],
        [111, 417],
        size=9.6,
        pad=4.5,
    )
    width, length, _ = checks["chassis_envelope_mm"]
    p.note(
        "Greenhouse clearance",
        f"The base with all three plates measures {width / 25.4:.1f} × {length / 25.4:.1f} in along the drawing axes. Its centered turn sweeps {checks['centered_rotation_diameter_in']:.1f} in ({checks['centered_rotation_diameter_in'] * 0.0254:.3f} m), leaving only {(36 - checks['centered_rotation_diameter_in']) / 2:.2f} in per side in a 36 in aisle. The plates keep this width with the pads retracted. Allow for the stowed arm, tool, cables, steering error and crops. Use a wider turning bay.",
    )
    p.par(
        "C15 and C16 are bolt-on parts. Retain them for the later lift evaluation. The supplied universal tray blank carries the new 9 × 4 1/4 in post pattern. Use it as the starting sketch for future electronics and lift-control shelves, specifying the appropriate material and thickness for each payload.",
        size=9.5,
        lead=13.1,
    )


def checks_page(p):
    checks = final_checks()
    model = checks["screen"]
    base = model["base_kg"]
    clearance = checks["services_mm"]
    edges = checks["deck_min_land_in"]
    p.section(
        "Shop handoff  /  installation checks",
        "Fits, fasteners and parked loading",
        "Q2B first-article acceptance. Fractional dimensions describe the custom geometry. Keep the component manufacturer’s dimensions for pilots, bolt circles, taps and sensor patterns.",
    )
    p.table(
        ["JOINT", "MACHINING AND INSPECTION"],
        [
            (
                "1/4-20 UNC",
                "Ø17/64 clearance in C01/C15, #7 (0.201 in) tap drill in C04/C06/C16. C04 and C16 flanges tap through 3/8 in stock. C06 tap drill depth is 3/4 in. Agree blind thread depth and screw length with the shop.",
            ),
            (
                "#8-32 and #10-24 UNC",
                "#8 uses Ø11/64 clearance and #29 (0.136 in) tap drill. #10 uses Ø13/64 clearance and #25 (0.1495 in) tap drill. Match tap type and thread class on the released drawing.",
            ),
            (
                "OEM and lift interfaces",
                "M3 at the motor, M4 at the sensor bridges, M5 at the arm, M8 at the pedestal and M12 at the feet. The wheel attachment awaits first-article approval. Retain the 20 × 20 mm mast square at X 181/201, Y 30/50 mm. The existing lift saddle seats on the Q2B pillars.",
            ),
            (
                "C15 / C16 parking feet",
                "Pad center 3 1/2 in outboard of the root rectangle centerline. C16 has a 3/8 in flange, Ø1 in stem and Ø9/16 upper relief. The stud spans the 1 in tap at both ends of its 1/2 in adjustment. Verify pitch, locknut seating and actual ground clearance.",
            ),
        ],
        [122, 406],
        size=9.35,
        pad=4.2,
    )
    p.h("Results from the assembled CAD")
    p.par(
        f"The direct STEP contains {checks['reopened_solids']} solids. The powered STEP contains 602. The base audit covers {sum(checks['mating_axes'].values())} mating axes and the interchangeable camera audit covers 22. The wheel-to-hanger axial gap is {model['wheel_hanger_gap_mm'] / 25.4:.2f} in. Minimum hole-to-edge, hole-to-hole and structural hole-to-pocket lands are {edges['edge']:.2f}, {edges['between_holes']:.2f} and {edges['pocket']:.2f} in respectively. The cable openings pass through pocket floors.",
        size=9.7,
        lead=13.5,
    )
    p.par(
        f"With the arm removed, the three loaded trays clear a 4 in lift. The closest clearance is {min(clearance[k][0] for k in ('Compute', 'Arm power', 'Modules')) / 25.4:.2f} in. A 16 1/2 in rear battery pull clears the nearest pillar by {clearance['battery'][0] / 25.4:.2f} in. Pages 19–21 give separate head and strap checks. Fit the actual locks, cables and buckles on the first assembly.",
        size=9.7,
        lead=13.5,
    )
    p.par(
        "<b>Trial lengths for the 1/4-20 joints.</b> Trial overall lengths for flush 82° heads are 1 1/2 in at C15 roots, 7/8 in at C04 and 1 in at C06. C16 uses conventional 7/8 in socket screws with washers. Check full locknut engagement, actual seating and usable tapped depth.",
        size=9.6,
        lead=13.4,
    )
    p.h("Direct camera on three locked feet · powered check on page 28")
    p.par(
        f"Custom aluminum totals {model['fabricated_al_kg']:.2f} kg. The estimated base with batteries is {base['kg']:.2f} kg (screening bounds {base['low']:.2f}–{base['high']:.2f} kg). The low-case moment ratio is <b>{model['level_static_ratio']:.3f} on level ground</b> and <b>{model['tilt_and_8Nm_ratio']:.4f} at 0.2° with an 8 N·m disturbance</b>. Target 1.50. The 4.8 kg NERO carries 3 kg total tool, adapter and object at 0.68 m radial offset. See page 23.",
        size=9.7,
        lead=13.5,
    )
    p.par(
        "The calculation reserves 5 mm at the foot edge and allows 20 mm outward base-CG offset. It uses the first three arm-link mass bounds and puts all distal mass at 0.70 m. It assumes a rigid, stationary platform, three loaded pads and a held arm pose. Weigh the actual robot, measure all three pad reactions and check joints, deck deflection, wheel loads and stopping behavior before releasing a payload or adding the lift. "
        + a("drills", "Tap-drill reference"),
        size=9.4,
        lead=13.1,
    )


def hardware_audit(p):
    report = json.loads((WORK / "connection_audit.json").read_text())
    hardware = report["hardware"]
    p.section(
        "Shop handoff  /  fit audit",
        "Fasteners, tools and battery retention",
        "These results use the exported Q2B assembly. Fastener head diameter, seat angle and cable or buckle location matter even when two hole centers coincide.",
    )
    p.table(
        ["JOINT", "Q2B GEOMETRY AND FIRST-ASSEMBLY CHECK"],
        [
            (
                "C01 to hangers and ribs",
                "30 top seats, Ø17/32 in at 82°, over Ø17/64 in clearances. Use flush 1/4-20 heads. Seat a sample and check that a straightedge passes over its head before fitting the upper equipment.",
            ),
            (
                "C15 to deck / C16",
                "12 matching 82° heads on top of the three foot plates. Put the washers and locknuts below C01. Six separate bolts for C16 retain their washers above. Check the actual socket, bolt protrusion and wrench swing.",
            ),
            (
                "Contactor plates",
                "Eight flush DIN 7991 M4 heads, up to Ø8 mm at 90°, locate the two C18 plates. Each has a 60 × 48 mm deck interface. Fit contactor terminals and the top cover before marking the supplier-specific mounting holes.",
            ),
            (
                "Sensor bridges",
                "The revised bridge walls clear all six M4 heads. Six Ø9 mm cap openings admit a straight Ø8 mm tool after removing the sensor. Use the short bridge at the indoor tag, then check with the actual driver and connector.",
            ),
            (
                "Sled and gates",
                "C11 is 1/4 in thick. Machine two 1 × 4 1/2 in channels 1/8 in deep on its underside. Each crosses three through-slots. The C12 keeper has 1/32 in running clearance over C11 and 1/8 in lip overlap. Deburr every webbing contact edge.",
            ),
            (
                "Pack end stops",
                "Two C17 angles, 1/2 × 1/2 × 1/16 in by 3 1/4 in long, attach to C11 with four #8-32 screws total. Inside faces are 7 in apart. Size the compliant pads on the actual packs and route all buckles and leads outside the pedestal.",
            ),
            (
                "Purchased C10 joints",
                "Fit twelve "
                + a("c10_lower_screw", "#8-32 × 3/4 in 82° flat heads")
                + " below C01 before fitting C06. Above, fit twelve "
                + a("c10_upper_screw", "#8-32 × 1/2 in socket heads")
                + " and twelve "
                + a("c10_washer", "#8 flat washers")
                + ". Check washer OD ≤7/16 in and thickness 1/32–1/16 in. Insertion is 1/4–11/32 in. "
                + a("raf_threads", "RAF blind tap depth is 7/16 in")
                + ". Gauge both ends and confirm clamp-up on receipt.",
            ),
        ],
        [120, 408],
        size=9.5,
        pad=4.1,
    )
    p.h("Pack and arm installation sequence")
    p.par(
        f"Fit low-profile M5 fasteners from below C02 while the plate and arm are supported off the chassis. Four head envelopes up to Ø10 × 3.2 mm and four separate 20 × 1.25 mm webbing loops cleared. Bare pack-to-plate space is {hardware['pack_to_plate_mm']:.2f} mm. Allowing for a head and one layer of web leaves {hardware['minimum_vertical_allowance_with_web_and_arm_head_mm']:.2f} mm (0.18 in) vertically. Confirm the actual heads, thread engagement, lead exits and swollen-pack rejection criteria.",
        size=9.7,
        lead=13.5,
    )
    p.note(
        "First article for Clemson",
        "Use the undrilled wheel-side C05 in folder 07 for the pilot. The C05 marked FIT_REFERENCE_ONLY in folder 02 illustrates the mating envelope. Bring the wheel, actuator, packs, straps, selected screws and sockets to the fitting appointment. Record actual dimensions and photograph the assembled joints.",
    )
    p.par(
        a("inch_flat", "82° socket flat-head dimensions")
        + "   ·   "
        + a("metric_flat", "DIN 7991 M4 geometry")
        + "   ·   "
        + a("armmanual", "AgileX arm mounting"),
        size=9.1,
        lead=12,
    )


def equipment_audit(p):
    p.section(
        "Shop handoff  /  bought-in equipment",
        "How each module attaches",
        "The dimensions below refer to the named revisions. Bring the delivered modules, mounting ears and cable plugs before machining a different footprint.",
    )
    p.table(
        ["MODULE AND SUPPORT", "INTERFACE AND WHAT TO VERIFY"],
        [
            (
                "NERO / C02",
                "Four M5 on a 70 mm square. Confirm the delivered arm’s thread depth, allowable engagement and the base connector path. Four M8 pillars preserve the 114 × 156 mm future lift interface.",
            ),
            (
                "Pi 5 / ESP32 / C07",
                "Pi 5 uses four M2.5 standoffs on 58 × 49 mm centers. Two M3 fasteners 66 mm apart secure the ESP carrier to C07. Fit the actual Amazon board on insulation with retainers clear of the pins, USB sockets and external antenna.",
            ),
            (
                "D435 / indoor UWB",
                "Direct D435 uses the 1/4-20 tripod screw. The powered option uses two rear M3 screws (page 26). The UWB upright bolts to its short bridge with two M3 on 44 mm centers. Transfer the actual tag holes to the blank upright and fit 4 mm insulating spacers.",
            ),
            (
                "BNO085 / regulator",
                "C01 has four M2.5 standoff taps at 20.32 × 17.78 mm for the Adafruit board. The Pololu D36V50F12 uses three M2 supports on three corners of a 21.082 mm square. Check orientation, solder clearance and connector strain relief.",
            ),
            (
                "RTK and GNSS",
                "C09 fits the SparkFun ZED-F9P SMA board, four M3 on a 38.1 mm square. C13 has a Ø11/16 in × 9/32 in deep recess for the ground plate’s underside 1/4-20 welded nut. Check the nut and head against the actual plate, bolt and coax.",
            ),
            (
                "Arm supply / Orion",
                "C08 holds the SD-200B-24 above, four M4 on 150 × 50 mm with ≤5 mm penetration. The metal-cased Orion hangs below C08 on two 3/8 in aluminum spacers. Its two Ø0.188 in ears use 6.52 in centers. Check ear thickness, screw engagement, connector exit and cooling on the actual unit.",
            ),
            (
                "Brake / contactors",
                "The screw-terminal ODrive board uses four M3 at 60 × 44 mm. Its optional heat spreader uses four M4 at 70 × 70 mm and needs an adapter. Mark actual EV200 flange holes on the two C18 blanks. Inspect the reverse side of every new hole.",
            ),
            (
                "Emergency stop / enable",
                "Schneider’s XB5AS8442 clamps on 1–6 mm stock. C01 has a Ø22.5 mm hole over a Ø2 1/4 in underside recess, 3/8 in deep. The resulting 1/8 in (3.175 mm) face accepts the collar. Clock the block, fit the anti-rotation feature to the supplied operator and check the terminals. Put the separate enable in a wired operator box with a compatible lid, gland and cable restraint.",
            ),
        ],
        [120, 408],
        size=9.2,
        pad=3.6,
    )
    p.h("Parts that still need a measured mount")
    p.par(
        "Locate the Pi power board, CAN transceiver, brake-resistor heat sink, fuse holders, insulating covers, and switch hardware against the delivered units. C07/C09 have auxiliary holes for local adapters. Make a removable plate when an actual pattern differs. Check underside switch bodies, lug bend radius, cooling airflow and lift-out with all harnesses fitted.",
        size=9.5,
        lead=13,
    )
    p.par(
        a("dcspec", "MEAN WELL case drawing, p. 3")
        + "   ·   "
        + a("imu_pcb", "Adafruit PCB")
        + "   ·   "
        + a("aux_dims", "Pololu drawing")
        + "   ·   "
        + a("rtk_dims", "SparkFun RTK")
        + "   ·   "
        + a("antenna_plate", "Ground plate")
        + "   ·   "
        + a("clampdoc", "ODrive mounts")
        + "   ·   "
        + a("stop_drawing", "Schneider clamping range, pp. 4–5"),
        size=9.1,
        lead=13,
    )


def operation_audit(p):
    audit = json.loads((WORK / "connection_audit.json").read_text())["arm_samples"]
    degrees = ", ".join(f"{item['degrees'][0]:+d}°" for item in audit["colliding"])
    assert all(item["degrees"][1:] == [95, 90] for item in audit["colliding"])
    p.section(
        "Shop handoff  /  integration and motion",
        "Arm clearance and electrical interfaces",
        "The fixed-pedestal arm test uses the manufacturer’s joint transforms and conservative link envelopes. The load rating, wiring and permitted paths require as-built measurements.",
    )
    p.note(
        f"Direct camera · {audit['clear']}/{audit['tested']} clear     Powered camera · 79/{audit['tested']} clear",
        f"At J2 = +95° and J4 = +90°, both mount options intersect at J1 = {degrees}. With the powered camera, link 4 also hits the D435 at J1/J2/J4 = −60°/+90°/+45°. Keep the arm and tool clear of these regions and their approaches. The other four joints were zero.",
        True,
    )
    p.par(
        f"Samples used 11 J1 settings from −150° to +150° in 30° steps and eight J2/J4 pairs. All eleven horizontal samples (J2 = 90°, J4 = 0°) cleared. Shortening the UWB bridge by 1/2 in gives {audit['link4_to_UWB_at_60_90_45_mm']:.1f} mm between link 4 and the radio envelope at J1/J2/J4 = 60°/90°/45°. Screen continuous paths, self-collision, tool, cable loops and stopping travel before commanding motion. Test with the arm supported and a reachable stop.",
        size=9.6,
        lead=13.3,
    )
    p.table(
        ["CIRCUIT", "CONNECTION AND ACCEPTANCE"],
        [
            (
                "Battery and stop",
                "Feed BMS/control power from its own fused, correctly rated branch after the service isolator and before K0. Orion discharge-enable sinks at most 175 mA. Use a low-input-current coil driver rated for EV200 pull-in, correct polarity and release time. Hardware stop opens K1 and its precharge bypass. Test manual restart, unplugged control and each contactor independently.",
            ),
            (
                "Drive regeneration",
                "After K1, feed the traction-only branch into clamp IN. OUT feeds the individually protected drives. R terminals feed a suitably heat-sunk brake resistor. Carry the NERO on a separate 24 V branch. Scope the clamped bus, arm rail, backfeed and resistor energy during braking, K1 opening and K0 opening before releasing the stop circuit.",
            ),
            (
                "Power under load",
                "8S packs give 29.6 V nominal, 33.6 V full and 296 Wh nominal. SD-200B-24 accepts 19–36 V and supplies 24 V at 8.4 A nominal. Check loaded cell voltages, arm transients, USB rail sag, thermal derating and inrush with full and low packs. Enclose electronics for greenhouse condensation and retest temperatures after installing covers.",
            ),
            (
                "Data and torque",
                "Assign the two Pi USB 3 ports to the D435 and RTK, the two USB 2 ports to UWB and the separate AgileX USB-to-CAN. Link Pi and ESP over 3.3 V UART with shared signal ground and separate regulated power. ESP TWAI connects through the transceiver to three drives and two 120 Ω ends. Use SPI for the IMU. Verify pin mux, USB power, encoder signs, motor current and calibrated wheel torque.",
            ),
        ],
        [108, 420],
        size=9.2,
        pad=4.0,
    )
    p.h("Before autonomous travel or lifting a load")
    p.par(
        "A single forward D435 leaves the sides and rear unobserved. Restrict autonomous travel to directions with validated obstacle coverage, or add sensors and repeat stopping-distance tests. With the arm stowed, measure the swept footprint in the actual aisle. For parked work, lock and load all three feet. Measure foot reactions, deck and foot-bracket deflection and arm-base fasteners with a restrained dummy at the actual tool offset. Establish the permitted load and trajectories from those results.",
        size=9.6,
        lead=13.3,
    )
    p.par(
        a("armmanual", "NERO manual")
        + "   ·   "
        + a("https://www.orionbms.com/manuals/pdf/jr2_operational_manual.pdf", "Orion output, p. 18")
        + "   ·   "
        + a("te_coil", "TE EV200")
        + "   ·   "
        + a("clampdoc", "Clamp terminals and limits")
        + "   ·   "
        + a("dcspec", "SD-200 ratings"),
        size=9,
        lead=12,
    )


def print_trays(p):
    audit = json.loads((WORK / "connection_audit.json").read_text())
    slices = json.loads((WORK / "tray_slices.json").read_text())
    bms = audit["orion_carrier"]
    p.section(
        "Fabrication  /  Bambu Lab P1S",
        "Print and fit C07 and C09",
        "Make one of each in unfilled Bambu PETG HF. Each tray measures 9 3/4 × 5 × 1/2 in (247.65 × 127 × 12.7 mm). The two views show the underside in its printing orientation.",
    )
    top = p.y
    for i, (code, label) in enumerate(
        (("C07", "Compute · Pi 5 and ESP32"), ("C09", "Navigation · RTK and low-voltage modules"))
    ):
        left = M + i * (BODY / 2 + 2)
        p.box(left, top, BODY / 2 - 3, 113, BG)
        p.img(WORK / f"{code}_tray.png", left + 2, top + 2, BODY / 2 - 7, 90)
        p.label(left + 8, top + 95, f"{code}  /  {label}", 8.4, "Head", MUTED)
    p.y = top + 123
    p.table(
        ["ORDER", "WHAT TO DO"],
        [
            (
                "1  Prepare the P1S",
                "Use the stock 0.4 mm nozzle, textured PEI plate and Bambu PETG HF preset. Dry the spool per the material sheet (65 °C for 8 h in a suitable forced-air filament dryer). Print one tray at a time. Import the mm STL at 100%, factory orientation, large equipment face on bed and ribs up.",
            ),
            (
                "2  Slice and print",
                "Use 0.20 mm Standard, 5 walls, 5 top and 5 bottom layers, 35% gyroid, supports off, outer brim 3 mm, brim gap 0.1 mm and no skirt. Center the long side across X. Inspect the preview including the cutter exclusion. Let the part cool on the plate before removing the brim.",
            ),
            (
                "3  Inspect the fit",
                "Prototype targets: both post pitches within ±0.3 mm of 228.6 × 107.95 mm and unloaded bow ≤0.5 mm. Fit the four Ø1/2 in C10 posts to each tray. All seats must bear and all #8-32 screws must hand-start. Use flat washers up to Ø7/16 in and snug without crushing the skin. Threads engage the metal posts.",
            ),
            (
                "4  Fit equipment",
                "Fit Pi/ESP to C07 and RTK/Pi PD to C09 on insulating standoffs. Keep open the fan intake, antenna and connector exits. Restrain harnesses on the chassis. With actual devices and cables fitted, trial a 4 in lift with the NERO removed. Record tray sag at the hottest measured service temperature; trial limit ≤1 mm at center. Recheck after sustained loading and a cool-down.",
            ),
        ],
        [100, 428],
        size=9.15,
        pad=4.3,
    )
    p.h("Install the BMS on the aluminum power tray")
    p.par(
        f"With C08 off the robot, attach the SD-200B above first. Invert the metal-cased Orion below on two aluminum Ø3/8 × 3/8 in spacers, Ø4.5 mm through. Use its two ears on 6.52 in centers. Trial M4 × 18 screws with 1 mm washers. A 3 mm ear gives {bms['usable_screw_engagement_mm']:.2f} mm thread in a 4.76 mm plate. Gauge each stack so the screw clears the converter above. Disconnect and support the cassette before service.",
        size=9.4,
        lead=12.9,
    )
    p.par(
        f"The CAD case is {min(bms['to_printed_trays_mm'].values()):.0f} mm from the nearer printed tray. Route its harness on the metal side, clear of flammables. For spray or condensation, use a suitable enclosure. Review heat removal for 12 W balancing and 35 W fault dissipation. Recheck fit, weight and hot-load sag for ABS, ASA or fiber-filled stock. "
        + a("orion_install", "Orion mounting, p. 9")
        + " · "
        + a("p1s_spec", "P1S specifications")
        + " · "
        + a("petg_spec", "PETG HF material sheet")
        + ".",
        size=9.2,
        lead=12.5,
    )
    p.par(
        f"Bambu Studio estimates {slices['C07']['estimated_time']} for C07 and {slices['C09']['estimated_time']} for C09. Both slices fit the bed with their brims. The parts budget is on page 29.",
        size=9,
        lead=12,
    )
    top = p.y
    p.box(M, top, BODY, 67, BG)
    p.box(M + 31, top + 3, 152, 14, "#597985")
    p.box(M + 15, top + 17, 184, 4, "#a5b5b8")
    for x in (M + 40, M + 170):
        p.box(x, top + 21, 5, 7, "#87969b")
    p.box(M + 36, top + 28, 143, 3, "#515c62")
    p.box(M + 48, top + 30, 119, 22, "#515c62")
    p.label(M + 15, top + 53, "C08 side section · schematic", 8, "Head", MUTED)
    p.label(M + 211, top + 1, "SD-200B above the 3/16 in aluminum plate", 8.6, "Head", INK)
    p.label(M + 211, top + 17, "Two metal spacers give a 3/8 in air gap.", 8.6, "Body", INK)
    p.label(M + 211, top + 32, "Orion mounting ears face up. Fasten from below.", 8.6, "Body", INK)
    p.label(
        M + 211,
        top + 47,
        f"Modeled case-to-deck clearance {bms['case_to_deck_mm']:.1f} mm.",
        8.6,
        "Body",
        INK,
    )
    p.y = top + 74


def print_loading(p):
    cad = final_checks()
    fit = json.loads((WORK / "connection_audit.json").read_text())
    rev, screen = cad["tray_revision"], cad["screen"]
    prev = rev["previous_screen"]
    old, new = prev["base_kg"]["kg"], screen["base_kg"]["kg"]
    p.section(
        "Verification  /  fixed pedestal",
        "Tray weights and NERO stability",
        "These direct-camera estimates include both owned batteries. The NERO mounts on C02 and four C03 pillars. All three parked feet carry load. See page 28 for the powered-camera weight and stability.",
    )
    rows = []
    for code, desc in (("C07", "Compute tray"), ("C09", "Navigation tray")):
        rows.append(
            (
                code + " · " + desc,
                f"{fit['printed_trays'][code]['previous_g']:.2f} g",
                f"{rev['slices'][code]['part_g']:.2f} g",
            )
        )
    rows += [
        ("Two trays installed", f"{rev['previous_pair_g']:.2f} g", f"{rev['retained_pair_g']:.2f} g"),
        (
            "Purchased C10 posts · 12 total",
            "Included in CNC metal",
            f"{screen['purchased_c10_lot_kg']['kg']:.3f} kg est.",
        ),
        (
            "Custom fabricated aluminum",
            f"{prev['fabricated_al_kg']:.2f} kg",
            f"{screen['fabricated_al_kg']:.2f} kg",
        ),
        ("Base with batteries, before arm", f"{old:.2f} kg", f"{new:.2f} kg"),
        ("Complete robot with 4.8 kg NERO", f"{old + 4.8:.2f} kg", f"<b>{new + 4.8:.2f} kg</b>"),
        ("Robot carrying 3 kg total at wrist", f"{old + 7.8:.2f} kg", f"<b>{new + 7.8:.2f} kg</b>"),
        (
            "Parked moment ratio · level",
            f"{prev['level_static_ratio']:.4f}",
            f"{screen['level_static_ratio']:.4f}",
        ),
        (
            "Parked moment ratio · 0.2° tilt and 8 N·m",
            f"{prev['tilt_and_8Nm_ratio']:.4f}",
            f"<b>{screen['tilt_and_8Nm_ratio']:.4f}</b>",
        ),
    ]
    p.table(
        ["CONFIGURATION", "Q2A / METAL TRAYS", "Q2B / PRINTED TRAYS"],
        rows,
        [260, 131, 137],
        size=9.4,
        pad=4.0,
    )
    p.par(
        f"The prints save {rev['tray_pair_saving_g']:.2f} g excluding brims. The RAF posts add {rev['c10_nominal_gain_g']:.1f} g per set of twelve. The deck changes by {rev['c10_deck_net_gain_g']:+.1f} g including the C10 seats, cable passages and saddle pads. With the BMS spacers and C08 taps, Q2B saves {rev['net_robot_saving_g']:.0f} g over Q2A. Estimated horizontal CG shift from an initially centered base is {rev['centered_base_cg_shift_estimate_mm']:.1f} mm.",
        size=9.5,
        lead=13.2,
    )
    p.note(
        "The adverse calculation has little reserve",
        f"The 1.50 target needs at least {screen['adverse_minimum_base_kg']:.3f} kg base mass under these assumptions. The low bound is {screen['base_kg']['low']:.3f} kg, about {1000 * rev['low_mass_above_adverse_min_kg']:.0f} g above that threshold. Weigh the twelve bare RAF posts together. The screen assumes 0.360–0.420 kg for the lot. Recalculate if outside this range. The low case omits the printed trays and BMS spacers. Confirm actual base weight and all three foot reactions before full reach.",
        True,
    )
    p.par(
        "Wrist reach is 0.580 m (22.8 in). The 3 kg includes gripper, adapter and object, with combined center up to 0.680 m (26.8 in) from the base axis. The model assumes ≤20 mm base-CG offset, 5 mm foot-edge reserve, locked feet and a held pose. Weigh the base on three scales. Compute CG from the reaction-weighted pad centers. If outside 20 mm, rebalance or recalculate the envelope. Repeat toward each edge with a restrained arm and dummy load (page 12).",
        size=9.5,
        lead=13.2,
    )
    p.par(
        f"The STEP verifies eight post seats and {sum(v['verified_lower_accesses'] for v in fit['printed_trays'].values())} lower fastener access locations on C07/C09. The equipment faces are 1/8 in above the posts. Page 21 lists the arm pose exclusions for each camera. Check actual tool paths, wiring, greenhouse temperature and sustained tray deflection.",
        size=9.3,
        lead=12.8,
    )
    p.h("Record on the first print")
    p.par(
        "Record each part’s filament, print settings, installed mass, hole pitches and maximum bow. With the real modules powered, log the hottest tray location, the BMS case temperature and loaded center deflection after a representative greenhouse work cycle. Inspect the post seats for creep after cooling. Use these measurements to release this material and fastener stack. Fiber-filled variants require compatible wear-resistant printer hardware and a new fit and thermal trial.",
        size=9.4,
        lead=13.2,
    )


def wiring_layout(p):
    p.section("Harness installation · shop reference", "Where the cables attach",
              "C01 top view, in the same inch coordinates as the CNC profiles. The drive-1 wheel is at +X. Both faces use the top-view datum.")
    deck = json.loads((WORK / "deck_view.json").read_text())
    fit = json.loads((WORK / "connection_audit.json").read_text())["wiring"]
    y0 = p.y
    p.box(M, y0, BODY, 299, BG)
    scale = 9.3

    def pt(x, y):
        return M + 108 + x * scale, y0 + 149 - y * scale

    def polygon(xys, fill):
        path = p.c.beginPath()
        for i, (x, y) in enumerate(xys):
            xx, yy = pt(x, y)
            (path.moveTo if i == 0 else path.lineTo)(xx, H - yy)
        path.close()
        p.c.setFillColor(C(fill))
        p.c.setStrokeColor(C(LINE))
        p.c.drawPath(path, fill=1, stroke=1)

    polygon(deck["outline"], "#e0e6e3")
    polygon([(-9.875, -2.375), (3.125, -2.375), (3.125, 2.375), (-9.875, 2.375)], "#bdc8d0")
    polygon(
        [
            (-3.5, -2.5),
            (-2.5, -3.5),
            (2.5, -3.5),
            (3.5, -2.5),
            (3.5, 2.5),
            (2.5, 3.5),
            (-2.5, 3.5),
            (-3.5, 2.5),
        ],
        "#cbd6d0",
    )
    polygon([(-7.58, 5.94), (-5.82, 5.94), (-5.82, 8.27), (-7.58, 8.27)], "#d9a391")
    for name, seq in {**wire.ROUTES, **wire.LOCAL_ROUTES}.items():
        color = "#8e4a1c" if name.startswith("Power") else TEAL if name.startswith("Signal") else "#465688"
        p.c.setDash([2.7, 2] if name.startswith("Under") else [])
        points = [pt(*point) for point in wire.route_xy(seq)]
        for left, right in zip(points, points[1:]):
            p.line(*left, *right, color, 1.4)
        p.c.setDash([])
    for key, coords in {**wire.SADDLES, **wire.DROPS}.items():
        x, y = pt(*coords[:2])
        col = "#8e4a1c" if key.startswith("P") else TEAL if key.startswith("S") else "#465688"
        p.c.setStrokeColor(C(col))
        p.c.setFillColor(colors.white if key.startswith("D") else C(col))
        p.c.circle(x, H - y, 3.7 if key.startswith("D") else 2.1, fill=1, stroke=1)
        # Keep busy western drops readable; the dimensioned overlay carries every ID.
        if key.startswith(("D", "U")):
            dx, dy = {
                "D1": (1, 4),
                "U1": (4, -10),
                "D2": (-14, -5),
                "U2": (-13, -12),
                "D3": (-16, -4),
                "U3": (-10, 3),
            }[key]
            p.label(x + dx, y + dy, key, 7.2, "Head", col)
        else:
            exterior = (key.startswith("P") and coords[1] > 0) or (key.startswith("S") and coords[1] < 0)
            p.label(x + 2, y - 9 if exterior else y + 1, key, 6.3, "Head", col)
    p.label(*pt(-0.2, 0.6), "C02", 6.4, "Head", MUTED, "center")
    p.label(*pt(-7.2, 0.9), "Sled", 6.7, "Head", MUTED, "center")
    p.label(*pt(-9.2, -11.4), "+X  →  drive 1", 7.1, "Head", MUTED)
    xx = M + 253
    p.label(xx, y0 + 12, "Installed locations", 12, "Head", TEAL)
    for i, (title, detail, col) in enumerate(
        [
            ("P1–P10  ·  power saddles", "Battery, protected branches, drives and arm supply.", AMBER),
            ("S1–S9  ·  data saddles", "CAN, USB, IMU and navigation leads.", TEAL),
            ("D1–D3  ·  protected drops", "One snap-in bushing at each drive.", "#465688"),
            ("U1–U3  ·  underside saddles", "Anchor the motor pigtail to the stationary chassis.", "#465688"),
        ]
    ):
        yy = y0 + 38 + i * 42
        p.label(xx, yy, title, 9.1, "Head", col)
        p.par(detail, x=xx, top=yy + 13, w=256, size=8.4, lead=10.7)
    p.par(
        "Gray strip = sled withdrawal. Terracotta = brake resistor envelope. Solid lines run above C01. Dashed lines run underneath. The full-size overlay in folder 10 labels every saddle.",
        x=xx,
        top=y0 + 211,
        w=254,
        size=8.8,
        lead=12,
    )
    p.par(
        "Origin at arm center · inch DXF · top view of both faces",
        x=M + 10,
        top=y0 + 281,
        w=BODY - 20,
        size=7.9,
        lead=10,
        color=MUTED,
    )
    p.y = y0 + 309
    p.step(
        "1  Machine C01 and fit the hardware",
        "Use the C01 CNC DXF. Drill #29 and tap 22 × #8-32 through the full 1/2 in lands. Install 19 saddles on top and U1–U3 below with #8-32 × 3/8 in pan heads. At D1–D3 bore Ø1 in through the 3/16 in pocket floors. Lightly deburr and insert Heyco 3108 from above. Gauge the fit in pocketed scrap first. "
        + a("heyco", "Heyco panel and bore dimensions")
        + ".",
    )
    p.step(
        "2  Set the bundle size before cutting the leads",
        "Finished envelopes including sleeve are 5/8 in for power and 1/2 in for signal. At each bushing the combined drive branch and CAN must fit within 9/16 in. Check the largest connector against the 19.4 mm opening before crimping. Use the manufacturer’s breakout if a plug cannot pass. Keep the fixed motor tail inboard of the rotating wheel.",
    )
    p.par(
        f"At the modeled bundle sizes the closest main power/data jackets are {fit['main_power_signal_jacket_gap_in']:.2f} in apart. The tightest fixed clearance is 0.087 in (2.2 mm) at the auxiliary regulator. Confirm clearance, connector bends and resistor temperature on the built harness. See page 25.",
        size=9.1,
        lead=12.4,
    )


    p.table(
        ["BRANCH","TOP SADDLES AT DRIVE EXIT","THROUGH C01 / UNDERSIDE"],
        [(f"Drive {i}", pair, f"D{i} bushing → U{i} saddle → stationary motor case")
         for i,pair in enumerate(("P5 and S5", "P10 and S6", "P1 and S1"),1)],
        [73,184,271], size=8.6, pad=2.5,
    )


def wiring_cart(p):
    p.section(
        "Harness installation · U.S. purchasing",
        "Cable-management shopping list",
        "Order quantities include spares and full reels. Prices are estimated merchandise totals in U.S. dollars before freight and tax.",
    )
    lines = []
    for part, qty, cost, key, seller, alt, alt_label in WIRE_CART:
        links = a(key, seller) + (" · " + a(alt, alt_label) if alt else "")
        lines.append((part, qty, links, f"${cost:,.2f}"))
    lines.append(("<b>Estimated order</b>", "", "", f"<b>${WIRE_TOTAL:.2f}</b>"))
    p.table(
        ["PART / ORDERING NUMBER", "QUANTITY / USE", "U.S. SOURCE", "AMOUNT"],
        lines,
        [214, 145, 102, 67],
        size=9.1,
        pad=3.5,
    )
    p.step(
        "3  Dress power and data by circuit",
        "Keep each DC supply and return together along P. Protect the two-pack series link, balance taps and thermistors at the sled. Use keyed disconnects and the page 11 Orion sequence. Carry K1 traction power through the clamp to the three separately fused drives. Keep the resistor leads short and the sleeve outside its hot airflow. Route the separate 24 V C08 branch to a fixed strain relief at the NERO pedestal and follow the OEM moving harness.",
    )
    p.par(
        "Use S for ESP32 drive CAN, the separate AgileX arm CAN, and Pi peripherals. Wire the drive CAN as one twisted-pair bus with 120 Ω only at its two physical ends. Keep device stubs short. The drawn lines allocate space for conductors. Route D435 USB 3 and RTK coax without sharp bends or crushing ties. Secure the DWM, IMU and stop/enable leads and label both ends by circuit and connector. "
        + a("can_network", "TI CAN cabling")
        + ".",
        size=9.4,
        lead=12.8,
    )
    p.step(
        "4  Check access with power isolated",
        "Give each C07/C08/C09 plug enough accessible slack to release its latch before lifting the tray 4 in. Park the disconnected leads on the fixed side. Release all sled plugs per the battery sequence before withdrawing it 16 1/2 in. Trim ties flush, rotate each wheel by hand, cycle the feet and sweep the supported arm through its approved poses. No connector should carry cable tension.",
    )
    p.par(
        "With the harness dressed, verify pinout, insulation, CAN termination and stop/reset, then monitor bus errors, USB dropouts, voltage drop and brake-resistor temperatures under load. Reweigh the assembled chassis and check foot reactions before loaded arm work. Confirm branch wire gauges, terminal sizes, fuses and lengths against the actual loads and vendor drawings before ordering cut wire.",
        size=9.1,
        lead=12.4,
    )


    p.h("At the bench")
    p.par("Test one actual CubeMars power/CAN lead and its connector at a 3/16 in test panel before releasing the deck. Use a light pull to check the bushing latch and both saddle anchors. Avoid overtightening ties on USB and coax. Support removable-plate leads above the fixed trunks and position unplugged connectors clear of the battery path. Measure cut lengths with string around the actual bends. The split wrap leaves enclosure entries and connectors exposed; specify the matching gland at each outdoor enclosure.",size=9.4,lead=12.8)


def camera_mount(p):
    p.section(
        "Modular camera  /  station 2",
        "Choose the D435 mount",
        "Both versions fasten to the same two tapped M4 holes, 80 mm (3.150 in) apart, on the forward sensor station. The aluminum deck accepts either version.",
    )
    top = p.y
    p.img(CAMERA_WORK / "camera_compare.png", M, top, BODY, 167)
    p.label(M + BODY * 0.27, top + 166, "Direct bridge", 9.5, "Head", TEAL, "center")
    p.label(M + BODY * 0.73, top + 166, "Two-axis mount", 9.5, "Head", TEAL, "center")
    p.label(
        M + BODY * 0.5,
        top + 182,
        "Both views show the D435. The direct model has a simplified optical face.",
        8,
        "Body",
        TEAL,
        "center",
    )
    p.y = top + 196
    p.table(
        ["INSTALLED DETAIL", "DIRECT", "POWERED"],
        [
            ("P1S parts, one of each", "Direct_bridge_P1S_mm", "CAM01 bridge, CAM02 carriage, CAM03 cradle"),
            ("Level lens height above rolling floor", "0.262 m  /  10.32 in", "0.292 m  /  11.50 in"),
            (
                "Camera retention",
                "One length-checked 1/4-20 tripod screw",
                "Two M3 × 6 mm rear screws on 45 mm centers",
            ),
            ("Retained PETG HF", "48.70 g", "36.31 + 7.62 + 10.11 = 54.04 g"),
        ],
        [160, 158, 210],
        size=9.4,
        pad=4,
    )
    p.h("Install or swap the module")
    p.par(
        "<b>1.</b> Park the robot, isolate power and unplug the camera. Undo both M4 deck screws and lift off the station. Keep the second tall bridge under the GNSS antenna in place. For the direct build, install the plain bridge and the D435 with the tripod screw. Gauge screw projection and verify the camera resists rotation.",
        size=9.5,
        lead=13,
    )
    p.par(
        "<b>2.</b> For the powered build, print the three STLs in their supplied orientation on the P1S. Use 0.4 mm nozzle, 0.20 mm layers, five walls, 35% gyroid, five top/bottom layers and a 3 mm brim. Enable normal supports for CAM01 and the optional direct print. Remove them from the screw seats and service openings.",
        size=9.5,
        lead=13,
    )
    p.par(
        "<b>3.</b> On the bench, fasten the pan servo case to CAM01 with four supplied M2 × 8 tapping screws from below. Index the horns at electrical center. Fasten CAM02 to the pan horn with four M2 × 6. Attach the tilt case to CAM02 with four M2 × 8, then attach CAM03 to the tilt horn with four M2 × 6. Fit the I/O carrier before bolting the assembly to C01.",
        size=9.5,
        lead=13,
    )
    p.par(
        "<b>4.</b> Secure the camera to CAM03. Across a 1/8 in printed wall, M3 × 6 enters 2.83 mm nominally. Measure the actual stack and use a thin washer if needed to stay at or below RealSense’s 3 mm maximum. ROBOTIS limits horn engagement to 3 mm. Check both screw sets against the delivered parts. "
        + a("d435_dims", "D435 drawing")
        + " · "
        + a("cam_frame_drawing", "X330 drawing")
        + ".",
        size=9.5,
        lead=13,
    )


def camera_cart(p):
    p.section(
        "Modular camera  /  U.S. purchasing",
        "Power and wire the moving camera",
        "Buy this kit when fitting pan and tilt. The direct build needs the camera, its USB 3 cable, the plain bridge and one tripod screw.",
    )
    p.table(
        ["POWERED KIT", "U.S. SOURCE AND ORDER BASIS", "USD"],
        [
            (
                "2 × ROBOTIS XL330-M288-T",
                a("cam_servo", "ROBOTIS America")
                + " · 902-0163-000, $27.49 each. Includes horns, case/horn screws and an X3P 180 mm lead per actuator.",
                "54.98",
            ),
            (
                "1 × Pololu D24V50F5 #2851",
                a("cam_reg", "Pololu") + " · 5 V, nominal 5 A. " + a("cam_reg_alt", "Distributor list") + ".",
                "32.95",
            ),
            (
                "1 × UART buffer and PCB parts",
                a("cam_buf", "DigiKey · TI SN74LVC1G125DBVR")
                + " · "
                + a("cam_pcb", "Adafruit SOT-23 adapter")
                + ". Includes blank board, 4.7 kΩ and 10 kΩ resistors, 0.1 µF bypass and headers. Estimate.",
                "10–20",
            ),
            (
                "1 × right-angle USB 3 A to C",
                a("cam_cable", "Newark · L-com U3A00075-1M")
                + " · "
                + a("cam_cable_alt", "RS Americas")
                + ". Select rearward cable exit. First-article price allowance.",
                "25–50",
            ),
            (
                "1 × small-parts allowance",
                a("screws", "McMaster-Carr")
                + " · M3 fasteners, keyed connectors, branch fuse/holder, lead wire and soft ties. Two deck M4 reused. Filament on page 29.",
                "8–18",
            ),
            (
                "<b>Optional kit total</b>",
                "Merchandise before tax and shipping. D435 purchased once for either mount.",
                "<b>130.93–175.93</b>",
            ),
        ],
        [159, 283, 86],
        size=9.1,
        pad=4,
    )
    p.h("Servo power and feedback")
    p.par(
        "Feed the #2851 from the fused 12 V auxiliary branch. Send its 5 V and return through a keyed disconnect to the two X330s. Keep servo power off Pi USB. Two motors can draw 2.94 A combined at stall (1.47 A each). At 85% converter efficiency that is about 1.45 A additional at 12 V. Verify thermal headroom with the Pi running and both axes moving. Size wiring, connector and branch protection together.",
        size=9.5,
        lead=13.2,
    )
    p.par(
        "The XL330 data bus uses 3.3 V logic. Use a spare ESP32-S3 UART and direction GPIO. Power the TI buffer at 3.3 V with 0.1 µF bypass. TX goes to A, Y goes to DATA and ESP RX listens on DATA. Pull DATA up to 3.3 V with 4.7 kΩ and active-low OE up with 10 kΩ. Drive OE low only while transmitting and release after the final stop bit. Share ground with servo power. Follow the three-pin JST pinout and verify unused GPIOs on your ESP board. "
        + a("cam_manual", "ROBOTIS pinout and control table")
        + " · "
        + a("cam_buf_doc", "TI buffer")
        + ".",
        size=9.5,
        lead=13.2,
    )
    p.par(
        "Make a 1 1/2 × 7/8 in insulating PCB carrier with two Ø3.4 mm holes on 1 1/4 in centers. Tap both CAM01 bosses M3 and fit short M3 screws. Mount the regulator low with insulation below. Keep the dressed board and connectors within 1.24 in (31.5 mm) above the deck, about 0.49 in (12.45 mm) above its two seats. Dry-fit the board and wires under the bridge before attaching the module to C01.",
        size=9.5,
        lead=13.2,
    )
    p.par(
        "Take D435 USB 3 directly to the Pi. Dress a loose loop at each axis, anchor the moving jacket to a CAM03 rear slot and the fixed jacket to a signal saddle. Keep tension off the USB socket. Check the cable maker’s repeated-motion radius and cycle life for the required duty. For continuous scanning, qualify a flex-rated right-angle assembly against the same clearance and USB tests.",
        size=9.5,
        lead=13.2,
    )


def camera_checks(p):
    fit = json.loads((CAMERA_WORK / "installation.json").read_text())
    p.section(
        "Modular camera  /  commissioning",
        "Set the view and verify clearance",
        "In Fusion, expand the powered camera and open Joints. Use Drive Joint for each axis. To inspect the direct option, hide the powered group and show Camera - direct mount. Both are in the main assembly.",
    )
    p.table(
        ["CAMERA POSE", "LEVEL-TO-FLOOR RANGE*", "LOWEST STEREO RAYS CLEAR"],
        [
            ("Direct, fixed and level", "0.473 m  /  18.6 in", "46 of 61. One imager sees the bridge at center."),
            ("Powered, level", "0.527 m  /  20.7 in", "61 of 61"),
            ("Powered, driving pose 8° down", "0.385 m  /  15.2 in", "61 of 61"),
            ("Powered, 15° down / 10° up", "0.298 / 0.854 m  (11.7 / 33.6 in)", "61 of 61 at each extreme"),
        ],
        [164, 160, 204],
        size=9.2,
        pad=4.4,
    )
    p.par(
        "*Horizontal distance from the lens projection to the first flat-floor intersection of the nominal lower field edge. Rolling chassis datum. Calculated with the D435’s nominal 87° × 58° depth field and the stereo imager locations. Direct-mount center distance is a geometric intersection with partial self-obstruction. Depth validity varies with the stream, sunlight, surface and calibration. "
        + a("d435_fov", "RealSense D435")
        + ".",
        size=9.2,
        lead=12.7,
    )
    p.h("Commission at the bench")
    p.par(
        "<b>1.</b> Set unique servo IDs individually (suggest pan 11, tilt 12). Calibrate true forward and level. Program servo position limits and host clamps of ±25° pan and −15° to +10° tilt, with negative tilt pointing down. Start at low speed/current. At a 0.12 kg moving-load allowance and 40 mm lever, gravity torque is at most 0.047 N·m. Allow 0.025 N·m for cable drag, then measure it. ROBOTIS estimates 0.10 N·m continuous torque at 5 V. Check temperature, backlash and holding error with the actual head.",
        size=9.5,
        lead=13.2,
    )
    p.par(
        "<b>2.</b> With propulsion inhibited, sweep both axes including corners and monitor USB frames, feedback and cable rub. The modeled rotating envelope reserves 3 3/8 in (85.7 mm) radius including the service loop, from 0.238 to 0.323 m above the rolling floor. Its closest fixed neighbor is the isolation-switch reserve at 5.38 mm. Verify plug projection, cable bending, stop-button access and all clearances on the built robot.",
        size=9.5,
        lead=13.2,
    )
    p.par(
        "<b>3.</b> Timestamp the two measured angles alongside each depth frame. Update base → pan → tilt → optical calibration on the Pi. Use measured forward pan and 8° down for validated driving. Stop to scan beyond the driving view, on missing depth, or on stale or implausible joint feedback. Require fresh frames and measured recentering before resuming. Test stopping distance from each allowed approach. The sides and rear need their own validated coverage.",
        size=9.5,
        lead=13.2,
    )
    p.h("NERO arm and three-foot stability")
    p.par(
        "The camera hardware cleared all 66 sampled pan and tilt combinations. The arm cleared 79 of 88 sampled postures. At J1 −60°, J2 +90° and J4 +45° with the other joints at zero, link 4 hits the D435 even with the camera centered. Exclude this fold and check paths approaching it. See page 21.",
        size=9.5,
        lead=13.2,
    )
    p.par(
        f"Powered base with two batteries: {fit['nominal_base_kg']:.2f} kg, or {fit['nominal_with_arm_kg']:.2f} kg with NERO. Estimated gain is 84 g. The parked adverse moment ratio is {fit['powered_adverse_ratio']:.4f} versus {fit['direct_adverse_ratio']:.4f} direct. Both use the page 23 load case. The powered calculation limits added electronics, fasteners and additional harness to 50 g within the stated station envelope. Weigh them, measure loaded pad reactions and recheck CG and the 1.50 target before using 3 kg at the wrist. Dynamic stopping and arm trajectories require physical tests.",
        size=9.5,
        lead=13.2,
    )


def budget(p):
    p.section(
        "Purchase estimate",
        "Remaining fixed-chassis parts budget",
        "Estimated new spending in U.S. dollars. Add the supplier's 12-piece C10 quote to the stated subtotals. The arm and both batteries are on hand.",
    )
    lines = [
        ("Nexus 14125 omni wheel", "3 × $150–225 estimate", 450, 675),
        ("CubeMars AK70-10 with driver", "3 × $565–725 estimate", 1695, 2175),
        ("CNC stock, hardware, pads and straps incl. BMS spacers", "1 allowance; C10 separate", 470, 1100),
        (
            "Bambu PETG HF for trays and small prints",
            "1 × 1 kg spool · " + a("petg_3du", "3D Universe"),
            35.99,
            35.99,
        ),
        ("R-LINK V2 adapter and matching leads", "1 set", 75, 125),
        ("Zeee 4S 10 Ah EC5 battery packs", "2 owned · buy 0", 0, 0),
        ("SkyRC D200neo + charge/balance leads", "1 charger + 4 leads", 155, 200),
        ("Orion Jr 2 CAN, 200 A sensor, harness/setup", "1 configured set", 656, 850),
        (
            "Converters, contactors, coil driver, clamp, stop / enable, fuses, wire and plugs",
            "1 allowance",
            850 - WIRE_TOTAL,
            1350 - WIRE_TOTAL,
        ),
        ("Cable management · seven itemized lines on page 25", "1 cart with spares", WIRE_TOTAL, WIRE_TOTAL),
        ("Pi 5, ESP32, cooler, storage, CAN and IMU", "1 set", 270, 440),
        ("RealSense D435", "1 camera", 375, 411.05),
        ("SparkFun RTK rover, antenna and ground plate", "1 complete kit", 315.95, 337.44),
        ("DWM1001 indoor positioning, supplies and mounts", "1 tag + 4 anchors", 210, 300),
        ("NERO arm and delivered interface", "already owned", 0, 0),
    ]

    def money(lo, hi):
        return f"${lo:,.0f}" if lo == hi else f"${lo:,.0f}–${hi:,.0f}"

    base_lo = sum(r[2] for r in lines)
    base_hi = sum(r[3] for r in lines)
    feet_lo, feet_hi = 180, 500
    sample_lo, sample_hi = (lines[0][i] / 3 + lines[1][i] / 3 for i in (2, 3))
    total_lo, total_hi = base_lo + feet_lo, base_hi + feet_hi
    non_drive_lo, non_drive_hi = total_lo - 3 * sample_lo, total_hi - 3 * sample_hi
    p.table(
        ["PURCHASE LINE", "QUANTITY / BASIS", "LINE TOTAL"],
        [(name, qty, money(lo, hi)) for name, qty, lo, hi in lines]
        + [
            ("C10 · " + a("raf_post", "RAF 1920-832-AL"), "12 finished standoffs", "Supplier quote"),
            ("<b>Base and sensing subtotal</b>", "", "<b>" + money(base_lo, base_hi) + " + C10</b>"),
            ("Three parking assemblies, fasteners and sensing allowance", "1 set", money(feet_lo, feet_hi)),
            (
                "<b>Direct build with parking hardware</b>",
                "",
                "<b>" + money(total_lo, total_hi) + " + C10</b>",
            ),
            ("<b>Powered build with parking hardware</b>", "Add camera kit, p. 27", "<b>"+money(total_lo+CAMERA_KIT[0], total_hi+CAMERA_KIT[1])+" + C10</b>"),
        ],
        [264, 146, 118],
        size=9.05,
        pad=2.7,
    )
    p.h("Budget in stages")
    p.par(
        "Allow "
        + money(sample_lo, sample_hi)
        + " for the <b>first wheel and motor</b>, and "
        + money(3 * sample_lo + lines[2][2] + lines[3][2], 3 * sample_hi + lines[2][3] + lines[3][3])
        + " <b>plus C10</b> for the three drives and mechanical chassis. The stock allowance deducts $14 for the former C10 bar. The full total includes parking hardware, power and sensing."
    )
    p.par(
        "<b>Using supplier quotes.</b> For the direct build, allow "
        + money(non_drive_lo, non_drive_hi)
        + " plus the 12-post quote and three wheel/motor pairs. Add the page 27 kit for powered motion. "
        + a("robot_motor", "RobotShop’s $563.76 motor")
        + " and "
        + a("open_motor", "OpenELAB’s $605.99 motor")
        + " are comparison prices. Use the quoted unit price including any duty or brokerage charged by the seller."
    )
    p.par(
        "<b>Budget separately</b> for paid machining, freight, applicable tax, a gripper, special tooling, premium foot instrumentation and RTK service. Every 10 billed hours at Clemson’s published internal rate adds $600. Replace any duplicated stock amount when MTS supplies the metal. "
        + a("rates", "Clemson rates")
        + ". A separate wheel spindle or vendor hub, if required, adds an unquoted cost. Q2B stock and shop time await Clemson’s quote.",
        size=9.5,
        lead=13.3,
    )


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    p = Guide()
    for page in (
        overview,
        clemson,
        request_page,
        mechanics,
        power_cart,
        instruments,
        register,
        deck_page,
        drive_page,
        assembly,
        electric,
        accept,
        special_orders,
        small_parts,
        us_stock,
        shop_layout,
        parking_drawing,
        checks_page,
        hardware_audit,
        equipment_audit,
        operation_audit,
        print_trays,
        print_loading,
        wiring_layout,
        wiring_cart,
        camera_mount,
        camera_cart,
        camera_checks,
        budget,
    ):
        page(p)
    p.save()


if __name__ == "__main__":
    main()
