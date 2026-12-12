# SPDX-License-Identifier: GPL-3.0-or-later
"""TimeDrivers: the date, the time, the seasons and the moon as driver
values, including dial angles for clock hands.

Works on its own: each scene's values are custom properties of a small Text
datablock that drivers read. When BlendJoy is running it also talks to
BlendJoy through BlendJoy's public hooks (see bridge.py)."""

import math
import re

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty,
                       FloatProperty, IntProperty, PointerProperty,
                       StringProperty)
from bpy.types import Menu, Operator, Panel, PropertyGroup, UIList

from . import bake, bridge, calendars, clock, engine


def _redraw(self=None, context=None):
    wm = bpy.context.window_manager
    for win in getattr(wm, "windows", ()):
        for area in win.screen.areas:
            area.tag_redraw()


# ---- property updates -------------------------------------------------------

def _name_update(self, context):
    if engine.QUIET[0]:
        return
    scene = self.id_data
    cfg = scene.timedrivers
    new = engine.unique_name(cfg, self.name, self)
    if new != self.name:
        with engine.quiet():
            self.name = new
    old = self.prev_name
    if old == self.name:
        return
    self.prev_name = self.name
    engine.rename_prop(scene, old, self.name)
    if self.in_blendjoy:
        bridge.rename_mapping(scene, self, old, self.name)


def _kind_update(self, context):
    """Field or output changed: a name still at its default follows."""
    if engine.QUIET[0]:
        return
    if self.prev_field in clock.LABELS:
        was = engine.default_name(self.prev_field, self.prev_output)
        if re.fullmatch(re.escape(was) + r"( \d+)?", self.name):
            self.name = engine.default_name(self.field, self.output)
    self.prev_field, self.prev_output = self.field, self.output
    _units_update(self, context)


def _units_update(self, context):
    if engine.QUIET[0]:
        return
    if self.in_blendjoy:
        bridge.sync_degrees(self.id_data, self)
    _redraw()


def _blendjoy_update(self, context):
    if engine.QUIET[0]:
        return
    scene = self.id_data
    if self.in_blendjoy:
        bridge.ensure_mapping(scene, self)
    else:
        bridge.remove_mapping(scene, self)


def _text_object_update(self, context):
    try:
        engine.write_scene(self.id_data, create=True)
    except Exception as ex:  # noqa: BLE001
        print("%r" % ex)


def _speed_update(self, context):
    """Speed or direction changed: the clock carries on from the time it
    shows, at the new rate."""
    clock.set_anchor(self)
    _redraw()


def _is_text(self, ob):
    return ob.type == "FONT"


# ---- settings -------------------------------------------------------------

