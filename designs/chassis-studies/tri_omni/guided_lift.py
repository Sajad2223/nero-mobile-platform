"""Size the A2 guided arm lift. Run with 'study' or 'cad' from the project root."""

import argparse
import json
from math import cos, hypot, pi, radians, sin, sqrt, tan
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/guided_lift"
TMP = ROOT / "tmp/greenhouse_light"
BASELINE = ROOT / "results/greenhouse_lift/design_data.json"
STROKE = 900.0
WIDTHS = (88.9, 76.2, 63.5)
WALL, LENGTH, DENSITY = 3.175, 700.0, 2.70e-6  # mm, mm, kg/mm³
FOOT_R, FOOT_T = 316.0, 150.0
PLATE_W, PLATE_L, PLATE_H, CORNER = 50.0, 119.0, 12.0, 5.0
ROOT_T = (55.0, 74.0)
G, PAYLOAD, ACCEL, MU = 9.81, 3.0, 0.10, 0.12
SPAN, OFFSET, HEAD_MOMENT = 0.200, 0.075, 55.0  # m, m, N m
MOVING_MAX, DRAG = 25.0, 20.0  # effective moving kg, parasitic N
RETURN_MIN, RETURN_MAX = 25.0, 35.0  # combined downward spring force, N
HMAX, TILT, DISTURBANCE, CG_OFFSET = 2.80, 0.20, 8.0, 0.020
ARM_X, LOAD_X = 0.700, 0.680
ARM_DRIFT = 0.010  # Additional horizontal displacement of arm and load due to compliance and alignment.
REMOVED = {"column", "oem_plates", "head_post"}
SOURCES = {
    "actuator": "https://gemingtech.com/product/hta23-telescopic-linear-actuator/",
    "sheet": "https://gemingtech.com/wp-content/uploads/2026/11/HTA23-EN.pdf#page=7",
    "pins": "https://gemingtech.com/wp-content/uploads/2026/11/HTA23-EN.pdf#page=4",
    "tube": "https://www.metalsdepot.com/aluminum-products/aluminum-square-tube",
    "shoes": "https://www.igus.com/plastic-bearings/resources/iglide-material-j",
    "springs": "https://www.vulcanspring.com/8-steps-to-a-constant-force-spring-design/",
    "arm": "https://global.agilex.ai/products/nero-7-dof-humanoid-robot-arm",
    "arm_manual": "https://cdn.shopify.com/s/files/1/0551/0630/6141/files/NERO_USER_MANUAL_2732ff89-040d-4b89-9b02-a09019f21b18.pdf?v=1792486598#page=37",
    "inertias": "https://github.com/agilexrobotics/agx_arm_urdf/tree/680fa925cd00db7e2628563d2edc5540963045de/nero",
}


def guidance_force(mu, mass_min):
    """Axial push on ascent and minimum compression on descent, including drive offset."""
    k = 2 * sqrt(2) * mu / SPAN
    if k * OFFSET >= 1:
        raise ValueError("Guide could wedge at this friction and offset")
    up = (MOVING_MAX * (G + ACCEL) + RETURN_MAX + DRAG + k * HEAD_MOMENT) / (1 - k * OFFSET)
    down = (mass_min * (G - ACCEL) + RETURN_MIN - DRAG - k * HEAD_MOMENT) / (1 + k * OFFSET)
    return {
        "mu": mu,
        "up_N": up,
        "descent_compression_floor_N": down,
        "thrust_ratio": 600 / up,
        "guide_moment_Nm": HEAD_MOMENT + OFFSET * up,
    }


def tipping(rows, near, t):
    """Use lower restoring masses, upper mass-height and inertial loads at the nearest edge."""
    edge = (hypot(FOOT_R, t) / 2 - 5) / 1000
    base_low = sum(row["low"] for row in rows if row["key"] != "arm")
    hsum = sum(row["high"] * row["z_high"] for row in rows) + PAYLOAD * HMAX
    distal = 4.8 - sum(row["mass_kg"] for row in near)
    restore = G * (
        base_low * (edge - CG_OFFSET) + sum(row["mass_kg"] * (edge - row["radius_m"]) for row in near)
    )
    tip = G * (distal * (ARM_X - edge) + PAYLOAD * (LOAD_X - edge))
    grade = G * hsum * tan(radians(TILT))
    # All ancillary moving mass within 300 mm in plan. Allow either acceleration sign.
    inertial = ACCEL * (
        4.8 * (ARM_X + edge) + PAYLOAD * (LOAD_X + edge) + (MOVING_MAX - 4.8 - PAYLOAD) * (0.300 + edge)
    )
    drift = (4.8 + PAYLOAD) * G * ARM_DRIFT
    inertial += (4.8 + PAYLOAD) * ACCEL * ARM_DRIFT
    adverse = tip + grade + drift + DISTURBANCE
    return {
        "effective_edge_m": edge,
        "base_low_kg": base_low,
        "height_bound_kg_m": hsum,
        "restore_Nm": restore,
        "gravity_tip_Nm": tip,
        "tilt_Nm": grade,
        "compliance_Nm": drift,
        "accel_Nm": inertial,
        "hold": restore / adverse,
        "moving": restore / (adverse + inertial),
    }


