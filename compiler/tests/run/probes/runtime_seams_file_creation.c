/* The C half of runtime_seams_file_creation.saw: threads that race the seams
 * for a name or for the creation mask, and the twin's own clock and reads. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

long __saw_rt_fs_open(const char *path, long mode, long perm);
long __saw_rt_descriptor_close(long fd);
long __saw_rt_fs_creation_mask(long mask);

static char joined[1024];
static const char *under(const char *dir, const char *name) {
    snprintf(joined, sizeof joined, "%s/%s", dir, name);
    return joined;
}

long probe_make_directory(const char *dir) {
    return mkdir(dir, 0755);
}

long probe_remove_directory(const char *dir) {
    static const char *names[] = {"fresh", "again", "kept", "raced", "masked"};
    for (unsigned k = 0; k < sizeof names / sizeof names[0]; k++) unlink(under(dir, names[k]));
    return rmdir(dir);
}

/* ---- two threads, one name -------------------------------------------- */
static const char *race_path;
static atomic_int race_ready, race_go, race_wins;

static void *racer(void *arg) {
    (void)arg;
    atomic_fetch_add(&race_ready, 1);
    while (!atomic_load(&race_go)) { }
    long fd = __saw_rt_fs_open(race_path, 3, 0644);
    if (fd >= 0) {
        atomic_fetch_add(&race_wins, 1);
        __saw_rt_descriptor_close(fd);
    } else if (fd != -12) {
        atomic_fetch_add(&race_wins, 100);
    }
    return NULL;
}

/* Rounds in which the two threads did not split one win and one -12. */
long probe_race_for_a_name(const char *path, long rounds) {
    long bad = 0;
    race_path = path;
    for (long r = 0; r < rounds; r++) {
        unlink(path);
        atomic_store(&race_ready, 0);
        atomic_store(&race_go, 0);
        atomic_store(&race_wins, 0);
        pthread_t a, b;
        pthread_create(&a, NULL, racer, NULL);
        pthread_create(&b, NULL, racer, NULL);
        while (atomic_load(&race_ready) < 2) { }
        atomic_store(&race_go, 1);
        pthread_join(a, NULL);
        pthread_join(b, NULL);
        if (atomic_load(&race_wins) != 1) bad++;
    }
    unlink(path);
    return bad;
}

/* ---- one thread makes files while another asks for the mask ------------- */
static pthread_t creator;
static atomic_int creator_done;
static long creator_too_many, creator_made, creator_count;
static const char *creator_dir;

static void *make_files(void *arg) {
    (void)arg;
    char name[1100];
    for (long k = 0; k < creator_count; k++) {
        snprintf(name, sizeof name, "%s/m%ld", creator_dir, k % 64);
        int fd = open(name, O_CREAT | O_WRONLY | O_TRUNC, 0666);
        if (fd < 0) continue;
        struct stat st;
        fstat(fd, &st);
        close(fd);
        creator_made++;
        if ((st.st_mode & 0777) & ~0644) creator_too_many++;
        unlink(name);
    }
    atomic_store(&creator_done, 1);
    return NULL;
}

/* The mask is 022 when this starts: a file made with 0666 may then have at
 * most 0644. */
void probe_creator_start(const char *dir, long count) {
    creator_dir = dir;
    creator_count = count;
    creator_too_many = creator_made = 0;
    atomic_store(&creator_done, 0);
    pthread_create(&creator, NULL, make_files, NULL);
}

long probe_creator_done(void) { return atomic_load(&creator_done); }

/* The files with a permission too many, after the thread has ended. */
long probe_creator_join(void) {
    pthread_join(creator, NULL);
    return creator_too_many;
}

/* Two threads ask for the mask 100,000 times each at once: how many answers
 * were not 022, then what the mask is left as. */
static long ask_wrong[2];
static void *asker(void *which) {
    long *wrong = &ask_wrong[(long)which];
    for (int k = 0; k < 100000; k++)
        if (__saw_rt_fs_creation_mask(-1) != 022) ++*wrong;
    return NULL;
}

long probe_ask_at_once(void) {
    pthread_t threads[2];
    ask_wrong[0] = ask_wrong[1] = 0;
    for (long k = 0; k < 2; k++) pthread_create(&threads[k], NULL, asker, (void *)k);
    for (int k = 0; k < 2; k++) pthread_join(threads[k], NULL);
    return ask_wrong[0] + ask_wrong[1];
}

long probe_creator_made(void) { return creator_made; }

/* ---- reads the twin makes ------------------------------------------------ */
long probe_mode_of(const char *path) {
    struct stat st;
    return stat(path, &st) == 0 ? (long)(st.st_mode & 07777) : -1;
}

long probe_size_of(const char *path) {
    struct stat st;
    return stat(path, &st) == 0 ? (long)st.st_size : -1;
}

/* Writes "xy" at the start of the open file, reads 5 bytes from the start and
 * answers whether they are "xyllo". */
long probe_rewrite(long fd) {
    char got[6] = {0};
    if (write((int)fd, "xy", 2) != 2 || lseek((int)fd, 0, SEEK_SET) != 0) return 0;
    return read((int)fd, got, 5) == 5 && memcmp(got, "xyllo", 5) == 0;
}

/* 1 when a read of the open file is refused, as of a file opened to write. */
long probe_read_refused(long fd) {
    char got[1];
    return read((int)fd, got, 1) < 0;
}

long probe_write_hello(const char *path) {
    int fd = open(path, O_CREAT | O_WRONLY | O_TRUNC, 0644);
    if (fd < 0 || write(fd, "hello", 5) != 5) return -1;
    close(fd);
    return 0;
}

long probe_realtime_nanos(void) {
    struct timespec t;
    clock_gettime(CLOCK_REALTIME, &t);
    return (long)t.tv_sec * 1000000000L + t.tv_nsec;
}