class TMD_Var(PropertyGroup):
    name: StringProperty(name="Name", update=_name_update,
                         description="The name drivers read the value by "
                                     "(drivers follow when you rename it)")
    prev_name: StringProperty(options={"HIDDEN"})
    uid: StringProperty(options={"HIDDEN"})
    field: EnumProperty(
        name="Value", items=list(clock.TIME_FIELDS), default="HOUR",
        update=_kind_update, description="Which part of the time")
    prev_field: StringProperty(options={"HIDDEN"})
    output: EnumProperty(
        name="Output", default="NUMBER", update=_kind_update,
        items=[("NUMBER", "Number", "The value itself (Hour: 0 to 23)"),
               ("ANGLE", "Dial Angle",
                "The angle of a hand on a dial, in degrees: a 12 hour "
                "dial turns 30 degrees an hour, minutes and seconds 6 "
                "degrees each")],
        description="Output the value, or the angle of a clock hand")
    prev_output: StringProperty(options={"HIDDEN"})
    dial_hours: EnumProperty(
        name="Dial", default="12", update=_redraw,
        items=[("12", "12 Hours", "One turn every 12 hours, 30 degrees an "
                                  "hour"),
               ("24", "24 Hours", "One turn a day, 15 degrees an hour")],
        description="How many hours one turn of the hour hand is")
    motion: EnumProperty(
        name="Movement", default="CONSTANT", update=_redraw,
        items=list(clock.MOTIONS),
        description="How the hand moves from mark to mark")
    ticks: IntProperty(
        name="Steps per Unit", default=1, min=1, soft_max=60, max=1000,
        update=_redraw,
        description="How many times the hand moves per unit of the dial. "
                    "1: the hour hand moves once an hour, the second hand "
                    "once a second. 60: the hour hand moves every minute. "
                    "8: a second hand that beats 8 times a second")
    smooth_time: FloatProperty(
        name="Move Time", default=0.25, min=0.0, soft_max=2.0, max=3600.0,
        subtype="TIME_ABSOLUTE", unit="TIME_ABSOLUTE", update=_redraw,
        description="How long the hand takes to reach the new mark (never "
                    "longer than the time between marks)")
    easing: EnumProperty(
        name="Easing", default="EASE_OUT", update=_redraw,
        items=list(clock.EASINGS),
        description="The shape of the move")
    overshoot: FloatProperty(
        name="Overshoot", default=0.15, min=0.0, soft_max=1.0, max=2.0,
        subtype="FACTOR", update=_redraw,
        description="How far past the mark the hand swings, as a share of "
                    "one step (0.15: 15%, about 0.9 degrees on a second "
                    "hand)")
    wobbles: FloatProperty(
        name="Wobbles", default=2.0, min=0.5, soft_max=6.0, max=20.0,
        update=_redraw,
        description="How many times the spring swings back and forth "
                    "before it settles")
    reverse: BoolProperty(
        name="Reverse", default=False, update=_redraw,
        description="Turn the other way (negative angles). Which way is "
                    "clockwise depends on the axis and which side you look "
                    "from")
    angle_offset: FloatProperty(
        name="Offset", default=0.0, soft_min=-360.0, soft_max=360.0,
        update=_redraw,
        description="Degrees added to the angle, for a hand modelled "
                    "pointing somewhere other than 12 o'clock")
    radians: BoolProperty(
        name="For Rotations", default=True, update=_units_update,
        description="On: drivers get radians, ready for a rotation (Blender "
                    "still shows degrees). Off: drivers get the plain number "
                    "of degrees")
    display: EnumProperty(
        name="Text", default="VALUE", update=_redraw,
        items=list(clock.DISPLAYS),
        description="What a text object (or a BlendJoy node) shows")
    time_format: StringProperty(
        name="Format", default="%H:%M:%S", update=_redraw,
        description=clock.DISPLAYS[2][2])
    text_object: PointerProperty(
        name="Text Object", type=bpy.types.Object, poll=_is_text, update=_text_object_update,
        description="A text object whose text shows this variable")
    var_zone: EnumProperty(
        name="Time Zone", default="SCENE", update=_redraw,
        items=[("SCENE", "Scene's Time Zone", "The zone chosen in Zone and "
                                              "Calendar")] + list(clock.ZONES),
        description="Show another time zone on this variable (a world "
                    "clock: one hour hand per zone)")
    offset_minutes: IntProperty(
        name="Minute Offset", default=0, soft_min=-120, soft_max=120,
        min=-1440, max=1440, update=_redraw,
        description="Minutes added for this variable only: zones that are "
                    "not whole hours away, or daylight saving (+60)")
    in_blendjoy: BoolProperty(
        name="Show in BlendJoy", default=False, update=_blendjoy_update,
        description="Also show this variable in BlendJoy, as an Add-on "
                    "Value mapping (nodes, the controller view, logic)")


