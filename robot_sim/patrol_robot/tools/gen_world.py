#!/usr/bin/env python3
"""Generate the Smart Patrol factory world (Gazebo Harmonic, SDF 1.9).

Layout (world frame, meters):
  * factory hall 18 x 12, outer walls at x=+-9, y=+-6
  * central equipment island x[-3.5,3.5] y[-1.5,1.5]
  * inspection targets mounted on the island faces:
      P1  1#配电柜   west  face  (pointer voltage meter + 3 indicator lights)
      P2  2#配电柜   south face  (digital ammeter + 3 indicator lights)
      P3  循环泵组   south face  (motor bearing thermal hot-spot)
      P4  储罐区     east  face  (pointer pressure gauge)
      P5  3#配电柜   north face  (digital voltmeter + 3 indicator lights)
  * charging dock at (-7.8, -4.55), robot spawn pose
  * static props (pallet / pillar) to force path detours

Usage: python3 gen_world.py <output.sdf>
"""
import math
import os
import sys

# ---------------------------------------------------------------- geometry
ISLAND_X, ISLAND_Y = 3.5, 1.5          # half extents
ISLAND_H = 1.8
PANEL_Z = 0.80                          # panel centre height
PANEL_T = 0.06
STOP_OFFSET = 1.65                      # robot stop distance from panel face

DOCK = (-7.8, -4.55, 0.0)               # robot spawn / dock pose (x, y, yaw)

PANEL_FACE_X = ISLAND_X + PANEL_T / 2.0      # 3.53  (panel centre plane)
PANEL_FACE_Y = ISLAND_Y + PANEL_T / 2.0


def f(v):
    if abs(v) < 1e-9:
        return "0"
    s = "%.4f" % v
    return s.rstrip("0").rstrip(".")


def material(color, emissive=None, spec=0.05):
    r, g, b = color
    er, eg, eb = emissive if emissive else (0.0, 0.0, 0.0)
    return (
        "<material>"
        f"<ambient>{f(r)} {f(g)} {f(b)} 1</ambient>"
        f"<diffuse>{f(r)} {f(g)} {f(b)} 1</diffuse>"
        f"<specular>{f(spec)} {f(spec)} {f(spec)} 1</specular>"
        f"<emissive>{f(er)} {f(eg)} {f(eb)} 1</emissive>"
        "</material>"
    )


def visual(name, geometry, pos, rpy=(0.0, 0.0, 0.0), color=(0.8, 0.8, 0.8), emissive=None, spec=0.05):
    x, y, z = pos
    r, p, yw = rpy
    return (
        f'<visual name="{name}">'
        f"<pose>{f(x)} {f(y)} {f(z)} {f(r)} {f(p)} {f(yw)}</pose>"
        f"<geometry>{geometry}</geometry>"
        f"{material(color, emissive, spec)}"
        "</visual>"
    )


def box_geom(sx, sy, sz):
    return f"<box><size>{f(sx)} {f(sy)} {f(sz)}</size></box>"


def cyl_geom(radius, length):
    return f"<cylinder><radius>{f(radius)}</radius><length>{f(length)}</length></cylinder>"


def collision(name, geometry, pos, rpy=(0.0, 0.0, 0.0)):
    x, y, z = pos
    r, p, yw = rpy
    return (
        f'<collision name="{name}">'
        f"<pose>{f(x)} {f(y)} {f(z)} {f(r)} {f(p)} {f(yw)}</pose>"
        f"<geometry>{geometry}</geometry>"
        "</collision>"
    )


def static_model(name, visuals="", collisions="", pose=(0, 0, 0, 0, 0, 0)):
    x, y, z, r, p, yw = pose
    return (
        f'<model name="{name}"><static>true</static>'
        f"<pose>{f(x)} {f(y)} {f(z)} {f(r)} {f(p)} {f(yw)}</pose>"
        f'<link name="link">{visuals}{collisions}</link></model>'
    )


