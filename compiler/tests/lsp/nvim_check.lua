-- Neovim with the lines its README gives and nothing of the user's, driven by
-- nvim_lane.py: `nvim -u NONE --headless -l nvim_check.lua REPO PROGRAM PID`, PID
-- the file the server that runs writes its process id to. Prints one `ok` or
-- `FAILED` line for each thing checked.
local repo, program, pid = arg[1], arg[2], arg[3]
vim.opt.rtp:append(repo .. "/editor/nvim")
vim.cmd("filetype plugin on")
vim.cmd("runtime! ftdetect/*.vim")
local said = {}
vim.notify = function(text) table.insert(said, text) end
vim.lsp.enable("saw")

local function check(what, holds, found)
  print((holds and "ok " or "FAILED ") .. what .. (holds and "" or ": " .. vim.inspect(found)))
end
local function client()
  local c = vim.lsp.get_clients({ bufnr = 0, name = "saw" })[1]
  return c and c.initialized and c
end
local function wait(holds)
  return vim.wait(20000, holds, 5)
end
local function put(pattern)
  vim.fn.cursor(1, 1)
  assert(vim.fn.search(pattern) > 0, pattern)
end
-- Where the cursor stands: the file's name and the text of its line.
local function here()
  return vim.fn.expand("%:t") .. ": " .. vim.trim(vim.api.nvim_get_current_line())
end
local function errors(buffer)
  return vim.diagnostic.get(buffer, { severity = vim.diagnostic.severity.ERROR })
end
local function warnings(buffer)
  return vim.diagnostic.get(buffer, { severity = vim.diagnostic.severity.WARN })
end
local function keys(typed)
  vim.cmd("normal! " .. vim.keycode(typed))
end