class TMD_Settings(PropertyGroup):
    vars: CollectionProperty(type=TMD_Var)
    active: IntProperty(default=0, min=0)
    uid: StringProperty(options={"HIDDEN"})
    carrier: PointerProperty(type=bpy.types.Text, options={"HIDDEN"})
    adopted: BoolProperty(options={"HIDDEN"})
    adopted_old: BoolProperty(options={"HIDDEN"})
    time_on: BoolProperty(
        name="Time On", default=True, update=_redraw,
        description="Off: every variable is 0")
    time_paused: BoolProperty(
        name="Pause", default=False, update=_redraw,
        description="Hold the time. Pressing it again catches up")
    time_source: EnumProperty(
        name="Time", default="CLOCK", update=_redraw,
        items=[("CLOCK", "Computer Clock", "The computer's own clock"),
               ("SCENE", "Scene Time",
                "A time you set for frame 1; it moves on with the timeline "
                "(and is exact in renders)")],
        description="Where the time comes from")
    time_speed: FloatProperty(
        name="Speed", default=1.0, min=0.0, soft_max=3600.0, precision=3,
        update=_speed_update,
        description="How fast time runs: 1 real time, 60 a minute a "
                    "second, 0.5 half speed. With Scene Time: seconds of "
                    "time per second of frames")
    time_backwards: BoolProperty(
        name="Run Backwards", default=False, update=_speed_update,
        description="Time runs backwards (smooth hands ease the way they "
                    "go)")
    tscene_year: IntProperty(name="Year", default=2000, min=1, max=9999)
    tscene_month: IntProperty(name="Month", default=1, min=1, max=12)
    tscene_day: IntProperty(name="Day", default=1, min=1, max=31)
    tscene_hour: IntProperty(name="Hour", default=12, min=0, max=23)
    tscene_minute: IntProperty(name="Minute", default=0, min=0, max=59)
    tscene_second: IntProperty(name="Second", default=0, min=0, max=59)
    time_offset: FloatProperty(
        name="Offset (Minutes)", default=0.0, soft_min=-1440.0,
        soft_max=1440.0,
        description="Minutes added to the time (negative: earlier). Can be "
                    "animated or driven")
    time_system_zone: BoolProperty(
        name="System Time Zone", default=True, update=_redraw,
        description="Use this computer's time zone (daylight saving "
                    "included). Off: choose a zone below")
    time_zone: EnumProperty(
        name="Time Zone", default=clock.ZONE_DEFAULT, update=_redraw,
        items=list(clock.ZONES))
    time_dst: BoolProperty(
        name="Daylight Saving", default=False,
        description="Add one hour. Not used with the computer's own zone")
    time_calendar: EnumProperty(
        name="Calendar", default="GREGORIAN", update=_redraw,
        items=[(k, n, d) for k, n, d, _p in calendars.CALENDARS])
    time_12h: BoolProperty(
        name="12 Hour Clock", default=False,
        description="The Hour number counts 1 to 12 and the full time is "
                    "written with AM / PM. (Dial angles use the Dial "
                    "setting instead)")
    time_first_day: EnumProperty(
        name="First Day of Week", default="SUN",
        items=[(k, n, "") for k, n, _i in clock.DAYS])
    time_hemisphere: EnumProperty(
        name="Hemisphere", default="NORTH",
        items=[("NORTH", "Northern", "Spring begins in March"),
               ("SOUTH", "Southern", "Spring begins in September")])
    time_season_mode: EnumProperty(
        name="Seasons", default="METEOROLOGICAL",
        items=[("METEOROLOGICAL", "Meteorological",
                "Whole months: spring is March to May"),
               ("ASTRONOMICAL", "Astronomical",
                "From the equinoxes and solstices (about the 20th or 21st)")])
    bj_pause_mapping: StringProperty(
        name="Pause With",
        description="A BlendJoy mapping that pauses the time while its "
                    "output is 0.5 or more (a button)")
    bj_offset_mapping: StringProperty(
        name="Move Time With",
        description="A BlendJoy mapping whose output moves the time (a stick "
                    "or knob that scrubs through the day)")
    bj_offset_scale: FloatProperty(
        name="Minutes per Unit", default=60.0, soft_min=-1440.0,
        soft_max=1440.0,
        description="How many minutes an output of 1 moves the time")


def _cfg(context):
    return context.scene.timedrivers


# ---- operators ------------------------------------------------------------

def _finish_add(op, context, uids):
    """After adding: look the new variables up again (adding to a
    collection can move its items), link them to BlendJoy if asked, and
    place their nodes."""
    scene = context.scene
    cfg = scene.timedrivers
    names = []
    for uid in uids:
        v = next((x for x in cfg.vars if x.uid == uid), None)
        if v is not None and op.blendjoy:
            v.in_blendjoy = True            # makes the mapping
            names.append(bridge.find_mapping(scene, v))
    engine.write_scene(scene, create=True)
    if op.blendjoy and op.node:
        a = bridge.api()
        for n in names:
            msg = a.place_node(context, n) if (a and n) else ""
            if msg:
                op.report({"WARNING"}, msg)
    return {"FINISHED"}