# ---------------------------------------------------------------- colors
C_FLOOR = (0.16, 0.17, 0.19)
C_WALL = (0.42, 0.46, 0.52)
C_ISLAND = (0.22, 0.27, 0.34)
C_ISLAND_TOP = (0.17, 0.21, 0.27)
C_PANEL = (0.86, 0.88, 0.90)
C_DARK = (0.10, 0.11, 0.13)
C_DIAL = (0.96, 0.96, 0.94)
C_NEEDLE = (0.92, 0.08, 0.05)
C_SEG_ON = (0.10, 1.00, 0.35)
C_SEG_OFF = (0.04, 0.10, 0.06)
C_YELLOW = (0.95, 0.72, 0.10)
LED_COLORS = {
    "green": (0.05, 0.95, 0.15),
    "red": (0.98, 0.08, 0.05),
    "yellow": (1.00, 0.75, 0.05),
}

# seven segment layout: a top, b top-right, c bottom-right, d bottom,
# e bottom-left, f top-left, g middle
SEG_MAP = {
    0: "abcdef", 1: "bc", 2: "abged", 3: "abgcd", 4: "fgbc",
    5: "afgcd", 6: "afgedc", 7: "abc", 8: "abcdefg", 9: "abcdfg",
}

# ---------------------------------------------------------------- presets
# 场景异常组合预设：通过命令行 --preset 切换，用于演示不同巡检结果（默认 default）
PRESETS = {
    "default": {          # 默认：P1 电压超上限、P5 B 相红灯、P3 热斑超温 → 3 处告警
        "P1_value": 11.3, "P1_lights": ["green", "green", "green"],
        "P2_text": "245.6", "P2_lights": ["green", "green", "green"],
        "P4_value": 0.42,
        "P5_text": "398.2", "P5_lights": ["green", "red", "green"],
        "P3_hot": True,
    },
    "all_normal": {       # 全部正常
        "P1_value": 9.8, "P1_lights": ["green", "green", "green"],
        "P2_text": "238.4", "P2_lights": ["green", "green", "green"],
        "P4_value": 0.45,
        "P5_text": "396.5", "P5_lights": ["green", "green", "green"],
        "P3_hot": False,
    },
    "faults": {           # 全部异常
        "P1_value": 11.8, "P1_lights": ["green", "yellow", "green"],
        "P2_text": "318.5", "P2_lights": ["green", "red", "green"],
        "P4_value": 0.72,
        "P5_text": "342.0", "P5_lights": ["red", "green", "green"],
        "P3_hot": True,
    },
}
ACTIVE = "default"


# ---------------------------------------------------------------- panel builders
# Panel local frame: front normal = -X, front face at x = -PANEL_T/2 = -0.03.
# "screen" coordinates (sx, sz): sx to the right when looking at the panel
# from the front, sz up.  local y = -sx, local z = sz.
FRONT_X = -PANEL_T / 2.0


def screen_to_local(sx, sz, x):
    return (x, -sx, sz)


def panel_base():
    # box: x thickness, y width, z height
    return visual("panel_base", box_geom(PANEL_T, 0.90, 0.72), (0, 0, 0), color=C_PANEL, spec=0.15)


