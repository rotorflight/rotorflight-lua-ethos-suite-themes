# KSE5 Colours

Keep the battery, headspeed, current and ESC temperature in the same four rings throughout the flight. See peak readings under the rings in flight and review the extremes after landing. Choose one of Kyle Stacy's 22 colour themes or follow the radio's colours.

Not continuously tested by the Rotorflight team.

No release of the suite has what this theme needs yet.

| Before the flight | In flight | After the flight |
| --- | --- | --- |
| ![Before the flight](screenshots/preflight.png) | ![In flight](screenshots/inflight.png) | ![After the flight](screenshots/postflight.png) |

## Credits

**KSE5 is a dashboard by Kyle Stacy: https://github.com/kylestacy2/KSE-Dashboards.** The design is his: the four rings with a line of
figures below each, the tiles with the bar at their side, the picture with the number of flights, and the 22 colour themes with their names.
The code is not: this theme is written anew for the suite's theme contract. It holds none of his files, neither code nor pictures nor sounds.
The colours were measured from his published pictures, and in *Light*, *Red*, *Pink*, *Sunset* and *Gulf* a few were changed so that they can be read.

`logo-white.png` is the Rotorflight logo of the suite with all its letters in white. It stands in for a missing model picture where the logo's blue is hard to read.

### How it differs from the suite's KSE5

The suite's KSE5 follows the radio's colours and switches to a large battery ring, two smaller rings and a row with current and throttle in flight. KSE5 Colours keeps all four rings, adds the peak readings below them and offers a choice of colours. The governor, BEC, voltage and capacity tiles stay in place during flight.

## What it shows

| Screen | Readings |
| --- | --- |
| Before the flight | Battery level, profile, cells and pack voltage, headspeed, current and ESC temperature. The governor tile reads DISARMED once the flight controller reports that state. |
| In flight | The same readings, with the highest headspeed, current and ESC temperature of this flight below the rings. |
| After the flight | Lowest battery level with highest pack voltage, highest and lowest headspeed, highest current and power, highest and lowest ESC temperature. The tiles show the lowest link quality, BEC voltage and selected voltage, and the highest used capacity. |

The used capacity is in mAh. The header shows the model name, flight time, PID and rate profiles, link bars and transmitter battery. Full screens have the model picture and flight count. Low windows put the tiles in one row when there is room. Smaller windows show as many rings as fit, down to a battery reading and bar.

## Settings

| Setting | Range | Default | What it does |
| --- | --- | --- | --- |
| Colour theme | As the radio, Dark, Light, Arctic Blue, Midnight Violet, Orange, Red, Blue, Pink, Green, Purple, Reef, Royal, Ember, Graphite, Glacier, Sunset, Synthwave, Gulf, Voltage, Titanium Ember, Aurora, Desert Night | Dark | As the radio follows the light or dark radio theme. |
| Voltage | Per cell or Whole pack | Per cell | Selects the voltage tile for all three phases. |
| Headspeed | 500 to 6000 rpm in steps of 50 | 3000 rpm | Sets the full ring. |
| Current | 10 to 500 A in steps of 5 | 150 A | Sets the full ring where the suite has no current limit of the ESC on file. With one, the ring is full at that limit. |
| ESC temperature | 40 to 150 °C in steps of 5 | 100 °C | Sets the full ring in Celsius. The display follows the pilot's temperature unit. |

## Good to know

- A missing reading shows dashes and an empty ring. With pack voltage alone the battery ring shows volts and the track stays empty.
- A filled title strip marks a warning. The battery uses the suite's low and critical levels. ESC temperature uses 70 and 90 percent of its ring end.
- LINK LOST stands at the top when the link goes while the model is armed: in flight with the figures of the flight so far, before it with dashes. DISCONNECTED marks a missing link otherwise.
- When the link comes back in flight, the battery level and the number of cells are there again where the helicopter sends them as telemetry. Otherwise they stay away until the model is disarmed, because the suite reads the battery settings only then. Without a battery level the ring shows the pack voltage and gives no warning. Without the number of cells there is no voltage per cell.
- The flight time and the last flight's time go on counting over several flights until the link is gone. That is how the suite counts them.
- Without a link the name, the time and the number of flights stay those of the last helicopter until the next one is connected, as long as a dashboard stays open. Where the suite has no name of a helicopter, the name of the radio's model stands there.

## Changes

- **0.1.0** First version.
