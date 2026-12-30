# A file's extended attributes (SL-1486)

Extends SL:posix-std, section 3. An extended attribute is a name with some bytes that a system keeps beside a file's
contents: a Finder tag, a resource fork, on Linux what a program may do without being root. sawbox's `cp -a`, and `mv`
to another disk, lose them today.

## Ruled (Dec 30)

The owner approved the design with its two recommendations:

1. **The name is `extended_attributes`** (and `extended_attribute`, `set_extended_attribute`, `remove_extended_attribute`).
2. **The loop that copies them all stays in `cp`.** std offers the four operations and no copy.

Since the design was written every runtime function has a group and a default answer (v0.43.0): the four seams are of the
group `file-extras`, `names` with the default `null` and the other three with `-Unsupported`.

## For the owner

A program can list, read, write and remove them, on an open file, an open directory or a path. With that, a copy
of 25 lines kept a file's tag, quarantine mark and resource fork on this Mac, byte for byte (ran). **A Mac's access lists stay
out,** as agreed on the issue: they are no attribute there, and need an interface of their own.

| | Question | Recommendation | To change later |
|---|---|---|---|
| 1 | **How long is the name?** `file.extended_attributes()` or `file.attributes()`? | **`extended_attributes`**, the systems' own term. "Attributes" alone is also what Windows, `chattr` and `lsattr` call a file's flags. | Dear: public names |
| 2 | **Who copies them all: std or `cp`?** What a system refuses must be left out, and somebody decides which refusals count. | **`cp`,** with the loop below. `cp -p`, `cp -a` and `mv` differ in what they keep and in what they say about the rest. | Cheap: std can add a call |

## The API

```saw
extension File {                                              // and the same four on an open `Directory`
    /// Returns the names of this file's extended attributes, in no particular order.
    public func extended_attributes(&self) unsafe -> Result<Vector<SystemText>, SystemError>
    /// Returns the value of the attribute `name`, all of it, or `NotFound` when the file has none of that name.
    public func extended_attribute(&self, name: SystemText) unsafe -> Result<Data, SystemError>
    /// Gives the attribute `name` the value `value`, making it or replacing the whole of what it held.
    public func set_extended_attribute(&self, name: SystemText, value: Data) unsafe -> Result<Void, SystemError>
    /// Removes the attribute `name`, or fails with `NotFound`.
    public func remove_extended_attribute(&self, name: SystemText) unsafe -> Result<Void, SystemError>

    /// The same for what `path` names, a link itself unless `follow_links` is `true`.
    public static func extended_attributes(path: Path, follow_links: Bool) unsafe -> Result<Vector<SystemText>, SystemError>
    // … and `extended_attribute`, `set_extended_attribute` and `remove_extended_attribute`, `follow_links` last
}
```

- **`follow_links` has no default here.** `File.metadata` does not follow and `File.set_mode` does. A copy that read by one
  rule and wrote by the other would put a link's attributes on the file behind it.
- **A name is bytes and a value is `Data`,** which may be empty. A Mac's names are UTF-8, Linux's need not be (ran).
- **A name in a held `Directory` waits:** open the file and ask that. A link there cannot be asked yet.
- **A resource fork can be huge,** and `extended_attribute` reads all of it into memory. A program that will not have that
  opens `photo/..namedfork/rsrc` as a `File`, which macOS allows (ran for the size of one of 200 MB).

This is the copy. It ran on macOS against a prototype of the calls, and on `/usr` it left out `com.apple.rootless`:

```saw
/// Gives `to` the attributes of `from`, and returns those the system would not take.
func copy_attributes(from: &File, to: &File) -> Result<Vector<SystemText>, SystemError> {
    var left_out = Vector<SystemText>()
    let names = try from.extended_attributes() catch {
        if error.kind() != SystemErrorKind.Unsupported { return error }
        return move left_out                     // no attributes here, so none is lost
    }
    for name in names {
        let value = try from.extended_attribute(name)
        match to.set_extended_attribute(name, value) {
            case Ok(_) -> {},
            case Err(e) if may_leave_out(e.kind()) -> { try! left_out.push(name) },   // PermissionDenied, Unsupported
            case Err(e) -> return e
        }
    }
    move left_out
}
```

**The order in a copy:** owner, contents, attributes, mode, times. A file with mode 0444 takes no attribute, even through a
descriptor opened before; writing an access list on Linux changes the mode; writing a resource fork changes the
modification time (all ran). Linux drops `security.capability` when the owner changes (recalled).

## What happens in each case (ran, unless it says otherwise)

