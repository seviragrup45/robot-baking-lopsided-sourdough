#!/usr/bin/env python3
"""Procedural 1024x1024 illustration: a tiny earnest flour-dusted kitchen robot
proudly presenting a hilariously lopsided loaf of sourdough bread.

Stage 2 full painterly rewrite:
- Unified smooth-union (smin) SDF sculpted lopsided sourdough loaf with
  continuous 3D surface normals, toasted mahogany crust, raised ear,
  porous pale crumb slash, blisters, and matte flour dusting.
- Bigger, chunkier vintage-cream robot with warm golden oven rim-light,
  cool teal ambient bounce, clearly visible crooked flour-puff chef hat,
  flour-dipped antenna, expressive glossy eyes, rosy cheeks, and crisp
  white flour handprints popping against warm ivory enamel and teal trim.
- Clear wooden counter lanes with unmistakable white robot flour footprints,
  a crumpled stitched burlap flour sack spilling a powdery cascade,
  tilted glazed mixing bowl with spoon/dough blob, and dusty rolling pin.
- Pure Python 3 standard library only. 2x supersampled (2048x2048 -> 1024x1024).
- Custom zlib + struct PNG encoder with adaptive Up/Sub/None filtering.
- 100% deterministic across runs.
"""

from __future__ import annotations

import math
import os
import random
import struct
import sys
import zlib

OUT_W = 1024
OUT_H = 1024
SS = 2
W = OUT_W * SS
H = OUT_H * SS


def clamp01(v: float) -> float:
    if v <= 0.0:
        return 0.0
    if v >= 1.0:
        return 1.0
    return v


def clamp255(v: float) -> int:
    if v <= 0.0:
        return 0
    if v >= 255.0:
        return 255
    return int(v + 0.5)


def smoothstep(e0: float, e1: float, x: float) -> float:
    if e1 == e0:
        return 0.0
    t = clamp01((x - e0) / (e1 - e0))
    return t * t * (3.0 - 2.0 * t)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def smin(a: float, b: float, k: float) -> float:
    """Polynomial smooth minimum for organic SDF unions."""
    h = max(k - abs(a - b), 0.0) / k
    return min(a, b) - h * h * k * 0.25


def hash2(ix: int, iy: int) -> float:
    n = (ix * 374761393 + iy * 668265263) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n ^= n >> 16
    return (n & 0xFFFFFF) / 16777216.0


def vnoise(x: float, y: float) -> float:
    ix = math.floor(x)
    iy = math.floor(y)
    fx = x - ix
    fy = y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    v00 = hash2(ix, iy)
    v10 = hash2(ix + 1, iy)
    v01 = hash2(ix, iy + 1)
    v11 = hash2(ix + 1, iy + 1)
    return (v00 + (v10 - v00) * ux) + ((v01 + (v11 - v01) * ux) - (v00 + (v10 - v00) * ux)) * uy


def fbm2(x: float, y: float) -> float:
    return 0.65 * vnoise(x, y) + 0.35 * vnoise(x * 2.03 + 17.1, y * 2.03 + 9.4)


