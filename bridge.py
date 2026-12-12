# SPDX-License-Identifier: GPL-3.0-or-later
"""TimeDrivers <-> BlendJoy, through BlendJoy's public API
(`bpy.app.driver_namespace["blendjoy"]`, API_VERSION 2 or later).

TimeDrivers works without BlendJoy. When BlendJoy is running:

* a variable with "Show in BlendJoy" on also appears there as an
  "Add-on Value" mapping, published from BlendJoy's "pre_tick" hook (angles
  in degrees; the mapping's Degrees switch hands drivers radians);
* BlendJoy mappings can pause the clock or move it (a stick that scrubs
  time), read back with `get_output`;
* files from BlendJoy 0.31-0.33 and from the BlendJoy Time add-on are taken
  over.

Each scene has its own id, so every scene's values are kept apart: the
mapping key is "<scene id>/<variable id>"."""

import sys

import bpy

from . import clock, engine

PROVIDER = "timedrivers"
TITLE = "TimeDrivers"
OLD_PROVIDER = "blendjoytime"
_state = {"connected": False}


def _usable(a):
    return (a is not None and getattr(a, "API_VERSION", 0) >= 2
            and hasattr(a, "register_provider"))


def _find_enabled():
    """BlendJoy's API module, found through the enabled add-ons (an
    extension is "bl_ext.<repository>.blendjoy"), or None."""
    try:
        keys = list(bpy.context.preferences.addons.keys())
    except Exception:  # noqa: BLE001
        return None
    for k in sorted(keys, key=lambda k: k.rsplit(".", 1)[-1] != "blendjoy"):
        m = sys.modules.get(k + ".api")
        if _usable(m) and hasattr(m, "create_mapping"):
            return m
    return None


def api():
    """BlendJoy's API, or None while BlendJoy is not enabled.

    BlendJoy puts its API in `bpy.app.driver_namespace`, but Blender empties
    that dictionary whenever a file is loaded (the startup file too), so it
    can be gone while BlendJoy runs. Then it is found through the enabled
    add-ons and put back for every other add-on."""
    a = bpy.app.driver_namespace.get("blendjoy")
    if _usable(a):
        return a
    a = _find_enabled()
    if a is not None:
        try:
            a.publish()
        except Exception:  # noqa: BLE001
            bpy.app.driver_namespace["blendjoy"] = a
    return a


def key(cfg, var):
    return "%s/%s" % (cfg.uid, var.uid)


def has_blendjoy(scene):
    return api() is not None and hasattr(scene, "joydriver")


# ---- reading BlendJoy ------------------------------------------------------

def link_state(scene, cfg):
    """(paused, extra minutes) from the linked BlendJoy mappings."""
    a = api()
    if a is None:
        return False, 0.0
    paused, minutes = False, 0.0
    try:
        if cfg.bj_pause_mapping:
            v = a.get_output(scene.name, cfg.bj_pause_mapping)
            paused = v is not None and v >= 0.5
        if cfg.bj_offset_mapping:
            v = a.get_output(scene.name, cfg.bj_offset_mapping)
            if v is not None:
                minutes = v * cfg.bj_offset_scale
    except Exception:  # noqa: BLE001
        pass
    return paused, minutes


# ---- mappings --------------------------------------------------------------

def find_mapping(scene, var):
    a = api()
    if a is None or not hasattr(scene, "joydriver"):
        return ""
    return a.find_mapping(PROVIDER, key(engine.settings(scene), var),
                          scope=scene.name)


def sync_degrees(scene, var):
    """The mapping's Degrees switch: on for an angle meant for rotations,
    so the degrees published reach drivers as radians."""
    a = api()
    if a is None:
        return
    m = a.get_mapping(PROVIDER, key(engine.settings(scene), var),
                      scope=scene.name)
    want = engine.is_radians(var)
    if m is not None and m.out_degrees != want:
        m.out_degrees = want


