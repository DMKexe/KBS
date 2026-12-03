# Kerala Bus Simulator - God's Own Roads (v4.5)
A game by **dmk.exe("developer")**.

## Install
Copy the APK to the phone and open it. It installs over earlier versions and keeps progress.
`KeralaBusSimulator-browser.html` is the same game for any desktop or mobile browser (without LAN).

## LAN multiplayer
Every driver is asked for a name (letters and numbers, 2 to 14) on first start; tap the name on the home
screen to change it. Connect all phones to one Wi-Fi network, or to one phone's hotspot. One driver taps
**LAN > Make Server** and picks any route or long journey; up to 7 others tap **LAN > Join**. If the server is
not listed, type the address shown on the host's screen. All phones need the same game version.
Some public or guest Wi-Fi networks stop phones talking to each other: use a hotspot there.
Each phone runs its own traffic and passengers; players, weather, time and signals are shared.

## The roads
36 routes and 8 long journeys. At junctions the route turns off while one or two other roads (closed further
on) lead the wrong way. Mountain routes climb through numbered hairpins, widened and walled, to high summits.
Long journeys are saved at every stop you serve: choose Resume on the Long Distance screen to carry on.

## Real places (GPS)
Every stop has an approximate real position and height above sea level (`src/geo.js`, rounded to about a
kilometre, from memory, not surveyed). The roads themselves are scaled down to a few kilometres, but:
- stops are spaced by the real distances between the towns (eased so none are crowded),
- the map's N arrow points the real compass way, and the map shows the real altitude,
- bus-stop boards show the height above sea level; kilometre stones count down the real kilometres left,
- each route card shows a small map of Kerala with the route on it, the real road length and the highest point.

## Bus physics
Rear-axle style turning (the front swings wide, the tail cuts in), a passenger load that slows the bus and
makes it lean, thin air costing engine power at height, descents where the bus runs away unless held by a low
gear and the brakes, brakes that fade when they get hot, grip that drops on grass and wet roads, and
potholes on village, forest, tea and ghat roads. The "Turning angle" slider sets how far the wheel turns.

## Map
Beside the speedometer, and on the dashboard in cockpit view. Tap it to zoom: close, far or whole route.

## Cockpit view
Press the camera button. Drag the screen to look left, right, up, down and behind. The seat button opens
arrows that move the driver's head left/right, up/down and forward/back.

## Phones with 2 to 4 GB of memory
Leave Settings > Display > Graphics on **Auto**: it reads the phone class, draws fewer pixels and less
scenery on weaker phones, and lowers detail further (then 30 frames per second) if driving is still slow.
If it is not smooth enough, choose **Lite** and restart the app. Needs Android 7 or newer.
 


## Build (Python 3 with Pillow and cryptography)
    python3 tools/build.py        # dist/index.html
    python3 tools/apk.py          # dist/KeralaBusSimulator.apk
    python3 tools/verify_apk.py dist/KeralaBusSimulator.apk


## Keyboard (desktop)
Arrows/WASD drive, Enter or O door, H horn, Q/E indicators, X hazard, L lights, C camera,
R reverse, F drive, N neutral, +/- gears, G refuel, Esc pause.
