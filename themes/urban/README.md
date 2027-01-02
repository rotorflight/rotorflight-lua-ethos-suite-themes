# Urban

Urban shows the model, the battery and five readings on one screen. Tap the battery in full screen to see the cell voltage and the capacity. After landing, compare the latest readings with the lowest and highest values of the flight.

Not continuously tested by the Rotorflight team.

No release of the suite has what this theme needs yet.

| Before the flight | In flight | After the flight |
| --- | --- | --- |
| ![Before the flight](screenshots/preflight.png) | ![In flight](screenshots/inflight.png) | ![After the flight](screenshots/postflight.png) |

## What it shows

| Screen | Readings |
| --- | --- |
| Before the flight | At the top the clock, a bar for the link quality and the transmitter's battery. At the left the model picture, flights, total time, governor, throttle, what blocks arming or else the arm state, and the three profiles. In the middle the battery with cells, level and used capacity, at the right five readings of your choice. At the foot the model name, the arm state and the ESC's status. |
| In flight | The same. |
| After the flight | Cell voltage, headspeed, current, ESC temperature and BEC voltage, each now, at the lowest and at the highest. The lowest headspeed and current are taken under power alone. Below them flight time, used capacity and the lowest battery level, above them model name, flights and total time. |

## Settings

| Setting | Range | Default | What it does |
| --- | --- | --- | --- |
| Colour scheme | Light or dark | Light | Sets the background and text colours. |
| Arm state colours | Green and red or amber and grey | Green and red | Sets the colours for armed and disarmed. |
| Temperature colours | Off, standard or early | Off | Colours ESC and MCU temperatures at two limits. |
| Battery yellow at | 0 to 100% or as in the suite | As in the suite | Shows yellow at or below this level. |
| Battery red at | 0 to 100% or as in the suite | As in the suite | Shows red at or below this level. The red limit cannot exceed the yellow limit. |
| Value rows | 15 readings or nothing | Cell voltage, headspeed, current, ESC temperature, BEC voltage | Selects each of the five rows. |
| Units beside the values | Off or on | Off | Shows the unit beside each reading. |
| Clock | Time only or date and time | Time only | Adds the date to the clock. |

## Good to know

A dash means that nothing was read. If the link is lost while the model is armed, the flight screen stays, with "Link lost" at the foot, or at the top of the battery page if that is open, and without the readings of the flight controller. Model name, flights and total time stay as they were.

In full screen a tap on the battery opens a page with the cell voltage on a scale from 3.0 to 4.2 V, the pack voltage, the lowest cell voltage of the flight, the battery profile and its capacity. The X closes it, and so does the table after a landing. In a smaller window a tap opens Ethos' own menu, as with any other widget.

For the cell voltage, the Latest column of the table shows that of the landing as long as the suite has it, else the present reading.

The link quality is what the suite takes for it. With a receiver firmware too old to send it, that is the signal strength: it stands there in dB, and the bar stays empty.

The flight time after a second flight on one pack is the time of both, as the suite counts it.

The model picture is the one the suite finds for your model. Without one the Rotorflight logo stands there.

## Changes

- **1.0.0** First version for Ethos.