def ensure_mapping(scene, var):
    """The BlendJoy mapping of `var` (made if needed). Returns its name,
    "" without BlendJoy."""
    a = api()
    if a is None or not hasattr(scene, "joydriver"):
        return ""
    cfg = engine.settings(scene)
    if not cfg.uid:
        cfg.uid = engine.new_uid()
    name = a.create_mapping(PROVIDER, key(cfg, var), var.name, symbol="t",
                            scope=scene.name)
    sync_degrees(scene, var)
    return name


def remove_mapping(scene, var):
    a = api()
    if a is None or not hasattr(scene, "joydriver"):
        return
    k = key(engine.settings(scene), var)
    a.remove_mapping(PROVIDER, k, scope=scene.name)
    a.set_value(PROVIDER, k, 0.0)
    a.set_text(PROVIDER, k, None)


def rename_mapping(scene, var, old, new):
    """Rename the mapping too, if it still has the variable's old name."""
    a = api()
    if a is None:
        return
    m = a.get_mapping(PROVIDER, key(engine.settings(scene), var),
                      scope=scene.name)
    if m is not None and m.name == old:
        m.name = new


def rekey_scene(scene, old_uid, new_uid):
    """The scene got a new id (it was a copy): its mappings follow."""
    jd = getattr(scene, "joydriver", None)
    if jd is None or not old_uid:
        return
    pre = old_uid + "/"
    for m in jd.mappings:
        if m.ext_provider == PROVIDER and m.ext_key.startswith(pre):
            m.ext_key = new_uid + "/" + m.ext_key[len(pre):]


# ---- publishing ------------------------------------------------------------

def publish(scopes=None):
    """BlendJoy's "pre_tick": every scene's values that BlendJoy shows."""
    a = api()
    if a is None:
        return
    for sc in bpy.data.scenes:
        cfg = getattr(sc, "timedrivers", None)
        if cfg is None or not any(v.in_blendjoy for v in cfg.vars):
            continue
        for v, num, txt in engine.compute(sc):
            if not v.in_blendjoy:
                continue
            k = key(cfg, v)
            a.set_value(PROVIDER, k, num)
            plain = (cfg.time_on and v.display == "VALUE"
                     and v.output == "NUMBER")
            a.set_text(PROVIDER, k, None if plain else txt)


# ---- taking over older files -----------------------------------------------

def _pick(items, i):
    try:
        return items[int(i)]
    except (TypeError, ValueError, IndexError):
        return None


_ENUMS = (("time_source", ("CLOCK", "SCENE")),
          ("time_zone", tuple(z[0] for z in clock.ZONES)),
          ("time_calendar", None),
          ("time_first_day", tuple(d[0] for d in clock.DAYS)),
          ("time_hemisphere", ("NORTH", "SOUTH")),
          ("time_season_mode", ("METEOROLOGICAL", "ASTRONOMICAL")))
_PLAIN = ("time_12h", "time_dst", "time_on", "time_paused", "tscene_year",
          "tscene_month", "tscene_day", "tscene_hour", "tscene_minute",
          "tscene_second")


def _copy_settings(src, cfg):
    from . import calendars
    for attr, items in _ENUMS:
        items = items or tuple(c[0] for c in calendars.CALENDARS)
        if attr in src:
            val = _pick(items, src[attr])
            if val:
                setattr(cfg, attr, val)
    for attr in _PLAIN:
        if attr in src:
            try:
                setattr(cfg, attr, type(getattr(cfg, attr))(src[attr]))
            except (TypeError, ValueError):
                pass


def _copy_display(src, var):
    disp = _pick([d[0] for d in clock.DISPLAYS], src.get("time_display", 0))
    if disp:
        var.display = disp
    if "time_format" in src:
        var.time_format = str(src["time_format"])


def adopt_settings(scene):
    """Settings and variables of the BlendJoy Time add-on (kept in the file
    even when that add-on is gone). Once per scene."""
    cfg = engine.settings(scene)
    if cfg.adopted or scene.library is not None:
        return
    cfg.adopted = True
    src = scene.get("blendjoytime")
    if not src:
        return
    _copy_settings(src, cfg)
    for sv in src.get("vars", ()):
        field = sv.get("time_field", "")
        if field not in clock.LABELS:
            continue
        v = engine.make_var(cfg, field, "NUMBER", in_blendjoy=True)
        _copy_display(sv, v)


