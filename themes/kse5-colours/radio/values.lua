local suite = ...
local state = suite.state
local format = string.format

local governor = {
  [0] = "@i18n(widgets.governor.OFF)@",
  "@i18n(widgets.governor.IDLE)@",
  "@i18n(widgets.governor.SPOOLUP)@",
  "@i18n(widgets.governor.RECOVERY)@",
  "@i18n(widgets.governor.ACTIVE)@",
  "@i18n(widgets.governor.THROFF)@",
  "@i18n(app.modules.settings.governor_state_lost_hs):upper()@",
  "@i18n(app.modules.settings.governor_state_autorot):upper()@",
  "@i18n(app.modules.settings.governor_state_bailout):upper()@",
  "@i18n(app.modules.settings.governor_state_bypass):upper()@",
  [100] = "@i18n(theme.disabled)@",
  [101] = "@i18n(widgets.governor.DISARMED)@",
}

local function read(name)
  return tonumber((suite.getSensor(name)))
end

local function extremes(name)
  local stats = suite.getSensorStats(name)
  if stats then return stats.min, stats.max end
end

local function clock(seconds)
  seconds = math.floor(seconds + 0.5)
  if seconds >= 6000 then return format("%d:%02d h", seconds // 3600, seconds // 60 % 60) end
  return format("%02d:%02d", seconds // 60, seconds % 60)
end

local function pack(volts)
  local profile, cells = read("battery_profile"), state.batteryCellCount
  local parts = {}
  if profile then parts[1] = format("P%.0f", profile) end
  if cells and cells > 0 then parts[#parts + 1] = format("%.0fS", cells) end
  if volts then parts[#parts + 1] = format("%.1fV", volts) end
  return table.concat(parts, " ")
end

-- "rssi" is the link quality in per cent. An old ELRS receiver sends the signal strength there, below zero.
local function linkBars(link)
  if not link then return 0 end
  local steps = link < 0 and {-120, -100, -85, -70} or {1, 50, 70, 90}
  local lit = 0
  for i, step in ipairs(steps) do
    if link >= step then lit = i end
  end
  return lit
end

local function header(v, phase, lost)
  v.name = state.craftName ~= "" and state.craftName or model.name() or "--"
  v.time = clock(phase == "postflight" and not lost and state.lastFlightSeconds or state.flightSeconds)
  -- Until the helicopter is known its number of flights is not.
  if state.mcuId then v.flights = format("@i18n(theme.flights)@", format("%.0f", state.flights)) end
  v.link = linkBars(read("rssi"))
  v.disconnected = not state.rfConnected or state.flightMode == "offline"
  if lost then
    v.status = "@i18n(theme.link_lost)@"
    v.warning = true
  elseif v.disconnected then
    v.status = "@i18n(theme.disconnected)@"
  else
    local pid, rate = read("pid_profile"), read("rate_profile")
    if pid and rate then
      pid, rate = format("%.0f", pid), format("%.0f", rate)
      v.status = format("@i18n(theme.profiles)@", pid, rate)
      v.short = "P" .. pid .. " / R" .. rate
    end
  end
end

local function ring(title, value, unit, full, foot, level)
  return {
    title = title, text = value and format("%d", math.floor(value + 0.5)) or "--", unit = unit,
    share = value and full and math.max(0, math.min(1, value / full)) or 0,
    foot = foot or "", level = level,
  }
end

local function battery(fuel, volts, foot, summary)
  local title = summary and "@i18n(theme.min_battery)@" or "@i18n(widgets.dashboard.battery):upper()@"
  local levels = state.fuelLevels
  fuel = fuel and math.floor(fuel + 0.5)
  local level = fuel and (fuel <= levels.critical and 2 or fuel <= levels.low and 1)
  if not fuel and volts then
    local result = ring(title, nil, "V", nil, foot)
    result.text = format("%.1f", volts)
    return result
  end
  return ring(title, fuel, "%", 100, foot, level)
end

local function maximum(value, suffix)
  if value then return format("@i18n(theme.max)@", format("%.0f", value) .. (suffix or "")) end
end

local function minimum(value)
  if value then return format("@i18n(theme.min)@", format("%.0f", value)) end
end

local function instruments(v, settings, summary)
  local fuel, volts, rpm, current, temp, load
  local batteryFoot, rpmFoot, currentFoot, tempFoot
  if summary then
    local high, low
    fuel = extremes("fuel")
    volts, high = extremes("voltage")
    if high then batteryFoot = format("@i18n(theme.max)@", format("%.1fV", high)) end
    low, rpm = extremes("rpm")
    rpmFoot = minimum(low)
    current = select(2, extremes("current"))
    currentFoot = maximum(select(2, extremes("watts")), " W")
    load = select(2, extremes("esc_load"))
    low, temp = extremes("temp_esc")
    tempFoot = minimum(low)
  else
    fuel, volts = read("fuel"), read("voltage")
    batteryFoot = pack(volts)
    rpm, current, temp = read("rpm"), read("current"), read("temp_esc")
    load = read("esc_load")
    -- Arming leaves the previous flight's extremes in place.
    if state.flightMode == "inflight" and state.rfConnected then
      if rpm then rpmFoot = maximum(select(2, extremes("rpm"))) end
      if current then currentFoot = maximum(select(2, extremes("current"))) end
      if temp then tempFoot = maximum(select(2, extremes("temp_esc"))) end
    end
  end

  local fahrenheit = state.units.temperature == "F"
  -- The ring and its warning go by degrees Celsius, whatever the pilot reads.
  local share = temp and (fahrenheit and (temp - 32) / 1.8 or temp) / settings.temp_max
  -- 129.2 degrees Fahrenheit are not quite the 54 degrees Celsius they were made from.
  local level = share and (share > 0.8999999 and 2 or share > 0.6999999 and 1)
  local r = v.rings
  r[1] = battery(fuel, volts, batteryFoot, summary)
  r[2] = ring(summary and "@i18n(theme.max_rpm)@" or "@i18n(theme.head_rpm)@",
    rpm, "@i18n(theme.rpm)@", settings.rpm_max, rpmFoot)
  r[3] = ring(summary and "@i18n(theme.max_current)@" or "@i18n(widgets.dashboard.current):upper()@",
    current, "@i18n(theme.amps)@", settings.current_max, currentFoot)
  if current and load then r[3].share = math.max(0, math.min(1, load / 100)) end
  r[4] = ring(summary and "@i18n(theme.max_esc_temp)@" or "@i18n(widgets.dashboard.esc_temp):upper()@",
    temp, fahrenheit and "°F" or "°C", nil, tempFoot, level)
  r[4].share = share and math.max(0, math.min(1, share)) or 0
end

local function tile(title, text, active)
  return {title = title, text = text or "--", active = active}
end

local function tiles(v, settings, summary)
  local t = v.tiles
  local cell = settings.voltage == "cell"
  local sensor = cell and "cell_voltage" or "voltage"
  local bec, volts, used, title
  if summary then
    local link = extremes("rssi")
    t[1] = tile("@i18n(theme.min_link)@", link and format(link < 0 and "%.0f dB" or "%.0f %%", link))
    bec, volts = extremes("bec_voltage"), extremes(sensor)
    used = select(2, extremes("consumption"))
    title = cell and "@i18n(theme.min_cell)@" or "@i18n(theme.min_pack)@"
  else
    local gov = read("governor")
    if state.armedSeen and not state.armed then gov = 101 end
    t[1] = tile("@i18n(theme.governor)@", governor[gov], gov == 4)
    bec, volts, used = read("bec_voltage"), read(sensor), read("consumption")
    title = cell and "@i18n(theme.cell)@" or "@i18n(theme.pack)@"
  end
  t[2] = tile(summary and "@i18n(theme.min_bec)@" or "@i18n(theme.bec)@", bec and format("%.1f V", bec))
  t[3] = tile(title, volts and format(cell and "%.2f V" or "%.1f V", volts))
  t[4] = tile("@i18n(theme.used)@", used and format("%.0f", used))
end

return function(phase, settings)
  local lost = state.flightMode == "inflight" and not state.rfConnected
  -- When the link comes back in flight, the suite draws the file for after the flight until it has read that the model is armed.
  if state.flightMode == "inflight" and state.rfConnected then phase = "inflight" end
  -- A link lost before the model flew is drawn by the file for before the flight: the extremes are those of the flight before.
  local summary = phase == "postflight"
  local v = {rings = {}, tiles = {}}
  header(v, phase, lost)
  instruments(v, settings, summary)
  tiles(v, settings, summary)
  return v
end