def study():
    old = json.loads(BASELINE.read_text())
    retained = [dict(row) for row in old["mass_ledger"] if row["key"] not in REMOVED]
    inherited = {row["key"]: row for row in retained}
    existing_total = old["stability"]["unloaded"]
    bracket_mass = 3 * DENSITY * PLATE_H * (PLATE_W * PLATE_L - 2 * CORNER**2 - 6 * pi * 3.3**2)
    extra_bores = 6 * DENSITY * 10 * pi * 3.3**2
    for k in ("kg", "low", "high"):
        inherited["T01"][k] -= extra_bores
    # Drill the lower saddle and head for the guide and the two drive yokes.
    drilled = {
        "bridge": 4 * pi * (2.5**2 + 1.65**2) * 14,
        "cap": 4 * pi * (3.3**2 * 12 + (5.5**2 - 3.3**2) * 6.5 + 1.65**2 * 12),
    }
    for key, volume in drilled.items():
        mass = volume * DENSITY
        for field in ("kg", "low", "high"):
            inherited[key][field] -= mass
        extra_bores += mass
    inherited["holder"]["z_high"] += 0.010

    def row(key, name, qty, mass, low, high, top, basis, source=""):
        return dict(
            key=key, name=name, qty=qty, kg=mass, low=low, high=high, z_high=top, kind=basis, source=source
        )

    sleeves = []
    for i, (width, top) in enumerate(zip(WIDTHS, (0.987, 1.445, 1.903))):
        mass = (width**2 - (width - 2 * WALL) ** 2) * LENGTH * DENSITY
        sleeves.append(
            row(
                "guide_" + str(i),
                f"{width:.1f} mm aluminium guide sleeve",
                1,
                mass,
                0.97 * mass,
                1.03 * mass,
                top,
                "Tube geometry",
                SOURCES["tube"],
            )
        )
    added = sleeves + [
        row(
            "rod",
            "HTA23 telescopic actuator",
            1,
            2.70,
            2.45,
            2.95,
            1.917,
            "Catalog + allowance",
            SOURCES["sheet"],
        ),
        row(
            "wear",
            "Guide shoes and two-way stage synchronizer",
            1,
            0.75,
            0.50,
            1.0,
            1.917,
            "Allowance",
            SOURCES["shoes"],
        ),
        row(
            "yokes", "Guide sockets, pin yokes and interface fittings", 1, 1.10, 0.95, 1.40, 1.917, "Allowance"
        ),
        row(
            "arrest", "Power-off brake, two catches, racks and fixings", 1, 1.30, 1.00, 1.60, 1.917, "Allowance"
        ),
        row(
            "springs",
            "Paired return springs and reels",
            2,
            0.45,
            0.30,
            0.65,
            1.917,
            "Allowance",
            SOURCES["springs"],
        ),
        row(
            "foot_plates",
            "Aluminium parking-foot extensions",
            3,
            bracket_mass,
            0.97 * bracket_mass,
            1.03 * bracket_mass,
            0.185,
            "Plate geometry",
        ),
        row("foot_fix", "Foot-extension fixings and contactor spacers", 1, 0.20, 0.15, 0.30, 0.19, "Allowance"),
    ]
    rows = sorted(retained + added, key=lambda item: -item["kg"])
    total = sum(r["kg"] for r in rows)
    narrow = [r for r in rows if r["key"] not in ("foot_plates", "foot_fix")]
    near = old["stability"]["near"]
    gravity = G * (
        sum(r["mass_kg"] * r["radius_m"] for r in near)
        + old["stability"]["arm_distal_kg"] * ARM_X
        + PAYLOAD * LOAD_X
    )
    moving_min = PAYLOAD + 4.8 + inherited["cap"]["low"] + sleeves[2]["low"] + sleeves[1]["low"] / 2
    # Treat both movable tubes and the entire actuator, brake and wiring allocations as moving.
    moving_keys = {
        "cap",
        "cable_tab",
        "guide_1",
        "guide_2",
        "rod",
        "wear",
        "yokes",
        "arrest",
        "springs",
        "hood",
        "chain",
        "arm",
    }
    moving_sum = PAYLOAD + sum(r["high"] for r in rows if r["key"] in moving_keys)
    added_nominal = sum(r["kg"] for r in added)
    old_changed = [r for r in old["mass_ledger"] if r["key"] in REMOVED]
    delta_low = sum(r["low"] for r in old_changed) - sum(r["high"] for r in added) + extra_bores
    delta_high = sum(r["high"] for r in old_changed) - sum(r["low"] for r in added) + extra_bores
    feet = [
        (
            FOOT_R * cos(radians(a)) - FOOT_T * sin(radians(a)),
            FOOT_R * sin(radians(a)) + FOOT_T * cos(radians(a)),
        )
        for a in (0, 120, 240)
    ]
    # Include all rotated plate corners and the 25 mm parking-pad radius when assigning aisle width.
    corners = [
        (r * cos(radians(a)) - t * sin(radians(a)), r * sin(radians(a)) + t * cos(radians(a)))
        for a in (0, 120, 240)
        for r in (291, 341)
        for t in (44, 163)
    ]
    lo_x = min(-288.74, min(x - 25 for x, y in feet), min(x for x, y in corners))
    hi_x = max(401.5, max(x + 25 for x, y in feet), max(x for x, y in corners))
    max_y = max(398.51, max(abs(y) + 25 for x, y in feet), max(abs(y) for x, y in corners))
    dim = {
        "travel_mm": STROKE,
        "face_parked_mm": [1015, 1915],
        "wrist_parked_mm": [1153, 2053],
        "positive_x_mm": hi_x,
        "negative_x_mm": lo_x,
        "y_bound_mm": max_y,
        "foot_centres_mm": feet,
        "foot_shift_mm": FOOT_T - 74,
        "width_mm": hi_x - lo_x,
        "length_mm": 2 * max_y,
        "reach_past_bench_mm": 580 + lo_x - 75,
        "minimum_aisle_mm": hi_x - lo_x + 150,
    }
    selected_force = guidance_force(MU, moving_min)
    tip = tipping(rows, near, FOOT_T)
    assert total < existing_total and moving_sum <= MOVING_MAX
    assert selected_force["up_N"] < 480 and selected_force["descent_compression_floor_N"] > 0
    assert tip["moving"] >= 1.50 and tip["hold"] >= 1.50
    net_section_mm = PLATE_W - 2 * 6.6
    proof_force = 1000.0
    plate_lever = FOOT_T - max(ROOT_T)
    bracket_stress = 6 * proof_force * plate_lever / (net_section_mm * PLATE_H**2)
    bracket_deflection = 4 * proof_force * plate_lever**3 / (69000 * net_section_mm * PLATE_H**3)
    section_I = (WIDTHS[-1] ** 4 - (WIDTHS[-1] - 2 * WALL) ** 4) / 12
    root_moment_Nmm = selected_force["guide_moment_Nm"] * 1000
    inputs = {
        "arm_and_tool_horizontal_drift_allowance_m": ARM_DRIFT,
        "guide_beam_screen": {
            "weakest_second_moment_mm4": section_I,
            "E_MPa": 69000,
            "section_stress_MPa": root_moment_Nmm * WIDTHS[-1] / (2 * section_I),
            "tube_only_tip_deflection_mm": root_moment_Nmm * 1628**2 / (2 * 69000 * section_I),
            "basis": "Equivalent 1628 mm cantilever, smallest section throughout, pure couple. Real socket and shoe compliance, lash and arm tool deflection require measurement.",
        },
        "payload_kg_including_tool": PAYLOAD,
        "payload_radius_m": LOAD_X,
        "distal_arm_radius_m": ARM_X,
        "moving_mass_design_bound_kg": MOVING_MAX,
        "external_moment_about_guide_before_drive_Nm": HEAD_MOMENT,
        "guide_external_moment_basis": "36.21 N m arm and load, 0.37 N m vertical acceleration, 8 N m disturbances, up to 0.8 kg m ancillary and offset first moment, 0.77 N m for 10 mm compliance, remainder for slope. Verify with actual hardware.",
        "drive_offset_m": OFFSET,
        "minimum_shoe_centres_m": SPAN,
        "maximum_shoe_breakaway_mu": MU,
        "shoe_preload_and_harness_drag_allowance_N": DRAG,
        "combined_downward_spring_force_N": [RETURN_MIN, RETURN_MAX],
        "vertical_accel_mps2": ACCEL,
        "max_commanded_speed_mm_s": 10,
        "actuator_rated_push_N": 600,
        "measured_peak_push_gate_N": 480,
        "target_stability_ratio": 1.5,
        "max_true_tilt_deg": TILT,
        "nonarm_cg_offset_limit_m": CG_OFFSET,
        "disturbance_moment_budget_Nm": DISTURBANCE,
        "minimum_effective_contact_inset_mm": 5,
        "highest_disturbance_point_m": HMAX,
        "thrust_calculation": "k = 2 sqrt(2) mu / bearing span. F_up = [m_max (g+a)+return_max+drag+k M0]/[1-k d]. F_down_min = [m_min (g-a)+return_min-drag-k M0]/[1+k d]. Each nested interface slides half the head displacement. M_guide <= M0+d F. Equations assume free synchronization and exclude shock.",
        "structural_screen": {
            "bracket_check_load_N": proof_force,
            "tip_lever_mm": plate_lever,
            "net_width_at_holes_mm": net_section_mm,
            "nominal_bending_MPa": bracket_stress,
            "cantilever_deflection_mm": bracket_deflection,
            "one_bolt_estimated_tension_N": proof_force * plate_lever / (2 * (ROOT_T[1] - ROOT_T[0])),
            "limits": "Ideal flat plate only. Check prying, deck, washer support, threaded holder, assembly and fatigue in prototype.",
        },
    }
    return {
        "dimensions": dim,
        "model_inputs": inputs,
        "mass_ledger": rows,
        "baseline_unloaded_kg": existing_total,
        "no_flange_payload_kg": total,
        "loaded_kg": total + PAYLOAD,
        "savings_kg": existing_total - total,
        "savings_percent": 100 * (existing_total - total) / existing_total,
        "paired_savings_range_kg": [delta_low, delta_high],
        "package_kg": added_nominal,
        "old_package_kg": sum(r["kg"] for r in old_changed),
        "chassis_sleeves_and_footplates_kg": sum(
            r["kg"] for r in rows if r["kind"] in ("Plate geometry", "Tube geometry", "CAD aluminium")
        ),
        "min_effective_lifted_kg": moving_min,
        "upper_moving_budget_kg": moving_sum,
        "arm_payload_moment_Nm": gravity,
        "up_down": selected_force,
        "friction_cases": [guidance_force(mu, moving_min) for mu in (0.10, 0.12, 0.15, 0.20)],
        "proposed_stability": tip,
        "original_foot_locations_with_guided_lift": tipping(narrow, near, 74),
        "sources": SOURCES,
    }


