# SPDX-License-Identifier: GPL-3.0-or-later
"""TimeDrivers: baking. Every driver that reads the scene's TimeDrivers
values is played through the frame range and replaced by keyframes, so the
animation no longer needs TimeDrivers (or the clock)."""

import datetime
import math

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty
from bpy.types import Operator

from . import clock, engine

UTC = datetime.timezone.utc


def _reads(fc, car):
    """The variable paths a driver reads from the carrier ([] if none)."""
    out = []
    for dv in fc.driver.variables:
        for t in dv.targets:
            try:
                if t.id == car:
                    out.append(t.data_path)
            except Exception:  # noqa: BLE001
                pass
    return out


def _mine(context):
    """Pointers of the selected objects and what belongs to them."""
    out = set()
    for ob in context.selected_objects:
        out.add(ob.as_pointer())
        for x in (ob.data, getattr(ob.data, "shape_keys", None)):
            if x is not None:
                out.add(x.as_pointer())
        for slot in ob.material_slots:
            m = slot.material
            if m is not None:
                out.add(m.as_pointer())
                if m.node_tree is not None:
                    out.add(m.node_tree.as_pointer())
    return out


def targets(context, scene, selected_only=False):
    """[(datablock, driver F-curve, angle period or 0)] reading this
    scene's values."""
    car = engine.settings(scene).carrier
    if car is None:
        return []
    by_path = {engine.path_of(v.name): v for v in engine.settings(scene).vars}
    only = _mine(context) if selected_only else None
    out = []
    for idb in engine._animated_ids():
        if only is not None and idb.as_pointer() not in only:
            continue
        if getattr(idb, "library", None) is not None:
            continue
        ad = getattr(idb, "animation_data", None)
        if ad is None:
            continue
        for fc in ad.drivers:
            paths = _reads(fc, car)
            if not paths:
                continue
            period = 0.0
            v = by_path.get(paths[0])
            if len(paths) == 1 and v is not None and v.output == "ANGLE":
                period = 2.0 * math.pi if engine.is_radians(v) else 360.0
            out.append((idb, fc, period))
    return out


def _read(idb, fc):
    try:
        val = idb.path_resolve(fc.data_path)
    except Exception:  # noqa: BLE001
        return None
    try:
        val = val[fc.array_index]
    except TypeError:
        pass
    except IndexError:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def unwrap(values, period):
    """No jump back at 12 o'clock: a full turn is added instead, so the
    hand keeps going round (and motion blur looks right)."""
    if not period or len(values) < 2:
        return values
    out = [values[0]]
    turns = 0.0
    for a, b in zip(values, values[1:]):
        d = b - a
        if d > period / 2.0:
            turns -= period
        elif d < -period / 2.0:
            turns += period
        out.append(b + turns)
    return out


def reduce_keys(frames, values, mode, tol=1e-6):
    """Drop keys the curve does not need (same value, or on the straight
    line between the keys around them)."""
    if mode == "BEZIER" or len(frames) < 3:
        return frames, values
    keep = [0]
    for i in range(1, len(frames) - 1):
        k = keep[-1]
        if mode == "CONSTANT":
            if abs(values[i] - values[k]) > tol:
                keep.append(i)
            continue
        # can a line from the last key to the next frame pass every frame
        # between? If not, frame i needs a key.
        f0, v0 = frames[k], values[k]
        f1, v1 = frames[i + 1], values[i + 1]
        slope = (v1 - v0) / float(f1 - f0)
        if any(abs(v0 + slope * (frames[j] - f0) - values[j]) > tol
               for j in range(k + 1, i + 1)):
            keep.append(i)
    keep.append(len(frames) - 1)
    return [frames[i] for i in keep], [values[i] for i in keep]


def _fcurve(idb, path, index):
    ad = idb.animation_data
    act = ad.action if ad else None
    if act is None:
        return None
    try:
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(act, ad.action_slot)
        if bag is not None:
            return bag.fcurves.find(path, index=index)
    except Exception:  # noqa: BLE001 (older Blender)
        pass
    try:
        return act.fcurves.find(path, index=index)
    except Exception:  # noqa: BLE001
        return None


