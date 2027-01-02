local suite = ...
local M = {}

M.rows = {
  { "cell_voltage", "@i18n(theme.cell_voltage)@", "4.88", "%.2f" },
  { "voltage", "@i18n(widgets.dashboard.voltage)@", "88.88", "%.2f" },
  { "rpm", "@i18n(widgets.dashboard.headspeed)@", "8888", "%.0f" },
  { "current", "@i18n(widgets.dashboard.current)@", "888.8", "%.1f" },
  { "temp_esc", "@i18n(widgets.dashboard.esc_temp)@", "-888", "%.0f" },
  { "temp_mcu", "@i18n(theme.mcu_temp)@", "-888", "%.0f" },
  { "bec_voltage", "@i18n(widgets.dashboard.bec_voltage)@", "88.88", "%.2f" },
  { "watts", "@i18n(theme.watts)@", "88888", "%.0f" },
  { "throttle_percent", "@i18n(widgets.dashboard.throttle)@", "100", "%.0f" },
  { "fuel", "@i18n(widgets.dashboard.battery)@", "100", "%.0f" },
  { "consumption", "@i18n(theme.mah_used)@", "88888", "%.0f" },
  { "altitude", "@i18n(theme.altitude)@", "-8888", "%.0f" },
  { "rssi", "@i18n(theme.link)@", "100", "%.0f" },
  { "esc_load", "@i18n(theme.esc_load)@", "888", "%.0f" },
  { "tailspeed", "@i18n(theme.tail_speed)@", "88888", "%.0f" },
  { "nothing", "@i18n(theme.key_none)@" },
}

M.byName = {}
for _, row in ipairs(M.rows) do M.byName[row[1]] = row end

M.choices = {
  scheme = {
    { "light", "@i18n(theme.scheme_light)@" },
    { "dark", "@i18n(theme.scheme_dark)@" },
  },
  arm_colors = {
    { "signal", "@i18n(theme.arm_signal)@" },
    { "amber", "@i18n(theme.arm_amber)@" },
  },
  temp_colors = {
    { "off", "@i18n(theme.off)@" },
    { "standard", "@i18n(theme.standard)@" },
    { "early", "@i18n(theme.temp_colors_early)@" },
  },
  units = {
    { "off", "@i18n(theme.off)@" },
    { "on", "@i18n(theme.on)@" },
  },
  clock = {
    { "time", "@i18n(theme.clock_time)@" },
    { "date_time", "@i18n(theme.clock_date_time)@" },
  },
}

M.defaults = {
  scheme = "light", arm_colors = "signal", temp_colors = "off",
  units = "off", clock = "time", fuel_low = "suite", fuel_crit = "suite",
  row1 = "cell_voltage", row2 = "rpm", row3 = "current",
  row4 = "temp_esc", row5 = "bec_voltage",
}

for i = 1, 5 do M.choices["row" .. i] = M.rows end

function M.read()
  local values = {}
  for key, default in pairs(M.defaults) do
    local value = suite.getPreference(key)
    values[key] = default
    local choices = M.choices[key]
    if choices then
      for _, choice in ipairs(choices) do
        if choice[1] == value then values[key] = value end
      end
    elseif default == "suite" then
      if type(value) == "number" and value >= 0 and value <= 100 and value % 1 == 0 then
        values[key] = value
      end
    end
  end
  return values
end

function M.levels(values)
  local levels = suite.state.fuelLevels
  local low = values.fuel_low == "suite" and levels.low or values.fuel_low
  local critical = values.fuel_crit == "suite" and levels.critical or values.fuel_crit
  return low, math.min(critical, low)
end

return M