def dial_visuals(dial_sx, dial_sz, radius, v_min, v_max, value, name_prefix="dial"):
    """Pointer gauge: dark bezel, white face, 13 ticks (12 divisions), red needle."""
    out = []
    x0 = FRONT_X
    # bezel (dark ring visible around face)
    out.append(visual(f"{name_prefix}_bezel", cyl_geom(radius + 0.014, 0.010),
                      (x0 - 0.005, -dial_sx, dial_sz), rpy=(0, math.pi / 2, 0), color=C_DARK, spec=0.2))
    # white face
    out.append(visual(f"{name_prefix}_face", cyl_geom(radius, 0.006),
                      (x0 - 0.009, -dial_sx, dial_sz), rpy=(0, math.pi / 2, 0), color=C_DIAL, spec=0.05))

    # ticks: 13 ticks, value 0..12 scaled
    divisions = 12
    for k in range(divisions + 1):
        frac = k / divisions
        phi = math.radians(225.0 - frac * 270.0)   # screen angle, CCW from +x
        major = (k % 2 == 0)
        tick_w = 0.016 if major else 0.010
        tick_len = 0.030 if major else 0.022
        r_mid = radius - 0.012 - tick_len / 2.0
        dir_y = -math.cos(phi)   # local direction
        dir_z = math.sin(phi)
        cy = -dial_sx + dir_y * r_mid
        cz = dial_sz + dir_z * r_mid
        roll = math.pi / 2.0 - phi
        out.append(visual(
            f"{name_prefix}_tick_{k}", box_geom(0.003, tick_w, tick_len),
            (x0 - 0.013, cy, cz), rpy=(roll, 0, 0),
            color=(0.05, 0.05, 0.05) if frac <= 0.875 else (0.80, 0.06, 0.05)))

    # needle
    frac = (value - v_min) / (v_max - v_min)
    frac = max(0.0, min(1.0, frac))
    phi_n = math.radians(225.0 - frac * 270.0)
    needle_len = radius * 0.80
    offset = needle_len / 2.0 - 0.012
    cy = -dial_sx - math.cos(phi_n) * offset
    cz = dial_sz + math.sin(phi_n) * offset
    roll = math.pi - phi_n
    out.append(visual(
        f"{name_prefix}_needle", box_geom(0.004, needle_len, 0.013),
        (x0 - 0.018, cy, cz), rpy=(roll, 0, 0), color=C_NEEDLE, emissive=(0.25, 0.02, 0.02)))

    # hub
    out.append(visual(f"{name_prefix}_hub", cyl_geom(0.016, 0.014),
                      (x0 - 0.022, -dial_sx, dial_sz), rpy=(0, math.pi / 2, 0), color=C_DARK, spec=0.2))
    return out


def digital_visuals(disp_sx, disp_sz, text, name_prefix="disp"):
    """Green 7-segment display.  text like '245.6' (up to 4 digits + '.')."""
    out = []
    x0 = FRONT_X
    w_box, h_box = 0.46, 0.24
    out.append(visual(f"{name_prefix}_bg", box_geom(0.012, w_box, h_box),
                      (x0 - 0.006, -disp_sx, disp_sz), color=(0.015, 0.015, 0.02), spec=0.3))

    digits = [c for c in text if c.isdigit()]
    dot_after = None
    if "." in text:
        dot_after = len(text.split(".")[0])   # number of digits before the dot

    dw, dh, t = 0.060, 0.115, 0.012
    pitch = 0.092
    n = len(digits)
    total_w = (n - 1) * pitch + dw
    left = disp_sx - total_w / 2.0
    bottom = disp_sz - dh / 2.0
    seg_x = x0 - 0.016

    def seg_rect(seg, ox, oy):
        """return (center_u, center_v, w, h) in digit-local coords (u right, v up)."""
        if seg == "a":
            return (dw / 2.0, dh - t / 2.0, dw - t, t)
        if seg == "d":
            return (dw / 2.0, t / 2.0, dw - t, t)
        if seg == "g":
            return (dw / 2.0, dh / 2.0, dw - t, t)
        if seg == "f":
            return (t / 2.0, 0.75 * dh, t, dh / 2.0 - t)
        if seg == "b":
            return (dw - t / 2.0, 0.75 * dh, t, dh / 2.0 - t)
        if seg == "e":
            return (t / 2.0, 0.25 * dh, t, dh / 2.0 - t)
        if seg == "c":
            return (dw - t / 2.0, 0.25 * dh, t, dh / 2.0 - t)
        raise ValueError(seg)

    for i, ch in enumerate(digits):
        ox = left + i * pitch
        lit = SEG_MAP[int(ch)]
        for seg in "abcdefg":
            cu, cv, sw, sh = seg_rect(seg, ox, bottom)
            on = seg in lit
            out.append(visual(
                f"{name_prefix}_d{i}_{seg}", box_geom(0.004, sw, sh),
                (seg_x, -(ox + cu), bottom + cv),
                color=C_SEG_ON if on else C_SEG_OFF,
                emissive=(0.06, 0.85, 0.28) if on else None, spec=0.2))

    if dot_after is not None:
        # 小数点放在相邻两位数字的间隙正中，与两侧数字留出清晰间距（便于识别分割）
        gap_mid = left + (dot_after - 1) * pitch + dw + (pitch - dw) / 2.0
        out.append(visual(f"{name_prefix}_dot", box_geom(0.004, 0.012, 0.012),
                          (seg_x, -gap_mid, bottom + 0.012),
                          color=C_SEG_ON, emissive=(0.06, 0.85, 0.28)))
    return out