def cad():
    """Create a distinct fit-review assembly and check proposed envelopes against the existing chassis."""
    from itertools import combinations
    import numpy as np
    import greenhouse as g
    from greenhouse import base as b
    from OCP.BRepCheck import BRepCheck_Analyzer

    scratch = TMP / "cad_inputs"
    scratch.mkdir(parents=True, exist_ok=True)
    # The previous builder emits intermediate plate profiles. Keep these in this study's scratch folder.
    g.OUT = scratch
    sh, items = g.engineering_shapes()
    deck_cutters = [b.cyl(*b.xy(r, ROOT_T[0], a), -1, 6.6, 12) for a in b.ANGLES for r in (300, 332)]
    original_deck = b.volume(sh["T01"])
    sh["T01"] = b.cut(sh["T01"], b.compound(deck_cutters))
    assert abs((original_deck - b.volume(sh["T01"])) - 6 * pi * 3.3**2 * 10) < 0.1
    plate = b.Profile(
        "Foot extension review", PLATE_H, [(x, y + 103.5) for x, y in b.clipped(PLATE_W, PLATE_L, CORNER)]
    )
    plate.drill([(x, t) for x in (-16, 16) for t in (*ROOT_T, FOOT_T)], 6.6)
    sh["foot_plates"] = b.plate_shape(plate)
    for i, width in enumerate(WIDTHS):
        inner = width - 2 * WALL
        sh["guide_" + str(i)] = b.cut(
            b.box(-width / 2, -width / 2, 0, width, width, LENGTH),
            b.box(-inner / 2, -inner / 2, -1, inner, inner, LENGTH + 2),
        )
    sh["socket"] = b.cut(b.box(-49, -49, 0, 98, 98, 40), b.box(-40, -40, 5, 80, 80, 36))
    # External socket and internal head plug leave the sliding faces clear of protruding screws.
    collar = b.cut(b.box(-49, -49, 40, 98, 98, 40), b.box(-44.6, -44.6, 39, 89.2, 89.2, 42))
    sh["socket"] = b.join(sh["socket"], collar)
    sh["head_plug"] = b.cut(b.box(-28.3, -28.3, 0, 56.6, 56.6, 36), b.box(-17, -17, -1, 34, 34, 38))
    for key, span, diam, depth in (("socket", 27, 6.6, 6), ("head_plug", 21, 5, 38)):
        sh[key] = b.cut(
            sh[key],
            b.compound([b.cyl(x, y, -1, diam, depth + 1) for x in (-span, span) for y in (-span, span)]),
        )
    for key, start_z, radius in (
        ("socket", 40, 51),
        ("guide_0", 0, 51),
        ("head_plug", 0, 35),
        ("guide_2", 664, 35),
    ):
        dia = 4.2 if key in ("socket", "head_plug") else 5.5
        tools = []
        for off in (-15, 15):
            for height in (9, 27):
                tools.append(b.cyl(-radius, off, start_z + height, dia, 2 * radius, (1, 0, 0)))
        sh[key] = b.cut(sh[key], b.compound(tools))
    for key, span, diam, thickness in (("bridge", 27, 5.0, 14), ("cap", 21, 6.6, 12)):
        holes = [b.cyl(-30 + x, y, -1, diam, thickness + 2) for x in (-span, span) for y in (-span, span)]
        holes.extend(b.cyl(45 + x, y, -1, 3.3, thickness + 2) for x in (-19, 19) for y in (-14, 14))
        sh[key] = b.cut(sh[key], b.compound(holes))
    sh["cap"] = b.cut(
        sh["cap"], b.compound([b.cyl(-30 + x, y, 5.5, 11, 7) for x in (-21, 21) for y in (-21, 21)])
    )
    sh["rod_block"] = b.box(-21, -22, 0, 42, 83, 130)
    sh["rod_0"] = g.spacer(42, 35.6, 460)
    sh["rod_1"] = g.spacer(34, 27, 495)
    sh["rod_2"] = b.cyl(0, 0, 0, 25, 480)

    # Base and head pin positions follow the supplier's clevis drawing. Yokes represent installation space.
    def fork(height, pin_from_base):
        sides = b.join(b.box(-14, -16, 0, 28, 7, height), b.box(-14, 9, 0, 28, 7, height))
        return b.cut(sides, b.cyl(0, -17, pin_from_base, 10, 34, (0, 1, 0)))

    sh["bottom_fork"] = fork(74, 67)
    sh["head_fork"] = fork(27, 8)
    for key, z in (("bottom_fork", 0), ("head_fork", 23)):
        mounting_foot = b.box(-25, -22, z, 50, 44, 4)
        boltholes = [b.cyl(x, y, z - 1, 4.5, 6) for x in (-19, 19) for y in (-14, 14)]
        sh[key] = b.cut(b.join(sh[key], mounting_foot), b.compound(boltholes))
    sh["rodpin"] = b.cyl(0, -16, 0, 10, 32, (0, 1, 0))
    sh["eye"] = b.cut(b.box(-9, -8, 0, 18, 16, 26), b.cyl(0, -9, 9, 10, 18, (0, 1, 0)))
    sh["upper_eye"] = b.cut(b.box(-8, -8, 0, 16, 16, 26), b.cyl(0, -9, 17, 10, 18, (0, 1, 0)))
    sh["spring_reel"] = b.cyl(0, -6, 0, 28, 12, (0, 1, 0))
    sh["contactor_post"] = g.spacer(9, 4.5, 16)
    sh["rack_zone"] = b.box(-4, -3, 0, 8, 6, 630)
    sizes = study()
    for row in sizes["mass_ledger"]:
        if row["key"] in ("guide_0", "guide_1", "guide_2", "foot_plates"):
            assert abs(row["qty"] * DENSITY * b.volume(sh[row["key"]]) - row["kg"]) < 0.006
        if row["key"] in ("bridge", "cap", "T01"):
            assert abs(DENSITY * b.volume(sh[row["key"]]) - row["kg"]) < 0.00001
    hardware_body_mass = sum(
        DENSITY * b.volume(sh[k]) for k in ("socket", "head_plug", "bottom_fork", "head_fork")
    )
    assert hardware_body_mass + 0.14 <= next(r["kg"] for r in sizes["mass_ledger"] if r["key"] == "yokes")
    hull_path = g.TMP / "arm_hulls.npz"
    if not hull_path.exists():
        raise FileNotFoundError("Run the greenhouse arm preparation described in README.md before CAD mode.")
    hulls = {k: g.hull_solid(v) for k, v in np.load(hull_path).items()}
    omit = {"outer", "middle", "inner", "footplate", "headplate", "head_post"}
    fits = []
    for stroke in (0, 450, 900):
        shapes, installed, _, poses = g.configure(sh, items, stroke, True, b.EXTENDED_POSE, hulls)
        occ = []
        for key, title, col, tf, group in installed:
            if key in omit:
                continue
            if key in ("holder", "stud", "park_pad"):
                angle = int(title.split("-")[0]) if key != "holder" else int(title.split()[2])
                tf = b.radial_frame(angle, FOOT_R, FOOT_T, 10 if key == "holder" else -2)
            if key == "Contactor envelope" and title.endswith("+1"):
                tf = tf @ b.xyz(-7, 10, 16)
            occ.append((key, title, col, tf, group))

        def place(k, title, col, tf, group="Guided lift review"):
            occ.append((k, title, col, tf, group))

        for x in (214, 274):
            for y in (28, 76):
                place("contactor_post", "Raised contactor stand-off", "rib", b.xyz(x, y, 171), "Fixed power")
        for a in b.ANGLES:
            place(
                "foot_plates",
                f"CNC foot extension {a} deg",
                "al_adapter",
                b.radial_frame(a, FOOT_R, 0, 171),
                "Parking feet",
            )
        place("socket", "Bolted bottom guide socket envelope", "rib", b.xyz(-30, 0, 245))
        place("head_plug", "Bolted guide plug beneath arm plate", "rib", b.xyz(-30, 0, 965 + stroke))
        for i, (title, z) in enumerate(
            zip(
                ("Fixed square guide", "Intermediate square guide", "Head square guide"),
                (285, 293 + stroke / 2, 301 + stroke),
            )
        ):
            place("guide_" + str(i), title, ("lift_fixed", "lift_mid", "lift_inner")[i], b.xyz(-30, 0, z))
        place("bottom_fork", "Lower double-shear pin yoke", "al_adapter", b.xyz(45, 0, 245))
        place("head_fork", "Head double-shear pin yoke", "al_adapter", b.xyz(45, 0, 974 + stroke))
        # Top fork terminates at the underside of the aluminium head.
        place("eye", "Drive bottom eye allowance", "rib", b.xyz(45, 0, 303))
        place("upper_eye", "Drive top eye allowance", "rib", b.xyz(45, 0, 965 + stroke))
        for title, z in (("Bottom pin", 312), ("Moving pin", 982 + stroke)):
            place("rodpin", title, "rib", b.xyz(45, 0, z))
        place("rod_block", "HTA23 motor and gearbox allowance", "power", b.xyz(45, 0, 329))
        place("rod_0", "HTA23 outer actuator envelope", "rib", b.xyz(45, 0, 459))
        place("rod_1", "HTA23 intermediate actuator envelope", "tray", b.xyz(45, 0, 446 + stroke / 2))
        place("rod_2", "HTA23 moving rod envelope", "lift_inner", b.xyz(45, 0, 485 + stroke))
        for side in (-1, 1):
            place("spring_reel", "Return reel allocation", "rib", b.xyz(-30, side * 56, 280))
        # These two envelopes identify catches 1 and 2. The actual shoes, reeving, guards,
        # catches and cable ends need detailed packaging once components are selected.
        for i, (y, z) in enumerate(((54, 306), (0, 315 + stroke / 2))):
            place("rack_zone", f"Arrest mechanism allocation {i + 1}", "al_adapter", b.xyz(-30, y, z))
        focus = {
            "foot_plates",
            "holder",
            "park_pad",
            "stud",
            "socket",
            "head_plug",
            "guide_0",
            "guide_1",
            "guide_2",
            "bottom_fork",
            "head_fork",
            "rodpin",
            "eye",
            "upper_eye",
            "rod_block",
            "rod_0",
            "rod_1",
            "rod_2",
            "spring_reel",
            "rack_zone",
            "contactor_post",
            "Contactor envelope",
        }
        # The motor housing contains the first 13 mm of its nested stage and the top fork/plate share a seat.
        planned = {frozenset(("holder", "stud")), frozenset(("rod_block", "rod_1"))}
        placed = [shapes[k].Moved(b.loc(tf)) for k, n, c, tf, group in occ]
        boxes = [b.bounds(s) for s in placed]
        hits = []
        for i, j in combinations(range(len(occ)), 2):
            ki, kj = occ[i][0], occ[j][0]
            if not ({ki, kj} & focus) or frozenset((ki, kj)) in planned:
                continue
            bi, bj = boxes[i], boxes[j]
            if np.any(np.minimum(bi[1], bj[1]) - np.maximum(bi[0], bj[0]) < 0.03):
                continue
            vol = b.volume(b.BRepAlgoAPI_Common(placed[i], placed[j]).Shape())
            if vol > 0.8:
                hits.append((occ[i][1], occ[j][1], round(vol, 2)))
        if hits:
            raise ValueError(f"Stroke {stroke} proposed-envelope intersections: {hits}")
        fits.append({"stroke_mm": stroke, "arm_pose": "full horizontal", "unintended_overlaps": []})
        if stroke == 0:
            fits[-1]["service_mm"] = g.service_checks(shapes, occ)
        if stroke == STROKE:
            scene = TMP / "raised"
            foundation = TMP / "foundation"
            # Reuse the verified wheel triangulations. Tessellate the new parts from the assembly.
            with np.load(g.TMP / "high/meshes.npz") as earlier:
                cache = {k: earlier[k] for k in earlier.files}
            for k in focus | {"T01", "cap", "bridge", "chain"}:
                cache[k] = b.triangle_mesh(shapes[k])
            g.save_scene(shapes, occ, cache, scene)
            base_view = [item for item in occ if item[4] != "Guided lift review"]
            g.save_scene(shapes, base_view, cache, foundation, True)
            if any(not BRepCheck_Analyzer(shapes[k]).IsValid() for k in focus):
                raise ValueError("Invalid new review body")
            name = "NERO_Guided_Lift_Concept.step"
            file = b.export_step(shapes, occ, OUT / name, "NERO greenhouse guided lift | fully raised concept")
            imported = b.read_step(file)
            count = sum(1 for _ in b.parts_of(imported, b.TopAbs_SOLID))
            expected = sum(sum(1 for _ in b.parts_of(shapes[k], b.TopAbs_SOLID)) for k, n, c, tf, gr in occ)
            if count != expected:
                raise ValueError(f"STEP solid readback {count} differs from {expected}")
            al_keys = g.AL_KEYS | {
                "guide_0",
                "guide_1",
                "guide_2",
                "foot_plates",
                "socket",
                "head_plug",
                "bottom_fork",
                "head_fork",
                "contactor_post",
            }
            aluminium = sum(DENSITY * b.volume(shapes[k]) for k, *_ in occ if k in al_keys)
            fits[-1].update(
                step=name,
                placed_components=len(occ),
                solids=count,
                fabricated_aluminium_kg=aluminium,
                socket_plug_and_yokes_kg=hardware_body_mass,
            )
    (TMP / "cad_checks.json").write_text(json.dumps(fits, indent=2) + "\n")
    print(fits)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("study", "cad"))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.action == "cad":
        cad()
    data = study()
    check_file = TMP / "cad_checks.json"
    if check_file.is_file():
        data["cad_checks"] = json.loads(check_file.read_text())
        high = data["cad_checks"][-1]
        if "fabricated_aluminium_kg" in high:
            data["fabricated_aluminium_kg"] = high["fabricated_aluminium_kg"]
    (OUT / "design_study.json").write_text(json.dumps(data, indent=2) + "\n")
    for key in (
        "no_flange_payload_kg",
        "savings_kg",
        "upper_moving_budget_kg",
        "up_down",
        "proposed_stability",
        "dimensions",
    ):
        print(key, data[key])


if __name__ == "__main__":
    main()
