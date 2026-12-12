# SPDX-License-Identifier: GPL-3.0-or-later
"""TimeDrivers: working out every scene's values and handing them to
drivers.

Each scene keeps its values on a small Text datablock (its "carrier") as
custom properties named after the variables: `["Hour Hand"]`. Drivers read
those (right-click a value > Copy as New Driver, then Paste Driver). Angles
meant for rotations are stored in radians with the Angle subtype, so Blender
shows them in degrees and a rotation driver needs no conversion."""

import uuid

import bpy

from . import clock

_holds = {}            # scene name -> (local, utc) while paused
_last = {}             # scene name -> {var uid: (number, text)}
_ui_done = set()       # (carrier pointer, prop name, angle?) already set up


def new_uid():
    return uuid.uuid4().hex[:8]


def settings(scene):
    return scene.timedrivers


# ---- computing -------------------------------------------------------------

def _links(scene, cfg):
    """(paused, extra minutes) from BlendJoy mappings linked in the
    BlendJoy panel; (False, 0) when BlendJoy is not running."""
    from . import bridge
    return bridge.link_state(scene, cfg)


def compute(scene, now_utc=None):
    """[(var, number, text)] for the scene's variables. `number` is what
    BlendJoy receives (degrees for an angle). `now_utc`: the computer
    clock's time to use instead of the real one (baking)."""
    cfg = settings(scene)
    if not len(cfg.vars):
        return []
    if not cfg.time_on:
        _holds.pop(scene.name, None)
        return [(v, 0.0, "--") for v in cfg.vars]
    link_pause, link_min = _links(scene, cfg)
    if cfg.time_paused or link_pause:
        held = _holds.get(scene.name)
        if held is None:
            held = _holds[scene.name] = clock.moment(cfg, scene, link_min,
                                                     now_utc)
        local, utc = held
    else:
        _holds.pop(scene.name, None)
        local, utc = clock.moment(cfg, scene, link_min, now_utc)
    fps = clock.frame_rate(scene)
    base_vals = clock.values(cfg, local, utc, fps)
    views = {}
    out = []
    for v in cfg.vars:
        try:
            key = (v.var_zone, int(v.offset_minutes))
            if key == ("SCENE", 0):
                lc, ut, vals = local, utc, base_vals
            else:
                if key not in views:
                    lc2, ut2 = clock.var_view(v, cfg, local, utc)
                    views[key] = (lc2, ut2, clock.values(cfg, lc2, ut2, fps))
                lc, ut, vals = views[key]
            num = clock.number(v, cfg, lc, ut, vals)
            txt = clock.display_text(v, cfg, lc, ut, num, fps)
        except Exception as ex:  # noqa: BLE001 (one bad variable only)
            print("TimeDrivers: %s: %r" % (v.name, ex))
            num, txt = 0.0, "?"
        out.append((v, num, txt))
    return out


def is_radians(var):
    return var.output == "ANGLE" and var.radians


# ---- the carrier -----------------------------------------------------------

def carrier(scene, create=False):
    cfg = settings(scene)
    car = cfg.carrier
    if car is None and create:
        car = bpy.data.texts.new("TimeDrivers " + scene.name)
        car.use_fake_user = True
        car.write("Values for TimeDrivers drivers (scene %s). Do not edit; "
                  "the values are custom properties of this text.\n"
                  % scene.name)
        cfg.carrier = car
    return car


def _setup_prop(car, name, angle):
    key = (car.as_pointer(), name, angle)
    if key in _ui_done:
        return
    try:
        ui = car.id_properties_ui(name)
        ui.clear()
        if angle:
            ui.update(subtype="ANGLE", precision=2)
        else:
            ui.update(subtype="NONE", precision=3)
    except Exception:  # noqa: BLE001
        pass
    _ui_done.add(key)
    _ui_done.discard((car.as_pointer(), name, not angle))


def write_scene(scene, tag=True, create=False, now_utc=None):
    """Work out the scene's values and store the ones that changed.
    Returns the results (see `compute`)."""
    res = compute(scene, now_utc)
    if not res:
        return res
    car = carrier(scene, create=create)
    last = _last.setdefault(scene.name, {})
    changed = False
    for v, num, txt in res:
        rad = is_radians(v)
        stored = num * 0.017453292519943295 if rad else num
        if car is not None and v.name:
            old = car.get(v.name)
            if (not isinstance(old, float)
                    or abs(old - stored) > 1e-9):
                car[v.name] = float(stored)
                changed = True
            _setup_prop(car, v.name, rad)
        # checked every time (not only when the text changes), so a text
        # object assigned later is filled in at once
        ob = v.text_object
        if ob is not None and ob.type == "FONT" and ob.data.body != txt:
            try:
                ob.data.body = txt
            except Exception:  # noqa: BLE001 (linked, or rendering)
                pass
        last[v.uid] = txt
    if changed and tag and car is not None:
        car.update_tag()
        _redraw_views()
    return res