def lights_visuals(lights_sx, lights_sz, colors, name_prefix="lamp"):
    """Row of indicator lamps, left to right."""
    out = []
    x0 = FRONT_X
    for i, cname in enumerate(colors):
        sx = lights_sx[i]
        sz = lights_sz
        col = LED_COLORS[cname]
        out.append(visual(f"{name_prefix}_{i}_bezel", cyl_geom(0.040, 0.010),
                          (x0 - 0.005, -sx, sz), rpy=(0, math.pi / 2, 0), color=C_DARK, spec=0.2))
        out.append(visual(f"{name_prefix}_{i}_lamp", cyl_geom(0.028, 0.014),
                          (x0 - 0.013, -sx, sz), rpy=(0, math.pi / 2, 0),
                          color=col, emissive=(col[0] * 0.9, col[1] * 0.9, col[2] * 0.9)))
    return out


def make_panel(name, pose, spec):
    """spec: dict(kind='pointer'|'digital', value, vmin, vmax, lights=[...])"""
    vis = [panel_base()]
    kind = spec["kind"]
    if kind == "pointer":
        vis += dial_visuals(0.0, 0.08, 0.13, spec["vmin"], spec["vmax"], spec["value"])
    elif kind == "digital":
        vis += digital_visuals(0.0, 0.09, spec["text"])
    lights = spec.get("lights", [])
    if lights:
        xs = [-0.16, 0.0, 0.16][: len(lights)] if len(lights) == 3 else \
             [(-0.16 + 0.32 * i / max(1, len(lights) - 1)) for i in range(len(lights))]
        vis += lights_visuals(xs, -0.24, lights)
    # decorative top strip
    vis.append(visual("top_strip", box_geom(0.004, 0.86, 0.022),
                      (FRONT_X - 0.002, 0, 0.325), color=(0.20, 0.42, 0.70)))
    x, y, z, yaw = pose
    return static_model(name, "".join(vis), "", (x, y, z, 0, 0, yaw))


