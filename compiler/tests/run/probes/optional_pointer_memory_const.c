/* The C half of optional_pointer_memory_const.saw: C's own declaration of each place, written from the C side. */
#include <stdint.h>
#include <stddef.h>
typedef intptr_t w;

/* a struct's field */
struct node_1 { int32_t head; void *name; w next; };
w c_read_1(struct node_1 *n) { return n->head == 7 && n->next == 42 ? (w)n->name : -9; }
void c_write_1(struct node_1 *n, w a) { n->head = 7; n->name = (void *)a; n->next = 42; }
/* the same through `&` and `&var` */
struct node_2 { int32_t head; void *name; w next; };
w c_read_2(struct node_2 *n) { return n->head == 7 && n->next == 42 ? (w)n->name : -9; }
void c_write_2(struct node_2 *n, w a) { n->head = 7; n->name = (void *)a; n->next = 42; }
/* the Optional alone, `&` and `&var` */
w c_read_3(void **n) { return (w)*n; }
void c_write_3(void **n, w a) { *n = (void *)a; }
/* a pointer to the Optional (`char **`) */
w c_read_4(void **n) { return (w)*n; }
void c_write_4(void **n, w a) { *n = (void *)a; }
/* an array `[P?; 3]` */
w c_read_5(void **n) { return n[0] || n[2] ? -9 : (w)n[1]; }
void c_write_5(void **n, w a) { n[0] = (void *)64; n[1] = (void *)a; n[2] = 0; }
/* an array that C made, ended by NULL */
static void *list_6[16];
void **c_list_6(w a) { list_6[0] = (void *)64; list_6[1] = (void *)a; list_6[2] = (void *)64; return list_6; }
/* an array field of a struct */
struct row_7 { void *cells[2]; w end; };
w c_read_7(struct row_7 *n) { return n->end == 42 && !n->cells[0] ? (w)n->cells[1] : -9; }
void c_write_7(struct row_7 *n, w a) { n->cells[0] = 0; n->cells[1] = (void *)a; n->end = 42; }
/* a struct inside a struct */
struct outer_8 { struct { uint8_t tag; void *name; } inner; w end; };
w c_read_8(struct outer_8 *n) { return n->end == 42 && n->inner.tag == 3 ? (w)n->inner.name : -9; }
void c_write_8(struct outer_8 *n, w a) { n->inner.tag = 3; n->inner.name = (void *)a; n->end = 42; }
/* a tuple */
struct node_9 { int32_t head; void *name; w next; };
w c_read_9(struct node_9 *n) { return n->head == 7 && n->next == 42 ? (w)n->name : -9; }
void c_write_9(struct node_9 *n, w a) { n->head = 7; n->name = (void *)a; n->next = 42; }
/* a static struct that C writes */
struct node_10 { int32_t head; void *name; w next; };
w c_read_10(struct node_10 *n) { return n->head == 7 && n->next == 42 ? (w)n->name : -9; }
void c_write_10(struct node_10 *n, w a) { n->head = 7; n->name = (void *)a; n->next = 42; }
/* a static array of them */
w c_read_11(void **n) { return n[0] || n[2] ? -9 : (w)n[1]; }
void c_write_11(void **n, w a) { n[0] = (void *)64; n[1] = (void *)a; n[2] = 0; }
/* a payload of an enum */
struct form_12 { int32_t tag; void *p; w n; };
w c_read_12(struct form_12 *n) { return n->tag == 1 && n->n == 42 ? (w)n->p : -9; }
void c_write_12(struct form_12 *n, w a) { n->tag = 1; n->p = (void *)a; n->n = 42; }
/* a generic struct `Cell<P?>` */
struct node_13 { int32_t head; void *name; w next; };
w c_read_13(struct node_13 *n) { return n->head == 7 && n->next == 42 ? (w)n->name : -9; }
void c_write_13(struct node_13 *n, w a) { n->head = 7; n->name = (void *)a; n->next = 42; }
/* a generic's field `T?`, T a pointer */
struct slot_14 { void *item; w next; };
w c_read_14(struct slot_14 *n) { return n->next == 42 ? (w)n->item : -9; }
void c_write_14(struct slot_14 *n, w a) { n->item = (void *)a; n->next = 42; }
/* a `Vector<P?>`'s elements */
w c_read_15(void **n) { return n[0] || n[2] ? -9 : (w)n[1]; }
void c_write_15(void **n, w a) { n[0] = (void *)64; n[1] = (void *)a; n[2] = 0; }
/* a `Box<Node>`'s value */
struct node_16 { int32_t head; void *name; w next; };
w c_read_16(struct node_16 *n) { return n->head == 7 && n->next == 42 ? (w)n->name : -9; }
void c_write_16(struct node_16 *n, w a) { n->head = 7; n->name = (void *)a; n->next = 42; }
/* behind a `FuncPointer` that C calls */
struct node_17 { int32_t head; void *name; w next; };
w c_call_17(w (*f)(struct node_17 *), w a) { struct node_17 n = { 7, (void *)a, 42 }; f(&n); return (w)n.name; }
/* `UnsafeMutableInterior<P?>` */
struct node_18 { int32_t head; void *name; w next; };
w c_read_18(struct node_18 *n) { return n->head == 7 && n->next == 42 ? (w)n->name : -9; }
void c_write_18(struct node_18 *n, w a) { n->head = 7; n->name = (void *)a; n->next = 42; }
/* a static that is the Optional itself */
w c_read_19(void **n) { return (w)*n; }
void c_write_19(void **n, w a) { *n = (void *)a; }
/* an `extern`'s parameter and result */
w c_read_20(void *n) { return (w)n; }
void *c_give_20(w a) { return (void *)a; }
/* nested, `P??`, as a flag and a pointer */
struct two_21 { uint8_t there; void *p; };
w c_read_21(struct two_21 *n) { return n->there == 1 ? (w)n->p : -9; }
void c_write_21(struct two_21 *n, w a) { n->there = 1; n->p = (void *)a; }
