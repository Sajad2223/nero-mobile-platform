"""Triangular NERO base. Design coordinates and shop profiles are in millimetres."""

from dataclasses import dataclass, field
from math import cos, sin, pi, sqrt, radians
from pathlib import Path
import json
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import ezdxf
import numpy as np
from OCP.BRep import BRep_Builder, BRep_Tool
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse, BRepAlgoAPI_Common
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepGProp import BRepGProp
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism
from OCP.Bnd import Bnd_Box
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.Quantity import Quantity_Color, Quantity_TOC_sRGB
from OCP.STEPCAFControl import STEPCAFControl_Writer
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Reader
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDocStd import TDocStd_Document
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS, TopoDS_Compound
from OCP.XCAFDoc import XCAFDoc_ColorGen, XCAFDoc_DocumentTool
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec
from shapely.affinity import rotate
from shapely.geometry import Point, Polygon, box as planar_box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/tri_omni_A2"
TEMP = ROOT / "tmp/triangular_A2"
REF = ROOT / "references"
WHEEL_R = 101.6
CONTACT_R = 400.0
ARM_Z = 267
ANGLES = (0, 120, 240)
CASSETTES = (180, 60, -60)
POSTS = [(x, y) for x in (-57, 57) for y in (-78, 78)]
BALLAST = [(x, y) for x in (-104, 104) for y in (-51, 51)]
CORNERS = [(u, v) for u in (-115, 115) for v in (-53, 53)]
SENSOR_BASE = [(330, -40), (330, 40)]
POCKET_DEPTH = 5.0
DECK_RIM = 12.0
DRIVE_LAND_WIDTH = 122.0
RADIAL_TIE_WIDTH = 14.0
BASE_ACCEPTANCE_KG = 21.0
SERVICE_POSE = {"joint2": -0.50, "joint4": 1.10}
EXTENDED_POSE = {"joint2": pi / 2}
MESH_DTYPE = np.dtype([("normal", "<f4", 3), ("tri", "<f4", (3, 3)), ("attr", "<u2")])
COLORS = dict(
    deck="#a7b8bf",
    rib="#83969f",
    armplate="#db9859",
    tray="#b9c7c9",
    motor="#364859",
    wheel="#35414a",
    hub="#d48c52",
    ballast="#607078",
    battery="#365f83",
    polymer="#3c8382",
    board="#387760",
    power="#8b99a0",
    sensor="#424d61",
    lens="#172b42",
    red="#c34938",
    cream="#d7d9d5",
)


def xy(r, t, angle):
    a = radians(angle)
    return (r * cos(a) - t * sin(a), r * sin(a) + t * cos(a))


def cassette_xy(u, v, angle):
    return xy(185 + v, -u, angle)


def radial_frame(angle, r=0, t=0, z=0):
    """Map local radial, tangential, vertical axes to the body frame."""
    a = radians(angle)
    x, y = xy(r, t, angle)
    return np.array([[cos(a), -sin(a), 0, x], [sin(a), cos(a), 0, y], [0, 0, 1, z], [0, 0, 0, 1.0]])


def xyz(x=0, y=0, z=0):
    return radial_frame(0, x, y, z)


def orient_radial_axis():
    # Local face coordinates u and v map to tangent and height, extrusion to radius.
    return np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1.0]])


def constellation(rad, n, off=0):
    return [(rad * cos(radians(off + 360 * i / n)), rad * sin(radians(off + 360 * i / n))) for i in range(n)]


def clipped(w, h, clip=0):
    x, y = w / 2, h / 2
    if not clip:
        return [(-x, -y), (x, -y), (x, y), (-x, y)]
    return [
        (-x + clip, -y),
        (x - clip, -y),
        (x, -y + clip),
        (x, y - clip),
        (x - clip, y),
        (-x + clip, y),
        (-x, y - clip),
        (-x, -y + clip),
    ]


@dataclass
class Profile:
    name: str
    thickness: float
    outline: list
    holes: list = field(default_factory=list)
    windows: list = field(default_factory=list)
    pockets: list = field(default_factory=list)

    def drill(self, points, dia, layer="THRU"):
        self.holes.extend((x, y, dia, layer) for x, y in points)


def underside_pockets(deck):
    """Leave uncut lands from the arm to every drive and full-depth bosses around the holes."""
    deck_region = Polygon(deck.outline)
    core = planar_box(-76, -95, 76, 95)
    protected = [core]
    for angle, width in [(a, DRIVE_LAND_WIDTH) for a in ANGLES] + [(a, RADIAL_TIE_WIDTH) for a in CASSETTES]:
        spoke = planar_box(0, -width / 2, CONTACT_R, width / 2)
        protected.append(rotate(spoke, angle, origin=(0, 0)))
    # A little over 9 mm compensates for polygon chord error at the circular bosses.
    protected.extend(Point(x, y).buffer(d / 2 + 9.1, quad_segs=8) for x, y, d, _ in deck.holes)
    # Allow for the chord approximation of the fillets at joins between lands.
    protected_region = unary_union(protected).buffer(0.25, join_style="mitre")
    clear = deck_region.buffer(-DECK_RIM, join_style="mitre").difference(protected_region)
    # A 6 mm corner radius leaves room for a 6 mm diameter end mill. Discard tiny slivers.
    rounded = clear.buffer(-6, quad_segs=6).buffer(6, quad_segs=6)
    pockets = sorted((p for p in rounded.geoms if p.area >= 450), key=lambda p: (p.centroid.x, p.centroid.y))
    result = []
    for pocket in pockets:
        if pocket.interiors:
            raise ValueError("Underside pocket has an island. Add a full-height tie to its boss.")
        result.append(list(orient(pocket, sign=1).exterior.coords)[:-1])
    return result


