# Library packages

`semver`, `sha256`, `toml`, `imgformat`, `lz4` and `regex` are Saw packages built by `sawc`.

Blade depends on `semver`, `sha256`, `toml` and `imgformat` (`make blade`), and the
sawos kernel compiles `imgformat` through `--module-path`. `sha256` holds the
compiler's own implementation (`compiler/driver/src/sha256.saw`). `lz4` is a vendored C
codec behind a safe Saw API and shows Blade's `[native]` inputs (see its
README). Each package's tests run with Blade:

```bash
make blade
cd libs/toml && ../../bin/blade test
```

`tools/blade_lane.py` runs the tests of all six. `regex` finds and
replaces text by POSIX patterns, basic and extended, back-references included: a search of a
pattern with one has a limit of steps (`step_limit`, 4,000,000 by default) and past it is an error,
never "no match" (its README).