| Case | macOS, APFS | Linux, ext4 | Kind |
|---|---|---|---|
| no attribute of that name | `ENOATTR` | `ENODATA` | `NotFound`; its `subject()` is the attribute, where a missing file's is the path |
| a file system without them | `ENOTSUP` (its manual) | `ENOTSUP` to write on tmpfs, whose list is empty | `Unsupported` |
| a file this user may not write | `EACCES`, `EPERM` | `EACCES` | `PermissionDenied` |
| `user.` on a link or a pipe | allowed | `EPERM` | `PermissionDenied` |
| `trusted.`, without root | - | `EPERM` to write; to read, as if it were not there | `PermissionDenied`, `NotFound` |
| `security.capability`, without root | - | read: yes. A real value written: `EPERM` (recalled) | `PermissionDenied` |
| any other prefix, or none | allowed | `ENOTSUP` | `Unsupported` |
| a value of 5,000 bytes | allowed, and 200 MB too | `ENOSPC`: ext4 gives them one block | `StorageFull` |
| a value over 64 KB | allowed | `E2BIG` | `FileTooLarge` |
| no name, one over 127 bytes (Linux 255), or on a Mac one that is not UTF-8 | `EINVAL`, `ENAMETOOLONG` | `ERANGE` | `InvalidArgument` |
| Finder information that is not 32 bytes | `ERANGE` | - | `InvalidArgument` |

- **An attribute that grows between two calls** is read again until it fits, so a value is never cut.
- **A fork that is being written may be missing or mixed for a reader, and two writers at once can leave a mix of both** (seen by the review of Dec 30: 711 of 90,000 reads, 3,749 of 4,000 rounds). A program that shares one needs a lock. A fork with no bytes is no fork.
- **macOS writes over a resource fork and does not replace it:** 3 bytes over 10 leave 10. The seam removes a longer one
  first, so a write that then fails leaves none.
- **`com.apple.provenance`** takes a write without an error and keeps its own value. macOS put it on every file my programs made.

**Access lists, and what a `cp -p` built on this does**

- **Linux** keeps them as `system.posix_acl_access`, and `system.posix_acl_default` for a directory. They are listed and
  copied like any other, users by number.
- **A Mac** does not list them. Its own `cp -p` kept one, and this copy lost it (ran). sawbox should say so in its README.
- **The Mac's `cp -p` also removes what the target had and the source has not** (ran). That is what `remove` is for.

## The seams

Four new names, `__saw_rt_fs_attribute_` and the word below. A NULL `path` asks about the open file `fd`; otherwise `fd` is
-1. The two together are `-Invalid`, and are kept for a name in a held directory. `0/-tag` is ABI.md's convention, and an
attribute that is not there is `-(256 + NotFound)`, to tell it from a file that is not.

| Seam | Asked, and what each answer means | macOS | Linux |
|---|---|---|---|
| `names(fd, path, follow, status_out) -> i8*` | Every name, each ended by a NUL and the last by two; none is two NULs. Released with `release_text`; NULL with a tag | `listxattr`, `XATTR_NOFOLLOW` | `listxattr`, `l…`, `f…` |
| `read(fd, path, name, follow, buffer, count) -> word` | The value's size. Its bytes are in `buffer` only when that is at most `count`; else the caller asks again with more room | `getxattr`, position 0 | `getxattr`, `l…`, `f…` |
| `write(fd, path, name, follow, bytes, count) -> word` | The whole value. 0/-tag | `setxattr`; a longer resource fork is removed first | `setxattr`, … |
| `remove(fd, path, name, follow) -> word` | 0/-tag | `removexattr` | `removexattr`, … |

A runtime without them answers `-Unsupported` to all four. **sawos needs nothing more,** and its lead has only to
confirm that. The seed stays: `sawc` calls none of them (read).

## One unit

- **Touches** `runtime/shim.c`, `runtime/ABI.md`, `compiler/tools/runtime_table.py`,
  `compiler/typecheck/src/runtimeabi.saw`, `std/file.saw`, `std/directory.saw`, the doc comment of `FileTooLarge`, the spec,
  README and the skill's `std.md`.
- **Models:** `run/seams.c` holds the four bodies for both hosts, and `run/addition.saw` the four methods on an open file.
  In the real ones an allocation that fails is `ResourcesExhausted`, where the model panics, and a closed `File` or a path with a NUL is
  `InvalidArgument`. The errors `ENOATTR`, `ENODATA`, `ERANGE` and `E2BIG` are read in these seams alone: the shared table stays.
- **Order:** the seams with their probe, then `File`, then `Directory`.

| Test | Red when |
|---|---|
| Write, list, read and remove by descriptor, path and directory; an empty value; a name that is not UTF-8 (Linux) | one form asks about something else |
| A link and its target with different attributes, `follow_links` both ways (macOS) | the flag is dropped or turned round |
| A value longer than the first buffer; 300 names; a value another thread makes longer and shorter in a loop, read whole each time, all of one letter | a value is cut, or two are mixed |
| A resource fork replaced by a shorter one | the old one's end is left (seen) |
| Each refusal in the table that needs no root, on both hosts, with its kind and `subject()` | a refusal is `Unknown` |

## Evidence and what is UNVERIFIED

In `run/`: `attributes.c` asks both systems (`.out` for each), `drive.c` asks the prototype's seams on both, and `copy.saw`
with `copy_mac.sh` is the copy beside `cp -p`. macOS 27.3 on APFS; Linux 6.1 on ext4 and tmpfs.

- The Saw side on Linux, all of sawos, and other file systems: a FAT or network disk on a Mac, xfs, btrfs.
- Anything as root, so writing a real capability, and `trusted.`.
- Reading a large resource fork part by part through `..namedfork/rsrc`: I opened one and asked its size.
- What GNU's `cp` does with attributes it may not write, which sawbox may want to match.