def plate_specs():
    """Define each CNC profile once for the solid model and the 1:1 DXF export."""
    deck = Profile("T01 Main deck", 10, [xy(364, t, a) for a in ANGLES for t in (-85, 85)])
    for angle in ANGLES:
        deck.drill([xy(r, t, angle) for r in (327, 351) for t in (-40, 40)], 6.6)
        deck.drill([xy(r, t, angle) for r in (151, 218, 292) for t in (-47, 47)], 6.6)
        deck.drill([xy(r, t, angle) for r, t in SENSOR_BASE], 3.3, "TAP_M4")
    for angle in CASSETTES:
        deck.drill([cassette_xy(u, v, angle) for u, v in CORNERS], 4.5)
    deck.drill(POSTS, 8.5)
    deck.drill(BALLAST, 6.8, "TAP_M8")
    deck.drill([(-128, -47), (-128, 47)], 4.2, "TAP_M5")
    deck.drill([(29, -70), (29, 70)], 3.3, "TAP_M4")
    deck.drill([(96, -13), (96, 13)], 3.3, "TAP_M4")
    # Additional paired points for clamp plates, thermostat, tie anchors and fuses.
    for angle in ANGLES:
        deck.drill([xy(r, t, angle) for r in (224, 280) for t in (-19, 19)], 3.3, "TAP_M4")
    deck.drill([xy(294, 80, 240)], 22.5, "SWITCH")
    deck.pockets = underside_pockets(deck)
    arm = Profile("T02 Arm adapter", 12, clipped(180, 180, 26))
    arm.drill(POSTS, 8.5)
    arm.drill([(x, y) for x in (-35, 35) for y in (-35, 35)], 5.5, "HOLD_NERO")
    blank = Profile("T03 Universal module plate", 4, clipped(250, 132, 5))
    blank.drill(CORNERS, 4.5)
    pi_plate = Profile("T04 Compute plate", 4, blank.outline.copy(), blank.holes.copy())
    pi_plate.drill([(x, y) for x in (-103, -45) for y in (-24.5, 24.5)], 2.8, "PI_M2_5")
    pi_plate.drill([(18, 0), (84, 0)], 3.4)
    for x in (2, 32, 62, 92):
        pi_plate.drill([(x, -43), (x, 43)], 3.4)
    power_plate = Profile("T05 Converter plate", 4, blank.outline.copy(), blank.holes.copy())
    # Four underside chassis threads, match to the exact delivered case variant.
    power_plate.drill([(x, y) for x in (-75, 75) for y in (-47.5, 47.5)], 4.5, "HOLD_CASE")
    battery = Profile("T06 Battery sled", 3, clipped(220, 120, 4))
    battery.drill([(-97, -47), (-97, 47)], 5.5)
    for u in (-42, 55):
        for v in (-54, 0, 54):
            battery.windows.append((u, v, 21, 4))
    modules = Profile("T08 Navigation and BMS plate", 4, blank.outline.copy(), blank.holes.copy())
    modules.drill([(-33 + dx, 0) for dx in (-82.804, 82.804)], 4.8, "HOLD_CASE")
    for v in (-31, 32):
        modules.drill([(90 + du, v + dv) for du in (-18, 18) for dv in (-12, 12)], 3.4)
    return [deck, arm, blank, pi_plate, power_plate, battery, modules]


def box(x, y, z, w, d, h):
    return BRepPrimAPI_MakeBox(gp_Pnt(x, y, z), w, d, h).Shape()


def cyl(x, y, z, d, h, axis=(0, 0, 1)):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, z), gp_Dir(*axis)), d / 2, h).Shape()


def cut(shape, tool):
    return BRepAlgoAPI_Cut(shape, tool).Shape()


def join(a, b):
    return BRepAlgoAPI_Fuse(a, b).Shape()


def compound(shapes):
    out = TopoDS_Compound()
    builder = BRep_Builder()
    builder.MakeCompound(out)
    for sh in shapes:
        builder.Add(out, sh)
    return out


def prism(points, thick):
    p = BRepBuilderAPI_MakePolygon()
    for x, y in points:
        p.Add(gp_Pnt(x, y, 0))
    p.Close()
    return BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(p.Wire()).Face(), gp_Vec(0, 0, thick)).Shape()


def through_slot(x, y, length, width, h):
    span = length - width
    return join(
        join(box(x - span / 2, y - width / 2, -1, span, width, h + 2), cyl(x - span / 2, y, -1, width, h + 2)),
        cyl(x + span / 2, y, -1, width, h + 2),
    )


def plate_shape(p):
    blank = prism(p.outline, p.thickness)
    cutters = [cyl(x, y, -1, d, p.thickness + 2) for x, y, d, _ in p.holes]
    cutters += [through_slot(x, y, l, w, p.thickness) for x, y, l, w in p.windows]
    cutters += [prism(loop, POCKET_DEPTH) for loop in p.pockets]
    return cut(blank, compound(cutters))


def write_dxf(p):
    doc = ezdxf.new("R2010")
    doc.units = 4
    for layer, color in (
        ("PROFILE", 7),
        ("THRU", 3),
        ("SLOT", 4),
        ("TAP_M4", 5),
        ("TAP_M5", 5),
        ("TAP_M8", 5),
        ("HOLD_NERO", 1),
        ("HOLD_CASE", 1),
        ("PI_M2_5", 3),
        ("SWITCH", 3),
    ):
        doc.layers.new(layer, dxfattribs={"color": color})
    m = doc.modelspace()
    m.add_lwpolyline(p.outline, close=True, dxfattribs={"layer": "PROFILE"})
    for x, y, d, layer in p.holes:
        m.add_circle((x, y), d / 2, dxfattribs={"layer": layer})
    for x, y, l, w in p.windows:
        a = (l - w) / 2
        b = w / 2
        m.add_lwpolyline(
            [(x - a, y - b, 0), (x + a, y - b, 1), (x + a, y + b, 0), (x - a, y + b, 1)],
            format="xyb",
            close=True,
            dxfattribs={"layer": "SLOT"},
        )
    doc.saveas(OUT / "dxf" / (p.name.split()[0] + ".dxf"))
    if p.pockets:
        # Flip about the body X axis. All features are as seen by the tool from below.
        bottom = ezdxf.new("R2010")
        bottom.units = 4
        for layer, color in (("POCKET_5MM", 4), ("DATUM_ONLY", 8)):
            bottom.layers.new(layer, dxfattribs={"color": color})
        underside = bottom.modelspace()
        for loop in p.pockets:
            underside.add_lwpolyline([(x, -y) for x, y in loop], close=True, dxfattribs={"layer": "POCKET_5MM"})
        underside.add_lwpolyline([(x, -y) for x, y in p.outline], close=True, dxfattribs={"layer": "DATUM_ONLY"})
        for x, y, diameter, _ in p.holes:
            underside.add_circle((x, -y), diameter / 2, dxfattribs={"layer": "DATUM_ONLY"})
        bottom.saveas(OUT / "dxf/T01B_underside.dxf")


def hanger():
    # Tangential x vertical profile. Fixed face begins at radial station 365.
    cheek = box(365, -56, 49, 8, 112, 112)
    foot = box(313, -56, 151, 60, 112, 10)
    sh = join(cheek, foot)
    bores = [cyl(364, 0, WHEEL_R, 77.6, 10, (1, 0, 0))]
    for u, v in constellation(41.5, 8, 22.5):
        bores.append(cyl(364, u, WHEEL_R + v, 3.4, 10, (1, 0, 0)))
    for r in (327, 351):
        for t in (-40, 40):
            bores.append(cyl(r, t, 150, 5.0, 12))
    return cut(sh, compound(bores))