class _AddBase:
    blendjoy: BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})
    node: BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"})

    def _check(self, context):
        if self.blendjoy and not bridge.has_blendjoy(context.scene):
            self.report({"WARNING"}, "BlendJoy is not running")
            return False
        return True


class TMD_OT_add_var(_AddBase, Operator):
    bl_idname = "timedrivers.add_var"
    bl_label = "Add Time Variable"
    bl_description = "Add this part of the time as a driver value"
    bl_options = {"REGISTER", "UNDO"}

    field: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    output: StringProperty(default="NUMBER",
                           options={"HIDDEN", "SKIP_SAVE"})

    def execute(self, context):
        if self.field not in clock.LABELS or not self._check(context):
            return {"CANCELLED"}
        out = "ANGLE" if self.output == "ANGLE" else "NUMBER"
        v = engine.make_var(_cfg(context), self.field, out)
        return _finish_add(self, context, [v.uid])


class TMD_OT_add_hands(_AddBase, Operator):
    bl_idname = "timedrivers.add_hands"
    bl_label = "Add Clock Hands"
    bl_description = ("Add Hour Hand, Minute Hand and Second Hand: dial "
                      "angles for a 12 hour clock (30 degrees an hour, 6 a "
                      "minute, 6 a second)")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        if not self._check(context):
            return {"CANCELLED"}
        cfg = _cfg(context)
        uids = [engine.make_var(cfg, f, "ANGLE").uid
                for f in ("HOUR", "MINUTE", "SECOND")]
        return _finish_add(self, context, uids)


class TMD_OT_remove_var(Operator):
    bl_idname = "timedrivers.remove_var"
    bl_label = "Remove Time Variable"
    bl_description = ("Remove the selected variable (its value, and its "
                      "BlendJoy mapping)")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return len(_cfg(context).vars) > 0

    def execute(self, context):
        cfg, scene = _cfg(context), context.scene
        i = cfg.active
        if not 0 <= i < len(cfg.vars):
            return {"CANCELLED"}
        v = cfg.vars[i]
        if v.in_blendjoy:
            bridge.remove_mapping(scene, v)
        engine.forget_prop(scene, v.name)
        cfg.vars.remove(i)
        cfg.active = max(0, min(i, len(cfg.vars) - 1))
        return {"FINISHED"}


class TMD_OT_copy_path(Operator):
    bl_idname = "timedrivers.copy_path"
    bl_label = "Copy Driver Path"
    bl_description = ("Copy the Python path of the selected value, for a "
                      "driver variable or a script")

    def execute(self, context):
        cfg = _cfg(context)
        car = engine.carrier(context.scene, create=True)
        if not 0 <= cfg.active < len(cfg.vars):
            return {"CANCELLED"}
        name = cfg.vars[cfg.active].name
        context.window_manager.clipboard = 'bpy.data.texts["%s"]%s' % (
            bpy.utils.escape_identifier(car.name), engine.path_of(name))
        self.report({"INFO"}, "Copied: Text %s, path %s"
                    % (car.name, engine.path_of(name)))
        return {"FINISHED"}


class TMD_OT_clock_now(Operator):
    bl_idname = "timedrivers.clock_now"
    bl_label = "Back to Now"
    bl_description = ("Set the computer clock back to the real time (it "
                      "keeps its speed and direction)")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        clock.set_anchor(_cfg(context), to_now=True)
        return {"FINISHED"}


class TMD_OT_make_mapping(Operator):
    bl_idname = "timedrivers.make_mapping"
    bl_label = "Make BlendJoy Mapping"
    bl_description = "The BlendJoy mapping was deleted: make it again"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        cfg = _cfg(context)
        if 0 <= cfg.active < len(cfg.vars):
            bridge.ensure_mapping(context.scene, cfg.vars[cfg.active])
        return {"FINISHED"}


