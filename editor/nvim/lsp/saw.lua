-- Saw's language server for Neovim, which reads this file when a config says
-- `vim.lsp.enable("saw")` and this directory's parent is on the runtime path.

-- One server serves every file: it finds each one's project itself, so no root
-- is given, and Neovim starts another server only for another root.

-- The checkout whose compiler runs: the one SAWLANG_ROOT names, else the `sawc`
-- on the PATH.
local root = vim.env.SAWLANG_ROOT
local sawc = root and root ~= "" and root .. "/bin/sawc" or "sawc"

-- What the exit statuses that no other try can change mean.
local final = {
  [2] = "this sawc has no language server: update the sawlang checkout it is from",
  [127] = "its compiler is not built yet: run `sawc --version` once, then `:lsp enable saw`",
}

-- A server that crashes is started again, three times in a minute at most.
-- Neovim runs this file anew each time, so when it crashed is kept in `vim.g`.
local tries = 3
local within = 60

local function say(text, level)
  vim.notify("saw: " .. text, level)
end

local function on_exit(code, signal)
  -- 0 is a server that was asked to stop, and 15 the signal that makes one.
  if signal == 15 or (code == 0 and signal == 0) then
    return
  end
  vim.schedule(function()
    if vim.v.exiting ~= vim.NIL or not vim.lsp.is_enabled("saw") then
      return
    end
    local log = vim.lsp.log.get_filename()
    if final[code] then
      say(final[code], vim.log.levels.ERROR)
      return
    end
    local now = vim.uv.hrtime() / 1e9
    local crashes = vim.tbl_filter(function(at)
      return now - at < within
    end, vim.g.saw_lsp_crashes or {})
    if #crashes >= tries then
      say("the language server keeps stopping and is left alone. What it was doing is in " .. log
        .. "; `:lsp enable saw` starts it again", vim.log.levels.ERROR)
      vim.g.saw_lsp_crashes = nil
      return
    end
    table.insert(crashes, now)
    vim.g.saw_lsp_crashes = crashes
    say("the language server stopped and is started again. What it was doing is in " .. log, vim.log.levels.WARN)
    -- Once the client that ended is gone, this attaches a new one to each buffer.
    vim.defer_fn(function()
      vim.lsp.enable("saw")
    end, 50)
  end)
end

return {
  cmd = { sawc, "lsp" },
  filetypes = { "saw" },
  on_exit = on_exit,
}