def flange():
    # z in this local profile is axial distance outboard of the motor output face.
    sh = join(cyl(0, 0, -1.4, 19.94, 1.4), cyl(0, 0, 0, 30, 4.5))
    sh = join(sh, cyl(0, 0, 4.5, 60, 12.8))
    sh = join(sh, cyl(0, 0, 17.3, 24.9, 1.5))
    for x, y in constellation(12.5, 6):
        sh = cut(sh, cyl(x, y, -2, 3.4, 23))
        sh = cut(sh, cyl(x, y, 4, 6.2, 16))
    for x, y in constellation(23.75, 6, 30):
        sh = cut(sh, cyl(x, y, 7.3, 3.3, 12))
    return sh


def motor():
    # Exterior and threaded-interface representation. The supplier file is a surface model.
    sh = join(cyl(321.25, 0, WHEEL_R, 71, 11.2, (1, 0, 0)), cyl(332.45, 0, WHEEL_R, 89, 32.55, (1, 0, 0)))
    sh = join(sh, cyl(365, 0, WHEEL_R, 77, 6, (1, 0, 0)))
    sh = join(sh, cyl(371, 0, WHEEL_R, 30, 0.5, (1, 0, 0)))
    sh = cut(sh, cyl(369.5, 0, WHEEL_R, 20, 2.1, (1, 0, 0)))
    for u, v in constellation(12.5, 6):
        sh = cut(sh, cyl(364.5, u, WHEEL_R + v, 2.5, 7.1, (1, 0, 0)))
    for u, v in constellation(41.5, 8, 22.5):
        sh = cut(sh, cyl(355, u, WHEEL_R + v, 2.5, 10.1, (1, 0, 0)))
    return sh


def rib():
    sh = box(138, -6, 116, 169, 12, 45)
    for r in (151, 218, 292):
        sh = cut(sh, cyl(r, 0, 143, 5, 19))
    return sh


def saddle():
    # Open-sided printed bridge, millimetres relative to deck top.
    sh = join(box(-17, -52, 0, 34, 20, 6), box(-15, -39, 5, 30, 6, 65))
    sh = join(sh, box(-17, -52, 69, 34, 104, 6))
    sh = join(sh, box(-15, 33, 5, 30, 6, 65))
    sh = join(sh, box(-17, 32, 0, 34, 20, 6))
    for y in (-40, 40):
        sh = cut(sh, cyl(0, y, -1, 4.5, 8))
    for y, d in ((0, 6.8), (-22, 3.4), (22, 3.4)):
        sh = cut(sh, cyl(0, y, 68, d, 9))
    return sh


def cradle():
    p = Profile("ESP insulated carrier", 4, clipped(85, 47, 4))
    p.drill([(-33, 0), (33, 0)], 3.4)
    for x in (-18, 18):
        for y in (-19, 19):
            p.windows.append((x, y, 9, 3))
    sh = plate_shape(p)
    for x in (-33, 33):
        sh = cut(sh, cyl(x, 0, 2, 6.3, 4))
    return sh


def loc(mat):
    tr = gp_Trsf()
    tr.SetValues(*mat[:3].flatten().tolist())
    return TopLoc_Location(tr)


def parts_of(sh, kind):
    ex = TopExp_Explorer(sh, kind)
    while ex.More():
        yield ex.Current()
        ex.Next()


def volume(sh):
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(sh, g)
    return abs(g.Mass())


def bounds(sh):
    b = Bnd_Box()
    BRepBndLib.AddOptimal_s(sh, b, False, False)
    return np.array([b.CornerMin().Coord(), b.CornerMax().Coord()])


def read_step(p):
    reader = STEPControl_Reader()
    if reader.ReadFile(str(p)) != IFSelect_RetDone:
        raise ValueError(p)
    reader.TransferRoots()
    return reader.OneShape()


def triangle_mesh(sh):
    BRepMesh_IncrementalMesh(sh, 0.35, False, 0.24, True)
    polys = []
    for face in parts_of(sh, TopAbs_FACE):
        face = TopoDS.Face_s(face)
        place = TopLoc_Location()
        mesh = BRep_Tool.Triangulation_s(face, place)
        if mesh is None:
            continue
        tf = place.Transformation()
        pts = np.array([mesh.Node(i).Transformed(tf).Coord() for i in range(1, mesh.NbNodes() + 1)])
        ids = np.array([mesh.Triangle(i).Get() for i in range(1, mesh.NbTriangles() + 1)], dtype=int) - 1
        if face.Orientation() == TopAbs_REVERSED:
            ids = ids[:, ::-1]
        polys.append(pts[ids])
    return np.concatenate(polys)


def write_stl(path, triangles):
    rows = np.zeros(len(triangles), dtype=MESH_DTYPE)
    rows["tri"] = triangles
    n = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    rows["normal"] = n / np.maximum(np.linalg.norm(n, axis=1)[:, None], 1.0e-20)
    with path.open("wb") as f:
        f.write(b"Tri Omni A2 | mm".ljust(80, b" "))
        f.write(len(rows).to_bytes(4, "little"))
        f.write(rows.tobytes())


def posed_arm(angles):
    """Pose the eight supplier collision meshes using their original metre-based URDF."""
    sys.path.insert(0, str(ROOT))
    from UGVConcept.detailed import pose_matrix

    with ZipFile(REF / "tri_omni/nero_collision_meshes.zip") as archive:
        robot = ET.fromstring(archive.read("nero/urdf/nero_description.urdf"))
        poses = {"world": xyz(z=ARM_Z / 1000)}
        groups = []
        for joint in robot.findall("joint"):
            origin = joint.find("origin")
            xyz_m = [float(v) for v in origin.get("xyz").split()]
            rpy = [float(v) for v in origin.get("rpy").split()]
            angle = angles.get(joint.get("name"), 0)
            parent = joint.find("parent").get("link")
            child = joint.find("child").get("link")
            transform = (
                poses[parent] @ np.array(pose_matrix(xyz_m, rpy)) @ np.array(pose_matrix(rpy=(0, 0, angle)))
            )
            poses[child] = transform
            data = archive.read(f"nero/meshes/{child}.stl")
            triangles = np.frombuffer(data, offset=84, dtype=MESH_DTYPE)["tri"]
            groups.append((triangles @ transform[:3, :3].T + transform[:3, 3]) * 1000)
    return np.concatenate(groups), poses


