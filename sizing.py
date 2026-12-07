"""Rolling-base mass budget and all-azimuth stability calculations. Lengths are mm."""

from dataclasses import dataclass
from functools import lru_cache
from math import cos, hypot, pi, radians, sqrt, tan

from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps

from chassis import (
    ARM_X,
    ARM_BEAMS,
    AXLE_X,
    BEAM_KG_M,
    BEAM_LENGTH,
    CASTER_TRAIL,
    FRONT_HALF_TRACK,
    HUB_BLOCK_LENGTH,
    MAST20_KG_M,
    NOSE_OVERHANG,
    PANEL_X,
    RAIL_START,
    REAR_TRACK,
    RF_STATIONS,
    RIB_X,
    TIE_POINTS,
    TRAY_CENTERS,
    WHEELBASE,
    cut_parts,
    floor_rib,
    gnss_cleat,
    nose_beams,
    panel_cleat,
)

ARM_KG, TOOL_KG = 4.8, 3.0
MIN_BASE_KG, MAX_GROSS_KG = 22.0, 42.0
BASE_CG_X = (145.0, 182.0)
BASE_CG_Y_TOL = 12.0
RESERVE_MM = 25.0
FITOUT_TOL_KG = 1.5


@dataclass(frozen=True)
class LoadCase:
    arm_radius: float
    tool_radius: float
    cg_height: float
    grade_deg: float
    acceleration: float

    @property
    def shift(self):
        angle = radians(self.grade_deg)
        return self.cg_height * (tan(angle) + self.acceleration / (9.81 * cos(angle)))


STOWED = LoadCase(150, 150, 350, 3, 0.25)
PARKED = LoadCase(260, 660, 400, 0.5, 0)
CREEP = LoadCase(260, 660, 400, 1, 0.10)
EXTENDED_TRAVEL = LoadCase(260, 660, 400, 3, 0.25)


def support_polygon(variant):
    """Guaranteed inner hull for all independent caster headings.

    A side through the fixed rear contact is tangent to the 40 mm uncertainty
    circle about the corresponding front pivot. Moving each virtual front
    vertex aft to that side also protects the front edge of the trapezoid.
    """
    if variant not in ("A", "B"):
        raise ValueError("Select UGV A or B.")
    rear_half = REAR_TRACK / 2
    front_half = 0 if variant == "A" else FRONT_HALF_TRACK
    length, taper = WHEELBASE[variant], rear_half - front_half
    squared = length**2 + taper**2
    nx = (length * CASTER_TRAIL + taper * sqrt(squared - CASTER_TRAIL**2)) / squared
    front = AXLE_X + length - CASTER_TRAIL / nx
    nose = [(front, 0)] if variant == "A" else [(front, -front_half), (front, front_half)]
    return [(AXLE_X, -rear_half), *nose, (AXLE_X, rear_half)]


def edge_distances(variant, case):
    """Worst per-mass distances to each edge, before slope and acceleration."""
    polygon = support_polygon(variant)
    for (x, y), (u, v) in zip(polygon, polygon[1:] + polygon[:1]):
        length = hypot(u - x, v - y)
        nx, ny = (y - v) / length, (u - x) / length
        base_x = BASE_CG_X[0] if nx >= 0 else BASE_CG_X[1]
        base = (base_x - x) * nx - y * ny - BASE_CG_Y_TOL * abs(ny)
        at_axis = (ARM_X - x) * nx - y * ny
        yield base, at_axis - case.arm_radius, at_axis - case.tool_radius


def margin(variant, case, base_kg, tool_kg=TOOL_KG):
    """Smallest effective support margin with arm and load free to face any direction."""
    total = base_kg + ARM_KG + tool_kg
    return min(
        (base_kg * b + ARM_KG * a + tool_kg * t) / total - case.shift
        for b, a, t in edge_distances(variant, case)
    )


def mass_floor(variant, case):
    """Base mass at which the 3 kg payload case first achieves the 25 mm reserve."""
    limit = RESERVE_MM + case.shift
    edges = list(edge_distances(variant, case))
    if any(b <= limit for b, _, _ in edges):
        raise ValueError("The allowed base CG does not clear every edge by the required reserve.")
    return max(
        0, max((ARM_KG * (limit - a) + TOOL_KG * (limit - t)) / (b - limit) for b, a, t in edges)
    )


@lru_cache(maxsize=1)
def cnc_weights():
    """Use finished solid volumes, including slots and underside countersinks."""
    masses = {}
    for key, part in cut_parts().items():
        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(part.solid(), props)
        density = 7.85e-6 if key in ("ground", "trim") else 2.70e-6
        masses[key] = (props.Mass() * density, props.CentreOfMass().X())
    for key, shape in (
        ("rib", floor_rib(0)),
        ("gnss_angle", gnss_cleat()),
        ("panel_angle", panel_cleat(1)),
    ):
        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(shape, props)
        masses[key] = props.Mass() * 2.70e-6, props.CentreOfMass().X()
    return masses


