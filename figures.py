"""Pose the vendor's NERO mesh and render views of the modeled chassis for the guide."""

from math import cos, radians, sin
from urllib.request import urlopen
import struct
import xml.etree.ElementTree as ET

import numpy as np
from numba import njit
from PIL import Image, ImageDraw, ImageFont
from OCP.BRep import BRep_Tool
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS

from chassis import ROOT, RESULTS, ARM_X, nose_beams, assembly, cut_parts, print_parts

SCRATCH = ROOT / "tmp"
REVISION = "680fa925cd00db7e2628563d2edc5540963045de"
VENDOR = f"https://raw.githubusercontent.com/agilexrobotics/agx_arm_urdf/{REVISION}"
STL_RECORD = np.dtype([("normal", "<f4", 3), ("points", "<f4", (3, 3)), ("attribute", "<u2")])
COVER_POSE = (135, 18, 5, 95, 24, 29, 0)


def vendor_file(remote, name):
    path = SCRATCH / name
    if not path.exists():
        with urlopen(f"{VENDOR}/{remote}", timeout=45) as response:
            path.write_bytes(response.read())
    return path


def rotation(roll, pitch, yaw):
    a, b, c, d, e, f = cos(roll), sin(roll), cos(pitch), sin(pitch), cos(yaw), sin(yaw)
    return np.array(
        [
            [e * c, e * d * b - f * a, e * d * a + f * b],
            [f * c, f * d * b + e * a, f * d * a - e * b],
            [-d, c * b, c * a],
        ]
    )


def arm_reference(joint_angles):
    """Apply URDF joint transforms, with the base at the bridge and metres converted to mm."""
    robot = ET.parse(vendor_file("nero/urdf/nero_description.urdf", "nero_description.urdf"))
    joints = (0, *joint_angles)  # the first joint fixes the base to the world
    world = np.eye(4)
    world[:3, 3] = (ARM_X / 1000, 0, 0.219)
    segments = []
    for joint, angle in zip(robot.findall("joint"), joints, strict=True):
        origin = joint.find("origin")
        frame = np.eye(4)
        frame[:3, 3] = np.fromstring(origin.get("xyz"), sep=" ")
        frame[:3, :3] = rotation(*map(float, origin.get("rpy").split())) @ rotation(
            0, 0, radians(angle)
        )
        world = world @ frame
        name = joint.find("child").get("link")
        buf = vendor_file(f"nero/meshes/{name}.stl", name + ".stl").read_bytes()
        count = struct.unpack_from("<I", buf, 80)[0]
        if len(buf) != 84 + 50 * count:
            raise ValueError(f"Unexpected STL layout for {name}")
        records = np.frombuffer(buf, STL_RECORD, offset=84, count=count).copy()
        records["points"] = (records["points"] @ world[:3, :3].T + world[:3, 3]) * 1000
        records["normal"] = records["normal"] @ world[:3, :3].T
        segments.append(records)
    return segments


def export_reference(segments):
    mesh = np.concatenate(segments)
    header = b"NERO reference in mm; AgileX URDF at 680fa925; see NERO_mesh_LICENSE.txt"
    (RESULTS / "cad" / "NERO_reference_pose_mm.stl").write_bytes(
        header.ljust(80, b" ") + struct.pack("<I", len(mesh)) + mesh.tobytes()
    )
    (RESULTS / "cad" / "NERO_mesh_LICENSE.txt").write_bytes(
        vendor_file("LICENSE", "agilex_license.txt").read_bytes()
    )


def triangles(shape):
    BRepMesh_IncrementalMesh(shape, 0.4, False, 0.22, True)
    explorer = TopExp_Explorer(shape, TopAbs_FACE)
    faces = []
    while explorer.More():
        face = TopoDS.Face(explorer.Current())
        loc = TopLoc_Location()
        mesh = BRep_Tool.Triangulation_s(face, loc)
        xyz = np.array(
            [
                mesh.Node(k).Transformed(loc.Transformation()).Coord()
                for k in range(1, mesh.NbNodes() + 1)
            ]
        )
        idx = np.array([mesh.Triangle(k).Get() for k in range(1, mesh.NbTriangles() + 1)]) - 1
        if face.Orientation() == TopAbs_REVERSED:
            idx = idx[:, ::-1]
        faces.append(xyz[idx])
        explorer.Next()
    return np.concatenate(faces)