def build():
    """Place fixed hardware, interchangeable cassettes and the three identical drives."""
    profiles = plate_specs()
    shapes = {p.name.split()[0]: plate_shape(p) for p in profiles}
    shapes.update(hanger=hanger(), motor=motor(), flange=flange(), rib=rib(), saddle=saddle(), cradle=cradle())
    shapes["post"] = cut(cyl(0, 0, 0, 26, 84), cyl(0, 0, -1, 6.8, 86))
    shapes["module_post"] = cut(cyl(0, 0, 0, 12, 74), cyl(0, 0, -1, 3.3, 76))
    shapes["wheel"] = read_step(REF / "tri_omni/Nexus_14125.step")
    shapes["pad"] = box(-84.5, -24, 0, 169, 48, 3)
    shapes["pack"] = box(-84.5, -24, 0, 169, 48, 42)
    shapes["gate"] = cut(join(box(-12, -5, 0, 24, 10, 7), box(-12, -12, 3.6, 24, 10, 3.4)), cyl(0, 0, -1, 4.5, 10))
    shapes["button"] = join(cyl(0, 0, -30, 21.8, 30), cyl(0, 0, 0, 40, 24))
    shapes["pi"] = box(-42.5, -28, 0, 85, 56, 1.6)
    for x, y in [(x, y) for x in (-39, 19) for y in (-24.5, 24.5)]:
        shapes["pi"] = cut(shapes["pi"], cyl(x, y, -1, 2.7, 4))
    shapes["pi_ports"] = box(22, -25, 0, 21, 50, 16)
    shapes["cooler"] = box(-23, -17, 0, 40, 34, 15)
    shapes["esp"] = box(-30, -15, 0, 60, 30, 12)
    shapes["imu"] = box(-14, -13, 0, 28, 26, 6)
    shapes["camera"] = box(-12.5, -45, 0, 25, 90, 25)
    shapes["lens"] = cyl(0, 0, 0, 8, 1, (1, 0, 0))
    shapes["gnss_disc"] = cyl(0, 0, 0, 101.6, 2)
    shapes["antenna"] = box(-30, -27, 0, 60, 54, 25)
    shapes["uwb"] = box(-1, -21.5, 0, 7, 43, 62)
    stand = join(box(-15, -32, 0, 30, 64, 4), box(-9, -28, 3, 4, 56, 49))
    for t in (-22, 22):
        stand = cut(stand, cyl(0, t, -1, 3.4, 7))
    for t in (-24, 24):
        for z in (11, 40):
            stand = cut(stand, cyl(-10, t, z, 3.5, 8, (1, 0, 0)))
    shapes["uwb_stand"] = stand
    shapes["converter"] = box(-107.5, -57.5, 0, 215, 115, 50)
    # Installation reservations. Machine local adapter strips after verifying delivered outlines.
    sizes = {
        "RTK receiver": (54, 54, 14),
        "Pi PD supply": (55, 44, 20),
        "12 V buck": (35, 25, 16),
        "CAN interface": (35, 22, 12),
        "Master isolator": (69, 69, 58),
        "Contactor envelope": (83, 67, 75),
        "Regen clamp": (66, 50, 16),
        "Resistor": (58, 18, 18),
        "Fuses and precharge bay": (118, 54, 43),
    }
    for key, (w, d, h) in sizes.items():
        shapes[key] = box(-w / 2, -d / 2, 0, w, d, h)
    shapes["Orion BMS bay"] = join(box(-76.38, -50.91, 0, 152.76, 101.82, 29), box(-90.68, -9.5, 0, 181.36, 19, 3))
    items = []

    def add(shape, name, color, tf, group):
        items.append((shape, name, color, tf, group))

    add("T01", "T01 chassis deck", "deck", xyz(z=161), "Structure")
    add("T02", "T02 fixed NERO adapter", "armplate", xyz(z=255), "Structure")
    for i, (x, y) in enumerate(POSTS):
        add("post", f"Arm pillar {i + 1}", "rib", xyz(x, y, 171), "Structure")
    add("T06", "T06 battery sled", "tray", xyz(-31, 0, 171), "Batteries")
    for s in (-1, 1):
        add("pack", f"Zeee pack {s:+}", "battery", xyz(-30, 27 * s, 177), "Batteries")
        add("pad", f"Soft battery pad {s:+}", "motor", xyz(-30, 27 * s, 174), "Batteries")
        rot = radial_frame(0 if s > 0 else 180, 0, 0)
        add("gate", f"Sled keeper {s:+}", "hub", xyz(29, 70 * s, 171) @ rot, "Structure")
    for i, ang in enumerate(ANGLES):
        g = f"Drive {i + 1}"
        f = radial_frame(ang)
        add("hanger", f"D{i + 1} machined hanger", "rib", f, g)
        add("motor", f"D{i + 1} AK70-10 exterior", "motor", f, g)
        add("flange", f"D{i + 1} wheel adapter", "hub", f @ xyz(371.5, 0, WHEEL_R) @ orient_radial_axis(), g)
        # Supplier CAD centre sits at local z=-8.2. Local x maps to body tangent.
        add(
            "wheel",
            f"D{i + 1} Nexus 14125 OEM",
            "wheel",
            f @ xyz(CONTACT_R + 8.2, 0, WHEEL_R) @ orient_radial_axis(),
            g,
        )
        for t in (-47, 47):
            add("rib", f"D{i + 1} radial rib {t:+}", "rib", f @ xyz(0, t, 0), "Structure")
        add("saddle", f"Sensor bridge {i + 1}", "polymer", f @ xyz(330, 0, 171), "Sensors")
    for code, ang, tag in zip(("T04", "T05", "T08"), CASSETTES, ("Compute", "Arm power", "Modules")):
        cf = radial_frame(ang, 185, 0, 245) @ radial_frame(-90)
        add(code, f"{code} {tag} cassette", "tray", cf, tag)
        for i, (u, v) in enumerate(CORNERS):
            x, y = cassette_xy(u, v, ang)
            add("module_post", f"{tag} post {i + 1}", "rib", xyz(x, y, 171), "Structure")
        if tag == "Compute":
            for key, label, col, u, v, z in [
                ("pi", "Pi 5 PCB", "board", -64, 0, 12),
                ("pi_ports", "Pi I/O envelope", "power", -64, 0, 13.6),
                ("cooler", "Pi active cooler envelope", "motor", -64, 0, 13.6),
                ("cradle", "ESP removable carrier", "polymer", 51, 0, 4),
                ("esp", "Specified S3 fit envelope", "board", 51, 0, 10),
                ("CAN interface", "3.3 V CAN PHY", "board", 54, -43, 10),
            ]:
                add(key, label, col, cf @ xyz(u, v, z), tag)
        elif tag == "Arm power":
            add("converter", "SD-200B-24 envelope", "power", cf @ xyz(z=4), tag)
        else:
            add("Orion BMS bay", "Orion BMS fit reserve", "motor", cf @ xyz(-33, 0, 7), tag)
            add("RTK receiver", "F9P receiver reserve", "board", cf @ xyz(90, -31, 12), tag)
            add("Pi PD supply", "Pi 5 PD converter", "board", cf @ xyz(90, 32, 10), tag)
    add("12 V buck", "Pololu auxiliary regulator", "board", xyz(134, 0, 179), "Fixed power")
    add("imu", "Rigid BNO085 near centre", "board", xyz(96, 0, 179), "Sensors")
    for s in (-1, 1):
        add("Contactor envelope", f"Main or motion contactor {s:+}", "power", xyz(251, s * 42, 171), "Fixed power")
    add("Regen clamp", "Motor bus clamp", "board", radial_frame(120, 258, 0, 177), "Fixed power")
    add("Resistor", "Brake resistor / heat sink point", "hub", radial_frame(120, 260, 57, 171), "Fixed power")
    add(
        "Fuses and precharge bay",
        "Covered distribution / precharge reserve",
        "power",
        radial_frame(240, 243, 0, 171),
        "Fixed power",
    )
    add(
        "Master isolator",
        "Manual isolation switch reserve",
        "red",
        radial_frame(120, 271, -90, 171),
        "Fixed power",
    )
    ex, ey = xy(294, 80, 240)
    add("button", "Latching emergency stop", "red", xyz(ex, ey, 171), "Fixed power")
    add("camera", "RealSense D435 front", "sensor", xyz(330, 0, 246), "Sensors")
    for y in (-29, 0, 29):
        add("lens", f"Optical window {y:+}", "lens", xyz(342.5, y, 258.5), "Sensors")
    gn = radial_frame(120, 330, 0, 246)
    shapes["disc_spacer"] = cut(cyl(0, 0, 0, 22, 10), cyl(0, 0, -1, 7, 12))
    add("disc_spacer", "GNSS nut and spacer allowance", "rib", gn, "Sensors")
    add("gnss_disc", "GNSS ground plane", "tray", gn @ xyz(z=10), "Sensors")
    add("antenna", "RTK active patch envelope", "cream", gn @ xyz(z=12), "Sensors")
    add("uwb_stand", "UWB upright adapter", "polymer", radial_frame(240, 330, 0, 246), "Sensors")
    add("uwb", "DWM1001-DEV radio reserve", "board", radial_frame(240, 330, 0, 254), "Sensors")
    return profiles, shapes, items