# ---- making drivers -------------------------------------------------------
# Blender's own "Copy as New Driver" does not work on a Text datablock's
# properties (Text cannot be animated), so TimeDrivers makes the driver
# itself: select a variable in the list, then right-click any property >
# Paste Time Driver.

def _target_from_context(context):
    """(datablock, data path, property) under the mouse, or None."""
    ptr = getattr(context, "button_pointer", None)
    prop = getattr(context, "button_prop", None)
    if ptr is None or prop is None:
        return None
    try:
        if prop.type not in {"FLOAT", "INT", "BOOLEAN"} or prop.is_readonly:
            return None
        idb = ptr.id_data
        if idb is None or isinstance(idb, bpy.types.Text) or \
                getattr(idb, "library", None) is not None:
            return None
        if not hasattr(idb, "driver_add"):
            return None
        path = ptr.path_from_id(prop.identifier)
    except Exception:  # noqa: BLE001
        return None
    return idb, path, prop


def _hovered_index(prop):
    """The array item under the mouse (1 for Rotation Y), or -1. Read from
    Blender's Copy Data Path, which knows it; the clipboard is put back."""
    if getattr(prop, "array_length", 0) <= 0:
        return -1
    wm = bpy.context.window_manager
    old = wm.clipboard
    index = -1
    try:
        bpy.ops.ui.copy_data_path_button(full_path=False)
        m = re.search(r"\[(\d+)\]\s*$", wm.clipboard)
        if m:
            index = int(m.group(1))
    except Exception:  # noqa: BLE001
        pass
    finally:
        wm.clipboard = old
    return index if index < prop.array_length else -1


def add_driver(idb, path, prop, scene, var, index=-1):
    """Drivers on idb.path (one item of an array, or all) that read `var`.
    Returns how many."""
    car = engine.carrier(scene, create=True)
    if var.name not in car:
        engine.write_scene(scene, create=True)
    if var.name not in car:
        car[var.name] = 0.0
    is_array = getattr(prop, "array_length", 0) > 0
    single = is_array and index >= 0
    ad = idb.animation_data
    if ad is not None:
        for fc in list(ad.drivers):
            if fc.data_path == path and (not single
                                         or fc.array_index == index):
                ad.drivers.remove(fc)
    if single:
        res = idb.driver_add(path, index)
    elif is_array:
        res = idb.driver_add(path, -1)
    else:
        res = idb.driver_add(path)
    fcs = [res] if isinstance(res, bpy.types.FCurve) else list(res)
    for fc in fcs:
        for mod in list(fc.modifiers):
            fc.modifiers.remove(mod)
        drv = fc.driver
        drv.type = "SUM"
        dv = drv.variables.new()
        dv.name = "time"
        dv.type = "SINGLE_PROP"
        t = dv.targets[0]
        t.id_type = "TEXT"
        t.id = car
        t.data_path = engine.path_of(var.name)
    return len(fcs)


class TMD_OT_paste_driver(Operator):
    bl_idname = "timedrivers.paste_driver"
    bl_label = "Paste Time Driver"
    bl_description = ("Drive this property with the variable selected in "
                      "the TimeDrivers list (on a rotation, only the X, Y "
                      "or Z under the mouse)")
    bl_options = {"REGISTER", "UNDO"}

    uid: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    scene: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    index: IntProperty(default=-2, options={"HIDDEN", "SKIP_SAVE"})

    def invoke(self, context, event):
        tg = _target_from_context(context)
        if tg is None:
            self.report({"WARNING"}, "Right-click a number property")
            return {"CANCELLED"}
        self._tg = tg
        if self.index == -2:
            self.index = _hovered_index(tg[2])
        return self.execute(context)

    def execute(self, context):
        tg = getattr(self, "_tg", None) or _target_from_context(context)
        sc = bpy.data.scenes.get(self.scene) or context.scene
        v = next((x for x in sc.timedrivers.vars if x.uid == self.uid), None)
        if tg is None or v is None:
            self.report({"WARNING"}, "Nothing to drive, or the variable is "
                                     "gone")
            return {"CANCELLED"}
        n = add_driver(*tg, sc, v, max(-1, self.index))
        if v.output == "ANGLE" and not v.radians and \
                getattr(tg[2], "subtype", "") in ("EULER", "ANGLE"):
            self.report({"WARNING"}, "'%s' gives plain degrees; turn on For "
                        "Rotations for a rotation" % v.name)
        else:
            self.report({"INFO"}, "%d driver%s reading '%s'"
                        % (n, "" if n == 1 else "s", v.name))
        return {"FINISHED"}