def write_keys(idb, path, index, frames, values, mode):
    idb.keyframe_insert(path, index=index, frame=frames[0])
    fc = _fcurve(idb, path, index)
    if fc is None:
        return False
    fc.keyframe_points.clear()
    fc.keyframe_points.add(len(frames))
    co = []
    for f, v in zip(frames, values):
        co += (float(f), v)
    fc.keyframe_points.foreach_set("co", co)
    fc.keyframe_points.foreach_set("interpolation", [
        {"CONSTANT": 0, "LINEAR": 1, "BEZIER": 2}[mode]] * len(frames))
    for kp in fc.keyframe_points:
        kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"
    fc.update()
    return True


class TMD_OT_bake(Operator):
    bl_idname = "timedrivers.bake"
    bl_label = "Bake Time Drivers"
    bl_description = ("Play the frame range and turn every driver that "
                      "reads TimeDrivers values into keyframes (the drivers "
                      "are removed)")
    bl_options = {"REGISTER", "UNDO"}

    frame_start: IntProperty(name="Start", default=1)
    frame_end: IntProperty(name="End", default=250)
    step: IntProperty(name="Every", default=1, min=1, max=1000,
                      description="A key every this many frames")
    interpolation: EnumProperty(
        name="Interpolation", default="LINEAR",
        items=[("CONSTANT", "Constant", "Hold each value (ticks stay "
                                        "sharp)"),
               ("LINEAR", "Linear", "Straight between keys"),
               ("BEZIER", "Bezier", "Smooth between keys")])
    reduce: BoolProperty(name="Only Needed Keys", default=True,
                         description="Leave out keys the curve does not "
                                     "need (same value, or on a straight "
                                     "line)")
    selected_only: BoolProperty(name="Selected Objects Only",
                                default=False)

    def invoke(self, context, event):
        sc = context.scene
        self.frame_start, self.frame_end = sc.frame_start, sc.frame_end
        return context.window_manager.invoke_props_dialog(self, width=320)

    def draw(self, context):
        lay = self.layout
        lay.use_property_split = True
        r = lay.row(align=True)
        r.prop(self, "frame_start")
        r.prop(self, "frame_end")
        lay.prop(self, "step")
        lay.prop(self, "interpolation")
        lay.prop(self, "reduce")
        lay.prop(self, "selected_only")
        n = len(targets(context, context.scene, self.selected_only))
        lay.label(text="%d driver%s to bake" % (n, "" if n == 1 else "s"),
                  icon="DRIVER")
        if engine.settings(context.scene).time_source == "CLOCK":
            lay.label(text="Computer Clock: starts now, one second per "
                           "second of frames (times the Speed)", icon="INFO")

    def execute(self, context):
        scene = context.scene
        tg = targets(context, scene, self.selected_only)
        if not tg:
            self.report({"WARNING"}, "No drivers read this scene's "
                                     "TimeDrivers values")
            return {"CANCELLED"}
        if self.frame_end < self.frame_start:
            self.report({"WARNING"}, "End is before Start")
            return {"CANCELLED"}
        frames = list(range(self.frame_start, self.frame_end + 1, self.step))
        if frames[-1] != self.frame_end:
            frames.append(self.frame_end)
        fps = clock.frame_rate(scene)
        real0 = datetime.datetime.now(UTC)
        keep = scene.frame_current, scene.frame_subframe
        samples = [[] for _ in tg]
        wm = context.window_manager
        wm.progress_begin(0, len(frames))
        try:
            for i, f in enumerate(frames):
                scene.frame_set(f)
                now = real0 + datetime.timedelta(
                    seconds=(f - self.frame_start) / fps)
                engine.write_scene(scene, tag=True, create=True, now_utc=now)
                context.view_layer.update()
                for s, (idb, fc, _p) in zip(samples, tg):
                    s.append(_read(idb, fc))
                wm.progress_update(i)
        finally:
            wm.progress_end()
        done = 0
        for s, (idb, fc, period) in zip(samples, tg):
            if any(v is None for v in s):
                continue
            path, index = fc.data_path, fc.array_index
            vals = unwrap(s, period)
            kf, kv = reduce_keys(frames, vals, self.interpolation)
            idb.animation_data.drivers.remove(fc)
            if write_keys(idb, path, index, kf, kv, self.interpolation):
                done += 1
        scene.frame_set(keep[0], subframe=keep[1])
        self.report({"INFO"}, "Baked %d of %d drivers (%d frames)"
                    % (done, len(tg), len(frames)))
        return {"FINISHED"}