def export_step(shapes, items, path=None, assembly_name="NERO triangular omni base A2"):
    doc = TDocStd_Document(TCollection_ExtendedString("MDTV-XCAF"))
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    ct = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())

    def name(label, value):
        TDataStd_Name.Set_s(label, TCollection_ExtendedString(value))

    root = st.NewShape()
    name(root, assembly_name)
    group_labels = {}
    definitions = {}
    for key, title, color, tf, group in items:
        if group not in group_labels:
            node = st.NewShape()
            name(node, group)
            group_labels[group] = node
            name(st.AddComponent(root, node, TopLoc_Location()), group)
        pair = (key, color)
        if pair not in definitions:
            part = st.AddShape(shapes[key], False, False)
            name(part, title)
            rgb = [int(COLORS[color][i : i + 2], 16) / 255 for i in (1, 3, 5)]
            ct.SetColor(part, Quantity_Color(*rgb, Quantity_TOC_sRGB), XCAFDoc_ColorGen)
            definitions[pair] = part
        inst = st.AddComponent(group_labels[group], definitions[pair], loc(tf))
        name(inst, title)
    st.UpdateAssemblies()
    writer = STEPCAFControl_Writer()
    writer.SetColorMode(True)
    writer.SetNameMode(True)
    if not writer.Transfer(doc, STEPControl_AsIs):
        raise RuntimeError("STEP translation failed")
    if path is None:
        path = OUT / "Tri_Omni_A2.step"
    if writer.Write(str(path)) != IFSelect_RetDone:
        raise RuntimeError("STEP write failed")
    return path


def arm_mass_bounds():
    """Bound every link's outward horizontal moment for any posture of the upright NERO."""
    with ZipFile(REF / "tri_omni/nero_collision_meshes.zip") as archive:
        robot = ET.fromstring(archive.read("nero/urdf/nero_description.urdf"))
    bounds_by_link = {"world": 0.0}
    links = []
    for joint in robot.findall("joint"):
        parent = joint.find("parent").get("link")
        child = joint.find("child").get("link")
        translation = np.fromstring(joint.find("origin").get("xyz"), sep=" ")
        inertial = robot.find(f"link[@name='{child}']/inertial")
        com = np.fromstring(inertial.find("origin").get("xyz"), sep=" ")
        # World/base are fixed and joint 1 yaws about vertical. Their height has no horizontal projection.
        vertical_axis = child in ("base_link", "link1")
        if vertical_axis:
            assert np.allclose(translation[:2], 0) and joint.find("origin").get("rpy") == "0 0 0"
            if child == "link1":
                assert joint.find("axis").get("xyz") == "0 0 1"
        increment = np.linalg.norm(translation[:2] if vertical_axis else translation)
        bounds_by_link[child] = bounds_by_link[parent] + increment
        radius = bounds_by_link[child] + np.linalg.norm(com[:2] if vertical_axis else com)
        links.append(dict(link=child, mass_kg=float(inertial.find("mass").get("value")), radius_m=float(radius)))
    residual = 4.8 - sum(link["mass_kg"] for link in links)
    if not 0 <= residual < 0.5:
        raise ValueError("Reconcile the installed arm mass with the source link inertias before proceeding.")
    links.append(dict(link="catalogue mass allowance", mass_kg=residual, radius_m=0.700))
    return links