HUB_PAIR_KG, PACK_KG = 4.4, 0.713
# Untested assembly estimates include each device, its small carrier and wiring as specified.
SHARED_FITOUT = (
    ("S1 drives, cases and brake resistors", 0.36, 10),
    ("Pi 5, ESP32, USB hub and carriers", 0.52, -60),
    ("Arm shunt regulator", 0.45, 4),
    ("24 V converter and mount", 0.50, 330),
    ("Sensors, antenna and depth camera", 0.33, 230),
    ("Power enclosure and contents", 0.98, 355),
    ("Switches, harness and guards", 0.75, 130),
)


@dataclass(frozen=True)
class MassRow:
    label: str
    basis: str
    kg: float
    moment: float
    aluminium: bool = False


@lru_cache(maxsize=2)
def mass_budget(variant):
    """Current, disjoint mass lines. Locations are longitudinal stations in the axle datum."""
    w = cnc_weights()
    pivot = WHEELBASE[variant]
    nose = nose_beams(variant)
    upper = pivot + NOSE_OVERHANG - RAIL_START
    n = {"A": 1, "B": 2}[variant]
    sleeve = pi * (7**2 - 4.5**2) * 40 * 2.70e-6
    rows = []

    def row(label, basis, components, aluminium=False):
        rows.append(
            MassRow(
                label,
                basis,
                sum(m for m, x in components),
                sum(m * x for m, x in components),
                aluminium,
            )
        )

    row(
        "Upper rails and lower hub blocks",
        "4 profiles, catalogue kg/m",
        [
            (2 * upper / 1000 * BEAM_KG_M, RAIL_START + upper / 2),
            (2 * HUB_BLOCK_LENGTH / 1000 * BEAM_KG_M, RAIL_START + HUB_BLOCK_LENGTH / 2),
        ],
        True,
    )
    row(
        "Arm and caster crossmembers",
        "4 profiles, catalogue kg/m",
        [(BEAM_LENGTH / 1000 * BEAM_KG_M, x) for x in (*ARM_BEAMS, *nose)],
        True,
    )
    row(
        "Belly, angle ribs and tie sleeves",
        "1 sheet, 2 angles, 10 sleeves",
        [
            w["floor"],
            *((w["rib"][0], x + w["rib"][1]) for x in RIB_X),
            *((sleeve, x) for x, y in TIE_POINTS),
        ],
        True,
    )
    row("Arm bridge", "1 finished 10 mm plate", [w["bridge"]], True)
    row(
        "Wheel hangers and inner hub ties",
        "2 hangers and 2 ties",
        [(2 * w["hanger"][0], AXLE_X + w["hanger"][1]), (2 * w["hub_tie"][0], w["hub_tie"][1])],
        True,
    )
    row(
        "Trays, operator panel and cleats",
        "2 trays, 1 panel, 2 angles",
        [
            (w["pi_tray"][0], TRAY_CENTERS[0] + w["pi_tray"][1]),
            (w["tray"][0], TRAY_CENTERS[1] + w["tray"][1]),
            (w["panel"][0], PANEL_X + 1.5),
            (2 * w["panel_angle"][0], w["panel_angle"][1]),
        ],
        True,
    )
    row(
        "Sensor masts, feet and GNSS cleats",
        "3 posts, 3 feet, 2 angles",
        [
            (
                sum(h for y, h in RF_STATIONS) / 1000 * MAST20_KG_M
                + 2 * w["camera_foot"][0]
                + 2 * w["gnss_angle"][0],
                ARM_X,
            ),
            (0.095 * MAST20_KG_M + w["camera_foot"][0], nose[1]),
        ],
        True,
    )
    row(
        "Caster spacer pads", "1 on A, 2 on B, finished Al", [(n * w["caster_pad"][0], pivot)], True
    )
    row("Steel GNSS ground plane", "1 finished 2 mm sheet", [(w["ground"][0], ARM_X)])
    row("Rear BotWheel drives with encoders", "2 at 2.20 kg, catalogue", [(HUB_PAIR_KG, AXLE_X)])
    row("Front swivel casters", "1 on A, 2 on B at 0.80 kg", [(n * 0.80, pivot - 20)])
    row("Zeee 4S battery", "1 installed pack, listed mass", [(PACK_KG, 320)])
    for name, mass, x in SHARED_FITOUT:
        row(name, "Installed allowance", [(mass, x)])
    # Extra hardware reserve includes the six new side-rail sleeves already weighed above.
    row(
        "Gussets, fasteners and mounts",
        "Installed hardware allowance",
        [(2.45, 170), (0.20, 150), (0.26 - 6 * sleeve, 65), (n * 0.04, pivot)],
    )
    return tuple(rows)


def mass_totals(variant):
    """Return original reference mass, current rolling mass and current longitudinal CG."""
    rows = mass_budget(variant)
    kg = sum(r.kg for r in rows)
    reference = {"A": 34.2428089935014, "B": 34.542808993501396}[variant]
    return reference, kg, sum(r.moment for r in rows) / kg
