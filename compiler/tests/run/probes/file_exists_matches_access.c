/* The C half of file_exists_matches_access.saw: the directory of the twelve
 * cases, made as the host's own calls make it, and access(2) itself, which
 * File.exists asked before it asked the runtime's metadata seam. */
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static int touch(const char *path) {
    FILE *f = fopen(path, "w");
    if (!f) return -1;
    fclose(f);
    return 0;
}

/* Makes `root` and what the cases name inside it: 0, or -1. */
long probe_make(const char *root) {
    char path[512];
    char target[512];
    if (mkdir(root, 0755) != 0) return -1;
#define IN(name) (snprintf(path, sizeof path, "%s/%s", root, name), path)
    if (touch(IN("file")) != 0) return -1;
    if (mkdir(IN("dir"), 0755) != 0) return -1;
    snprintf(target, sizeof target, "%s/nothing", root);
    if (symlink(target, IN("dangling")) != 0) return -1;
    snprintf(target, sizeof target, "%s/file", root);
    if (symlink(target, IN("link_to_file")) != 0) return -1;
    snprintf(target, sizeof target, "%s/dir", root);
    if (symlink(target, IN("link_to_dir")) != 0) return -1;
    snprintf(target, sizeof target, "%s/loop_b", root);
    if (symlink(target, IN("loop_a")) != 0) return -1;
    snprintf(target, sizeof target, "%s/loop_a", root);
    if (symlink(target, IN("loop_b")) != 0) return -1;
    if (mkdir(IN("closed"), 0755) != 0) return -1;
    if (touch(IN("closed/inside")) != 0) return -1;
    if (chmod(IN("closed"), 0) != 0) return -1;
    return 0;
}

/* Removes what `probe_make` made. */
void probe_remove(const char *root) {
    char path[512];
    IN("closed");
    chmod(path, 0755);
    unlink(IN("closed/inside"));
    rmdir(IN("closed"));
    unlink(IN("loop_a"));
    unlink(IN("loop_b"));
    unlink(IN("link_to_dir"));
    unlink(IN("link_to_file"));
    unlink(IN("dangling"));
    rmdir(IN("dir"));
    unlink(IN("file"));
    rmdir(root);
}

/* Whether access(path, F_OK) says the path exists. */
long probe_access(const char *path) {
    return access(path, F_OK) == 0;
}

/* Whether the process can be refused a search at all: not the superuser. */
long probe_is_superuser(void) {
    return geteuid() == 0;
}
