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
  `{interpolation}`, and raw strings (`#"\d+"#`, `##"a"#b"##`), whose text is
  highlighted as it is and which end at the end of their line;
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

**Errors** appear when a file is opened and saved, never while you type or when you
jump. The whole package is checked, so a save shows the errors it causes in other
files; `:lua vim.diagnostic.setqflist()` lists them all.

**Lint findings** are warnings, sent beside the errors at the same times, each with
its category as the code (`unused-import`). Every file of the package shows what
`sawc lint` prints for it, under the project's lint table (the default categories
where it has none), and `@lint(allow=...)` holds. A program with an error shows its
errors and no warning, a file that does not parse included, and the warnings come
back once it is mended. A `deny` in the table is a warning here too. Only the
package's own files have them, never std's or a dependency's. A change to the lint
table takes effect at the next save. A file that belongs to no package shows the
findings of that file alone. The fix-its are not offered yet.

**Text not saved yet** is what the answers are about, in every open file. The first
question after an edit checks the package again, so it takes a moment longer than
the next one: about a tenth of a second in a package the size of Blade, and half a
second or a little more in the compiler's largest. A new file has no answers until it is saved once.

**A half-written file** answers everywhere but where it is broken, and does so when it
was broken as it was opened. In a function, the statement that does not parse is left
out, and the names that depend on it have no answer until it does: what it binds, what
takes the value of a block it is in or one the mending closed, and a call one of whose
lines is left out. A line that is left out keeps its walls: it closes as many blocks
and opens as many as it did, so a block whose head is half typed (`if n. {`, `} els {`)
keeps its names to itself. Where lines are not indented yet and the blocks cannot be
told, the names they bind have no answer after them. A declaration whose first line
does not parse stands as it was before, for an extension or a trait only when its head
says the same, or, when it is new, is left out; its name, an enum's cases, a type's
fields, an extension's members, an `init`'s type and the labels of a call to it have no
answer anywhere. A modifier or a keyword not typed yet (`pub`, `fu`, `enu`) is not a
break of the declaration. On a save the list has the syntax errors, and the other
errors that are not a result of them.

Not held:
- A string over lines whose closing quote is not typed: its lines are taken for code.
- A raw string literal (`#"…"#`) ends on its line, so one not closed yet spoils that
  line alone, and its quotes and backslashes never open a string over lines.
- A quote is looked for on the lines that do not lex only: a string that closes on a line
  of its own declaration, or leaves that declaration whole when its lines are taken out.
- The `error` of a `try` block whose function is lost shows as `Never`.
- A body less indented than its head, and the arms of a `match` whose bodies are not
  indented yet, may bind names in the wrong block.
- A `}` typed too early is told from one that closes nothing by the nearest closer at its
  column.

**Packages** are found as `sawc lint` finds them (LANGUAGE_SPEC.md, "Project
descriptions"): a `saw-project.json` above the file that names its package, else
the `Saw.toml` above it. When one does not read, Neovim shows why, once, and its
files are checked alone until it does. A file that belongs to no project is
checked with the files beside it.

**When you edit one package and ask in another** that uses it, the answer waits for
every package between the two to be checked: up to a few seconds from the
compiler's driver.

**The compiler** is the one that is built: after a `git pull` or an edit to it,
run `sawc --version`, which builds it, and then `:lsp restart saw`. When none is
built yet Neovim says so.

**A server that stops** by a fault of its own is started again, three times in a
minute at most. What it was asked is then the last thing in the file
`:lua =vim.lsp.log.get_filename()` names, which is what a report of it needs.