def _redraw_views():
    """Driven values changed: have the viewports (and animation editors)
    redraw, or they show the old pose until something else moves."""
    try:
        for win in bpy.context.window_manager.windows:
            for area in win.screen.areas:
                if area.type in ("VIEW_3D", "GRAPH_EDITOR", "DOPESHEET_EDITOR",
                                 "NODE_EDITOR", "SEQUENCE_EDITOR", "IMAGE_EDITOR"):
                    area.tag_redraw()
    except Exception:  # noqa: BLE001
        pass


def forget_prop(scene, name):
    car = settings(scene).carrier
    if car is not None and name in car:
        del car[name]


def rename_prop(scene, old, new):
    """Move a value to its new name and point drivers that read it there."""
    car = settings(scene).carrier
    if car is None or not old or old == new:
        return
    if old in car:
        car[new] = car[old]
        del car[old]
    _ui_done.clear()
    retarget(car, old, car, new)


def path_of(name):
    return '["%s"]' % bpy.utils.escape_identifier(name)


def _animated_ids():
    for attr in ("objects", "meshes", "curves", "materials", "node_groups",
                 "shape_keys", "cameras", "lights", "armatures", "worlds",
                 "scenes", "lattices", "metaballs", "grease_pencils",
                 "hair_curves", "pointclouds", "volumes", "speakers",
                 "particles", "textures", "linestyles", "collections"):
        for idb in getattr(bpy.data, attr, ()):
            yield idb
            nt = getattr(idb, "node_tree", None)
            if nt is not None:
                yield nt


def retarget(old_car, old_name, new_car, new_name, only=None):
    """Point drivers that read `old_car["old_name"]` at
    `new_car["new_name"]`. `only`: a set of datablock pointers
    (`as_pointer()`) to limit it to."""
    o, n = path_of(old_name), path_of(new_name)
    for idb in _animated_ids():
        if only is not None and idb.as_pointer() not in only:
            continue
        ad = getattr(idb, "animation_data", None)
        if ad is None or getattr(idb, "library", None) is not None:
            continue
        for fc in ad.drivers:
            for dv in fc.driver.variables:
                for t in dv.targets:
                    try:
                        if t.id == old_car and t.data_path == o:
                            t.id = new_car
                            t.data_path = n
                    except Exception:  # noqa: BLE001
                        pass


# ---- running ---------------------------------------------------------------

def _interval(scene):
    """How often the scene needs new values while the clock runs (None:
    the usual 5 times a second is enough)."""
    cfg = settings(scene)
    if not cfg.time_on or cfg.time_paused or cfg.time_source != "CLOCK":
        return None
    best = None
    fast = abs(clock.rate(cfg)) > 1.0

    def use(x):
        nonlocal best
        best = x if best is None else min(best, x)
    for v in cfg.vars:
        if fast:
            use(1.0 / 30.0)
        if v.field == "FRAME":
            use(max(1.0 / 120.0, 0.5 / clock.frame_rate(scene)))
        elif v.field == "MILLISECOND":
            use(1.0 / 60.0)
        if v.output != "ANGLE":
            continue
        if v.motion == "SMOOTH":
            use(1.0 / 60.0)
        elif v.motion == "CONSTANT" and v.field in ("SECOND", "MINUTE"):
            use(1.0 / 30.0)
        elif v.motion == "INSTANT" and v.field == "SECOND" and v.ticks > 1:
            use(1.0 / 30.0)
    return best


def upgrade(scene):
    """1.0.0 files: "Sweep" became the Movement mode. Files from before
    System Time Zone existed keep the zone they had."""
    cfg = settings(scene)
    if "time_system_zone" not in cfg.keys():
        with quiet():
            cfg.time_system_zone = cfg.time_zone == "LOCAL" or \
                cfg.time_zone == clock.ZONE_DEFAULT
    for v in settings(scene).vars:
        sw = v.get("sweep")
        if sw is not None:
            with quiet():
                v.motion = "CONSTANT" if sw else "INSTANT"
            del v["sweep"]


