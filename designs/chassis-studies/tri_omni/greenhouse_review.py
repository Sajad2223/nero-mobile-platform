"""Prepare OEM NERO geometry, sample bench approach poses and render the mobile robot."""

import argparse
import json
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
TMP = ROOT / "tmp/greenhouse"
OUT = ROOT / "results/greenhouse_lift"


def prepare():
    """Make lightweight STEP references and solve example joint-limited wrist poses."""
    from scipy.optimize import least_squares
    from scipy.spatial import ConvexHull
    from scipy.spatial.transform import Rotation

    TMP.mkdir(parents=True, exist_ok=True)
    with ZipFile(ROOT / "references/tri_omni/nero_collision_meshes.zip") as archive:
        robot = ET.fromstring(archive.read("nero/urdf/nero_description.urdf"))
        index = np.arange(180) + 0.5
        z = 1 - 2 * index / len(index)
        phi = index * np.pi * (3 - np.sqrt(5))
        directions = np.array([np.sqrt(1 - z * z) * np.cos(phi), np.sqrt(1 - z * z) * np.sin(phi), z]).T
        hulls = {}
        vertices = {}
        for link in robot.findall("link"):
            name = link.get("name")
            filename = f"nero/meshes/{name}.stl"
            if filename not in archive.namelist():
                continue
            mesh = np.frombuffer(
                archive.read(filename), offset=84, dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]
            )["v"]
            pts = np.unique(mesh.reshape(-1, 3), axis=0).astype(float) * 1000
            vertices[name] = pts
            selected = pts[np.unique((pts @ directions.T).argmax(axis=0))]
            hull = ConvexHull(selected)
            tri = selected[hull.simplices]
            reverse = (np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]) * hull.equations[:, :3]).sum(
                axis=1
            ) < 0
            tri[reverse] = tri[reverse, ::-1]
            hulls[name] = tri
        np.savez(TMP / "arm_hulls.npz", **hulls)

    origins, limits = [], []
    for joint in robot.findall("joint"):
        origin = joint.find("origin")
        tf = np.eye(4)
        tf[:3, 3] = np.fromstring(origin.get("xyz"), sep=" ") * 1000
        tf[:3, :3] = Rotation.from_euler("xyz", np.fromstring(origin.get("rpy"), sep=" ")).as_matrix()
        joint_limit = joint.find("limit")
        if joint_limit is not None:
            limits.append((float(joint_limit.get("lower")), float(joint_limit.get("upper"))))
        origins.append((joint.find("child").get("link"), tf))

    def pose(angles):
        transforms = {}
        tf = np.eye(4)
        for i, (name, origin) in enumerate(origins):
            tf = tf @ origin
            if i:
                angle = angles[i - 1] if i <= len(angles) else 0
                c, s = np.cos(angle), np.sin(angle)
                tf = tf @ np.array([[c, -s, 0, 0], [s, c, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])
            transforms[name] = tf
        return transforms

    # The bench is represented by a solid half space beyond its near edge up to its top.
    # Use the complete mesh vertices and the convex hull of the sections that cross its edge.
    def edge_clearance(transforms, edge, top, face):
        lowest = np.inf
        for name, t in transforms.items():
            p = vertices[name] @ t[:3, :3].T + t[:3, 3]
            if np.min(p[:, 0]) > -edge:
                continue
            section = p[p[:, 0] <= -edge, 2].min()
            # A convex x-z silhouette contains the true mesh and gives a conservative edge intersection.
            xz = p[:, [0, 2]][ConvexHull(p[:, [0, 2]]).vertices]
            for a, b in zip(xz, np.roll(xz, 1, axis=0)):
                if (a[0] + edge) * (b[0] + edge) < 0:
                    section = min(section, a[1] + (-edge - a[0]) * (b[1] - a[1]) / (b[0] - a[0]))
            lowest = min(lowest, section + face - top)
        return lowest

    samples = []
    bounds = np.array(limits[:4]).T
    # Low bench, high bench and canopy samples all use the identical parking offset.
    for bench, face, height, depth in [(813, 1015, 913, 50), (914, 1015, 1014, 75), (914, 1915, 1900, 150)]:
        edge = 363.74
        target = np.array([-edge - depth, 0, height - face])

        def solve(q):
            return pose(q)["link5"][:3, 3] - target

        best = None
        for seed in (
            [0, 1.52, 0, -0.75],
            [0, 1.1, 0, 1.6],
            [0.3, 1.5, 2.1, 1.2],
            [-1.3, -1.3, 0.7, 1.1],
            [2.1, -1.2, -2.4, 1.2],
        ):
            sol = least_squares(solve, seed, bounds=bounds, max_nfev=400, gtol=1e-9)
            err = float(np.linalg.norm(solve(sol.x)))
            if err > 0.1:
                continue
            tf = pose(sol.x)
            clearance = edge_clearance(tf, edge, bench, face)
            # Prefer joint margin among near-equal clearance solutions.
            margin = float(np.min(np.minimum(bounds[1] - sol.x, sol.x - bounds[0])))
            score = min(clearance, 80) + 2 * margin
            if best is None or score > best[0]:
                best = (
                    score,
                    dict(
                        bench=bench,
                        face=face,
                        height=height,
                        depth=depth,
                        joints=np.round(sol.x, 6).tolist(),
                        error_mm=err,
                        clearance_mm=float(clearance),
                    ),
                )
        if best is not None:
            samples.append(best[1])
    stowed = pose([0] * 7)
    maximum_z = max(float((vertices[n] @ t[:3, :3].T + t[:3, 3])[:, 2].max()) for n, t in stowed.items())
    (TMP / "poses.json").write_text(json.dumps(dict(samples=samples, tucked_mesh_height=maximum_z), indent=2))
    print("Bench examples", samples, "Upright arm height from face", maximum_z)


def render():
    from packet import render_views

    for folder, requests in [
        ("low", [("retracted", (1.1, -1.75, 0.69), "full", 760, 1130)]),
        ("high", [("extended", (0.43, -1.75, 0.45), "extended", 770, 1160)]),
        ("foundation", [("foundation", (1.28, -1.6, 1.52), "base", 1280, 880)]),
    ]:
        d = TMP / folder
        render_views(
            d, TMP / "low", [(TMP / (name + ".png"), look, mode, w, h) for name, look, mode, w, h in requests]
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["prepare", "render"])
    stage = parser.parse_args().stage
    (prepare if stage == "prepare" else render)()