@njit
def rasterize(projected, colors, width, height):
    rgb = np.full((height, width, 3), 255, np.uint8)
    depth = np.full((height, width), -1e15)
    for i in range(len(projected)):
        t = projected[i]
        xa, ya, za = t[0]
        xb, yb, zb = t[1]
        xc, yc, zc = t[2]
        denom = (yb - yc) * (xa - xc) + (xc - xb) * (ya - yc)
        if abs(denom) < 1e-8:
            continue
        for y in range(
            max(0, int(np.floor(min(ya, yb, yc)))), min(height, int(np.ceil(max(ya, yb, yc))) + 1)
        ):
            for x in range(
                max(0, int(np.floor(min(xa, xb, xc)))),
                min(width, int(np.ceil(max(xa, xb, xc))) + 1),
            ):
                u = ((yb - yc) * (x + 0.5 - xc) + (xc - xb) * (y + 0.5 - yc)) / denom
                v = ((yc - ya) * (x + 0.5 - xc) + (xa - xc) * (y + 0.5 - yc)) / denom
                w = 1 - u - v
                if min(u, v, w) < 0:
                    continue
                z = u * za + v * zb + w * zc
                if z > depth[y, x]:
                    depth[y, x] = z
                    rgb[y, x] = colors[i]
    return rgb, depth


def view_axes(eye):
    normal = np.array(eye, dtype=float)
    normal /= np.linalg.norm(normal)
    right = np.cross([0, 0, 1], normal)
    right /= np.linalg.norm(right)
    return np.column_stack((right, -np.cross(normal, right), normal))


@njit
def apply_studio_light(
    rgb, depth, axes, center, scale, to_light, light_origin, light_scale, shadow
):
    """Filter a directional shadow map over visible surfaces and the ground plane."""
    height, width = depth.shape
    taps = (
        (0.0, 0.0),
        (0.34, 0.12),
        (-0.27, 0.38),
        (0.08, -0.47),
        (-0.64, -0.24),
        (0.57, -0.39),
        (0.51, 0.67),
        (-0.36, 0.77),
        (-0.86, 0.2),
        (0.14, 0.94),
        (0.89, 0.17),
        (-0.41, -0.80),
        (0.24, -0.91),
    )
    for y in range(height):
        for x in range(width):
            u = (x + 0.5 - width / 2) / scale + center[0]
            v = (y + 0.5 - height / 2) / scale + center[1]
            d = depth[y, x]
            floor = d < -1e14
            if floor:
                if axes[2, 2] <= 0:
                    continue
                d = -(u * axes[2, 0] + v * axes[2, 1]) / axes[2, 2]
            sx = (
                u * to_light[0, 0] + v * to_light[1, 0] + d * to_light[2, 0] - light_origin[0]
            ) * light_scale + 4
            sy = (
                u * to_light[0, 1] + v * to_light[1, 1] + d * to_light[2, 1] - light_origin[1]
            ) * light_scale + 4
            if not (0 <= sx < shadow.shape[1] and 0 <= sy < shadow.shape[0]):
                continue
            sd = u * to_light[0, 2] + v * to_light[1, 2] + d * to_light[2, 2]
            gap = max(0.0, shadow[int(sy), int(sx)] - sd)
            radius = min(19.0, max(1.5, gap * 0.09)) * light_scale
            hits = 0
            for dx, dy in taps:
                xx, yy = int(sx + radius * dx), int(sy + radius * dy)
                if 0 <= xx < shadow.shape[1] and 0 <= yy < shadow.shape[0]:
                    hits += shadow[yy, xx] > sd + 2.5 + 0.22 * radius / light_scale
            strength = (0.15 if floor else 0.26) * hits / len(taps)
            if floor:
                strength *= min(1.0, min(x, width - 1 - x, y, height - 1 - y) / (0.065 * height))
            rgb[y, x] = rgb[y, x] * (1.0 - strength)