# ---------------------------------------------------------------- world parts
def build():
    parts = []
    # ---- floor
    parts.append(static_model(
        "floor",
        visual("floor_vis", "<plane><normal>0 0 1</normal><size>22 16</size></plane>", (0, 0, 0),
               color=C_FLOOR, spec=0.02),
        collision("floor_col", "<plane><normal>0 0 1</normal><size>22 16</size></plane>", (0, 0, 0)),
    ))

    # ---- outer walls
    wall_h, wall_t = 2.6, 0.2
    walls = [
        ("wall_north", (0.0, 6.1, wall_h / 2), (18.4, wall_t, wall_h)),
        ("wall_south", (0.0, -6.1, wall_h / 2), (18.4, wall_t, wall_h)),
        ("wall_east", (9.1, 0.0, wall_h / 2), (wall_t, 12.4, wall_h)),
        ("wall_west", (-9.1, 0.0, wall_h / 2), (wall_t, 12.4, wall_h)),
    ]
    for nm, pos, size in walls:
        g = box_geom(*size)
        parts.append(static_model(nm, visual(nm + "_v", g, pos, color=C_WALL),
                                  collision(nm + "_c", g, pos)))

    # ---- ceiling (visual only, gives an enclosed hall look)
    parts.append(static_model(
        "ceiling",
        visual("ceiling_v", box_geom(18.4, 12.4, 0.08), (0.0, 0.0, 2.62),
               color=(0.52, 0.55, 0.58), spec=0.02),
    ))

    # ---- central equipment island
    g = box_geom(ISLAND_X * 2, ISLAND_Y * 2, ISLAND_H)
    vis = [visual("island_v", g, (0, 0, ISLAND_H / 2), color=C_ISLAND, spec=0.1),
           visual("island_top", box_geom(6.6, 2.6, 0.04), (0, 0, ISLAND_H + 0.02), color=C_ISLAND_TOP)]
    # decorative cabinets standing on the island
    cab_defs = [(-2.6, 0.4), (-1.6, 0.5), (0.2, 0.3), (1.1, 0.6), (2.5, 0.2)]
    for i, (cx, cy) in enumerate(cab_defs):
        h = 0.85 if i % 2 == 0 else 0.65
        vis.append(visual(f"cab_{i}", box_geom(0.55, 0.45, h),
                          (cx, cy, ISLAND_H + 0.04 + h / 2),
                          color=(0.55, 0.58, 0.62) if i % 2 else (0.62, 0.64, 0.67), spec=0.15))
        vis.append(visual(f"cab_{i}_lamp", box_geom(0.05, 0.03, 0.03),
                          (cx - 0.20, cy - 0.23, ISLAND_H + 0.04 + h * 0.75),
                          color=(0.1, 0.9, 0.3), emissive=(0.08, 0.8, 0.25)))
    # yellow safety lines on the floor around the island
    for i, (pos, size) in enumerate([
        ((0, 1.85, 0.004), (8.0, 0.08, 0.008)),
        ((0, -1.85, 0.004), (8.0, 0.08, 0.008)),
        ((3.85, 0, 0.004), (0.08, 3.7, 0.008)),
        ((-3.85, 0, 0.004), (0.08, 3.7, 0.008)),
    ]):
        vis.append(visual(f"safe_line_{i}", box_geom(*size), pos, color=C_YELLOW))
    parts.append(static_model("island", "".join(vis),
                              collision("island_c", g, (0, 0, ISLAND_H / 2))))

    # ---- inspection panels (mounted on the island faces)
    # panel origin sits PANEL_T/2 outside the island face so its front face is flush+thick
    px = ISLAND_X + PANEL_T / 2.0   # 3.53
    py = ISLAND_Y + PANEL_T / 2.0   # 1.53

    pre = PRESETS[ACTIVE]
    # P1 1#配电柜: west face, facing -x  -> yaw 0
    parts.append(make_panel(
        "panel_P1", (-px, 0.9, PANEL_Z, 0.0),
        {"kind": "pointer", "vmin": 0.0, "vmax": 12.0, "value": pre["P1_value"],
         "lights": pre["P1_lights"]}))

    # P2 2#配电柜: south face, facing -y -> yaw +pi/2
    parts.append(make_panel(
        "panel_P2", (-1.4, -py, PANEL_Z, math.pi / 2),
        {"kind": "digital", "text": pre["P2_text"],
         "lights": pre["P2_lights"]}))

    # P4 储罐区压力表: east face, facing +x -> yaw pi
    parts.append(make_panel(
        "panel_P4", (px, 0.5, PANEL_Z, math.pi),
        {"kind": "pointer", "vmin": 0.0, "vmax": 1.0, "value": pre["P4_value"],
         "lights": []}))

    # P5 3#配电柜: north face, facing +y -> yaw -pi/2
    parts.append(make_panel(
        "panel_P5", (0.6, py, PANEL_Z, -math.pi / 2),
        {"kind": "digital", "text": pre["P5_text"],
         "lights": pre["P5_lights"]}))

    # ---- P3 循环泵组 (south face, facing -y), with thermal hot-spot
    pump_vis = []
    pump_vis.append(visual("plinth", box_geom(0.72, 0.46, 0.50), (1.6, -1.73, 0.25),
                           color=(0.32, 0.34, 0.37), spec=0.1))
    # pump barrel (axis along x)
    pump_vis.append(visual("pump_body", cyl_geom(0.155, 0.34), (1.40, -1.75, 0.66),
                           rpy=(0, math.pi / 2, 0), color=(0.12, 0.36, 0.62), spec=0.25))
    pump_vis.append(visual("pump_flange", cyl_geom(0.175, 0.03), (1.56, -1.75, 0.66),
                           rpy=(0, math.pi / 2, 0), color=(0.20, 0.22, 0.25), spec=0.2))
    # motor body
    pump_vis.append(visual("motor_body", box_geom(0.34, 0.34, 0.32), (1.74, -1.75, 0.67),
                           color=(0.22, 0.24, 0.27), spec=0.2))
    # cooling fins
    for i in range(4):
        pump_vis.append(visual(f"fin_{i}", box_geom(0.34, 0.015, 0.02),
                               (1.74, -1.93, 0.56 + i * 0.07), color=(0.30, 0.32, 0.35)))
    # bearing housing facing the robot (-y)
    pump_vis.append(visual("bearing", cyl_geom(0.095, 0.06), (1.74, -1.945, 0.72),
                           rpy=(math.pi / 2, 0, 0), color=(0.14, 0.15, 0.17), spec=0.2))
    # hot-spot (emissive, orange-red) —— 由场景预设 P3_hot 控制是否过热
    if PRESETS[ACTIVE].get("P3_hot", True):
        pump_vis.append(visual("hotspot_core", cyl_geom(0.072, 0.022), (1.74, -1.985, 0.72),
                               rpy=(math.pi / 2, 0, 0), color=(1.0, 0.36, 0.05),
                               emissive=(1.0, 0.30, 0.03)))
    else:
        pump_vis.append(visual("hotspot_core", cyl_geom(0.072, 0.022), (1.74, -1.985, 0.72),
                               rpy=(math.pi / 2, 0, 0), color=(0.16, 0.17, 0.19), emissive=None))
    # inlet / outlet pipes
    pump_vis.append(visual("pipe_in", cyl_geom(0.05, 0.55), (1.40, -1.62, 0.98),
                           rpy=(0, math.pi / 2, 0), color=(0.55, 0.57, 0.60), spec=0.3))
    pump_vis.append(visual("pipe_up", cyl_geom(0.05, 0.40), (1.12, -1.62, 0.80),
                           color=(0.55, 0.57, 0.60), spec=0.3))
    parts.append(static_model(
        "pump_P3", "".join(pump_vis),
        collision("plinth_c", box_geom(0.72, 0.46, 0.50), (1.6, -1.73, 0.25))))

    # ---- charging dock
    dock_vis = [
        visual("dock_pad", box_geom(0.90, 0.72, 0.015), (-7.8, -4.55, 0.008),
               color=(0.10, 0.45, 0.30), spec=0.1),
        visual("dock_frame", box_geom(0.94, 0.76, 0.006), (-7.8, -4.55, 0.004),
               color=(0.85, 0.85, 0.82)),
        visual("dock_pile", box_geom(0.36, 0.26, 0.90), (-7.8, -5.45, 0.45),
               color=(0.20, 0.22, 0.25), spec=0.15),
        visual("dock_led", box_geom(0.28, 0.02, 0.05), (-7.8, -5.315, 0.78),
               color=(0.10, 0.95, 0.35), emissive=(0.08, 0.85, 0.30)),
        visual("dock_screen", box_geom(0.22, 0.01, 0.12), (-7.8, -5.315, 0.55),
               color=(0.05, 0.25, 0.35), emissive=(0.03, 0.18, 0.25)),
    ]
    parts.append(static_model(
        "dock", "".join(dock_vis),
        collision("dock_pile_c", box_geom(0.36, 0.26, 0.90), (-7.8, -5.45, 0.45))))

    # ---- props forcing detours
    # pallet 1 (west corridor)
    p1_vis = [
        visual("pallet_a", box_geom(0.82, 0.82, 0.14), (-6.0, -1.3, 0.07),
               color=(0.55, 0.40, 0.24), spec=0.05),
        visual("pallet_a_box", box_geom(0.66, 0.66, 0.62), (-6.0, -1.3, 0.45),
               color=(0.50, 0.38, 0.26), spec=0.05),
    ]
    parts.append(static_model("pallet_west", "".join(p1_vis),
                              collision("pallet_west_c", box_geom(0.82, 0.82, 0.76), (-6.0, -1.3, 0.38))))

    # pillar (south-east corridor)
    parts.append(static_model(
        "pillar_east",
        visual("pillar_v", box_geom(0.45, 0.45, 2.6), (6.3, -2.5, 1.3), color=(0.60, 0.60, 0.62)),
        collision("pillar_c", box_geom(0.45, 0.45, 2.6), (6.3, -2.5, 1.3))))

    # pallet 2 (north corridor)
    p2_vis = [
        visual("pallet_b", box_geom(0.74, 0.74, 0.14), (-2.0, 4.4, 0.07),
               color=(0.55, 0.40, 0.24), spec=0.05),
        visual("pallet_b_box", box_geom(0.58, 0.58, 0.62), (-2.0, 4.4, 0.45),
               color=(0.32, 0.45, 0.55), spec=0.05),
    ]
    parts.append(static_model("pallet_north", "".join(p2_vis),
                              collision("pallet_north_c", box_geom(0.74, 0.74, 0.76), (-2.0, 4.4, 0.38))))

    # ---- assemble world
    header = """<?xml version="1.0"?>
<sdf version="1.9">
  <world name="factory">
    <physics name="default_physics" default="true" type="ignored">
      <max_step_size>0.005</max_step_size>
      <real_time_factor>1.0</real_time_factor>
      <real_time_update_rate>200</real_time_update_rate>
    </physics>
    <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/>
    <plugin filename="gz-sim-user-commands-system" name="gz::sim::systems::UserCommands"/>
    <plugin filename="gz-sim-scene-broadcaster-system" name="gz::sim::systems::SceneBroadcaster"/>
    <plugin filename="gz-sim-sensors-system" name="gz::sim::systems::Sensors">
      <render_engine>ogre2</render_engine>
    </plugin>
    <scene>
      <ambient>0.55 0.57 0.60 1</ambient>
      <background>0.08 0.10 0.13 1</background>
      <shadows>false</shadows>
      <grid>false</grid>
    </scene>
    <light type="directional" name="sun">
      <cast_shadows>false</cast_shadows>
      <pose>0 0 12 0 0 0</pose>
      <diffuse>1.0 0.98 0.94 1</diffuse>
      <specular>0.3 0.3 0.3 1</specular>
      <direction>-0.25 0.15 -1</direction>
    </light>
    <light type="point" name="fill_east">
      <pose>5 0 4.5 0 0 0</pose>
      <diffuse>0.35 0.38 0.42 1</diffuse>
      <specular>0.05 0.05 0.05 1</specular>
      <attenuation><range>15</range><constant>0.5</constant><linear>0.05</linear><quadratic>0.01</quadratic></attenuation>
    </light>
    <light type="point" name="fill_west">
      <pose>-5 0 4.5 0 0 0</pose>
      <diffuse>0.35 0.38 0.42 1</diffuse>
      <specular>0.05 0.05 0.05 1</specular>
      <attenuation><range>15</range><constant>0.5</constant><linear>0.05</linear><quadratic>0.01</quadratic></attenuation>
    </light>
"""
    footer = """
  </world>
</sdf>
"""
    return header + "\n".join("    " + p for p in parts) + footer