def _active_var(scene):
    cfg = scene.timedrivers
    if 0 <= cfg.active < len(cfg.vars):
        return cfg.vars[cfg.active]
    return None


def _context_menu(self, context):
    """Right-click on a property: drive it with the variable selected in
    the TimeDrivers list (nothing when no variable is selected)."""
    v = _active_var(context.scene)
    if v is None or _target_from_context(context) is None:
        return
    self.layout.separator()
    op = self.layout.operator("timedrivers.paste_driver",
                              text="Paste Time Driver: %s" % v.name,
                              icon="PASTEDOWN")
    op.uid, op.scene = v.uid, context.scene.name


# ---- menus ----------------------------------------------------------------

def _draw_add(layout, blendjoy, node):
    op = layout.operator("timedrivers.add_hands", icon="TIME")
    op.blendjoy, op.node = blendjoy, node
    layout.separator()
    layout.label(text="Number")
    for key, label, _d in clock.TIME_FIELDS:
        op = layout.operator("timedrivers.add_var", text=label)
        op.field, op.output, op.blendjoy, op.node = key, "NUMBER", \
            blendjoy, node
    layout.separator()
    layout.menu("TMD_MT_angles_bj" if blendjoy else "TMD_MT_angles",
                icon="DRIVER_ROTATIONAL_DIFFERENCE")


def _draw_angles(layout, blendjoy, node):
    for key, label, _d in clock.TIME_FIELDS:
        op = layout.operator("timedrivers.add_var",
                             text=engine.default_name(key, "ANGLE"))
        op.field, op.output, op.blendjoy, op.node = key, "ANGLE", \
            blendjoy, node


class TMD_MT_angles(Menu):
    bl_idname = "TMD_MT_angles"
    bl_label = "Dial Angle"

    def draw(self, context):
        _draw_angles(self.layout, False, False)


class TMD_MT_angles_bj(Menu):
    bl_idname = "TMD_MT_angles_bj"
    bl_label = "Dial Angle"

    def draw(self, context):
        sp = context.space_data
        _draw_angles(self.layout, True,
                     sp is not None and sp.type == "NODE_EDITOR")


class TMD_MT_add(Menu):
    bl_idname = "TMD_MT_add"
    bl_label = "Add Time Variable"

    def draw(self, context):
        _draw_add(self.layout, False, False)


class TMD_MT_blendjoy_add(Menu):
    """Shown in BlendJoy's Add menus (added through BlendJoy's API)."""
    bl_idname = "TMD_MT_blendjoy_add"
    bl_label = "TimeDrivers"

    def draw(self, context):
        sp = context.space_data
        _draw_add(self.layout, True,
                  sp is not None and sp.type == "NODE_EDITOR")


# ---- panels ---------------------------------------------------------------

def _shown(v, car):
    val = car.get(v.name) if car is not None else None
    if not isinstance(val, float):
        return "--"
    if engine.is_radians(v):
        return "%.1f°" % math.degrees(val)
    if v.output == "ANGLE":
        return "%.1f°" % val
    return "%g" % round(val, 4)


class TMD_UL_vars(UIList):
    def draw_item(self, context, layout, data, item, icon, active_data,
                  active_propname, index):
        row = layout.row(align=True)
        row.prop(item, "name", text="", emboss=False,
                 icon="DRIVER_ROTATIONAL_DIFFERENCE"
                 if item.output == "ANGLE" else "TIME")
        if item.in_blendjoy:
            row.label(text="", icon="LINKED")
        row.label(text=_shown(item, data.carrier))


