-- The settings with their defaults and limits, shared by the screens and the settings page.
local suite = ...
return {
  -- What is stored can be from another version of the theme, so the limits are kept here as well.
  headspeed = function() return math.min(math.max(tonumber(suite.getPreference("headspeed")) or 2000, 500), 4000) end,
}
