-- Before the flight and after it: two pages, turned by a swipe, and a tap that changes the voltage shown.
local suite = ...
local parts = suite.load("parts.lua")
local state = suite.state
local page, cell = 1, false

local function clock(seconds)
  seconds = math.floor(seconds or 0)
  return string.format("%d:%02d", seconds // 60, seconds % 60)
end

-- A link that went while the model was armed is no landing, so it says so on both pages.
local function status()
  if state.flightMode == "inflight" and not state.rfConnected then
    return "@i18n(theme.link_lost)@", lcd.RGB(220, 40, 40)
  end
  if not state.rfConnected then return "@i18n(theme.no_link)@" end
  if not state.armedSeen then return "@i18n(theme.arm_unknown)@" end
  return state.armed and "@i18n(widgets.governor.ARMED)@" or "@i18n(widgets.governor.DISARMED)@"
end

local function overview(x, y, w, h, colors)
  -- The logo where there is room for it beside the name.
  local logo = w >= 700 and suite.image(suite.logo(state.scheme))
  if logo then lcd.drawBitmap(x + w - logo:width() - 12, y + 12, logo) end
  local name = cell and "cell_voltage" or "voltage"
  local label = cell and "@i18n(theme.cell)@" or "@i18n(widgets.dashboard.voltage)@"
  -- In the middle, and below the status in a small window.
  local top = y + math.max(h // 2 - 56, 66)
  parts.text(x + 12, top, FONT_S, colors.quiet, label)
  parts.text(x + 12, top + 20, FONT_XL, colors.text, parts.reading(name, cell and "%.2f" or "%.1f"))
  if state.batteryCapacity then
    parts.text(x + w - 12, top + 26, FONT_L, colors.quiet, string.format("%.0f mAh", state.batteryCapacity), RIGHT)
  end
  local bar = h < 250 and 40 or 60
  parts.fuelBar(x + 12, y + h - 12 - bar, w - 24, bar, colors)
end

-- The last flight, or the one that goes on while the link is lost.
local function flight(x, y, w, h, colors)
  local rpm, current = suite.getSensorStats("rpm"), suite.getSensorStats("current")
  local flying = state.flightMode == "inflight"
  local rows = {
    {"@i18n(widgets.dashboard.flight_time)@", clock(flying and state.flightSeconds or state.lastFlightSeconds)},
    {"@i18n(widgets.dashboard.headspeed)@", rpm and rpm.max and string.format("%.0f rpm", rpm.max) or "--"},
    {"@i18n(widgets.dashboard.current)@", current and current.max and string.format("%.0f A", current.max) or "--"},
  }
  if not flying then
    local landing = suite.getLanding()
    rows[4] = {"@i18n(theme.landed_with)@", landing and landing.voltage and string.format("%.1f V", landing.voltage) or "--"}
    rows[5] = {"@i18n(widgets.dashboard.flights)@", string.format("%.0f", state.flights)}
  end
  local top, step = y + 80, (h - 84) // 5
  local font = step < 26 and FONT_S or FONT_STD
  for i = 1, #rows do
    parts.text(x + 12, top + (i - 1) * step, font, colors.quiet, rows[i][1])
    parts.text(x + w - 12, top + (i - 1) * step, font, colors.text, rows[i][2], RIGHT)
  end
end

local function paint(x, y, w, h)
  local colors = parts.colors()
  lcd.color(colors.ground)
  lcd.drawFilledRectangle(x, y, w, h)
  local word, color = status()
  local title = state.craftName or model.name()
  if page == 2 then title = state.flightMode == "inflight" and "@i18n(theme.this_flight)@" or "@i18n(theme.last_flight)@" end
  parts.text(x + 12, y + 8, FONT_L, colors.text, title)
  parts.text(x + 12, y + 42, FONT_STD, color or colors.quiet, word)
  if page == 1 then overview(x, y, w, h, colors) else flight(x, y, w, h, colors) end
end

return {
  layout = {cols = 1, rows = 1},
  boxes = {{type = "func", col = 1, row = 1, paint = paint}},
  tap = function() cell = not cell end,
  swipe = function(direction) page = direction == "left" and 2 or 1 end,
}