class TMD_PT_main(Panel):
    bl_label = "TimeDrivers"
    bl_idname = "TMD_PT_main"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "scene"

    def draw_header(self, context):
        self.layout.prop(_cfg(context), "time_on", text="")

    def draw(self, context):
        layout = self.layout
        s = _cfg(context)
        layout.active = s.time_on
        row = layout.row()
        row.template_list("TMD_UL_vars", "", s, "vars", s, "active", rows=4)
        side = row.column(align=True)
        side.menu("TMD_MT_add", icon="ADD", text="")
        side.operator("timedrivers.remove_var", icon="REMOVE", text="")
        if not len(s.vars):
            layout.label(text="Add a variable with +, or Add Clock Hands")
            layout.operator("timedrivers.add_hands", icon="TIME")
            return
        if not 0 <= s.active < len(s.vars):
            return
        v = s.vars[s.active]
        col = layout.column()
        col.use_property_split = True
        col.use_property_decorate = False
        col.prop(v, "name")
        col.prop(v, "field")
        zone = col.column(align=True)
        zone.prop(v, "var_zone")
        zone.prop(v, "offset_minutes")
        col.row().prop(v, "output", expand=True)
        if v.output == "ANGLE":
            box = col.box()
            box.label(text=clock.DIALS[v.field][1]
                      if v.field != "HOUR" or v.dial_hours == "12"
                      else "24 hours a turn, 15 degrees an hour",
                      icon="DRIVER_ROTATIONAL_DIFFERENCE")
            if v.field == "HOUR":
                box.row().prop(v, "dial_hours", expand=True)
            box.row().prop(v, "motion", expand=True)
            if v.motion != "CONSTANT":
                box.prop(v, "ticks")
            if v.motion == "SMOOTH":
                sub = box.column()
                sub.prop(v, "smooth_time")
                sub.prop(v, "easing")
                if v.easing in ("OVERSHOOT", "SPRING"):
                    sub.prop(v, "overshoot")
                if v.easing == "SPRING":
                    sub.prop(v, "wobbles")
                if clock.DIALS[v.field][0] is None and v.field == "MOON_LIT":
                    sub.label(text="Moon Lit is not tied to time: it "
                                   "jumps", icon="INFO")
            box.prop(v, "reverse")
            box.prop(v, "angle_offset")
            box.prop(v, "radians")
        r = col.row(align=True)
        r.label(text="Driver Value: " + _shown(v, s.carrier))
        r = col.row(align=True)
        r.label(text="Right-click a property > Paste Time Driver",
                icon="PASTEDOWN")
        r.operator("timedrivers.copy_path", text="", icon="COPYDOWN")
        col.separator()
        col.prop(v, "text_object")
        sub = col.column()
        sub.active = v.text_object is not None or v.in_blendjoy
        sub.prop(v, "display")
        if v.display == "CUSTOM":
            sub.prop(v, "time_format")
        col.separator()
        on = bridge.has_blendjoy(context.scene)
        r = col.row()
        r.active = on or v.in_blendjoy
        r.prop(v, "in_blendjoy")
        if on and v.in_blendjoy and not bridge.find_mapping(context.scene, v):
            col.operator("timedrivers.make_mapping", icon="ERROR")


class TMD_PT_time(Panel):
    bl_label = "Time"
    bl_idname = "TMD_PT_time"
    bl_parent_id = "TMD_PT_main"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "scene"

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = _cfg(context)
        layout.active = s.time_on
        layout.prop(s, "time_paused", toggle=True, icon="PAUSE",
                    text="Paused" if s.time_paused else "Pause")
        layout.row().prop(s, "time_source", expand=True)
        if s.time_source == "SCENE":
            box = layout.box()
            box.label(text="The time at frame 1", icon="TIME")
            r = box.row(align=True)
            r.prop(s, "tscene_year", text="Y")
            r.prop(s, "tscene_month", text="M")
            r.prop(s, "tscene_day", text="D")
            r = box.row(align=True)
            r.prop(s, "tscene_hour", text="h")
            r.prop(s, "tscene_minute", text="m")
            r.prop(s, "tscene_second", text="s")
            box.label(text="Then it follows the timeline and frame rate")
        r = layout.row(align=True)
        r.prop(s, "time_speed")
        r.prop(s, "time_backwards", text="", icon="PLAY_REVERSE")
        if s.time_source == "CLOCK" and "td_anchor" in s:
            layout.operator("timedrivers.clock_now", icon="TIME")
        layout.prop(s, "time_offset")
        layout.operator("timedrivers.bake", icon="KEYTYPE_KEYFRAME_VEC")