def tick():
    """The timer: every scene with variables."""
    busy, wait = False, 0.2
    for sc in bpy.data.scenes:
        try:
            cfg = settings(sc)
        except AttributeError:
            continue
        if not len(cfg.vars):
            continue
        busy = True
        iv = _interval(sc)
        if iv is not None:
            wait = min(wait, iv)
        if sc.library is not None:
            continue
        try:
            write_scene(sc, create=True)
        except Exception as ex:  # noqa: BLE001 (keep the timer alive)
            print("TimeDrivers: %s: %r" % (sc.name, ex))
    if not busy:
        return 1.0
    _redraw_panels()
    return wait


_last_redraw = [0.0]


def _redraw_panels():
    """Keep the values in the Scene properties moving (5 times a second)."""
    import time
    now = time.monotonic()
    if now - _last_redraw[0] < 0.2:
        return
    _last_redraw[0] = now
    for win in getattr(bpy.context.window_manager, "windows", ()):
        for area in win.screen.areas:
            if area.type == "PROPERTIES":
                area.tag_redraw()


@bpy.app.handlers.persistent
def on_frame(scene, depsgraph=None):
    """Before a frame is evaluated (playback, scrubbing, rendering): Scene
    Time follows the frame exactly."""
    try:
        cfg = settings(scene)
    except AttributeError:
        return
    if len(cfg.vars) and cfg.time_source == "SCENE":
        try:
            write_scene(scene, tag=False)
        except Exception as ex:  # noqa: BLE001
            print("TimeDrivers: %r" % ex)


def reset():
    _holds.clear()
    _last.clear()
    _ui_done.clear()


def fix_copies():
    """A scene copied with Scene > New > Full Copy shares its carrier and
    its id with the original. Give the copy its own; drivers on the copy's
    own objects follow."""
    seen_car, seen_uid = {}, set()
    for sc in sorted(bpy.data.scenes, key=lambda s: s.name):
        if sc.library is not None:
            continue
        cfg = settings(sc)
        if cfg.uid in seen_uid or not cfg.uid:
            old = cfg.uid
            cfg.uid = new_uid()
            from . import bridge
            bridge.rekey_scene(sc, old, cfg.uid)
        seen_uid.add(cfg.uid)
        car = cfg.carrier
        if car is None:
            continue
        if car.as_pointer() in seen_car:
            cfg.carrier = None
            new = carrier(sc, create=True)
            mine = []
            for ob in sc.objects:
                if len(ob.users_scene) == 1:
                    mine.append(ob)
                    if ob.data is not None:
                        mine.append(ob.data)
                    for slot in ob.material_slots:
                        if slot.material is not None:
                            mine.append(slot.material)
                            if slot.material.node_tree is not None:
                                mine.append(slot.material.node_tree)
                    sk = getattr(ob.data, "shape_keys", None)
                    if sk is not None:
                        mine.append(sk)
            for v in cfg.vars:
                retarget(car, v.name, new, v.name,
                         only={i.as_pointer() for i in mine})
            write_scene(sc)
        else:
            seen_car[car.as_pointer()] = sc


# ---- variables -------------------------------------------------------------

QUIET = [0]            # > 0: property updates do nothing (set by code)


class quiet:
    def __enter__(self):
        QUIET[0] += 1

    def __exit__(self, *exc):
        QUIET[0] -= 1


def default_name(field, output):
    if output == "ANGLE":
        return clock.HAND_NAMES.get(field, clock.LABELS[field] + " Angle")
    return clock.LABELS[field]


def unique_name(cfg, base, skip=None):
    base = (base or "Time").strip() or "Time"
    taken = {v.name for v in cfg.vars if skip is None or v != skip}
    name, n = base, 1
    while name in taken:
        n += 1
        name = "%s %d" % (base, n)
    return name


def make_var(cfg, field, output="NUMBER", name="", in_blendjoy=False):
    """A new variable, named after what it shows (unique in the scene).
    Makes no BlendJoy mapping: set `in_blendjoy` afterwards for that, or
    pass it here to only mark it (the mapping is linked by the caller)."""
    with quiet():
        if not cfg.uid:
            cfg.uid = new_uid()
        v = cfg.vars.add()
        v.uid = new_uid()
        v.field = field
        v.output = output
        v.prev_field, v.prev_output = field, output
        v.name = unique_name(cfg, name or default_name(field, output), v)
        v.prev_name = v.name
        v.in_blendjoy = in_blendjoy
        cfg.active = len(cfg.vars) - 1
    return v


def quiet_set_name(scene, var, name):
    cfg = settings(scene)
    old = var.name
    with quiet():
        var.name = unique_name(cfg, name, var)
        var.prev_name = var.name
    rename_prop(scene, old, var.name)