def obstacles_yaml():
    """2D obstacle rectangles (world frame) used by the lightweight lidar simulator."""
    rects = [
        ("wall_north", -9.2, 9.2, 6.0, 6.2),
        ("wall_south", -9.2, 9.2, -6.2, -6.0),
        ("wall_east", 9.0, 9.2, -6.2, 6.2),
        ("wall_west", -9.2, -9.0, -6.2, 6.2),
        ("island", -3.5, 3.5, -1.5, 1.5),
        ("pallet_west", -6.41, -5.59, -1.71, -0.89),
        ("pillar_east", 6.075, 6.525, -2.725, -2.275),
        ("pallet_north", -2.37, -1.63, 4.03, 4.77),
        ("dock_pile", -7.98, -7.62, -5.58, -5.32),
        ("pump_plinth", 1.24, 1.96, -1.96, -1.50),
    ]
    lines = ["# 2D obstacles (world frame) for lidar ray casting: name, xmin, xmax, ymin, ymax", "obstacles:"]
    for nm, x0, x1, y0, y1 in rects:
        lines.append(f"  - {{name: {nm}, xmin: {x0}, xmax: {x1}, ymin: {y0}, ymax: {y1}}}")
    lines.append(f"robot_spawn: {{x: {DOCK[0]}, y: {DOCK[1]}, yaw: {DOCK[2]}}}")
    return "\n".join(lines) + "\n"