class TMD_PT_clock(Panel):
    bl_label = "Zone and Calendar"
    bl_idname = "TMD_PT_clock"
    bl_parent_id = "TMD_PT_main"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "scene"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = _cfg(context)
        layout.prop(s, "time_system_zone")
        if s.time_system_zone:
            import time
            layout.label(text="Now: %s" % "/".join(sorted(set(time.tzname))),
                         icon="TIME")
        sub = layout.column()
        sub.active = not s.time_system_zone
        sub.prop(s, "time_zone")
        sub.prop(s, "time_dst")
        layout.prop(s, "time_calendar")
        why = calendars.missing(s.time_calendar)
        if why:
            layout.label(text="Not installed: showing Gregorian",
                         icon="ERROR")
            layout.label(text=why)
        layout.prop(s, "time_12h")
        layout.prop(s, "time_first_day")
        layout.prop(s, "time_hemisphere")
        layout.prop(s, "time_season_mode")


class TMD_PT_blendjoy(Panel):
    bl_label = "BlendJoy"
    bl_idname = "TMD_PT_blendjoy"
    bl_parent_id = "TMD_PT_main"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "scene"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        if not bridge.has_blendjoy(scene):
            layout.label(text="BlendJoy is not running (0.34 or newer "
                              "connects by itself)", icon="INFO")
            return
        layout.label(text="Connected to BlendJoy", icon="LINKED")
        if bridge.blendjoy_time_running():
            layout.label(text="Disable the old BlendJoy Time add-on: "
                              "TimeDrivers replaces it", icon="ERROR")
        layout.use_property_split = True
        layout.use_property_decorate = False
        s = _cfg(context)
        jd = scene.joydriver
        layout.prop_search(s, "bj_pause_mapping", jd, "mappings",
                           icon="PAUSE")
        layout.prop_search(s, "bj_offset_mapping", jd, "mappings",
                           icon="TIME")
        sub = layout.column()
        sub.active = bool(s.bj_offset_mapping)
        sub.prop(s, "bj_offset_scale")


# ---- registering ----------------------------------------------------------

_classes = (TMD_Var, TMD_Settings, TMD_OT_add_var, TMD_OT_add_hands,
            TMD_OT_remove_var, TMD_OT_copy_path, TMD_OT_clock_now,
            TMD_OT_make_mapping, bake.TMD_OT_bake,
            TMD_OT_paste_driver,
            TMD_MT_angles, TMD_MT_angles_bj, TMD_MT_add, TMD_MT_blendjoy_add,
            TMD_UL_vars, TMD_PT_main, TMD_PT_time, TMD_PT_clock, TMD_PT_blendjoy)


@bpy.app.handlers.persistent
def _on_load(*_args):
    engine.reset()
    bridge.on_load()


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.timedrivers = PointerProperty(type=TMD_Settings)
    bpy.app.timers.register(engine.tick, first_interval=0.2, persistent=True)
    bpy.app.timers.register(bridge.watch, first_interval=0.1,
                            persistent=True)
    bpy.app.handlers.frame_change_pre.append(engine.on_frame)
    bpy.app.handlers.load_post.append(_on_load)
    bpy.types.UI_MT_button_context_menu.append(_context_menu)


def unregister():
    bpy.types.UI_MT_button_context_menu.remove(_context_menu)
    for fn, lst in ((engine.on_frame, bpy.app.handlers.frame_change_pre),
                    (_on_load, bpy.app.handlers.load_post)):
        if fn in lst:
            lst.remove(fn)
    for fn in (engine.tick, bridge.watch):
        if bpy.app.timers.is_registered(fn):
            bpy.app.timers.unregister(fn)
    bridge.disconnect()
    engine.reset()
    del bpy.types.Scene.timedrivers
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
