local suite = ...
local Options = {}

Options.looks = {
  "radio", "dark", "light", "arctic_blue", "midnight_violet", "orange", "red",
  "blue", "pink", "green", "purple", "reef", "royal", "ember", "graphite",
  "glacier", "sunset", "synthwave", "gulf", "voltage", "titanium_ember", "aurora", "desert_night",
}

Options.rings = {
  {key = "rpm_max", default = 3000, min = 500, max = 6000, step = 50, suffix = " rpm"},
  {key = "current_max", default = 150, min = 10, max = 500, step = 5, suffix = " A"},
  {key = "temp_max", default = 100, min = 40, max = 150, step = 5, suffix = " °C"},
}

function Options.read()
  local look = suite.getPreference("look")
  local values = {
    look = "dark",
    voltage = suite.getPreference("voltage") == "pack" and "pack" or "cell",
  }
  for _, name in ipairs(Options.looks) do
    if name == look then values.look = name end
  end
  for _, ring in ipairs(Options.rings) do
    local value = tonumber(suite.getPreference(ring.key)) or ring.default
    value = math.max(ring.min, math.min(ring.max, value))
    values[ring.key] = ring.min + math.floor((value - ring.min) / ring.step + 0.5) * ring.step
  end
  return values
end

return Options