def main():
    global ACTIVE
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    args = [a for a in sys.argv[1:]]
    if "--preset" in args:
        i = args.index("--preset")
        ACTIVE = args[i + 1] if i + 1 < len(args) else "default"
        del args[i:i + 2]
    if ACTIVE not in PRESETS:
        print("unknown preset:", ACTIVE, "available:", list(PRESETS.keys()))
        sys.exit(2)
    out = args[0] if len(args) > 0 else os.path.join(here, "src", "patrol_sim", "worlds", "factory.sdf")
    geom = args[1] if len(args) > 1 else os.path.join(here, "src", "patrol_sim", "config", "world_geometry.yaml")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    os.makedirs(os.path.dirname(geom), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(build())
    with open(geom, "w", encoding="utf-8") as fh:
        fh.write(obstacles_yaml())
    print("preset:", ACTIVE)
    print("world written:", out, os.path.getsize(out), "bytes")
    print("geometry written:", geom)
    # print map-frame inspection poses for convenience (map origin = dock)
    dx, dy, _ = DOCK
    stops = {
        "P1": (-ISLAND_X - PANEL_T / 2.0 - STOP_OFFSET, 0.9, 0.0),
        "P2": (-1.4, -ISLAND_Y - PANEL_T / 2.0 - STOP_OFFSET, math.pi / 2),
        "P3": (1.6, -ISLAND_Y - PANEL_T / 2.0 - STOP_OFFSET, math.pi / 2),
        "P4": (ISLAND_X + PANEL_T / 2.0 + STOP_OFFSET, 0.5, math.pi),
        "P5": (0.6, ISLAND_Y + PANEL_T / 2.0 + STOP_OFFSET, -math.pi / 2),
    }
    print("map-frame poses (map origin = dock):")
    for k, (x, y, yaw) in stops.items():
        print(f"  {k}: x={x - dx:.2f} y={y - dy:.2f} yaw={yaw:.4f}   (world {x:.2f}, {y:.2f})")


if __name__ == "__main__":
    main()