def adopt_mappings(scene):
    """BlendJoy mappings that BlendJoy Time or BlendJoy 0.31-0.33 made:
    from now on TimeDrivers feeds them. Returns how many."""
    jd = getattr(scene, "joydriver", None)
    if jd is None or scene.library is not None:
        return 0
    cfg = engine.settings(scene)
    if not cfg.uid:
        cfg.uid = engine.new_uid()
    fields = [f[0] for f in clock.TIME_FIELDS]
    done = 0
    for m in jd.mappings:
        if m.source != "EXTERNAL":
            continue
        legacy = None
        if m.ext_provider == OLD_PROVIDER:
            field = m.ext_key
        elif not m.ext_provider and any(
                k in m for k in ("time_field", "time_display",
                                 "time_format")):
            field = _pick(fields, m.get("time_field", 3))   # 3: Hour
            legacy = m
            if not cfg.adopted_old:
                cfg.adopted_old = True
                _copy_settings(jd, cfg)
        else:
            continue
        if field not in clock.LABELS:
            continue
        taken = {m2.ext_key for m2 in jd.mappings
                 if m2.ext_provider == PROVIDER}
        var = next((v for v in cfg.vars
                    if v.field == field and v.in_blendjoy
                    and v.output == "NUMBER"
                    and key(cfg, v) not in taken), None)
        if var is None:
            var = engine.make_var(cfg, field, "NUMBER", in_blendjoy=True)
            if legacy is not None:
                _copy_display(legacy, var)
        engine.quiet_set_name(scene, var, m.name)
        m.ext_provider, m.ext_key, m.ext_symbol = PROVIDER, key(cfg, var), "t"
        done += 1
    if done:
        print("TimeDrivers: took over %d time mapping(s) in %s"
              % (done, scene.name))
    return done


# ---- connecting ------------------------------------------------------------

def _connect(a):
    _state["connected"] = True
    a.register_provider(PROVIDER, TITLE)
    a.add_hook("pre_tick", publish, owner=PROVIDER)
    a.add_menu("TMD_MT_blendjoy_add", TITLE, "TIME", owner=PROVIDER)
    for sc in bpy.data.scenes:
        try:
            adopt_settings(sc)
            adopt_mappings(sc)
            for v in engine.settings(sc).vars:
                if v.in_blendjoy:
                    sync_degrees(sc, v)
        except Exception as ex:  # noqa: BLE001
            print("TimeDrivers: connecting %s: %r" % (sc.name, ex))


def watch():
    """Every two seconds: has BlendJoy come, gone or restarted? Also gives
    copied scenes their own ids."""
    a = api()
    if a is not None and (not _state["connected"]
                          or not a.has_provider(PROVIDER)):
        _connect(a)
    elif a is None:
        _state["connected"] = False
    for sc in bpy.data.scenes:
        try:
            if sc.library is None and hasattr(sc, "timedrivers"):
                engine.upgrade(sc)
        except Exception as ex:  # noqa: BLE001
            print("TimeDrivers: %r" % ex)
    try:
        engine.fix_copies()
    except Exception as ex:  # noqa: BLE001
        print("TimeDrivers: %r" % ex)
    return 2.0


def on_load():
    _state["connected"] = False          # adopt again for the new file
    for sc in bpy.data.scenes:
        try:
            adopt_settings(sc)
            engine.upgrade(sc)
        except Exception as ex:  # noqa: BLE001
            print("TimeDrivers: %r" % ex)
    watch()


def blendjoy_time_running():
    a = api()
    return a is not None and a.has_provider(OLD_PROVIDER)


def disconnect():
    a = api()
    if a is not None:
        a.unregister_provider(PROVIDER)
    _state["connected"] = False