def parked_case(base_kg, contacts_m, links, payload_radius_m, payload_kg=3.0, offset_m=0.010):
    """Sum restoring and overturning moments separately about the least favorable support edge."""
    edge = contacts_m / 2 - 0.015
    loads = [(p["mass_kg"], p["radius_m"]) for p in links] + [(payload_kg, payload_radius_m)]
    other_restore = sum(m * max(edge - x, 0) for m, x in loads)
    overturn = sum(m * max(x - edge, 0) for m, x in loads)
    restore = base_kg * (edge - offset_m) + other_restore
    gross = base_kg + sum(m for m, _ in loads)
    cg = (base_kg * offset_m + sum(m * x for m, x in loads)) / gross
    return dict(
        base_kg=base_kg,
        payload_kg=payload_kg,
        payload_radius_mm=payload_radius_m * 1000,
        effective_edge_mm=edge * 1000,
        restoring_Nm=9.81 * restore,
        overturning_Nm=9.81 * overturn,
        ratio=restore / overturn,
        minimum_base_kg_at_1p5=(1.5 * overturn - other_restore) / (edge - offset_m),
        projected_cg_limit_mm=cg * 1000,
        edge_clearance_mm=(edge - cg) * 1000,
        extra_moment_at_1p5_Nm=9.81 * (restore / 1.5 - overturn),
        gross_kg=gross,
        wheel_min_kg=gross * (1 - 2 * cg / contacts_m) / 3,
        wheel_max_kg=gross * (1 + 2 * cg / contacts_m) / 3,
    )


def engineering():
    """Evaluate the level-floor tipping case, drivetrain demand and local section loads."""
    r = CONTACT_R / 1000
    rw = WHEEL_R / 1000
    edge = r / 2 - 0.015
    base = BASE_ACCEPTANCE_KG
    offset = 0.010
    links = arm_mass_bounds()
    nominal = parked_case(base, r, links, 0.580)
    design = parked_case(base, r, links, 0.680)
    # Independent looser bound: lump every unplaced/distal gram at 700 mm.
    near = links[:3]
    coarse_links = near + [dict(mass_kg=4.8 - sum(p["mass_kg"] for p in near), radius_m=0.700)]
    coarse = parked_case(base, r, coarse_links, 0.680)
    all_at_tip = [dict(mass_kg=4.8, radius_m=0.580)]
    historical = parked_case(28.0, r, all_at_tip, 0.580)
    arm_mass_moment = sum(p["mass_kg"] * p["radius_m"] for p in links)
    if min(coarse["ratio"], design["ratio"]) < 1.5:
        raise ValueError("The selected full-reach mass case falls below the parking target.")
    jt = np.array([[-sin(radians(a)), cos(radians(a)), r] for a in ANGLES])
    motor_speed = np.linalg.solve(jt.T, [1, 0, 0])
    total_force = 40 * (0.30 + 9.81 * (sin(radians(3)) + 0.04 * cos(radians(3))))
    I = 12 * 45**3 / 12
    # 60% of a 400 N test load on one rib, conservatively treat it as a cantilever.
    rib_stress = 240 * 169 * 22.5 / I
    tip_load = 400
    return dict(
        contact_radius_mm=CONTACT_R,
        axle_z_mm=WHEEL_R,
        contact_points_mm=[xy(CONTACT_R, 0, a) for a in ANGLES],
        vertex_spacing_mm=sqrt(3) * CONTACT_R,
        ideal_edge_mm=r * 500,
        roller_reserve_mm=15,
        effective_edge_mm=edge * 1000,
        base_target_kg=base,
        gross_static_kg=design["gross_kg"],
        base_cg_offset_limit_mm=offset * 1000,
        reach_and_tool_assumptions="Upright 4.8 kg OEM NERO. 3 kg total tool and object at 580 mm, and a 680 mm load-CG case including 100 mm tool overhang. Level, stationary, no external force.",
        static_moment_ratio=design["ratio"],
        base_min_for_ratio_1p5_kg=design["minimum_base_kg_at_1p5"],
        loaded_projected_cg_mm=design["projected_cg_limit_mm"],
        static_edge_clearance_mm=design["edge_clearance_mm"],
        stationary_additional_moment_Nm=design["restoring_Nm"] - design["overturning_Nm"],
        wheel_reaction_max_kg=design["wheel_max_kg"],
        wheel_reaction_min_kg=design["wheel_min_kg"],
        arm_link_bounds=links,
        arm_cg_radius_upper_mm=1000 * arm_mass_moment / 4.8,
        parked_nominal=nominal,
        parked_tool_offset=design,
        parked_coarse_check=coarse,
        A1_original_all_tip=historical,
        A1_geometry_under_A2_model=parked_case(28.0, r, links, 0.680),
        wider_R460_original_all_tip=parked_case(base, 0.460, all_at_tip, 0.580),
        arm_pedestal_service_moment_Nm=9.81 * (arm_mass_moment + 3 * 0.680),
        drive_gross_kg=40,
        drive_force_N=total_force,
        worst_single_wheel_torque_Nm=2 * total_force * rw / 3,
        wheel_rpm_at_0p5_mps=60 * 0.5 / (2 * pi * rw),
        rated_24V_wheel_speed_mps=148 * 2 * pi * rw / 60,
        current_for_design_torque_A=(2 * total_force * rw / 3) / (0.123 * 10 * 0.8),
        screening_proof_radial_N=tip_load,
        flange_bending_at_output_Nm=tip_load * (400 - 371.5) / 1000,
        rib_stress_MPa=rib_stress,
        rib_deflection_mm=240 * 169**3 / (3 * 69000 * I),
        deck_transition_stress_MPa=6 * 400 * 60 / (80 * 10**2),
        deck_transition_deflection_mm=400 * 60**3 / (3 * 69000 * (80 * 10**3 / 12)),
        jacobian_rank=int(np.linalg.matrix_rank(jt)),
        unit_forward_force_wheel_fractions=motor_speed.tolist(),
        roundtrip_error=float(np.max(abs(np.linalg.inv(jt) @ jt - np.eye(3)))),
        nominal_energy_Wh=29.6 * 10,
        runtime_hours_at_150W_bus=0.8 * 29.6 * 10 / 150,
    )