-- The highlighting of raw string literals, in a buffer of its own: the group of the
-- character at a line and a column (1-based).
vim.cmd("syntax on")
vim.cmd("enew")
vim.bo.filetype = "saw"
vim.api.nvim_buf_set_lines(0, 0, -1, false, {
  [[let a = #"\d{2}"# + 1]],
  [[let b = ##"a"#b"## + 1]],
  [[let c = "x {#"q"#} y" + 1]],
  [[#file #"a"# + 1]],
  [[let d = #"never]],
  [[let e = 1]],
  [[let f = "a\\d" + 1]],
  [[@export(#"sym"#) func g() {}]],
})
vim.cmd("syntax sync fromstart")
local function group(line, col)
  return vim.fn.synIDattr(vim.fn.synID(line, col, 1), "name")
end
check("a raw literal's text is itself", group(1, 12) == "sawRawString" and group(1, 14) == "sawRawString", { group(1, 12), group(1, 14) })
check("and its close ends it", group(1, 19) ~= "sawRawString", group(1, 19))
check("two marks hold a quote and one mark", group(2, 12) == "sawRawString" and group(2, 20) ~= "sawRawString",
  { group(2, 12), group(2, 20) })
check("a raw literal inside an interpolation", group(3, 15) == "sawRawString", group(3, 15))
check("beside a directive", group(4, 2) == "sawDirective" and group(4, 9) == "sawRawString", { group(4, 2), group(4, 9) })
check("one never closed stops at its line", group(5, 14) == "sawRawString" and group(6, 1) == "sawKeyword",
  { group(5, 14), group(6, 1) })
check("an ordinary string keeps its escapes", group(7, 12) == "sawEscape", group(7, 12))
check("a raw literal in an attribute", group(8, 12) == "sawRawString", group(8, 12))
vim.cmd("bwipeout!")

vim.cmd("edit " .. vim.fn.fnameescape(program .. "/src/main.saw"))
check("a server attaches", wait(client), said)
check("columns are bytes", client().offset_encoding == "utf-8", client().offset_encoding)

put("shapes.area(")
vim.fn.search("area")
keys("<C-]>")
check("CTRL-] goes to the definition", here() == "shapes.saw: public func area(of: Int) -> Int {", here())
keys("<C-t>")
check("CTRL-T comes back", here() == "main.saw: let n = shapes.area(of: 2)", here())
put("names.push(")
vim.fn.search("push")
keys("<C-]>")
check("CTRL-] goes into std", vim.startswith(here(), "vector.saw: public func push("), here())
check("the file in std has the same server", wait(client) and #vim.lsp.get_clients() == 1, #vim.lsp.get_clients())
keys("<C-t>")

put("shapes.area(")
vim.fn.search("area")
vim.lsp.buf.hover()
local shown
wait(function()
  for _, w in ipairs(vim.api.nvim_list_wins()) do
    if vim.api.nvim_win_get_config(w).relative ~= "" then
      shown = table.concat(vim.api.nvim_buf_get_lines(vim.api.nvim_win_get_buf(w), 0, -1, true), "\n")
      return true
    end
  end
end)
check("K shows the signature and the doc comment",
  shown and shown:find("public func area(of: Int) -> Int", 1, true) and shown:find("The area of a square", 1, true), shown)
check("K, gO and CTRL-] are mapped", vim.fn.maparg("K", "n") ~= "" and vim.fn.maparg("gO", "n") ~= ""
  and vim.bo.tagfunc ~= "", { vim.fn.maparg("K", "n"), vim.fn.maparg("gO", "n"), vim.bo.tagfunc })
vim.cmd("fclose!")

local listed
vim.lsp.buf.document_symbol({ on_list = function(list) listed = list.items end })
wait(function() return listed end)
check("the outline lists the functions", listed and #listed == 2 and listed[1].text:find("main") ~= nil, listed)

-- A lint finding is a warning, shown at a save.
vim.cmd("silent write")
local unused = vim.fn.search("func other", "nw")
check("a save shows a lint finding as a warning", wait(function() return #warnings(0) == 1 end)
  and warnings(0)[1].lnum == unused - 1 and warnings(0)[1].code == "unused-private" and warnings(0)[1].source == "sawc",
  vim.diagnostic.get(0))

-- An error on save, on its line, and gone when it is mended.
local line = vim.fn.search("shapes.area(")
local before = vim.api.nvim_get_current_line()
vim.api.nvim_set_current_line((before:gsub("area", "aera")))
vim.cmd("silent write")
wait(function() return #errors(0) > 0 end)
local found = errors(0)[1] or {}
check("a save shows an error on its line", found.lnum == line - 1 and found.source == "sawc", found)
check("and takes the warnings back", wait(function() return #warnings(0) == 0 end), vim.diagnostic.get(0))
vim.api.nvim_set_current_line(before)
vim.cmd("silent write")
check("and takes it back", wait(function() return #errors(0) == 0 end), vim.diagnostic.get(0))
check("and gives the warnings back", wait(function() return #warnings(0) == 1 end), vim.diagnostic.get(0))

-- Unsaved lines above move a jump's target with them.
vim.api.nvim_buf_set_lines(0, 2, 2, false, { "// a line", "// another" })
put("print(n)")
vim.fn.search("n)")
keys("<C-]>")
check("a jump follows lines not saved yet", here() == "main.saw: let n = shapes.area(of: 2)", here())
vim.cmd("silent undo")

-- A line typed and not saved answers, and one half written costs only itself.
vim.fn.cursor(vim.fn.search("print(n)"), 1)
vim.cmd("normal! olet half = shapes.area(of: n)")
vim.fn.search("area", "bc")
keys("<C-]>")
check("a line not saved answers", here() == "shapes.saw: public func area(of: Int) -> Int {", here())
keys("<C-t>")
vim.cmd("normal! olet begun = shapes.area(of:")
put("print(n)")
vim.fn.search("n)")
keys("<C-]>")
check("a file half written answers", here() == "main.saw: let n = shapes.area(of: 2)", here())
vim.wait(500)
check("no error is shown while a line is being written", #errors() == 0, vim.diagnostic.get())
vim.cmd("silent write")
check("a save shows the parser's error alone", wait(function() return #errors(0) == 1 end)
  and #vim.diagnostic.get(0) == 1 and errors(0)[1].lnum == vim.fn.search("begun", "nw") - 1, vim.diagnostic.get(0))
vim.cmd("global/half =\\|begun =/delete")
vim.cmd("silent write")
check("and a save without it takes that back", wait(function() return #errors(0) == 0 end)
  and wait(function() return #warnings(0) == 1 end), vim.diagnostic.get(0))

-- A server that dies is started again, three times, and then left alone. The
-- process is gone with no word to the client, as a crash ends it.
local function kill()
  vim.uv.kill(assert(tonumber(vim.fn.readfile(pid)[1])), "sigkill")
end
for try = 1, 3 do
  local dead = client().id
  kill()
  check("crash " .. try .. ": started again", wait(function()
    local c = client()
    return c and c.id ~= dead
  end), said)
end
put("print(n)")
vim.fn.search("n)")
keys("<C-]>")
check("the new server answers", here() == "main.saw: let n = shapes.area(of: 2)", here())
kill()
local function left()
  return table.concat(said, "\n"):find("left alone", 1, true)
end
wait(left)
vim.wait(500)
check("the fourth crash in a minute is the last", not client() and left(), said)
vim.cmd("lsp enable saw")
check("`:lsp enable saw` starts it again", wait(client), said)
local c = client()
c:stop()
check("asked to stop, it stops", wait(function() return c:is_stopped() and not client() end), said)
vim.wait(300)
check("and is not started again", #vim.lsp.get_clients() == 0, #vim.lsp.get_clients())