def render(objects, eye, path, width=1220, height=840, studio=False):
    projection = view_axes(eye)
    normal = projection[:, 2]
    light = np.array([0.21, -0.48, 0.85])
    points, swatches = [], []
    for vertices, color in objects:
        face = np.cross(vertices[:, 1] - vertices[:, 0], vertices[:, 2] - vertices[:, 0])
        face /= np.maximum(np.linalg.norm(face, axis=1, keepdims=True), 1e-12)
        keep = face @ normal > 0
        base = np.array([int(color[i : i + 2], 16) for i in (1, 3, 5)])
        shade = (
            0.72
            + 0.26 * np.maximum(face[keep] @ light, 0)
            + 0.08 * np.maximum(face[keep] @ normal, 0)
        )
        points.append(vertices[keep] @ projection)
        swatches.append(np.clip(shade[:, None] * base, 0, 255).astype(np.uint8))
    points = np.concatenate(points)
    lo, hi = points.min(axis=(0, 1)), points.max(axis=(0, 1))
    scale = (0.92 if studio else 0.97) * min(width / (hi[0] - lo[0]), height / (hi[1] - lo[1]))
    points[:, :, :2] = (points[:, :, :2] - (lo[:2] + hi[:2]) / 2) * scale + [width / 2, height / 2]
    rgb, depth = rasterize(points, np.concatenate(swatches), width, height)
    if studio:
        light_frame = view_axes(light)
        triangles_light = np.concatenate([vertices @ light_frame for vertices, _ in objects])
        origin = triangles_light[:, :, :2].min(axis=(0, 1))
        extent = triangles_light[:, :, :2].max(axis=(0, 1)) - origin
        light_scale = 1400 / max(extent)
        triangles_light[:, :, :2] = (triangles_light[:, :, :2] - origin) * light_scale + 4
        w, h = np.ceil(extent * light_scale + 9).astype(int)
        _, shadow = rasterize(triangles_light, np.zeros((len(triangles_light), 3), np.uint8), w, h)
        apply_studio_light(
            rgb,
            depth,
            projection,
            (lo[:2] + hi[:2]) / 2,
            scale,
            projection.T @ light_frame,
            origin,
            light_scale,
            shadow,
        )
    im = Image.fromarray(rgb)
    im.save(path)


def main():
    (SCRATCH / "pdfs").mkdir(parents=True, exist_ok=True)
    (RESULTS / "cad").mkdir(parents=True, exist_ok=True)
    palette = (
        "#bbc1c1",
        "#53636a",
        "#b7c3c7",
        "#637781",
        "#a2b4b8",
        "#576970",
        "#a2b3b7",
        "#5c7176",
    )
    folded = arm_reference((0, -10, 0, 120, 0, 0, 0))
    export_reference(folded)
    arm = [(s["points"].astype(float), c) for s, c in zip(folded, palette, strict=True)]
    horizontal = arm_reference((-135, 90, 0, 0, 0, 0, 0))
    extended = [(s["points"].astype(float), c) for s, c in zip(horizontal, palette, strict=True)]
    photo_pose = arm_reference(COVER_POSE)
    raised_arm = [(s["points"].astype(float), c) for s, c in zip(photo_pose, palette, strict=True)]
    plates = {k: p.solid() for k, p in cut_parts().items()}
    prints = print_parts()
    for letter in ("A", "B"):
        parts = assembly(letter, plates, prints)
        bodies = [(n, triangles(s), c, f) for n, s, c, f in parts]
        visible = [(v, c) for n, v, c, f in bodies if f != "Arm interface"]
        render(visible + arm, (1.25, -1.7, 0.92), SCRATCH / "pdfs" / f"iso_{letter}.png")
        render(
            visible + extended,
            (2.3, -0.72, 0.57),
            SCRATCH / "pdfs" / f"front_{letter}.png",
            870,
            670,
        )
        # Looking across the raised elbow also exposes the shoulder mount between the masts.
        render(
            visible + raised_arm,
            (1.3, 1.22, 0.68),
            SCRATCH / "pdfs" / f"assembly_{letter}.png",
            1560,
            920,
            studio=True,
        )
        nose_names = {f"UL crossmember x{x:g}" for x in nose_beams(letter)}
        nose = [(v, c) for n, v, c, _ in bodies if n.startswith("Caster ") or n in nose_names]
        render(
            nose,
            (1.7, -0.74, -0.43),
            SCRATCH / "pdfs" / f"caster_{letter}.png",
            750,
            550,
            studio=True,
        )
        if letter == "B":
            low = [
                (v, c)
                for n, v, c, f in bodies
                if f not in ("Service plates", "Arm interface", "Sensors")
                and not any(
                    k in n
                    for k in ("module", "ESP", "Pi ", "Raspberry", "GNSS", "USB hub", "Covered")
                )
                and n != "Fixed arm bridge"
            ]
            render(low, (0.7, -0.9, 1.85), SCRATCH / "pdfs" / "open_frame.png", 1200, 720)
            render(visible + arm, (1.25, -1.7, 0.92), RESULTS / "UGV_B_preview.png", 1600, 1100)
    comparison = Image.new("RGB", (1880, 780), "white")
    draw = ImageDraw.Draw(comparison)
    for i, (letter, caption) in enumerate((("A", "one front caster"), ("B", "two front casters"))):
        x = 40 + 940 * i
        with Image.open(SCRATCH / "pdfs" / f"front_{letter}.png") as preview:
            comparison.paste(preview, (x, 16))
        draw.text(
            (x + 435, 724),
            f"UGV {letter}  /  {caption}",
            fill="#20343a",
            font=ImageFont.load_default(size=32),
            anchor="mm",
        )
    comparison.save(RESULTS / "UGV_comparison.png")


if __name__ == "__main__":
    main()
