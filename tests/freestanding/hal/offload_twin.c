// The C side of a blocking extern called in a task: each function
// takes the argument types of one row of the offload's matrix, in the
// target's own C convention, and answers a value that depends on every
// argument, so a word that reached it in the wrong place or the wrong half
// shows in the result. Compiled by the row's clang, so what it reads is what
// C reads of those types: an `int64_t` in the register pair or stack slot the
// target's convention gives it, a `double` in the soft-float convention.
//
// Nothing here does arithmetic C would answer with a library routine: a
// double is moved as its bits, and a 64-bit value is added and shifted
// (SL-1464).

typedef signed char i8;
typedef unsigned char u8;
typedef short i16;
typedef unsigned short u16;
typedef int i32;
typedef unsigned u32;
typedef long long i64;
typedef unsigned long long u64;

static u64 bits_of(double d) {
    union { double d; u64 b; } u;
    u.d = d;
    return u.b;
}

static double double_of(u64 b) {
    union { double d; u64 b; } u;
    u.b = b;
    return u.d;
}

i8 fs_twin_i8(i8 a) { return (i8)(a + 1); }
u8 fs_twin_u8(u8 a) { return (u8)(a + 1); }
i16 fs_twin_i16(i16 a) { return (i16)(a - 3); }
u16 fs_twin_u16(u16 a) { return (u16)(a + 3); }
i32 fs_twin_i32(i32 a) { return a ^ 0x55AA55AA; }
u32 fs_twin_u32(u32 a) { return a ^ 0xAA55AA55u; }
long fs_twin_word(long a) { return a + 7; }
unsigned long fs_twin_unsigned_word(unsigned long a) { return a + 9; }
i64 fs_twin_i64(i64 a) { return a + 0x0102030405060708LL; }
u64 fs_twin_u64(u64 a) { return a ^ 0xF0E0D0C0B0A09080ULL; }
double fs_twin_float(double a) { return double_of(bits_of(a) + 1); }
void *fs_twin_pointer(void *a) { return (char *)a + 8; }

// Narrow, wide and floating-point values mixed, so a 64-bit value follows a
// byte and a half (the register pair or the stack slot it needs is not where
// the word count alone puts it).
i64 fs_twin_mixed_i64(i8 a, i64 b, i16 c, double d, u64 e, i32 f) {
    return (i64)((u64)b + e + bits_of(d) + (u64)(i64)a + (u64)(i64)c + (u64)(i64)f);
}

double fs_twin_mixed_float(u8 a, u64 b, double c, i32 d, i64 e, void *f) {
    return double_of(b ^ bits_of(c) ^ (u64)e ^ (u64)a ^ (u64)(i64)d ^ (u64)(unsigned long)f);
}

// Stores through its pointer what a void extern must show: the halves of a
// 64-bit argument and a double's bits, which reach a word at a time.
void fs_twin_void(i64 a, double b, i32 *out) {
    out[0] = (i32)a;
    out[1] = (i32)(a >> 32);
    u64 bits = bits_of(b);
    out[2] = (i32)bits;
    out[3] = (i32)(bits >> 32);
}

// A call with no result, whose one word is kept where a compiler would not
// drop the call.
static volatile long noted;
void fs_twin_note(long a) { noted = a; }

// Three 64-bit values, the most that Xtensa's call0 convention passes in
// registers: its clang cannot compile a call of more words (reported with
// the case).
i64 fs_twin_many(i64 a, i64 b, i64 c) {
    return (i64)((u64)a + ((u64)b << 1) + ((u64)c << 2));
}