def verify(shapes, items, step):
    """Check solids, repeated drive interfaces, the rear service path and DXF scale."""
    custom = [k for k in shapes if k != "wheel"]
    for k in custom:
        if not BRepCheck_Analyzer(shapes[k]).IsValid() or volume(shapes[k]) < 0.001:
            raise ValueError(f"Invalid solid {k}")
    entries = [(k, n, s.Moved(loc(tf))) for k, n, _, tf, _ in items for s in [shapes[k]]]
    b = [bounds(s) for _, _, s in entries]
    pairs = []
    broad = 0
    for i, (k, n, sh) in enumerate(entries):
        if k == "wheel":
            continue
        for j in range(i):
            kk, nn, other = entries[j]
            if kk == "wheel" or not np.all(np.minimum(b[i][1], b[j][1]) - np.maximum(b[i][0], b[j][0]) > 0.001):
                continue
            broad += 1
            overlap = volume(BRepAlgoAPI_Common(sh, other).Shape())
            if overlap > 0.02:
                pairs.append([n, nn, round(overlap, 3)])
    # Wheel interface checked once in local coordinates, same placement at the 3 stations.
    w = next(sh for k, _, sh in entries if k == "wheel")
    for k, title, sh in entries:
        if title in ("D1 machined hanger", "D1 wheel adapter", "D1 AK70-10 exterior", "T01 chassis deck"):
            v = volume(BRepAlgoAPI_Common(w, sh).Shape())
            if v > 0.02:
                pairs.append(["D1 OEM wheel", title, round(v, 3)])
    if pairs:
        raise ValueError(f"Material overlaps (cubic mm): {pairs}")
    restored = read_step(step)
    expected = sum(sum(1 for _ in parts_of(shapes[k], TopAbs_SOLID)) for k, _, _, _, _ in items)
    got = sum(1 for _ in parts_of(restored, TopAbs_SOLID))
    if expected != got:
        raise ValueError((expected, got))
    # Centred outward extraction: 420 mm of rearward travel covers the entire deck.
    sled_sweeps = [box(-561, -60, 171.02, 640, 120, 2.96), box(-535, -51, 174.02, 590, 102, 49.98)]
    obstacles = [(n, s) for k, n, s in entries if k not in ("T06", "pack", "pad", "wheel")]
    for path in sled_sweeps:
        bp = bounds(path)
        for n, s in obstacles:
            bs = bounds(s)
            if np.all(np.minimum(bp[1], bs[1]) - np.maximum(bp[0], bs[0]) > 0.01):
                if volume(BRepAlgoAPI_Common(s, path).Shape()) > 0.02:
                    raise ValueError(f"Sled path hits {n}")
    for p in plate_specs():
        d = ezdxf.readfile(OUT / "dxf" / (p.name.split()[0] + ".dxf"))
        assert (
            d.units == 4 and len(d.modelspace()) == 1 + len(p.holes) + len(p.windows) and not d.audit().has_errors
        )
    deck = plate_specs()[0]
    bottom = ezdxf.readfile(OUT / "dxf/T01B_underside.dxf")
    outlines = list(bottom.modelspace().query('LWPOLYLINE[layer=="POCKET_5MM"]'))
    assert bottom.units == 4 and not bottom.audit().has_errors and len(outlines) == len(deck.pockets)
    for loop, entity in zip(deck.pockets, outlines, strict=True):
        assert entity.closed and np.allclose(entity.get_points("xy"), np.asarray(loop) * [1, -1])
    datum = list(bottom.modelspace().query('CIRCLE[layer=="DATUM_ONLY"]'))
    assert len(datum) == len(deck.holes)
    for h, c in zip(deck.holes, datum, strict=True):
        assert np.allclose([h[0], -h[1], h[2] / 2], [c.dxf.center.x, c.dxf.center.y, c.dxf.radius])
    lands = [Polygon(loop) for loop in deck.pockets]
    if any(p.intersects(q) for i, p in enumerate(lands) for q in lands[i + 1 :]):
        raise ValueError("Overlapping pocket contours")
    minimum_boss = min(p.distance(Point(x, y)) - d / 2 for p in lands for x, y, d, _ in deck.holes)
    if minimum_boss < 9.0 or min(p.distance(Polygon(deck.outline).boundary) for p in lands) < DECK_RIM - 0.001:
        raise ValueError("The underside machining violates the nominal boss or edge land")
    for angle, width in [(a, DRIVE_LAND_WIDTH) for a in ANGLES] + [(a, RADIAL_TIE_WIDTH) for a in CASSETTES]:
        radial_land = rotate(planar_box(0, -width / 2, 364, width / 2), angle, origin=(0, 0))
        assert all(p.intersection(radial_land).area < 0.001 for p in lands)
    assert all(p.intersection(planar_box(-76, -95, 76, 95)).area < 0.001 for p in lands)
    pocket_area = sum(p.area for p in lands)
    deck_before = Profile(deck.name, deck.thickness, deck.outline, deck.holes, deck.windows)
    deck_before_kg = volume(plate_shape(deck_before)) * 2.70e-6
    deck_after_kg = volume(shapes["T01"]) * 2.70e-6
    pocket_saved = deck_before_kg - deck_after_kg
    assert abs(pocket_saved - pocket_area * POCKET_DEPTH * 2.70e-6) < 0.00001
    # Minimum enclosing strip width bounds the clear cross-span of each irregular pocket.
    spans = []
    for pocket in lands:
        hull = np.asarray(pocket.convex_hull.exterior.coords)
        sides = np.diff(hull, axis=0)
        normals = np.column_stack((-sides[:, 1], sides[:, 0])) / np.linalg.norm(sides, axis=1)[:, None]
        spans.append(float(np.ptp(hull @ normals.T, axis=0).min()))
    proof_span = float(np.ceil(max(spans)))
    local_load, strip_width, floor = 100.0, 50.0, deck.thickness - POCKET_DEPTH
    local_stress = 1.5 * local_load * proof_span / (strip_width * floor**2)
    local_defl = local_load * proof_span**3 / (48 * 69000 * (strip_width * floor**3 / 12))
    # A1's two 240 x 130 x 12 clipped, drilled steel leaves, density 7.85 g/cm³.
    leaf_volume = (240 * 130 - 4 * 8**2 / 2 - 4 * pi * (8.5 / 2) ** 2) * 12
    steel_saved = 2 * leaf_volume * 7.85e-6
    aluminium_kg = sum(
        volume(shapes[k]) * 2.70e-6
        for k, _, _, _, _ in items
        if k
        in (
            "T01",
            "T02",
            "T04",
            "T05",
            "T06",
            "T08",
            "hanger",
            "rib",
            "post",
            "module_post",
            "flange",
            "gate",
            "disc_spacer",
        )
    )
    known_subtotal = aluminium_kg + 3 * (1.30 + 0.621) + 2 * 0.713
    mass_comparison = dict(
        steel_removed_kg=steel_saved,
        pocket_removed_kg=pocket_saved,
        saved_kg=steel_saved + pocket_saved,
        A1_known_kg=known_subtotal + steel_saved + pocket_saved,
        A2_known_kg=known_subtotal,
        remaining_equipment_allowance_kg=[3.5, 5.5],
        A2_estimated_complete_kg=[known_subtotal + 3.5, known_subtotal + 5.5],
    )
    ext = np.stack(b)
    return dict(
        shape_definitions_checked=len(custom),
        nonwheel_broad_phase_pairs=broad,
        wheel_comparisons=4,
        conflicting_pairs=pairs,
        reopened_STEP_solids=got,
        assembly_instances=len(items),
        modeled_bounds_mm=[ext[:, 0].min(axis=0).round(3).tolist(), ext[:, 1].max(axis=0).round(3).tolist()],
        model_extents_mm=(ext[:, 1].max(axis=0) - ext[:, 0].min(axis=0)).round(2).tolist(),
        rear_battery_extraction_mm=420,
        deck_mass_kg=deck_after_kg,
        A1_deck_mass_kg=deck_before_kg,
        custom_aluminium_mass_kg=aluminium_kg,
        weights=mass_comparison,
        underside_pockets=dict(
            count=len(lands),
            cut_depth_mm=POCKET_DEPTH,
            floor_mm=floor,
            total_area_mm2=pocket_area,
            minimum_bore_edge_land_mm=minimum_boss,
            max_pocket_enclosing_width_mm=max(spans),
            strip_check_span_mm=proof_span,
            strip_load_N=local_load,
            strip_width_mm=strip_width,
            strip_stress_MPa=local_stress,
            strip_deflection_mm=local_defl,
        ),
        limitations="No physical load test, fatigue, arm sweep, wire harness, screw-head sweep, dynamic stability or certified stop evaluation. Hardware model uses nominal custom interfaces. CAD wheel contact varies by roller.",
    )


