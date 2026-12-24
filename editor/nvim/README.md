# Saw in Neovim and Vim

Syntax highlighting and filetype settings for `.saw` files, with `Saw.toml` and
`Saw.lock` read as TOML, and the setup of Saw's language server for Neovim.
There is no build step here. The syntax files work in Vim too.

The highlighting follows the lexical layer in `GRAMMAR.md` (section 2):

- the keywords, and the contextual words only in the position where each has a
  meaning (`type` before a name, `const` in a generic list, `any` before a
  trait, the effect slot after a parameter list such as `consumes unsafe sync`,
  `import` and `module` at the head of an item, `private` before a field,
  `lends`, a capture list's `copy`); everywhere else they are identifiers, so
  `let type = 7` is not highlighted as a keyword;
- the primitive types, the prelude's types and traits, and the std types most
  programs import;
- integer literals with `_` separators and width suffixes (`0x8000_0000u32`,
  `2_u8`), floats, closure shorthand parameters (`$0`), and the `#file`,
  `#line` and `#function` directives;
- strings with their escapes (`\{` and `\}` are literal braces) and
  `{interpolation}`;
- `//` comments, with `///` and `//!` doc comments set apart;
- attributes (`@synthesize`, `@export`, `@test(...)`).

## Install

Replace `/path/to/sawlang` with your checkout.

**lazy.nvim**
```lua
{ dir = "/path/to/sawlang/editor/nvim", name = "saw" }
```

**vim-plug**
```vim
Plug '/path/to/sawlang/editor/nvim'
```

**No plugin manager**
```vim
set runtimepath+=/path/to/sawlang/editor/nvim
```

## The language server

It needs Neovim 0.11 or later (0.13 is the one it is tested with) and `sawc` and
`blade` on your `PATH`, which `make install` in the checkout sees to. Then one
line of `init.lua`, after the one that puts this directory on the runtime path,
turns it on:

```lua
vim.lsp.enable("saw")
```

`lsp/saw.lua` holds the rest: Neovim starts `sawc lsp` with the first `.saw` file
and serves every other from the same process. `SAWLANG_ROOT` set in Neovim's
environment names the checkout whose `sawc` it starts instead.

| Key | What it does |
|---|---|
| `CTRL-]` | goes to the definition of the name under the cursor, into std and other packages too; `CTRL-T` comes back |
| `K` | shows its signature or type and its doc comment |
| `gO` | lists the file's declarations |
| `]d`, `[d` | go to the next and the last error |
| `CTRL-W d` | shows the error on the line whole |

Neovim maps these itself. For `gd` as well:

```lua
vim.keymap.set("n", "gd", vim.lsp.buf.definition)
```

Finding a name's uses (`grr`), renaming, completion and quick fixes are not
there yet, and Neovim says so when asked.

**Errors** appear when a file is opened and saved, never while you type. The whole
package is checked, so a save shows the errors it causes in other files; `:lua
vim.diagnostic.setqflist()` lists them all. Lint findings are `sawc lint`'s alone.

**Text not saved yet** has no answers of its own. The lines you have not touched
answer as they were at the last save, wherever they have moved to, and a line you
have edited answers nothing until you save.

**A file with a syntax error** answers from its last text without one, and the
rest of its package is checked with that text.

**Packages** are found as `sawc lint` finds them (LANGUAGE_SPEC.md, "Project
descriptions"): a `saw-project.json` above the file that names its package, else
the `Saw.toml` above it. When one does not read, Neovim shows why, once, and its
files are checked alone until it does. A file that belongs to no project is
checked with the files beside it.

**The compiler** is the one that is built: after a `git pull` or an edit to it,
run `sawc --version`, which builds it, and then `:lsp restart saw`. When none is
built yet Neovim says so.

**A server that stops** by a fault of its own is started again, three times in a
minute at most. What it was asked is then the last thing in the file
`:lua =vim.lsp.log.get_filename()` names, which is what a report of it needs.