class Canvas:
    """RGB bytearray canvas operating in logical 1024x1024 coords scaled by SS."""

    def __init__(self, width: int, height: int, scale: int = 2) -> None:
        self.w = width
        self.h = height
        self.s = scale
        n = width * height
        self.r = bytearray(n)
        self.g = bytearray(n)
        self.b = bytearray(n)

    def _bbox(self, x0: float, y0: float, x1: float, y1: float) -> tuple[int, int, int, int]:
        s = self.s
        return (
            max(0, int(math.floor(x0 * s))),
            max(0, int(math.floor(y0 * s))),
            min(self.w, int(math.ceil(x1 * s))),
            min(self.h, int(math.ceil(y1 * s))),
        )

    def fill_rect(self, x0: float, y0: float, x1: float, y1: float, color: tuple[int, int, int], alpha: float = 1.0) -> None:
        ix0, iy0, ix1, iy1 = self._bbox(x0, y0, x1, y1)
        if ix0 >= ix1 or iy0 >= iy1:
            return
        w = self.w
        r, g, b = self.r, self.g, self.b
        cr, cg, cb = color
        if alpha >= 0.999:
            span = ix1 - ix0
            rb = bytes((cr,)) * span
            gb = bytes((cg,)) * span
            bb = bytes((cb,)) * span
            for y in range(iy0, iy1):
                base = y * w + ix0
                r[base:base + span] = rb
                g[base:base + span] = gb
                b[base:base + span] = bb
        else:
            inv = 1.0 - alpha
            ar, ag, ab = cr * alpha, cg * alpha, cb * alpha
            for y in range(iy0, iy1):
                base = y * w
                for x in range(ix0, ix1):
                    i = base + x
                    r[i] = int(r[i] * inv + ar + 0.5)
                    g[i] = int(g[i] * inv + ag + 0.5)
                    b[i] = int(b[i] * inv + ab + 0.5)

    def fill_rect_vgrad(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        c_top: tuple[int, int, int],
        c_bot: tuple[int, int, int],
        alpha: float = 1.0,
    ) -> None:
        ix0, iy0, ix1, iy1 = self._bbox(x0, y0, x1, y1)
        if ix0 >= ix1 or iy0 >= iy1:
            return
        w = self.w
        inv_s = 1.0 / self.s
        inv_h = 1.0 / max(1e-6, y1 - y0)
        r, g, b = self.r, self.g, self.b
        span = ix1 - ix0
        r0, g0, b0 = c_top
        r1, g1, b1 = c_bot
        if alpha >= 0.999:
            for y in range(iy0, iy1):
                t = clamp01(((y + 0.5) * inv_s - y0) * inv_h)
                base = y * w + ix0
                r[base:base + span] = bytes((clamp255(r0 + (r1 - r0) * t),)) * span
                g[base:base + span] = bytes((clamp255(g0 + (g1 - g0) * t),)) * span
                b[base:base + span] = bytes((clamp255(b0 + (b1 - b0) * t),)) * span
        else:
            inv = 1.0 - alpha
            for y in range(iy0, iy1):
                t = clamp01(((y + 0.5) * inv_s - y0) * inv_h)
                ar = (r0 + (r1 - r0) * t) * alpha
                ag = (g0 + (g1 - g0) * t) * alpha
                ab = (b0 + (b1 - b0) * t) * alpha
                base = y * w
                for x in range(ix0, ix1):
                    i = base + x
                    r[i] = clamp255(r[i] * inv + ar)
                    g[i] = clamp255(g[i] * inv + ag)
                    b[i] = clamp255(b[i] * inv + ab)

    def radial_glow(
        self,
        cx: float,
        cy: float,
        rx: float,
        ry: float,
        color: tuple[int, int, int],
        alpha: float = 0.5,
        power: float = 1.8,
        mode: str = "alpha",
    ) -> None:
        ix0, iy0, ix1, iy1 = self._bbox(cx - rx, cy - ry, cx + rx, cy + ry)
        if ix0 >= ix1 or iy0 >= iy1:
            return
        w = self.w
        inv_s = 1.0 / self.s
        inv_rx = 1.0 / rx
        inv_ry = 1.0 / ry
        r, g, b = self.r, self.g, self.b
        cr, cg, cb = color
        xs2 = [(((x + 0.5) * inv_s - cx) * inv_rx) ** 2 for x in range(ix0, ix1)]
        if mode == "add":
            for y in range(iy0, iy1):
                dy = ((y + 0.5) * inv_s - cy) * inv_ry
                dy2 = dy * dy
                if dy2 >= 1.0:
                    continue
                base = y * w + ix0
                for k, dx2 in enumerate(xs2):
                    d2 = dx2 + dy2
                    if d2 >= 1.0:
                        continue
                    f = (1.0 - math.sqrt(d2)) ** power * alpha
                    i = base + k
                    nr = r[i] + cr * f
                    ng = g[i] + cg * f
                    nb = b[i] + cb * f
                    r[i] = 255 if nr >= 255 else int(nr + 0.5)
                    g[i] = 255 if ng >= 255 else int(ng + 0.5)
                    b[i] = 255 if nb >= 255 else int(nb + 0.5)
        else:
            for y in range(iy0, iy1):
                dy = ((y + 0.5) * inv_s - cy) * inv_ry
                dy2 = dy * dy
                if dy2 >= 1.0:
                    continue
                base = y * w + ix0
                for k, dx2 in enumerate(xs2):
                    d2 = dx2 + dy2
                    if d2 >= 1.0:
                        continue
                    f = (1.0 - math.sqrt(d2)) ** power * alpha
                    inv = 1.0 - f
                    i = base + k
                    r[i] = int(r[i] * inv + cr * f + 0.5)
                    g[i] = int(g[i] * inv + cg * f + 0.5)
                    b[i] = int(b[i] * inv + cb * f + 0.5)

    def fill_rrect(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        radius: float,
        color: tuple[int, int, int],
        alpha: float = 1.0,
        c_bot: tuple[int, int, int] | None = None,
        outline: tuple[int, int, int] | None = None,
        outline_w: float = 0.0,
    ) -> None:
        pad = outline_w + 1.5
        ix0, iy0, ix1, iy1 = self._bbox(x0 - pad, y0 - pad, x1 + pad, y1 + pad)
        if ix0 >= ix1 or iy0 >= iy1:
            return
        w = self.w
        inv_s = 1.0 / self.s
        cx = 0.5 * (x0 + x1)
        cy = 0.5 * (y0 + y1)
        hw = 0.5 * (x1 - x0) - radius
        hh = 0.5 * (y1 - y0) - radius
        inv_h = 1.0 / max(1e-6, y1 - y0)
        r, g, b = self.r, self.g, self.b
        cr0, cg0, cb0 = color
        use_grad = c_bot is not None
        if use_grad:
            cr1, cg1, cb1 = c_bot  # type: ignore[misc]
        use_out = outline is not None and outline_w > 0.0
        if use_out:
            or_, og_, ob_ = outline  # type: ignore[misc]
        aa = 0.75
        for y in range(iy0, iy1):
            py = (y + 0.5) * inv_s
            qy = abs(py - cy) - hh
            qyc = qy if qy > 0.0 else 0.0
            if use_grad:
                t = clamp01((py - y0) * inv_h)
                fc_r = cr0 + (cr1 - cr0) * t
                fc_g = cg0 + (cg1 - cg0) * t
                fc_b = cb0 + (cb1 - cb0) * t
            else:
                fc_r, fc_g, fc_b = cr0, cg0, cb0
            base = y * w
            for x in range(ix0, ix1):
                px = (x + 0.5) * inv_s
                qx = abs(px - cx) - hw
                qxc = qx if qx > 0.0 else 0.0
                sd = math.hypot(qxc, qyc) + min(max(qx, qy), 0.0) - radius
                if sd >= (outline_w * 0.5 if use_out else 0.0) + aa:
                    continue
                i = base + x
                fa = clamp01((aa - sd) / (2.0 * aa)) * alpha
                if fa > 0.0:
                    inv = 1.0 - fa
                    r[i] = clamp255(r[i] * inv + fc_r * fa)
                    g[i] = clamp255(g[i] * inv + fc_g * fa)
                    b[i] = clamp255(b[i] * inv + fc_b * fa)
                if use_out:
                    ea = clamp01((outline_w * 0.5 + aa - abs(sd)) / (2.0 * aa)) * alpha
                    if ea > 0.0:
                        inv = 1.0 - ea
                        r[i] = clamp255(r[i] * inv + or_ * ea)
                        g[i] = clamp255(g[i] * inv + og_ * ea)
                        b[i] = clamp255(b[i] * inv + ob_ * ea)

    def fill_ellipse(
        self,
        cx: float,
        cy: float,
        rx: float,
        ry: float,
        color: tuple[int, int, int],
        angle: float = 0.0,
        alpha: float = 1.0,
        softness: float = 0.0,
        shade_dir: tuple[float, float] | None = None,
        shade_light: tuple[int, int, int] | None = None,
        shade_dark: tuple[int, int, int] | None = None,
        rim_color: tuple[int, int, int] | None = None,
        rim_dir: tuple[float, float] = (0.0, 1.0),
        rim_strength: float = 0.0,
        rim2_color: tuple[int, int, int] | None = None,
        rim2_dir: tuple[float, float] = (-0.8, -0.5),
        rim2_strength: float = 0.0,
        tex_amp: float = 0.0,
        tex_scale: float = 0.04,
        outline: tuple[int, int, int] | None = None,
        outline_w: float = 0.0,
    ) -> None:
        ca = math.cos(angle)
        sa = math.sin(angle)
        ex = math.hypot(rx * ca, ry * sa) + outline_w + softness + 2.0
        ey = math.hypot(rx * sa, ry * ca) + outline_w + softness + 2.0
        ix0, iy0, ix1, iy1 = self._bbox(cx - ex, cy - ey, cx + ex, cy + ey)
        if ix0 >= ix1 or iy0 >= iy1:
            return
        w = self.w
        inv_s = 1.0 / self.s
        inv_rx = 1.0 / rx
        inv_ry = 1.0 / ry
        r, g, b = self.r, self.g, self.b
        cr, cg, cb = color
        use_shade = shade_dir is not None and shade_light is not None and shade_dark is not None
        if use_shade:
            lx, ly = shade_dir  # type: ignore[misc]
            ll = math.hypot(lx, ly) or 1.0
            lx /= ll
            ly /= ll
            slr, slg, slb = shade_light  # type: ignore[misc]
            sdr, sdg, sdb = shade_dark  # type: ignore[misc]
        use_rim = rim_color is not None and rim_strength > 0.0
        if use_rim:
            rmx, rmy = rim_dir
            rl = math.hypot(rmx, rmy) or 1.0
            rmx /= rl
            rmy /= rl
            rmr, rmg, rmb = rim_color  # type: ignore[misc]
        use_rim2 = rim2_color is not None and rim2_strength > 0.0
        if use_rim2:
            rm2x, rm2y = rim2_dir
            rl2 = math.hypot(rm2x, rm2y) or 1.0
            rm2x /= rl2
            rm2y /= rl2
            rm2r, rm2g, rm2b = rim2_color  # type: ignore[misc]
        use_out = outline is not None and outline_w > 0.0
        if use_out:
            or_, og_, ob_ = outline  # type: ignore[misc]
        avg_r = 0.5 * (rx + ry)
        edge_soft = max(0.75, softness)
        for y in range(iy0, iy1):
            py = (y + 0.5) * inv_s
            dy = py - cy
            base = y * w
            for x in range(ix0, ix1):
                px = (x + 0.5) * inv_s
                dx = px - cx
                ux = (dx * ca + dy * sa) * inv_rx
                uy = (-dx * sa + dy * ca) * inv_ry
                d = math.hypot(ux, uy)
                sd = (d - 1.0) * avg_r
                if sd >= edge_soft + (outline_w * 0.5 if use_out else 0.0):
                    continue
                if use_shade:
                    nz = math.sqrt(max(0.0, 1.0 - min(1.0, d * d)))
                    dot = ux * lx + uy * ly + nz * 0.52
                    if dot >= 0.0:
                        t = clamp01(dot * 0.92)
                        pr = cr + (slr - cr) * t
                        pg = cg + (slg - cg) * t
                        pb = cb + (slb - cb) * t
                    else:
                        t = clamp01(-dot * 1.15)
                        pr = cr + (sdr - cr) * t
                        pg = cg + (sdg - cg) * t
                        pb = cb + (sdb - cb) * t
                else:
                    pr, pg, pb = cr, cg, cb
                if tex_amp > 0.0:
                    n = (vnoise(px * tex_scale, py * tex_scale) - 0.5) * tex_amp
                    pr += n
                    pg += n * 0.94
                    pb += n * 0.85
                if use_rim and d > 0.42:
                    rdot = clamp01(ux * rmx + uy * rmy)
                    rf = smoothstep(0.50, 0.98, d) * rdot * rim_strength
                    pr += (rmr - pr) * rf
                    pg += (rmg - pg) * rf
                    pb += (rmb - pb) * rf
                if use_rim2 and d > 0.42:
                    rdot2 = clamp01(ux * rm2x + uy * rm2y)
                    rf2 = smoothstep(0.52, 0.98, d) * rdot2 * rim2_strength
                    pr += (rm2r - pr) * rf2
                    pg += (rm2g - pg) * rf2
                    pb += (rm2b - pb) * rf2
                i = base + x
                if softness > 0.75:
                    fa = clamp01((1.0 - d) * avg_r / softness) * alpha
                    fa = fa * fa * (3.0 - 2.0 * fa)
                else:
                    fa = clamp01((edge_soft - sd) / (2.0 * edge_soft)) * alpha
                if fa > 0.0:
                    if fa >= 0.999:
                        r[i] = clamp255(pr)
                        g[i] = clamp255(pg)
                        b[i] = clamp255(pb)
                    else:
                        inv = 1.0 - fa
                        r[i] = clamp255(r[i] * inv + pr * fa)
                        g[i] = clamp255(g[i] * inv + pg * fa)
                        b[i] = clamp255(b[i] * inv + pb * fa)
                if use_out:
                    ea = clamp01((outline_w * 0.5 + 0.75 - abs(sd)) / 1.5) * alpha
                    if ea > 0.0:
                        inv = 1.0 - ea
                        r[i] = clamp255(r[i] * inv + or_ * ea)
                        g[i] = clamp255(g[i] * inv + og_ * ea)
                        b[i] = clamp255(b[i] * inv + ob_ * ea)

    def fill_capsule(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        r0: float,
        r1: float,
        color: tuple[int, int, int],
        alpha: float = 1.0,
        shade_light: tuple[int, int, int] | None = None,
        shade_dark: tuple[int, int, int] | None = None,
        outline: tuple[int, int, int] | None = None,
        outline_w: float = 0.0,
    ) -> None:
        rmax = max(r0, r1) + outline_w + 2.0
        ix0, iy0, ix1, iy1 = self._bbox(min(x0, x1) - rmax, min(y0, y1) - rmax, max(x0, x1) + rmax, max(y0, y1) + rmax)
        if ix0 >= ix1 or iy0 >= iy1:
            return
        w = self.w
        inv_s = 1.0 / self.s
        vx = x1 - x0
        vy = y1 - y0
        len2 = vx * vx + vy * vy or 1e-6
        seg_len = math.sqrt(len2)
        nx = -vy / seg_len
        ny = vx / seg_len
        cr, cg, cb = color
        use_shade = shade_light is not None and shade_dark is not None
        if use_shade:
            slr, slg, slb = shade_light  # type: ignore[misc]
            sdr, sdg, sdb = shade_dark  # type: ignore[misc]
        use_out = outline is not None and outline_w > 0.0
        if use_out:
            or_, og_, ob_ = outline  # type: ignore[misc]
        r, g, b = self.r, self.g, self.b
        aa = 0.75
        for y in range(iy0, iy1):
            py = (y + 0.5) * inv_s
            dy0 = py - y0
            base = y * w
            for x in range(ix0, ix1):
                px = (x + 0.5) * inv_s
                dx0 = px - x0
                t = clamp01((dx0 * vx + dy0 * vy) / len2)
                cx = x0 + vx * t
                cy = y0 + vy * t
                rad = r0 + (r1 - r0) * t
                ddx = px - cx
                ddy = py - cy
                sd = math.hypot(ddx, ddy) - rad
                if sd >= aa + (outline_w * 0.5 if use_out else 0.0):
                    continue
                if use_shade and rad > 0.5:
                    side = (ddx * nx + ddy * ny) / rad
                    if ny > 0:
                        side = -side
                    if side >= 0.0:
                        k = clamp01(side * 0.85)
                        pr = cr + (slr - cr) * k
                        pg = cg + (slg - cg) * k
                        pb = cb + (slb - cb) * k
                    else:
                        k = clamp01(-side * 0.95)
                        pr = cr + (sdr - cr) * k
                        pg = cg + (sdg - cg) * k
                        pb = cb + (sdb - cb) * k
                else:
                    pr, pg, pb = cr, cg, cb
                i = base + x
                fa = clamp01((aa - sd) / (2.0 * aa)) * alpha
                if fa > 0.0:
                    inv = 1.0 - fa
                    r[i] = clamp255(r[i] * inv + pr * fa)
                    g[i] = clamp255(g[i] * inv + pg * fa)
                    b[i] = clamp255(b[i] * inv + pb * fa)
                if use_out:
                    ea = clamp01((outline_w * 0.5 + aa - abs(sd)) / (2.0 * aa)) * alpha
                    if ea > 0.0:
                        inv = 1.0 - ea
                        r[i] = clamp255(r[i] * inv + or_ * ea)
                        g[i] = clamp255(g[i] * inv + og_ * ea)
                        b[i] = clamp255(b[i] * inv + ob_ * ea)

    def stroke_bezier(
        self,
        pts: list[tuple[float, float]],
        r_start: float,
        r_end: float,
        color: tuple[int, int, int],
        alpha_start: float = 1.0,
        alpha_end: float = 1.0,
        steps: int = 38,
    ) -> None:
        n = len(pts)

        def ev(t: float) -> tuple[float, float]:
            u = 1.0 - t
            if n == 3:
                return (
                    u * u * pts[0][0] + 2 * u * t * pts[1][0] + t * t * pts[2][0],
                    u * u * pts[0][1] + 2 * u * t * pts[1][1] + t * t * pts[2][1],
                )
            return (
                u * u * u * pts[0][0] + 3 * u * u * t * pts[1][0] + 3 * u * t * t * pts[2][0] + t * t * t * pts[3][0],
                u * u * u * pts[0][1] + 3 * u * u * t * pts[1][1] + 3 * u * t * t * pts[2][1] + t * t * t * pts[3][1],
            )

        prev = ev(0.0)
        for k in range(1, steps + 1):
            t0 = (k - 1) / steps
            t1 = k / steps
            cur = ev(t1)
            tm = 0.5 * (t0 + t1)
            self.fill_capsule(prev[0], prev[1], cur[0], cur[1], lerp(r_start, r_end, tm), lerp(r_start, r_end, tm), color, alpha=lerp(alpha_start, alpha_end, tm))
            prev = cur

    def stroke_arc(
        self,
        cx: float,
        cy: float,
        rx: float,
        ry: float,
        a0: float,
        a1: float,
        thickness: float,
        color: tuple[int, int, int],
        alpha: float = 1.0,
        steps: int = 24,
    ) -> None:
        px = cx + math.cos(a0) * rx
        py = cy + math.sin(a0) * ry
        for k in range(1, steps + 1):
            a = lerp(a0, a1, k / steps)
            nx = cx + math.cos(a) * rx
            ny = cy + math.sin(a) * ry
            self.fill_capsule(px, py, nx, ny, thickness, thickness, color, alpha=alpha)
            px, py = nx, ny

    def fill_polygon(self, pts: list[tuple[float, float]], color: tuple[int, int, int], alpha: float = 1.0) -> None:
        ys = [p[1] for p in pts]
        xs = [p[0] for p in pts]
        ix0, iy0, ix1, iy1 = self._bbox(min(xs) - 1, min(ys) - 1, max(xs) + 1, max(ys) + 1)
        if ix0 >= ix1 or iy0 >= iy1:
            return
        w = self.w
        inv_s = 1.0 / self.s
        cr, cg, cb = color
        r, g, b = self.r, self.g, self.b
        n = len(pts)
        edges = [(pts[i][0], pts[i][1], pts[(i + 1) % n][0], pts[(i + 1) % n][1]) for i in range(n) if pts[i][1] != pts[(i + 1) % n][1]]
        inv = 1.0 - alpha
        ar, ag, ab = cr * alpha, cg * alpha, cb * alpha
        for y in range(iy0, iy1):
            py = (y + 0.5) * inv_s
            hits = []
            for x1, y1, x2, y2 in edges:
                if (y1 <= py < y2) or (y2 <= py < y1):
                    hits.append(x1 + (py - y1) / (y2 - y1) * (x2 - x1))
            hits.sort()
            base = y * w
            for k in range(0, len(hits) - 1, 2):
                sx0 = max(ix0, int(math.floor(hits[k] * self.s)))
                sx1 = min(ix1, int(math.ceil(hits[k + 1] * self.s)))
                if sx1 <= sx0:
                    continue
                if alpha >= 0.999:
                    ln = sx1 - sx0
                    r[base + sx0:base + sx1] = bytes((cr,)) * ln
                    g[base + sx0:base + sx1] = bytes((cg,)) * ln
                    b[base + sx0:base + sx1] = bytes((cb,)) * ln
                else:
                    for x in range(sx0, sx1):
                        i = base + x
                        r[i] = int(r[i] * inv + ar + 0.5)
                        g[i] = int(g[i] * inv + ag + 0.5)
                        b[i] = int(b[i] * inv + ab + 0.5)

    def fill_blob(
        self,
        cx: float,
        cy: float,
        rx: float,
        ry: float,
        lobes: list[tuple[float, float, float]],
        color: tuple[int, int, int],
        alpha: float = 1.0,
        softness: float = 1.0,
        shade_light: tuple[int, int, int] | None = None,
        shade_dark: tuple[int, int, int] | None = None,
    ) -> None:
        pad = rx * 0.36 + softness + 4.0
        ix0, iy0, ix1, iy1 = self._bbox(cx - rx - pad, cy - ry - pad, cx + rx + pad, cy + ry + pad)
        if ix0 >= ix1 or iy0 >= iy1:
            return
        w = self.w
        inv_s = 1.0 / self.s
        inv_rx = 1.0 / rx
        inv_ry = 1.0 / ry
        r, g, b = self.r, self.g, self.b
        cr, cg, cb = color
        use_shade = shade_light is not None and shade_dark is not None
        if use_shade:
            slr, slg, slb = shade_light  # type: ignore[misc]
            sdr, sdg, sdb = shade_dark  # type: ignore[misc]
        avg_r = 0.5 * (rx + ry)
        for y in range(iy0, iy1):
            dy = ((y + 0.5) * inv_s - cy) * inv_ry
            base = y * w
            for x in range(ix0, ix1):
                dx = ((x + 0.5) * inv_s - cx) * inv_rx
                ang = math.atan2(dy, dx)
                rad_mod = 1.0
                for amp, freq, phase in lobes:
                    rad_mod += amp * math.sin(ang * freq + phase)
                d = math.hypot(dx, dy) / max(0.3, rad_mod)
                sd = (d - 1.0) * avg_r
                if sd >= softness:
                    continue
                if use_shade:
                    shade = clamp01(0.55 - dy * 0.45 - dx * 0.22)
                    pr = lerp(cr, lerp(sdr, slr, shade), 0.58)
                    pg = lerp(cg, lerp(sdg, slg, shade), 0.58)
                    pb = lerp(cb, lerp(sdb, slb, shade), 0.58)
                else:
                    pr, pg, pb = cr, cg, cb
                a = clamp01((softness - sd) / (2.0 * softness)) * alpha
                i = base + x
                inv = 1.0 - a
                r[i] = clamp255(r[i] * inv + pr * a)
                g[i] = clamp255(g[i] * inv + pg * a)
                b[i] = clamp255(b[i] * inv + pb * a)

    def downsample_and_save_png(self, path: str) -> None:
        """2x2 box-downsample from 2048x2048 -> 1024x1024 and write PNG via zlib+struct."""
        out_w = self.w // 2
        out_h = self.h // 2
        w = self.w
        r, g, b = self.r, self.g, self.b
        stride = out_w * 3

        raw_rows = bytearray()
        prev_row = bytearray(stride)
        row_buf = bytearray(stride)

        for oy in range(out_h):
            y0 = oy * 2
            b0 = y0 * w
            b1 = b0 + w
            idx = 0
            for ox in range(out_w):
                x0 = ox * 2
                i00 = b0 + x0
                i01 = i00 + 1
                i10 = b1 + x0
                i11 = i10 + 1
                row_buf[idx] = (r[i00] + r[i01] + r[i10] + r[i11] + 2) >> 2
                row_buf[idx + 1] = (g[i00] + g[i01] + g[i10] + g[i11] + 2) >> 2
                row_buf[idx + 2] = (b[i00] + b[i01] + b[i10] + b[i11] + 2) >> 2
                idx += 3

            # Adaptive filter per row (choose smallest sum of signed bytes: None/Sub/Up).
            # Up (2) usually wins on smooth gradients; Sub (1) wins on vertical lines.
            f_up = bytes((row_buf[k] - prev_row[k]) & 0xFF for k in range(stride))
            cost_up = 0
            for v in f_up:
                cost_up += v if v < 128 else 256 - v
            f_sub = bytearray(stride)
            f_sub[0:3] = row_buf[0:3]
            for k in range(3, stride):
                f_sub[k] = (row_buf[k] - row_buf[k - 3]) & 0xFF
            cost_sub = 0
            for v in f_sub:
                cost_sub += v if v < 128 else 256 - v

            if cost_up <= cost_sub:
                raw_rows.append(2)
                raw_rows.extend(f_up)
            else:
                raw_rows.append(1)
                raw_rows.extend(f_sub)
            prev_row[:] = row_buf

        def chunk(tag: bytes, data: bytes) -> bytes:
            crc = zlib.crc32(tag + data) & 0xFFFFFFFF
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

        ihdr = struct.pack(">IIBBBBB", out_w, out_h, 8, 2, 0, 0, 0)
        idat = zlib.compress(bytes(raw_rows), level=9)
        png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")

        parent = os.path.dirname(os.path.abspath(path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "wb") as f:
            f.write(png)


def draw_background_wall(c: Canvas) -> None:
    """Deep rich teal tiled kitchen wall with soft atmospheric falloff and cozy props."""
    c.fill_rect_vgrad(0, 0, 1024, 725, (12, 46, 54), (24, 82, 90))
    c.radial_glow(512, 230, 560, 420, (44, 118, 126), alpha=0.52, power=1.5)
    # Warm golden atmospheric bloom climbing wall behind the oven & loaf.
    c.radial_glow(512, 545, 500, 380, (255, 138, 42), alpha=0.26, power=1.8, mode="add")

    rng = random.Random(107)
    tile_w = 104
    tile_h = 52
    for row in range(0, 14):
        y0 = row * tile_h
        offset = 0 if (row % 2 == 0) else -(tile_w // 2)
        for col in range(-1, 12):
            x0 = col * tile_w + offset
            if 262 < x0 and x0 + tile_w < 762 and y0 > 350:
                continue
            delta = rng.randint(-7, 7)
            tc = (
                max(10, min(62, 18 + delta + int(row * 0.4))),
                max(36, min(116, 72 + delta + int(row * 0.8))),
                max(44, min(124, 82 + delta + int(row * 0.7))),
            )
            c.fill_rrect(x0 + 2, y0 + 2, x0 + tile_w - 2, y0 + tile_h - 2, 4, tc, alpha=0.48)
            c.fill_rect(x0 + 5, y0 + 4, x0 + tile_w - 5, y0 + 7, (128, 198, 200), alpha=0.14)
            c.fill_rect(x0, y0 + tile_h - 2, x0 + tile_w, y0 + tile_h, (6, 26, 32), alpha=0.42)
            c.fill_rect(x0 + tile_w - 2, y0, x0 + tile_w, y0 + tile_h, (6, 26, 32), alpha=0.35)

    # Cozy vignette corners on wall.
    c.radial_glow(0, 0, 420, 360, (5, 18, 24), alpha=0.52, power=1.6)
    c.radial_glow(1024, 0, 420, 360, (5, 18, 24), alpha=0.52, power=1.6)

    # Soft muted wooden shelves on outer edges (uncluttered, zero text!).
    for sx0, sx1 in [(12, 196), (828, 1012)]:
        c.fill_rect(sx0 + 18, 294, sx0 + 32, 324, (8, 28, 32), alpha=0.52)
        c.fill_rect(sx1 - 32, 294, sx1 - 18, 324, (8, 28, 32), alpha=0.52)
        c.fill_rrect(sx0, 280, sx1, 296, 4, (92, 58, 36), c_bot=(60, 38, 22), outline=(30, 18, 12), outline_w=1.2)
        c.fill_rect(sx0 + 4, 281, sx1 - 4, 284, (168, 118, 74), alpha=0.32)

    # Left shelf props (soft low-contrast silhouette ceramics).
    c.fill_rrect(36, 218, 104, 280, 10, (176, 188, 180), c_bot=(120, 138, 134), outline=(36, 54, 56), outline_w=1.0)
    c.fill_rrect(32, 208, 108, 220, 6, (142, 86, 50), c_bot=(98, 56, 32))
    c.fill_ellipse(70, 206, 10, 7, (170, 110, 62))
    c.fill_rrect(124, 234, 174, 280, 8, (112, 158, 160), alpha=0.52, outline=(34, 66, 70), outline_w=1.0)
    c.fill_rrect(128, 252, 170, 276, 4, (206, 172, 114), alpha=0.62)
    c.fill_rrect(122, 226, 176, 236, 5, (140, 92, 56))

    # Right shelf props (plain ceramic jug + little jar).
    c.fill_rrect(856, 228, 916, 280, 12, (198, 138, 96), c_bot=(146, 88, 58), outline=(58, 34, 22), outline_w=1.0)
    c.fill_rrect(850, 218, 922, 230, 5, (156, 94, 62))
    c.fill_ellipse(962, 254, 24, 26, (186, 178, 158), shade_dir=(-0.5, -0.5), shade_light=(224, 216, 198), shade_dark=(110, 114, 106))
    c.fill_rect(948, 275, 976, 281, (108, 108, 100))

    # Subtle hanging copper whisk on right wall below shelf (storytelling prop!).
    c.fill_ellipse(912, 336, 5, 5, (186, 128, 76))
    c.fill_capsule(912, 340, 912, 386, 4.0, 3.6, (164, 108, 62), outline=(44, 28, 16), outline_w=1.0)
    for dx in (-10, -4, 4, 10):
        c.stroke_bezier([(912, 386), (912 + dx * 1.4, 412), (912 + dx * 0.9, 434), (912, 438)], 1.6, 1.3, (176, 168, 156), alpha_start=0.72, alpha_end=0.58, steps=16)


def draw_oven_and_glow(c: Canvas) -> None:
    """Warm blazing vintage wall oven behind the robot, creating bold warm/teal contrast."""
    c.radial_glow(512, 560, 440, 340, (255, 148, 48), alpha=0.46, power=1.7, mode="add")
    c.radial_glow(512, 576, 300, 220, (255, 206, 96), alpha=0.38, power=1.5, mode="add")

    # Dark slate oven casing.
    c.fill_rrect(236, 356, 788, 722, 22, (44, 56, 64), c_bot=(24, 30, 36), outline=(14, 20, 24), outline_w=2.8)
    # Brushed bezel control strip.
    c.fill_rrect(252, 370, 772, 436, 12, (66, 80, 90), c_bot=(40, 50, 58), outline=(18, 24, 28), outline_w=1.6)
    c.fill_rect(264, 374, 760, 378, (132, 152, 164), alpha=0.32)

    # Plain brass oven dials (ZERO letters/numbers).
    for kx in (304, 358, 666, 720):
        c.fill_ellipse(kx, 404, 17, 17, (178, 128, 72), shade_dir=(-0.6, -0.6), shade_light=(248, 208, 136), shade_dark=(94, 58, 28), outline=(30, 20, 14), outline_w=1.4)
        c.fill_capsule(kx, 404, kx + 6, 395, 2.5, 2.5, (48, 30, 18))

    # Oven door outer frame.
    c.fill_rrect(256, 446, 768, 710, 16, (34, 44, 52), c_bot=(18, 24, 30), outline=(12, 16, 20), outline_w=2.2)

    # Blazing golden-amber glass window!
    c.fill_rrect(290, 484, 734, 686, 18, (255, 202, 86), c_bot=(206, 82, 18), outline=(20, 14, 12), outline_w=2.4)
    c.radial_glow(512, 578, 224, 128, (255, 248, 192), alpha=0.92, power=1.35)
    c.radial_glow(512, 656, 225, 70, (176, 56, 12), alpha=0.58, power=1.35)
    # Soft glowing coil & rack silhouettes inside oven.
    for ry in (560, 622):
        c.fill_rect(296, ry, 728, ry + 5, (148, 62, 18), alpha=0.52)
    # Subtle glass reflections.
    c.fill_polygon([(324, 488), (362, 488), (320, 682), (294, 682)], (255, 248, 218), alpha=0.14)
    c.fill_polygon([(660, 488), (680, 488), (636, 682), (616, 682)], (255, 248, 218), alpha=0.10)

    # Small flour smudges dusted on the lower oven window edge (comedic aftermath!).
    c.fill_ellipse(344, 672, 28, 12, (254, 246, 232), alpha=0.34, softness=6.0)
    c.fill_ellipse(696, 666, 24, 11, (254, 246, 232), alpha=0.30, softness=6.0)

    # Chunky copper oven door handle.
    c.fill_capsule(326, 462, 698, 462, 11, 11, (192, 124, 70), shade_light=(248, 206, 148), shade_dark=(104, 58, 26), outline=(40, 22, 12), outline_w=1.6)
    for hx in (340, 684):
        c.fill_rrect(hx - 10, 452, hx + 10, 484, 4, (148, 94, 52), c_bot=(92, 54, 26))


def draw_pendant_lamp(c: Canvas) -> None:
    """Warm hanging copper pendant lamp tucked cleanly in upper left."""
    c.fill_rect(120, 0, 126, 86, (26, 22, 20))
    c.radial_glow(123, 126, 260, 240, (255, 210, 122), alpha=0.22, power=1.7, mode="add")
    c.fill_ellipse(123, 108, 60, 36, (186, 110, 60), shade_dir=(-0.4, -0.5), shade_light=(244, 188, 128), shade_dark=(94, 46, 22), outline=(40, 20, 12), outline_w=1.8)
    c.fill_ellipse(123, 126, 52, 13, (255, 234, 174), outline=(108, 58, 26), outline_w=1.4)
    c.fill_ellipse(123, 129, 18, 10, (255, 252, 228))


def draw_counter(c: Canvas) -> None:
    """Richer dark honey-walnut oak counter so bright white flour footprints POP cleanly!"""
    c.fill_rect(0, 696, 1024, 714, (28, 16, 10), alpha=0.88)
    c.fill_rect_vgrad(0, 706, 1024, 968, (124, 76, 42), (88, 50, 26))
    c.fill_rect_vgrad(0, 966, 1024, 1024, (70, 40, 20), (46, 24, 12))
    c.fill_rect(0, 963, 1024, 969, (188, 134, 82), alpha=0.35)

    # Perspective butcher-block plank seams.
    for px in (96, 250, 418, 594, 766, 924):
        top_x = 512 + (px - 512) * 0.72
        bot_x = 512 + (px - 512) * 1.18
        c.fill_capsule(top_x, 706, bot_x, 966, 1.3, 2.0, (50, 26, 14), alpha=0.52)

    # Subtle warm wood grain streaks.
    rng = random.Random(211)
    for _ in range(44):
        y0 = rng.uniform(716, 956)
        x0 = rng.uniform(-20, 980)
        ln = rng.uniform(90, 250)
        col = (158, 106, 62) if rng.random() > 0.48 else (60, 34, 16)
        c.fill_capsule(x0, y0, x0 + ln, y0 + rng.uniform(-5, 5), rng.uniform(0.9, 1.9), rng.uniform(0.6, 1.4), col, alpha=0.16)

    # Warm amber bounce from oven reflected across center-back wood counter.
    c.radial_glow(512, 742, 410, 124, (255, 174, 70), alpha=0.36, power=1.6, mode="add")


def draw_flour_mess(c: Canvas) -> None:
    """Clear white flour drifts with dark wood lanes for unmistakable robot footprints,
    plus a crumpled stitched burlap flour sack, tilted mixing bowl, and rolling pin."""
    rng = random.Random(313)

    # Separated powdery flour drifts leaving dark wood trail lanes visible!
    drifts = [
        (268, 838, 138, 44, (248, 246, 240), 0.94),
        (368, 868, 118, 34, (244, 242, 236), 0.86),
        (512, 858, 136, 40, (244, 241, 235), 0.78),
        (686, 866, 122, 36, (246, 244, 238), 0.82),
    ]
    for dx, dy, rx, ry, col, alp in drifts:
        lobes = [(0.16, 3, rng.uniform(0, 6.28)), (0.10, 5, rng.uniform(0, 6.28)), (0.05, 8, rng.uniform(0, 6.28))]
        c.fill_blob(dx, dy, rx, ry, lobes, col, alpha=alp, softness=11.0, shade_light=(255, 255, 255), shade_dark=(198, 194, 188))

    # Crisp scattered flour crumbs/specks radiating out across darker wood.
    for _ in range(110):
        fx = rng.gauss(500, 235)
        fy = rng.uniform(730, 958)
        if 35 < fx < 995:
            rad = rng.uniform(1.4, 5.4)
            c.fill_ellipse(fx, fy, rad * 1.4, rad * 0.72, (254, 252, 248), alpha=rng.uniform(0.42, 0.88), softness=1.6)

    # Unmistakable white ROBOT FLOUR FOOTPRINTS (heel + toe pad!) marching cleanly across dark oak wood!
    prints = [
        (292, 742, -0.35, 0.80),
        (340, 768, -0.26, 0.88),
        (392, 796, -0.18, 0.94),
        (428, 904, -0.12, 1.02),
        (518, 924, 0.08, 1.05),
        (616, 898, 0.22, 1.00),
        (658, 784, 0.34, 0.88),
        (706, 756, 0.42, 0.80),
    ]
    for px, py, ang, sc in prints:
        ca, sa = math.cos(ang), math.sin(ang)
        # Slightly larger front toe pad + smaller rounded heel pad = unmistakable boot print!
        hx, hy = px - 10.0 * sc * ca, py - 10.0 * sc * sa
        tx, ty = px + 8.0 * sc * ca, py + 8.0 * sc * sa
        c.fill_ellipse(hx, hy, 9.5 * sc, 7.5 * sc, (254, 253, 250), angle=ang, alpha=0.90, softness=1.9)
        c.fill_ellipse(tx, ty, 13.0 * sc, 9.5 * sc, (255, 255, 253), angle=ang, alpha=0.93, softness=1.9)

    # ---- TIPPED-OVER CRUMPLED BURLAP FLOUR SACK (Left) — ZERO text/letters! ----
    c.fill_ellipse(142, 838, 124, 34, (32, 18, 10), alpha=0.50, softness=10.0)

    # Sculpted soft cloth sack via organic SDF (not a stiff egg!).
    ix0, iy0, ix1, iy1 = c._bbox(16, 680, 260, 860)
    w = c.w
    inv_s = 1.0 / c.s
    r, g, b = c.r, c.g, c.b
    for y in range(iy0, iy1):
        py = (y + 0.5) * inv_s
        base = y * w
        for x in range(ix0, ix1):
            px = (x + 0.5) * inv_s
            # Rotate into sack frame tilted gently toward pouring right mouth.
            dx = px - 122.0
            dy = py - 778.0
            u = dx * 0.96 - dy * 0.28
            v = dx * 0.28 + dy * 0.96
            # Plump bottom on left, gathered pinched neck near u=+55, flared cuff at u=+80.
            bulge = 1.0 - 0.0028 * u + 0.14 * math.sin(u * 0.065)
            d_body = math.hypot(u / 86.0, v / (56.0 * max(0.55, bulge))) - 1.0
            # Little ear-corner fold at top-left and bottom-left of burlap bag!
            d_ear1 = math.hypot((u + 74.0) / 26.0, (v + 38.0) / 24.0) - 1.0
            d_ear2 = math.hypot((u + 76.0) / 24.0, (v - 40.0) / 22.0) - 1.0
            d = smin(d_body, smin(d_ear1, d_ear2, 0.28), 0.24)
            sd = d * 56.0
            if sd >= 2.0:
                continue
            # Woven burlap cloth lighting + soft wrinkles + subtle woven texture.
            weave = (math.sin(u * 0.9) * math.sin(v * 0.9)) * 2.2
            fold = math.sin(u * 0.14 + v * 0.06) * 7.5
            shade = clamp01(0.56 - v * 0.0082 - u * 0.0028)
            cr = lerp(138, 240, shade) + fold + weave
            cg = lerp(114, 224, shade) + fold * 0.9 + weave * 0.85
            cb = lerp(84, 192, shade) + fold * 0.7 + weave * 0.7
            # Plain stitched teal band + thin coral thread stripe (ZERO text!).
            if -24.0 < u < -4.0:
                cr = lerp(cr, 48, 0.72)
                cg = lerp(cg, 118, 0.72)
                cb = lerp(cb, 122, 0.72)
            elif 4.0 < u < 10.0:
                cr = lerp(cr, 196, 0.78)
                cg = lerp(cg, 98, 0.78)
                cb = lerp(cb, 68, 0.78)
            # Flour dust clinging around mouth end.
            dust = smoothstep(26.0, 72.0, u) * 0.55
            cr = lerp(cr, 252, dust)
            cg = lerp(cg, 250, dust)
            cb = lerp(cb, 246, dust)
            # Soft warm sepia outline.
            fa = clamp01((0.9 - sd) / 1.8)
            i = base + x
            if fa > 0.0:
                inv = 1.0 - fa
                r[i] = clamp255(r[i] * inv + cr * fa)
                g[i] = clamp255(g[i] * inv + cg * fa)
                b[i] = clamp255(b[i] * inv + cb * fa)
            ea = clamp01((1.6 - abs(sd)) / 1.6) * 0.85
            if ea > 0.0:
                inv = 1.0 - ea
                r[i] = clamp255(r[i] * inv + 78 * ea)
                g[i] = clamp255(g[i] * inv + 56 * ea)
                b[i] = clamp255(b[i] * inv + 36 * ea)

    # Tied twine cord + ruffled open bag mouth pouring natural white flour cascade.
    c.stroke_arc(178, 800, 12, 34, -1.4, 1.4, 3.8, (152, 92, 52), steps=14)
    c.fill_ellipse(202, 808, 22, 36, (108, 84, 58), angle=0.28, outline=(72, 52, 34), outline_w=1.8)
    # Ruffled burlap cuff lip.
    c.stroke_arc(198, 808, 26, 40, -1.8, 1.7, 5.2, (216, 198, 166), steps=18)
    # Cascading powdery white flour pyramid pouring straight out of sack mouth!
    c.fill_polygon([(194, 796), (222, 792), (318, 846), (206, 856)], (250, 249, 246), alpha=0.95)
    c.fill_blob(264, 838, 76, 32, [(0.14, 3, 0.5), (0.09, 5, 1.9)], (253, 252, 249), alpha=0.98, softness=5.5, shade_light=(255, 255, 255), shade_dark=(208, 206, 202))
    c.fill_ellipse(216, 814, 24, 16, (255, 255, 254), alpha=0.96, softness=3.0)

    # ---- CERAMIC MIXING BOWL (Right midground) with wooden spoon & dough blob ----
    c.fill_ellipse(870, 826, 92, 26, (30, 18, 10), alpha=0.48, softness=9.0)
    # Wooden spoon angled out playfully.
    c.fill_capsule(888, 742, 954, 646, 7.5, 5.5, (176, 120, 68), shade_light=(228, 180, 120), shade_dark=(98, 56, 28), outline=(58, 32, 16), outline_w=1.5)
    c.fill_ellipse(955, 642, 14, 18, (186, 130, 76), angle=0.58, shade_dir=(-0.4, -0.5), shade_light=(234, 188, 128), shade_dark=(104, 62, 32), outline=(58, 32, 16), outline_w=1.5)
    c.fill_ellipse(951, 639, 9, 11, (252, 248, 240), angle=0.58, alpha=0.82, softness=2.2)

    # Glazed teal mixing bowl with warm rim highlight.
    c.fill_ellipse(866, 776, 82, 54, (48, 116, 120), shade_dir=(-0.5, -0.5), shade_light=(112, 184, 184), shade_dark=(22, 58, 64), outline=(18, 38, 42), outline_w=2.0)
    # Smooth cream ceramic stripe around bowl belly.
    c.stroke_arc(866, 774, 77, 26, 0.22, math.pi - 0.22, 4.0, (238, 230, 214), alpha=0.68, steps=52)
    c.fill_ellipse(866, 744, 78, 26, (238, 232, 218), outline=(18, 38, 42), outline_w=1.8)
    c.fill_ellipse(866, 746, 66, 18, (200, 192, 180))
    # Fluffy dough/flour puff + comical drip over rim!
    c.fill_blob(864, 734, 56, 27, [(0.17, 4, 0.7), (0.09, 6, 2.2)], (254, 252, 248), alpha=0.98, softness=3.0, shade_light=(255, 255, 255), shade_dark=(214, 210, 204))
    c.fill_ellipse(806, 766, 14, 22, (252, 250, 246), angle=0.14, softness=2.0)
    c.fill_ellipse(810, 796, 8, 9, (252, 250, 246), softness=1.6)

    # ---- WOODEN ROLLING PIN (Right foreground) heavily dusted in flour ----
    c.fill_capsule(748, 902, 944, 868, 22, 22, (26, 14, 8), alpha=0.42)
    c.fill_capsule(722, 896, 756, 890, 9, 10, (144, 86, 46), shade_light=(204, 146, 92), shade_dark=(78, 42, 18), outline=(48, 26, 12), outline_w=1.6)
    c.fill_capsule(934, 858, 968, 852, 10, 9, (144, 86, 46), shade_light=(204, 146, 92), shade_dark=(78, 42, 18), outline=(48, 26, 12), outline_w=1.6)
    c.fill_capsule(760, 890, 930, 860, 21, 21, (192, 136, 80), shade_light=(238, 194, 138), shade_dark=(112, 66, 32), outline=(58, 32, 16), outline_w=1.8)
    # Soft powdery flour patch across rolling pin.
    c.fill_ellipse(822, 872, 38, 12, (254, 252, 248), angle=-0.17, alpha=0.84, softness=5.0)
    c.fill_ellipse(882, 862, 26, 10, (254, 252, 248), angle=-0.17, alpha=0.68, softness=4.0)


def draw_flour_handprint(c: Canvas, cx: float, cy: float, angle: float = 0.0, scale: float = 1.0, alpha: float = 0.92) -> None:
    """Crisp unmistakable white 3-fingered robot flour handprint smudge."""
    ca = math.cos(angle)
    sa = math.sin(angle)

    def rot(dx: float, dy: float) -> tuple[float, float]:
        return cx + (dx * ca - dy * sa) * scale, cy + (dx * sa + dy * ca) * scale

    # Very subtle dusty halo behind so white pops unmistakably even on warm cream enamel!
    c.fill_ellipse(cx, cy, 15 * scale, 13 * scale, (198, 186, 174), angle=angle, alpha=alpha * 0.25, softness=3.5)
    c.fill_ellipse(cx, cy, 13 * scale, 11 * scale, (255, 255, 255), angle=angle, alpha=alpha, softness=1.9)
    for fx, fy in [(-11, -15), (0, -20), (11, -15)]:
        px, py = rot(fx, fy)
        c.fill_ellipse(px, py, 4.8 * scale, 8.2 * scale, (255, 255, 255), angle=angle + fx * 0.025, alpha=alpha, softness=1.4)


def draw_robot(c: Canvas) -> None:
    """Bigger, chunkier, irresistibly earnest cream kitchen robot dusted in flour."""
    # Strong grounded contact shadows.
    c.fill_ellipse(512, 862, 154, 30, (44, 28, 20), alpha=0.44, softness=10.0)
    c.fill_ellipse(450, 858, 56, 19, (34, 20, 14), alpha=0.48, softness=6.0)
    c.fill_ellipse(574, 858, 56, 19, (34, 20, 14), alpha=0.48, softness=6.0)

    # Sturdy short legs + chunky rounded feet.
    for lx in (450, 574):
        sign = -1 if lx < 512 else 1
        c.fill_capsule(lx, 756, lx, 822, 26, 22, (62, 108, 114), shade_light=(126, 178, 182), shade_dark=(28, 54, 58), outline=(28, 34, 36), outline_w=2.2)
        # Cream foot boot with warm oven rim-light.
        c.fill_ellipse(lx + sign * 8, 838, 48, 28, (230, 214, 188), shade_dir=(-0.4, -0.6), shade_light=(248, 238, 218), shade_dark=(152, 134, 112), rim_color=(255, 196, 98), rim_dir=(0.0, 0.8), rim_strength=0.35, outline=(56, 42, 32), outline_w=2.4)
        c.fill_ellipse(lx + sign * 12, 845, 32, 13, (186, 120, 66), outline=(66, 40, 22), outline_w=1.4)
        # Thick white powdery flour coating over boot toes!
        c.fill_ellipse(lx + sign * 10, 840, 38, 17, (255, 255, 254), alpha=0.92, softness=4.0)

    # Joyful wide raised "TA-DA!" arms holding up the huge loaf!
    # Left arm: shoulder (388, 636) -> elbow (258, 536) -> wrist (292, 336)
    c.fill_capsule(390, 638, 258, 536, 26, 22, (66, 114, 120), shade_light=(132, 184, 188), shade_dark=(28, 58, 64), outline=(28, 34, 36), outline_w=2.4)
    # Flour dusting popped clearly on dark teal upper arm!
    c.fill_ellipse(314, 578, 26, 12, (255, 255, 254), angle=0.66, alpha=0.65, softness=5.0)
    c.fill_ellipse(258, 536, 24, 24, (192, 124, 68), shade_dir=(-0.5, -0.5), shade_light=(246, 200, 140), shade_dark=(98, 58, 28), outline=(44, 28, 18), outline_w=2.2)
    c.fill_capsule(258, 534, 290, 332, 22, 19, (232, 216, 190), shade_light=(252, 244, 226), shade_dark=(156, 138, 116), outline=(56, 42, 32), outline_w=2.4)

    # Right arm: shoulder (636, 638) -> elbow (766, 536) -> wrist (734, 344)
    c.fill_capsule(634, 638, 766, 536, 26, 22, (66, 114, 120), shade_light=(132, 184, 188), shade_dark=(28, 58, 64), outline=(28, 34, 36), outline_w=2.4)
    c.fill_ellipse(708, 580, 26, 12, (255, 255, 254), angle=-0.66, alpha=0.60, softness=5.0)
    c.fill_ellipse(766, 536, 24, 24, (192, 124, 68), shade_dir=(-0.5, -0.5), shade_light=(246, 200, 140), shade_dark=(98, 58, 28), outline=(44, 28, 18), outline_w=2.2)
    c.fill_capsule(766, 534, 724, 330, 22, 19, (232, 216, 190), shade_light=(252, 244, 226), shade_dark=(156, 138, 116), outline=(56, 42, 32), outline_w=2.4)

    # Copper shoulder joints.
    for sx in (386, 638):
        c.fill_ellipse(sx, 638, 36, 36, (192, 124, 68), shade_dir=(-0.5, -0.5), shade_light=(246, 200, 140), shade_dark=(98, 58, 28), outline=(50, 34, 22), outline_w=2.2)

    # Plump warm-ivory vintage enamel torso (slightly warmer buttercream so WHITE flour pops!).
    c.fill_ellipse(
        512, 682, 138, 118, (230, 212, 182),
        shade_dir=(-0.42, -0.52),
        shade_light=(248, 238, 218),
        shade_dark=(156, 136, 114),
        rim_color=(255, 190, 86), rim_dir=(0.0, 0.85), rim_strength=0.46,
        rim2_color=(112, 188, 192), rim2_dir=(-0.9, -0.3), rim2_strength=0.22,
        tex_amp=4.0, tex_scale=0.05,
        outline=(54, 40, 30), outline_w=2.8,
    )

    # Chest seam & retro teal control badge (NO text/numbers!).
    c.stroke_arc(512, 608, 96, 25, 0.22, math.pi - 0.22, 1.5, (144, 124, 100), alpha=0.55, steps=22)
    c.fill_rrect(472, 646, 552, 696, 14, (64, 112, 118), c_bot=(40, 76, 82), outline=(34, 44, 46), outline_w=1.8)
    c.fill_ellipse(496, 671, 10, 10, (255, 196, 84), outline=(122, 70, 22), outline_w=1.3)
    c.fill_ellipse(522, 671, 6.5, 6.5, (246, 142, 118))
    c.fill_ellipse(539, 671, 4.5, 4.5, (192, 232, 224))

    # BIG, OBVIOUS white flour smudges & crisp 3-fingered flour handprints!
    c.fill_ellipse(454, 718, 44, 28, (255, 255, 254), alpha=0.46, softness=13.0)
    c.fill_ellipse(576, 728, 36, 24, (255, 255, 254), alpha=0.42, softness=11.0)
    draw_flour_handprint(c, 456, 726, angle=-0.38, scale=1.38, alpha=0.96)
    draw_flour_handprint(c, 568, 706, angle=0.42, scale=1.22, alpha=0.92)
    # Extra comical flour handprint right across the dark teal chest badge!
    draw_flour_handprint(c, 534, 676, angle=0.22, scale=0.88, alpha=0.86)

    # Ribbed teal-brass neck collar.
    c.fill_rrect(454, 562, 570, 594, 12, (62, 108, 114), c_bot=(34, 66, 70), outline=(28, 36, 38), outline_w=2.2)
    c.fill_rect(466, 572, 558, 577, (198, 134, 76), alpha=0.78)

    # Copper-and-teal ear hubs.
    for ex, sign in [(374, -1), (650, 1)]:
        c.fill_ellipse(ex, 502, 26, 36, (192, 124, 68), shade_dir=(-0.5, -0.5), shade_light=(248, 202, 144), shade_dark=(98, 58, 28), outline=(48, 32, 20), outline_w=2.2)
        c.fill_ellipse(ex + sign * 8, 502, 11, 19, (64, 112, 118), outline=(28, 38, 40), outline_w=1.6)

    # Big endearing rounded dome head! (warm ivory so flour puff & cheek smudges pop!)
    c.fill_ellipse(
        512, 498, 136, 100, (232, 216, 188),
        shade_dir=(-0.42, -0.52),
        shade_light=(250, 240, 222),
        shade_dark=(158, 140, 118),
        rim_color=(255, 198, 102), rim_dir=(0.0, -0.75), rim_strength=0.22,
        rim2_color=(112, 188, 192), rim2_dir=(-0.9, 0.2), rim2_strength=0.18,
        tex_amp=3.5, tex_scale=0.05,
        outline=(54, 40, 30), outline_w=2.8,
    )

    # Glowing rosy coral blush cheeks!
    c.fill_ellipse(434, 530, 28, 17, (246, 124, 108), alpha=0.72, softness=7.5)
    c.fill_ellipse(590, 530, 28, 17, (246, 124, 108), alpha=0.72, softness=7.5)

    # Big glossy earnest eyes looking slightly UP toward viewer with proud warmth!
    for ex, slant in [(458, -0.07), (566, 0.07)]:
        c.fill_ellipse(ex, 494, 29, 32, (206, 188, 166), alpha=0.62, softness=2.2)
        c.fill_ellipse(ex, 492, 24, 27, (30, 26, 28), shade_dir=(-0.3, -0.4), shade_light=(64, 58, 62), shade_dark=(12, 10, 12))
        # Soft warm teal-amber inner eye shimmer bottom rim.
        c.fill_ellipse(ex, 504, 15, 9, (64, 112, 114), alpha=0.35, softness=3.5)
        # Bright sparkling upper-left catchlight.
        c.fill_ellipse(ex - 8, 482, 8.8, 10.5, (255, 255, 255), alpha=0.98)
        # Secondary lower-right golden glint.
        c.fill_ellipse(ex + 9, 503, 4.4, 4.8, (255, 244, 214), alpha=0.92)
        # Earnest proud arched eyebrows (tilted slightly up in center = genuine pride!).
        c.stroke_arc(ex, 461, 22, 11, math.pi + 0.34 + slant, 2 * math.pi - 0.34 + slant, 4.4, (84, 60, 44), steps=16)
        # Tiny hilarious speck of flour on eyebrow edge!
        if ex < 512:
            c.fill_ellipse(ex - 12, 452, 8, 5, (255, 255, 254), alpha=0.92, softness=1.6)

    # Proud earnest beaming smile!
    c.stroke_arc(512, 520, 28, 18, 0.24, math.pi - 0.24, 4.4, (68, 46, 34), steps=20)

    # Crisp comedic white flour smudge on left cheek/nose bridge & right forehead!
    c.fill_ellipse(410, 506, 22, 15, (255, 255, 254), angle=-0.25, alpha=0.78, softness=5.0)
    c.fill_ellipse(582, 452, 30, 16, (255, 255, 254), angle=0.30, alpha=0.82, softness=5.5)

    # Bent copper antenna sticking clearly OUT right side of flour puff hat!
    c.fill_capsule(600, 428, 650, 368, 5.0, 4.2, (192, 124, 66), outline=(50, 32, 18), outline_w=1.6)
    c.fill_ellipse(654, 362, 15, 15, (218, 144, 78), shade_dir=(-0.5, -0.5), shade_light=(252, 222, 166), shade_dark=(118, 66, 30), outline=(50, 32, 18), outline_w=1.8)
    c.fill_ellipse(650, 355, 13, 9, (255, 255, 254), alpha=0.95, softness=2.2)

    # Hilarious UNOBSTRUCTED FLOUR PUFF "chef hat gone wrong" perched crookedly on head!
    # Layered soft billowing white clouds with subtle cool-warm shadow underside.
    hat_puffs = [
        (460, 408, 46, 30, (238, 236, 232)),
        (562, 404, 48, 30, (238, 236, 232)),
        (512, 396, 62, 38, (248, 247, 244)),
        (476, 376, 42, 30, (253, 252, 250)),
        (542, 368, 48, 34, (255, 255, 254)),
        (506, 356, 44, 30, (255, 255, 255)),
        (558, 350, 26, 22, (255, 255, 255)),  # goofy leaning top puff!
    ]
    for hx, hy, rx, ry, col in hat_puffs:
        c.fill_ellipse(hx, hy, rx, ry, col, shade_dir=(-0.4, -0.6), shade_light=(255, 255, 255), shade_dark=(196, 194, 192), softness=2.4)
    # Powdery edge wisps spilling gently onto forehead rim.
    c.fill_ellipse(482, 430, 36, 12, (255, 255, 254), alpha=0.78, softness=5.5)
    c.fill_ellipse(544, 432, 28, 10, (255, 255, 254), alpha=0.72, softness=4.8)


def loaf_sdf(px: float, py: float) -> float:
    """SINGLE unified smooth-union SDF for a hilariously lopsided sourdough boule!
    Left half: MASSIVELY ballooned over-proofed golden dome!
    Right half: squashed, plumply pinched flat pancake lobe (reads as bread, not drumstick)!
    """
    wobble = 0.022 * math.sin(px * 0.032 + 0.5) + 0.015 * math.cos(py * 0.048 - 0.3)

    # 1. Massive towering ballooned left dome (centered x=382, y=198).
    dx1 = px - 382.0
    dy1 = py - 198.0
    u1 = dx1 * 0.990 - dy1 * 0.14
    v1 = dx1 * 0.14 + dy1 * 0.990
    ry1 = 132.0 if v1 < 0 else 108.0
    d1 = math.hypot(u1 / 192.0, v1 / ry1) - 1.0

    # 2. Plump lower bridge connecting left dome to squashed right lobe.
    dx2 = px - 558.0
    dy2 = py - 246.0
    u2 = dx2 * 0.98 + dy2 * 0.19
    v2 = -dx2 * 0.19 + dy2 * 0.98
    ry2 = 78.0 if v2 < 0 else 66.0
    d2 = math.hypot(u2 / 146.0, v2 / ry2) - 1.0

    # 3. Squashed, stubby, hilariously deflated flat right side of the boule!
    dx3 = px - 674.0
    dy3 = py - 270.0
    u3 = dx3 * 0.97 + dy3 * 0.22
    v3 = -dx3 * 0.22 + dy3 * 0.97
    ry3 = 58.0 if v3 < 0 else 48.0
    d3 = math.hypot(u3 / 118.0, v3 / ry3) - 1.0

    d = smin(d1, d2, 0.38)
    d = smin(d, d3, 0.32)
    return (d + wobble) * 115.0


def draw_lopsided_sourdough_and_hands(c: Canvas) -> None:
    """Painterly, unified SDF-sculpted absurdly lopsided giant sourdough loaf!"""
    # Soft warm golden halo behind loaf so its silhouette pops sharply against deep teal wall!
    c.radial_glow(490, 210, 360, 185, (255, 196, 98), alpha=0.25, power=1.7, mode="add")

    # Render unified sourdough SDF with continuous surface normals & painterly crust shading!
    ix0, iy0, ix1, iy1 = c._bbox(160, 48, 860, 355)
    w = c.w
    inv_s = 1.0 / c.s
    r, g, b = c.r, c.g, c.b
    eps = 2.0

    for y in range(iy0, iy1):
        py = (y + 0.5) * inv_s
        base = y * w
        for x in range(ix0, ix1):
            px = (x + 0.5) * inv_s
            sd = loaf_sdf(px, py)
            if sd >= 3.6:
                continue

            # Compute smooth surface normal via finite differences!
            nx = loaf_sdf(px + eps, py) - loaf_sdf(px - eps, py)
            ny = loaf_sdf(px, py + eps) - loaf_sdf(px, py - eps)
            nl = math.hypot(nx, ny) or 1.0
            nx /= nl
            ny /= nl

            # Approximate interior dome depth [0 at edge .. 1 deep center].
            depth = clamp01(-sd / 72.0)
            nz = math.sqrt(max(0.08, depth))

            # Directional warm top-left key light + golden bottom bounce from oven!
            ld = clamp01(nx * -0.45 + ny * -0.62 + nz * 0.65)
            bounce = clamp01(ny * 0.72 + (1.0 - depth) * 0.35)

            # Organic baked sourdough crust noise (blisters, maillard browning, matte flour).
            n_big = fbm2(px * 0.022, py * 0.022)
            n_med = vnoise(px * 0.075 + 4.3, py * 0.075 + 1.9)

            # Rich toasted crust gradient: deep mahogany base -> golden-amber mid -> honey highlight.
            toast = clamp01(0.18 + (1.0 - depth) * 0.52 + (py - 160.0) / 360.0 + (n_big - 0.5) * 0.34)
            # Base warm golden-ochre crust.
            cr = lerp(244, 152, toast) + (n_med - 0.5) * 18.0
            cg = lerp(188, 72, toast) + (n_med - 0.5) * 14.0
            cb = lerp(86, 24, toast) + (n_med - 0.5) * 9.0

            # Key highlight glow across upper ballooned dome.
            hl = smoothstep(0.45, 0.96, ld) * (0.45 + 0.55 * depth)
            cr = lerp(cr, 255, hl * 0.36)
            cg = lerp(cg, 224, hl * 0.30)
            cb = lerp(cb, 134, hl * 0.24)

            # Warm roasted bottom rim bounce from oven glow below.
            cr = lerp(cr, 232, bounce * 0.22)
            cg = lerp(cg, 118, bounce * 0.16)
            cb = lerp(cb, 38, bounce * 0.08)

            # Subtle dark caramelized toasted edge darkening near silhouette contour.
            edge_toast = smoothstep(26.0, 0.0, -sd)
            cr = lerp(cr, 96, edge_toast * 0.45)
            cg = lerp(cg, 38, edge_toast * 0.45)
            cb = lerp(cb, 14, edge_toast * 0.45)

            # ---- DRAMATIC DEEP SOURDOUGH SCORE SLASH across the huge ballooned dome! ----
            sx_t = (px - 248.0) / 262.0
            if -0.05 < sx_t < 1.05:
                slash_y = 204.0 - 70.0 * math.sin(clamp01(sx_t) * math.pi)
                half_w = 24.0 * (math.sin(clamp01(sx_t) * math.pi) ** 0.65)
                dy_s = py - slash_y
                if abs(dy_s) < half_w + 18.0:
                    if -half_w - 14.0 < dy_s < -half_w + 6.0:
                        ear_k = clamp01(1.0 - abs(dy_s - (-half_w - 3.0)) / 12.0) * math.sin(clamp01(sx_t) * math.pi)
                        cr = lerp(cr, 84, ear_k * 0.88)
                        cg = lerp(cg, 32, ear_k * 0.88)
                        cb = lerp(cb, 10, ear_k * 0.88)
                    if abs(dy_s) < half_w:
                        crumb_k = smoothstep(half_w, half_w - 6.0, abs(dy_s))
                        pore = smoothstep(0.66, 0.88, vnoise(px * 0.14, py * 0.14))
                        cm_r = lerp(252, 178, pore * 0.62)
                        cm_g = lerp(230, 124, pore * 0.62)
                        cm_b = lerp(178, 68, pore * 0.62)
                        ear_sh = smoothstep(0.0, -half_w + 2.0, dy_s) * 0.42
                        cm_r = lerp(cm_r, 150, ear_sh)
                        cm_g = lerp(cm_g, 90, ear_sh)
                        cm_b = lerp(cm_b, 40, ear_sh)
                        cr = lerp(cr, cm_r, crumb_k)
                        cg = lerp(cg, cm_g, crumb_k)
                        cb = lerp(cb, cm_b, crumb_k)

            # Secondary smaller crooked slash on the flat squashed right lobe!
            rx_t = (px - 596.0) / 112.0
            if 0.0 < rx_t < 1.0:
                r_sy = 258.0 + 18.0 * rx_t - 10.0 * math.sin(rx_t * math.pi)
                rw = 9.5 * math.sin(rx_t * math.pi)
                rdy = py - r_sy
                if abs(rdy) < rw + 6.0:
                    if abs(rdy) < rw:
                        rk = smoothstep(rw, rw - 3.0, abs(rdy))
                        cr = lerp(cr, 244, rk * 0.88)
                        cg = lerp(cg, 212, rk * 0.88)
                        cb = lerp(cb, 152, rk * 0.88)
                    elif rdy < -rw + 2.0:
                        cr = lerp(cr, 96, 0.58)
                        cg = lerp(cg, 38, 0.58)
                        cb = lerp(cb, 14, 0.58)

            # Smooth organic matte WHITE FLOUR DUSTING (zero hard box edges!)
            d_left_patch = math.hypot((px - 365.0) / 115.0, (py - 238.0) / 48.0)
            d_right_patch = math.hypot((px - 635.0) / 96.0, (py - 252.0) / 44.0)
            patch_env = max(
                smoothstep(1.0, 0.15, d_left_patch) * 0.60,
                smoothstep(1.0, 0.15, d_right_patch) * 0.48,
            )
            flour_zone = smoothstep(0.40, 0.74, n_big) * smoothstep(-6.0, -30.0, sd)
            f_amt = clamp01(flour_zone * 0.48 + patch_env * smoothstep(0.30, 0.72, n_med))
            cr = lerp(cr, 253, f_amt * 0.58)
            cg = lerp(cg, 249, f_amt * 0.58)
            cb = lerp(cb, 241, f_amt * 0.58)

            # Warm dark sepia edge stroke for razor-crisp 160px thumbnail read!
            fa = clamp01((1.0 - sd) / 1.8)
            i = base + x
            if fa > 0.0:
                inv = 1.0 - fa
                r[i] = clamp255(r[i] * inv + cr * fa)
                g[i] = clamp255(g[i] * inv + cg * fa)
                b[i] = clamp255(b[i] * inv + cb * fa)
            ea = clamp01((2.4 - abs(sd)) / 1.8) * 0.92
            if ea > 0.0:
                inv = 1.0 - ea
                r[i] = clamp255(r[i] * inv + 72 * ea)
                g[i] = clamp255(g[i] * inv + 28 * ea)
                b[i] = clamp255(b[i] * inv + 10 * ea)

    # Extra crisp golden crust blisters tucked organically onto loaf.
    rng = random.Random(419)
    for _ in range(26):
        bx = rng.uniform(225, 760)
        by = rng.uniform(100, 315)
        if loaf_sdf(bx, by) < -18.0:
            rad = rng.uniform(2.8, 7.2)
            col = (122, 50, 14) if rng.random() > 0.35 else (246, 198, 102)
            c.fill_ellipse(bx, by, rad * 1.25, rad * 0.78, col, angle=rng.uniform(0, 3.14), alpha=0.42, softness=2.0)

    # Cute flour-dusted robot mitten hands clutching underneath the giant loaf!
    # Left hand supporting the massive heavy ballooned side!
    c.fill_ellipse(290, 326, 36, 25, (64, 112, 118), angle=-0.34, shade_dir=(-0.4, -0.5), shade_light=(132, 184, 188), shade_dark=(28, 56, 62), outline=(28, 36, 38), outline_w=2.2)
    c.fill_ellipse(308, 310, 15, 11, (236, 222, 198), angle=-0.42, outline=(52, 40, 30), outline_w=1.6)
    c.fill_ellipse(280, 304, 15, 11, (236, 222, 198), angle=-0.22, outline=(52, 40, 30), outline_w=1.6)
    c.fill_ellipse(294, 310, 24, 12, (255, 255, 254), alpha=0.82, softness=3.5)

    # Right hand proudly propping up the absurd squashed flat right side!
    c.fill_ellipse(724, 326, 36, 25, (64, 112, 118), angle=0.34, shade_dir=(-0.4, -0.5), shade_light=(132, 184, 188), shade_dark=(28, 56, 62), outline=(28, 36, 38), outline_w=2.2)
    c.fill_ellipse(708, 310, 15, 11, (236, 222, 198), angle=0.38, outline=(52, 40, 30), outline_w=1.6)
    c.fill_ellipse(736, 310, 15, 11, (236, 222, 198), angle=0.20, outline=(52, 40, 30), outline_w=1.6)
    c.fill_ellipse(722, 312, 24, 12, (255, 255, 254), alpha=0.82, softness=3.5)

    # Lush curling translucent ribbons of hot sourdough steam!
    steams = [
        [(312, 82), (288, 52), (326, 34), (304, 8)],
        [(396, 66), (420, 42), (386, 24), (406, 2)],
        [(638, 206), (664, 166), (624, 134), (652, 94)],
    ]
    for pts in steams:
        c.stroke_bezier(pts, 7.5, 2.4, (255, 250, 236), alpha_start=0.56, alpha_end=0.04, steps=30)


def draw_atmosphere(c: Canvas) -> None:
    """Floating golden-lit airborne flour motes & gentle cinematic corner vignette."""
    rng = random.Random(521)
    for _ in range(52):
        mx = rng.uniform(90, 934)
        my = rng.uniform(110, 790)
        dist = math.hypot((mx - 512) / 380, (my - 500) / 330)
        rad = rng.uniform(1.6, 4.4)
        alp = clamp01(0.72 - dist * 0.35) * rng.uniform(0.4, 0.92)
        c.fill_ellipse(mx, my, rad, rad, (255, 250, 234), alpha=alp, softness=rad * 0.85)

    c.radial_glow(0, 1024, 380, 260, (16, 8, 6), alpha=0.38, power=1.7)
    c.radial_glow(1024, 1024, 380, 260, (16, 8, 6), alpha=0.38, power=1.7)


def render(output_path: str) -> None:
    c = Canvas(W, H, scale=SS)
    draw_background_wall(c)
    draw_oven_and_glow(c)
    draw_pendant_lamp(c)
    draw_counter(c)
    draw_flour_mess(c)
    draw_robot(c)
    draw_lopsided_sourdough_and_hands(c)
    draw_atmosphere(c)
    c.downsample_and_save_png(output_path)


def main() -> None:
    out_path = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    render(out_path)


if __name__ == "__main__":
    main()