def main():
    """Export the assembled design, service meshes, CNC profiles and checks."""
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "dxf").mkdir(exist_ok=True)
    TEMP.mkdir(parents=True, exist_ok=True)
    profiles, shapes, items = build()
    for p in profiles:
        write_dxf(p)
    path = export_step(shapes, items)
    checks = verify(shapes, items, path)
    cache = {key: triangle_mesh(sh) for key, sh in shapes.items()}
    metallic = []
    rubber = []
    for sh in parts_of(shapes["wheel"], TopAbs_SOLID):
        b = bounds(sh)
        rad = np.linalg.norm(b.mean(axis=0)[:2])
        (rubber if rad > 75 and volume(sh) > 1400 else metallic).append(triangle_mesh(sh))
    cache["wheel_metal"] = np.concatenate(metallic)
    cache["wheel_rubber"] = np.concatenate(rubber)
    arm, _ = posed_arm(SERVICE_POSE)
    write_stl(OUT / "NERO_reference_at_assembly_origin_mm.stl", arm)
    extended_arm, extended_joints = posed_arm(EXTENDED_POSE)
    write_stl(OUT / "NERO_full_reach_mm.stl", extended_arm)
    wrist = extended_joints["link5"][:3, 3] * 1000
    assert abs(np.linalg.norm(wrist[:2]) - 580) < 0.1 and wrist[0] < 0
    # Screen each arm facet against every fitted component's bounding box, excluding
    # tangency at the intended pedestal interface. This checks one illustrated pose.
    tri_min, tri_max = extended_arm.min(axis=1), extended_arm.max(axis=1)
    arm_min, arm_max = tri_min.min(axis=0), tri_max.max(axis=0)
    for key, title, _, tf, _ in items:
        lower, upper = bounds(shapes[key].Moved(loc(tf)))
        if np.all(arm_max > lower + 0.02) and np.all(arm_min < upper - 0.02):
            overlap = ((tri_max > lower + 0.02) & (tri_min < upper - 0.02)).all(axis=1)
            if overlap.any():
                raise ValueError(f"Inspect the full-reach arm against {title}")
    checks["extended_pose"] = dict(
        joint_angles_rad=[EXTENDED_POSE.get(f"joint{i}", 0) for i in range(1, 8)],
        edge_normal=[-1, 0],
        joint5_wrist_radius_mm=float(np.linalg.norm(wrist[:2])),
        joint5_wrist_xyz_mm=wrist.round(3).tolist(),
        link7_origin_xyz_mm=(extended_joints["link7"][:3, 3] * 1000).round(3).tolist(),
        fixed_component_check="Single shown pose clears the fitted base envelopes above the mounting plane, at 0.02 mm test tolerance.",
        reference_bounds_mm=[
            extended_arm.min(axis=(0, 1)).round(2).tolist(),
            extended_arm.max(axis=(0, 1)).round(2).tolist(),
        ],
    )
    with ZipFile(REF / "tri_omni/nero_collision_meshes.zip") as archive:
        (OUT / "NERO_LICENSE.txt").write_bytes(archive.read("LICENSE"))
    for key, filename in [("saddle", "sensor_bridge"), ("cradle", "ESP_carrier"), ("uwb_stand", "UWB_upright")]:
        write_stl(OUT / (filename + ".stl"), cache[key])
    np.savez_compressed(TEMP / "meshes.npz", **cache)
    (TEMP / "scene.json").write_text(json.dumps([(k, n, COLORS[c], tf.tolist(), g) for k, n, c, tf, g in items]))
    (TEMP / "profiles.json").write_text(json.dumps([vars(p) for p in profiles]))
    parked_arm_checks = {}
    for angle, tag in zip(CASSETTES, ("Compute", "Arm power", "Modules")):
        base = radial_frame(angle, 185, 0, 245) @ radial_frame(-90)
        swept = box(-125, -66, 0.01, 250, 132, 154).Moved(loc(base))
        sb = bounds(swept)
        for k, title, _, tf, group in items:
            if group == tag or k == "wheel":
                continue  # Entire wheel is below all three lifts.
            other = shapes[k].Moved(loc(tf))
            ob = bounds(other)
            if np.all(np.minimum(sb[1], ob[1]) - np.maximum(sb[0], ob[0]) > 0.01):
                if volume(BRepAlgoAPI_Common(swept, other).Shape()) > 0.02:
                    raise ValueError(f"{tag} lift hits {title}")
        local = (arm - base[:3, 3]) @ base[:3, :3]
        hit = ((local.max(axis=1) > [-125, -66, 0]) & (local.min(axis=1) < [125, 66, 154])).all(axis=1)
        if hit.any():
            raise ValueError(f"{tag} lift intersects parked arm triangle bounds")
        parked_arm_checks[tag] = (
            "100 mm lift clears modeled fixed bodies and parked arm triangle bounds; all connectors detached"
        )
    checks["service_lifts"] = parked_arm_checks
    checks["swept_wheel_envelope_xy_mm"] = [
        (CONTACT_R + 19.5) * 1.5 + WHEEL_R * sqrt(3) / 2,
        2 * ((CONTACT_R + 19.5) * sqrt(3) / 2 + WHEEL_R / 2),
    ]
    checks["arm_reference_bounds_mm"] = [a.round(2).tolist() for a in (arm.min(axis=(0, 1)), arm.max(axis=(0, 1)))]
    result = {"engineering": engineering(), "CAD_checks": checks}
    (OUT / "design_checks.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
