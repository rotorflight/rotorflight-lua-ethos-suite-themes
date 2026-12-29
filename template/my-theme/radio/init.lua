-- The manifest: the name, the contract, the file for each flight phase and the settings page.
return {
  name = "My Theme",
  contract = 1,
  preflight = "ground.lua",
  inflight = "flight.lua",
  postflight = "ground.lua",
  configure = "configure.lua",
}
