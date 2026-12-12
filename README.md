# TimeDrivers

The date, time, seasons and moon as driver values, including dial angles
for clock hands. It works on its own. When BlendJoy (0.34 or newer) is
running, it also connects to BlendJoy's public hooks.

Panel: **Properties > Scene > TimeDrivers**.

## Clock hands

**+ > Add Clock Hands** adds Hour Hand, Minute Hand and Second Hand:

| Hand   | Dial                     | Per unit    |
|--------|--------------------------|-------------|
| Hour   | 12 hours a turn (or 24)  | 30° an hour (15° on 24) |
| Minute | 60 a turn                | 6° a minute |
| Second | 60 a turn                | 6° a second |

* **Movement**:
  * **Constant**: the hand glides all the time (the hour hand is at 15° at
    half past twelve).
  * **Instant**: the hand jumps from mark to mark.
  * **Smooth**: the hand travels to each new mark in **Move Time**, with an
    **Easing**: Linear, Ease In, Ease Out, Ease In and Out, **Overshoot**
    (swings past once and comes back), **Spring** (wobbles back and forth
    as it settles; set Overshoot and Wobbles) or **Bounce** (hits the mark
    and bounces off it).
  * **Steps per Unit** (Instant and Smooth): 60 makes the hour hand move
    every minute, and 8 makes a second hand that beats 8 times a second.
  Every position comes from the time alone, so Smooth also works while
  paused, with Scene Time and in renders.
* **Reverse** turns the other way, and **Offset** adds degrees for a hand
  modelled pointing somewhere other than 12.
* **For Rotations** on (the default): drivers get radians, ready for a
  rotation channel. Blender still shows the value in degrees. Off: drivers
  get the plain number of degrees.

Any value can be a dial angle: month, day, day of week, moon phase,
season, frame, and so on (pick **Dial Angle** as the output).

**Frame** counts the frames within the second, from 0 up to the Frame Rate
set in Output Format less 1 (0–23 at 24 fps, 0–29 at 29.97). With Scene
Time it matches the timeline exactly. **Millisecond** counts thousandths of
a second, 0–999.

## Making a driver

1. Select a variable in the TimeDrivers list.
2. Right-click any property, such as a hand's Rotation Y, and choose
   **Paste Time Driver: <name>**. On a rotation or location, only the X, Y
   or Z under the mouse is driven.

Blender's own Copy as New Driver can't copy from TimeDrivers values,
because they live on a Text datablock. **Copy Driver Path** copies the
Python path for a script or a hand-made driver variable (ID type Text).
Renaming a variable updates the drivers
that read it.

## Time

* **Computer Clock**, or **Scene Time**: a date and time for frame 1 that
  moves on with the timeline. Scene Time is set before every frame, so
  renders get the exact time.
* **Offset (Minutes)** can be animated or driven.
* **Pause** holds the time. The checkbox in the header sets every value to 0.
* Time zones, daylight saving, 14 calendars, 12 hour clock, first day of
  the week, hemisphere and season style are under **Zone and Calendar**.
* **Text Object**: any variable can write itself into a text object (the
  number, the full date and time, or a format of your own: `%H:%M`, `%K`
  season, `%L` moon stage, `%Q` frame, `%N` milliseconds, and so on;
  `%H:%M:%S:%Q` is timecode).

## Time zone

**System Time Zone** (on by default) uses this computer's zone, daylight saving included. Turn it off to pick a zone and Daylight Saving yourself. Files saved before this option keep the zone they had.

**World clocks:** every variable has its own **Time Zone** (default: the
scene's) and **Minute Offset**. Give each hour hand a different zone, and
use the Minute Offset for anything else (UTC+05:45 is in the list; a zone
with daylight saving this month: +60). Zones list their abbreviations
(UTC-05:00 EST, CDT, COT).

## Speed and running backwards

In the Time panel, **Speed** sets how fast time runs (1 real time, 60 a
minute every second, 0.5 half speed, 0 stopped) and the **Run Backwards**
button (◀) turns it round. With the Computer Clock, changing either carries
on from the time shown, and **Back to Now** returns to the real time. With
Scene Time, Speed is seconds of time per second of frames, counted from
frame 1. Smooth hands keep their Move Time in real seconds, and running
backwards they ease the way they are going.

## Baking

**Bake Time Drivers** (Time panel) plays the frame range and turns every
driver that reads this scene's TimeDrivers values into keyframes; the
drivers are removed, so the animation no longer needs TimeDrivers. Choose
the range, a key every N frames, Constant / Linear / Bezier, and Only
Needed Keys (leaves out keys on a flat or straight stretch). Hands keep
turning past 12 instead of jumping back. With the Computer Clock the bake
starts at the time shown now and runs one second per second of frames
(times the Speed). Text objects are not baked (Blender cannot keyframe
text). Undo puts the drivers back.

## With BlendJoy

* **Show in BlendJoy** turns a variable into an "Add-on Value" mapping
  (nodes, controller view, logic). Angles arrive in degrees with the
  mapping's Degrees switch set to match **For Rotations**. BlendJoy's Add
  menus get a **TimeDrivers** entry.
* **BlendJoy** sub-panel: **Pause With** pauses the time while a mapping's
  output is 0.5 or more (a button). **Move Time With** shifts the time by
  the mapping's output × **Minutes per Unit** (a stick that scrubs through
  the day).
* Every scene has its own values in BlendJoy too.
* Files from BlendJoy 0.31–0.33 and from the BlendJoy Time add-on are taken
  over by themselves. Disable BlendJoy Time; TimeDrivers replaces it.

Either add-on can be enabled, disabled or updated without the other.

Calendars that need extra Python packages: Chinese (`lunardate`), Indian
National, Bahá'í and French Republican (`convertdate`).
