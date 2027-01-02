/* The C half of optional_pointer_operations_table.saw: a library's table of operations, declared
 * as C declares it, where a callback or the context may be NULL. */
#include <stdint.h>

typedef intptr_t w;

struct operations {
    w (*start)(w);
    w (*stop)(w);
    void *context;
    w version;
};

w probe_run(struct operations *t, w n) {
    if (t->version != 3) {
        return -9;
    }
    return (t->start ? t->start(n) : 0) * 1000 + (t->stop ? t->stop(n) : 0);
}

w probe_context(struct operations *t) {
    return (w)t->context;
}

static w twice(w n) {
    return 2 * n;
}

static struct operations table = {twice, 0, 0, 3};

struct operations *probe_table(void) {
    return &table;
}
