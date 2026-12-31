local suite = ...
-- The table after a landing, and the flight screen while the link is lost in flight. The suite works the boxes of a
-- layout out once, so the boxes of both stand in it and the table is laid over the others.
local Draw = suite.load("draw.lua")
local parts = suite.load("parts.lua")
local options = suite.load("options.lua")
local state, C = suite.state, parts.colors
local text, number, pair = parts.text, parts.number, parts.pair
local flight = suite.load("flight.lua")

local source = options.byName
local rows = { source.cell_voltage, source.rpm, source.current, source.temp_esc, source.bec_voltage }

local function prepare(w, h)
  local width = w - 12
  local label = width * 31 // 100
  local column = (width - label) // 3
  local row = h * 12 // 100
  local header = h * 9 // 100
  local totals = parts.labels({ "@i18n(widgets.dashboard.flights)@", "@i18n(theme.total_time)@" },
    width // 5, h * 7 // 100, true)
  local heads = parts.labels({ "@i18n(theme.latest)@", "@i18n(widgets.dashboard.min)@", "@i18n(widgets.dashboard.max)@" },
    column - 4, header * 7 // 10)
  local foot = parts.labels({ "@i18n(widgets.dashboard.flight_time)@", "@i18n(theme.mah_used)@", "@i18n(theme.fuel_min)@" },
    width // 3 - 4, h * 55 // 1000, true)
  local names = {}
  for i, info in ipairs(rows) do names[i] = info[2] .. (i == 1 and " (12S)" or "") end
  local view = {
    width = width, label = label, column = column, row = row, header = header,
    flights = totals[1], total = totals[2],
    count = parts.face("88888", width // 5, h * 9 // 100),
    duration = parts.face("888:88 h", width // 4, h * 9 // 100),
    latest = heads[1], minimum = heads[2], maximum = heads[3],
    time = foot[1], used = foot[2], fuel = foot[3],
    summary = parts.face("88888 mAh", width // 3, h * 6 // 100),
    rows = {},
  }
  for i, name in ipairs(parts.labels(names, label - 4, row - 3)) do
    view.rows[i] = { label = name, figure = parts.face(rows[i][3], column - 4, row - 3) }
  end
  return view
end

local function update(view)
  flight.close()
  -- Not the name of the radio's model: the figures are those of one helicopter.
  local name = state.craftName or "-"
  if view.name ~= name then
    view.name = name
    view.model = parts.label(name, view.width * 54 // 100, view.header)
  end
  local status, color = parts.connection()
  if status ~= view.status then
    view.status = status
    view.connection = parts.label(status, view.label - 4, view.header * 7 // 10)
  end
  view.color = color
  local landing = suite.getLanding()
  -- A landing just behind a link that came back has no count of its own.
  local cells = landing and landing.cells or state.batteryCellCount
  if view.cells ~= cells or not view.fitted then
    view.cells, view.fitted = cells, true
    local first = view.rows[1].label
    first.text = Draw.fit(rows[1][2] .. (cells and string.format(" (%.0fS)", cells) or ""), view.label - 4, { first.font })
  end
  for i, info in ipairs(rows) do
    local field = view.rows[i]
    local value = suite.getSensor(info[1])
    -- Without a link, and with a pack of another count plugged in since, the cell voltage is that of the landing.
    if i == 1 and landing and landing.voltage and landing.cells and landing.cells > 0
      and (not value or state.batteryCellCount ~= landing.cells) then
      value = landing.voltage / landing.cells
    end
    local stats = suite.getSensorStats(info[1])
    field.now = number(value, info[4])
    field.low = number(stats and stats.min, info[4])
    field.high = number(stats and stats.max, info[4])
    field.color = parts.temperature(info[1], value)
  end
  local seconds = math.floor(state.mcuId and state.lastFlightSeconds or 0)
  view.timeValue = "-"
  if seconds > 0 then view.timeValue = string.format("%d:%02d", seconds // 60, seconds % 60) end
  -- That of the flight first: the reading is that of the next pack as soon as one is plugged in.
  local stats = suite.getSensorStats("consumption")
  local used = stats and stats.max or suite.getSensor("consumption")
  view.usedValue = number(used, "%.0f", " mAh")
  local fuel = suite.getSensorStats("fuel")
  view.fuelValue = number(fuel and fuel.min, "%.0f", "%")
end

local ground, current = parts.screen(prepare, update)
local clear = ground.paint

local function paint(x, y, w, h)
  if not flight.landed() then return end
  clear(x, y, w, h)
  local view = current()
  if not view then return end
  x = x + 6
  local width, column, row = view.width, view.column, view.row
  local middle = y + h * 9 // 100
  text(view.model, x, middle)
  pair(x + width * 65 // 100, middle, view.flights, view.count, parts.flights())
  pair(x + width * 87 // 100, middle, view.total, view.duration, parts.total())
  local first = x + view.label + column // 2
  middle = y + h * 23 // 100
  text(view.connection, x, middle, nil, view.color)
  text(view.latest, first, middle, nil, C.label, CENTERED)
  text(view.minimum, first + column, middle, nil, C.label, CENTERED)
  text(view.maximum, first + 2 * column, middle, nil, C.label, CENTERED)
  local top = y + h * 28 // 100
  for _, field in ipairs(view.rows) do
    parts.line(x, top, width)
    middle = top + row // 2
    text(field.label, x, middle, nil, C.label)
    text(field.figure, first, middle, field.now, field.color, CENTERED)
    text(field.figure, first + column, middle, field.low, C.text, CENTERED)
    text(field.figure, first + 2 * column, middle, field.high, C.text, CENTERED)
    top = top + row
  end
  parts.line(x, top, width)
  middle = (top + y + h) // 2
  pair(x + width // 6, middle, view.time, view.summary, view.timeValue)
  pair(x + width // 2, middle, view.used, view.summary, view.usedValue)
  pair(x + width * 5 // 6, middle, view.fuel, view.summary, view.fuelValue)
end

ground.paint = paint
local boxes = {}
for i, box in ipairs(flight.boxes) do boxes[i] = box end
boxes[#boxes + 1] = ground

return { boxes = boxes, tap = flight.tap, touch = flight.touch }
