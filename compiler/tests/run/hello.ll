; sawc link manifest
; target arm64-apple-darwin
; speed -O0
; runtime hosted

target triple = "arm64-apple-macosx11.0.0"

@.bytes.0 = private unnamed_addr constant [12 x i8] c"hello, world"
@.bytes.1 = private unnamed_addr constant [9 x i8] c"hello.saw"
@"static std.panic.PANIC_REPORT" = internal global i64 0, align 8
@"static std.panic.PANIC_REPORTING" = internal global i64 0, align 8
@"static std.string.LENGTH_SLOT" = internal global i64 -1
@.bytes.2 = private unnamed_addr constant [9 x i8] c"panic.saw"
@.bytes.3 = private unnamed_addr constant { i64, i64, [6 x i8] } { i64 -1, i64 5, [6 x i8] c"write\00" }, align 16
@.bytes.4 = private unnamed_addr constant { i64, i64, [28 x i8] } { i64 -1, i64 27, [28 x i8] c"failed printing to stdout: \00" }, align 16
@"static std.stringbuilder.MIN_FIXED_CAPACITY" = internal global i64 5
@.bytes.5 = private unnamed_addr constant [17 x i8] c"stringbuilder.saw"
@.bytes.6 = private unnamed_addr constant [68 x i8] c"StringBuilder(bytes:capacity:): capacity is too small to format into"
@.bytes.7 = private unnamed_addr constant { i64, i64, [15 x i8] } { i64 -1, i64 14, [15 x i8] c"allocation of \00" }, align 16
@.bytes.8 = private unnamed_addr constant [9 x i8] c"alloc.saw"
@.bytes.9 = private unnamed_addr constant { i64, i64, [15 x i8] } { i64 -1, i64 14, [15 x i8] c" bytes (align \00" }, align 16
@.bytes.10 = private unnamed_addr constant { i64, i64, [9 x i8] } { i64 -1, i64 8, [9 x i8] c") failed\00" }, align 16
@.bytes.11 = private unnamed_addr constant [15 x i8] c"systemerror.saw"
@.bytes.12 = private unnamed_addr constant { i64, i64, [10 x i8] } { i64 -1, i64 9, [10 x i8] c" failed (\00" }, align 16
@.bytes.13 = private unnamed_addr constant { i64, i64, [3 x i8] } { i64 -1, i64 2, [3 x i8] c" \22\00" }, align 16
@.bytes.14 = private unnamed_addr constant { i64, i64, [2 x i8] } { i64 -1, i64 1, [2 x i8] c"\22\00" }, align 16
@.bytes.15 = private unnamed_addr constant { i64, i64, [2 x i8] } { i64 -1, i64 1, [2 x i8] c")\00" }, align 16
@.bytes.16 = private unnamed_addr constant { i64, i64, [9 x i8] } { i64 -1, i64 8, [9 x i8] c", errno \00" }, align 16
@"static std.string.REFCOUNT_SLOT" = internal global i64 -2
@"static std.string.IMMORTAL" = internal global i64 -1
@"static std.systemerror.TAG_WOULD_BLOCK" = internal global i64 1
@"static std.systemerror.TAG_IN_PROGRESS" = internal global i64 2
@"static std.systemerror.TAG_ALREADY_CONNECTED" = internal global i64 3
@"static std.systemerror.TAG_INTERRUPTED" = internal global i64 4
@"static std.systemerror.TAG_CONNECTION_RESET" = internal global i64 5
@"static std.systemerror.TAG_CONNECTION_REFUSED" = internal global i64 6
@"static std.systemerror.TAG_CONNECTION_ABORTED" = internal global i64 7
@"static std.systemerror.TAG_BROKEN_PIPE" = internal global i64 8
@"static std.systemerror.TAG_NOT_CONNECTED" = internal global i64 9
@"static std.systemerror.TAG_NOT_FOUND" = internal global i64 10
@"static std.systemerror.TAG_PERMISSION_DENIED" = internal global i64 11
@"static std.systemerror.TAG_ALREADY_EXISTS" = internal global i64 12
@"static std.systemerror.TAG_ADDRESS_IN_USE" = internal global i64 13
@"static std.systemerror.TAG_INVALID_ARGUMENT" = internal global i64 14
@"static std.systemerror.TAG_RESOURCES_EXHAUSTED" = internal global i64 15
@"static std.systemerror.TAG_HOST_UNREACHABLE" = internal global i64 17
@"static std.systemerror.TAG_NETWORK_UNREACHABLE" = internal global i64 18
@"static std.systemerror.TAG_TIMED_OUT" = internal global i64 19
@"static std.systemerror.TAG_HOST_DOWN" = internal global i64 20
@"static std.systemerror.TAG_NETWORK_DOWN" = internal global i64 21
@"static std.systemerror.TAG_INVALID_DESCRIPTOR" = internal global i64 22
@"static std.systemerror.TAG_INPUT_OUTPUT_FAILED" = internal global i64 23
@"static std.systemerror.TAG_NOT_EXECUTABLE" = internal global i64 24
@"static std.systemerror.TAG_UNSUPPORTED" = internal global i64 25
@"static std.systemerror.TAG_IS_DIRECTORY" = internal global i64 26
@"static std.systemerror.TAG_NOT_DIRECTORY" = internal global i64 27
@"static std.systemerror.TAG_DIRECTORY_NOT_EMPTY" = internal global i64 28
@"static std.systemerror.TAG_DIFFERENT_FILE_SYSTEM" = internal global i64 29
@"static std.systemerror.TAG_READ_ONLY_FILE_SYSTEM" = internal global i64 30
@"static std.systemerror.TAG_STORAGE_FULL" = internal global i64 31
@"static std.systemerror.TAG_FILE_TOO_LARGE" = internal global i64 32
@.bytes.17 = private unnamed_addr constant { i64, i64, [3 x i8] } { i64 -1, i64 2, [3 x i8] c"\5C0\00" }, align 16
@.bytes.18 = private unnamed_addr constant { i64, i64, [12 x i8] } { i64 -1, i64 11, [12 x i8] c"would block\00" }, align 16
@.bytes.19 = private unnamed_addr constant { i64, i64, [12 x i8] } { i64 -1, i64 11, [12 x i8] c"in progress\00" }, align 16
@.bytes.20 = private unnamed_addr constant { i64, i64, [18 x i8] } { i64 -1, i64 17, [18 x i8] c"already connected\00" }, align 16
@.bytes.21 = private unnamed_addr constant { i64, i64, [12 x i8] } { i64 -1, i64 11, [12 x i8] c"interrupted\00" }, align 16
@.bytes.22 = private unnamed_addr constant { i64, i64, [17 x i8] } { i64 -1, i64 16, [17 x i8] c"connection reset\00" }, align 16
@.bytes.23 = private unnamed_addr constant { i64, i64, [19 x i8] } { i64 -1, i64 18, [19 x i8] c"connection refused\00" }, align 16
@.bytes.24 = private unnamed_addr constant { i64, i64, [19 x i8] } { i64 -1, i64 18, [19 x i8] c"connection aborted\00" }, align 16
@.bytes.25 = private unnamed_addr constant { i64, i64, [12 x i8] } { i64 -1, i64 11, [12 x i8] c"broken pipe\00" }, align 16
@.bytes.26 = private unnamed_addr constant { i64, i64, [14 x i8] } { i64 -1, i64 13, [14 x i8] c"not connected\00" }, align 16
@.bytes.27 = private unnamed_addr constant { i64, i64, [10 x i8] } { i64 -1, i64 9, [10 x i8] c"not found\00" }, align 16
@.bytes.28 = private unnamed_addr constant { i64, i64, [18 x i8] } { i64 -1, i64 17, [18 x i8] c"permission denied\00" }, align 16
@.bytes.29 = private unnamed_addr constant { i64, i64, [15 x i8] } { i64 -1, i64 14, [15 x i8] c"already exists\00" }, align 16
@.bytes.30 = private unnamed_addr constant { i64, i64, [15 x i8] } { i64 -1, i64 14, [15 x i8] c"address in use\00" }, align 16
@.bytes.31 = private unnamed_addr constant { i64, i64, [17 x i8] } { i64 -1, i64 16, [17 x i8] c"invalid argument\00" }, align 16
@.bytes.32 = private unnamed_addr constant { i64, i64, [20 x i8] } { i64 -1, i64 19, [20 x i8] c"resources exhausted\00" }, align 16
@.bytes.33 = private unnamed_addr constant { i64, i64, [12 x i8] } { i64 -1, i64 11, [12 x i8] c"other error\00" }, align 16
@.bytes.34 = private unnamed_addr constant { i64, i64, [17 x i8] } { i64 -1, i64 16, [17 x i8] c"host unreachable\00" }, align 16
@.bytes.35 = private unnamed_addr constant { i64, i64, [20 x i8] } { i64 -1, i64 19, [20 x i8] c"network unreachable\00" }, align 16
@.bytes.36 = private unnamed_addr constant { i64, i64, [10 x i8] } { i64 -1, i64 9, [10 x i8] c"timed out\00" }, align 16
@.bytes.37 = private unnamed_addr constant { i64, i64, [13 x i8] } { i64 -1, i64 12, [13 x i8] c"host is down\00" }, align 16
@.bytes.38 = private unnamed_addr constant { i64, i64, [16 x i8] } { i64 -1, i64 15, [16 x i8] c"network is down\00" }, align 16
@.bytes.39 = private unnamed_addr constant { i64, i64, [19 x i8] } { i64 -1, i64 18, [19 x i8] c"invalid descriptor\00" }, align 16
@.bytes.40 = private unnamed_addr constant { i64, i64, [20 x i8] } { i64 -1, i64 19, [20 x i8] c"input/output failed\00" }, align 16
@.bytes.41 = private unnamed_addr constant { i64, i64, [23 x i8] } { i64 -1, i64 22, [23 x i8] c"unexpected end of data\00" }, align 16
@.bytes.42 = private unnamed_addr constant { i64, i64, [18 x i8] } { i64 -1, i64 17, [18 x i8] c"not an executable\00" }, align 16
@.bytes.43 = private unnamed_addr constant { i64, i64, [16 x i8] } { i64 -1, i64 15, [16 x i8] c"not valid UTF-8\00" }, align 16
@.bytes.44 = private unnamed_addr constant { i64, i64, [14 x i8] } { i64 -1, i64 13, [14 x i8] c"limit reached\00" }, align 16
@.bytes.45 = private unnamed_addr constant { i64, i64, [14 x i8] } { i64 -1, i64 13, [14 x i8] c"not supported\00" }, align 16
@.bytes.46 = private unnamed_addr constant { i64, i64, [15 x i8] } { i64 -1, i64 14, [15 x i8] c"is a directory\00" }, align 16
@.bytes.47 = private unnamed_addr constant { i64, i64, [16 x i8] } { i64 -1, i64 15, [16 x i8] c"not a directory\00" }, align 16
@.bytes.48 = private unnamed_addr constant { i64, i64, [20 x i8] } { i64 -1, i64 19, [20 x i8] c"directory not empty\00" }, align 16
@.bytes.49 = private unnamed_addr constant { i64, i64, [22 x i8] } { i64 -1, i64 21, [22 x i8] c"different file system\00" }, align 16
@.bytes.50 = private unnamed_addr constant { i64, i64, [22 x i8] } { i64 -1, i64 21, [22 x i8] c"read-only file system\00" }, align 16
@.bytes.51 = private unnamed_addr constant { i64, i64, [14 x i8] } { i64 -1, i64 13, [14 x i8] c"no space left\00" }, align 16
@.bytes.52 = private unnamed_addr constant { i64, i64, [15 x i8] } { i64 -1, i64 14, [15 x i8] c"file too large\00" }, align 16
@"static std.stringbuilder.MINUS_SIGN" = internal global i64 45
@"static std.stringbuilder.ASCII_ZERO" = internal global i64 48
@.bytes.53 = private unnamed_addr constant [10 x i8] c"string.saw"
@.bytes.54 = private unnamed_addr constant [63 x i8] c"String: over-release of a String reference (refcount underflow)"
@"static std.string.HEADER_WORDS" = internal global i64 2
@"static std.string.BLOCK_ALIGN" = internal global i64 16
@"static std.stringbuilder.MARKER_LEN" = internal global i64 3
@"static std.stringbuilder.FIRST_CAPACITY" = internal global i64 16
@.bytes.55 = private unnamed_addr constant [7 x i8] c"mem.saw"
@"static std.stringbuilder.MARKER_BYTE_0" = internal global i64 226
@"static std.stringbuilder.MARKER_BYTE_1" = internal global i64 128
@"static std.stringbuilder.MARKER_BYTE_2" = internal global i64 166
@"static std.stringbuilder.CONTINUATION_FIRST" = internal global i64 128
@"static std.stringbuilder.CONTINUATION_END" = internal global i64 192
@.bytes.56 = private unnamed_addr constant [36 x i8] c"String.byte_at: index out of range: "
@.bytes.57 = private unnamed_addr constant [6 x i8] c" (len "
@.bytes.58 = private unnamed_addr constant [1 x i8] c")"
@.bytes.59 = private unnamed_addr constant [0 x i8] c""
@"static std.stringbuilder.ONE_BYTE_END" = internal global i64 128
@.bytes.60 = private unnamed_addr constant [8 x i8] c"utf8.saw"
@"static std.utf8.LONGEST_SEQUENCE" = internal global i64 4
@"static std.utf8.CONTINUATION_LOW" = internal global i64 128
@"static std.utf8.CONTINUATION_HIGH" = internal global i64 191
@"static std.utf8.ASCII_END" = internal global i64 128
@"static std.utf8.TWO_BYTE_LEAD_LOW" = internal global i64 194
@"static std.utf8.THREE_BYTE_LEAD_LOW" = internal global i64 224
@"static std.utf8.LEAD_END" = internal global i64 245
@"static std.utf8.OVERLONG_THREE_LEAD" = internal global i64 224
@"static std.utf8.FOUR_BYTE_LEAD_LOW" = internal global i64 240
@"static std.utf8.OVERLONG_THREE_LOW" = internal global i64 160
@"static std.utf8.SURROGATE_LEAD" = internal global i64 237
@"static std.utf8.SURROGATE_HIGH" = internal global i64 159
@"static std.utf8.OVERLONG_FOUR_LEAD" = internal global i64 240
@"static std.utf8.OVERLONG_FOUR_LOW" = internal global i64 144
@"static std.utf8.MAX_SCALAR_LEAD" = internal global i64 244
@"static std.utf8.MAX_SCALAR_HIGH" = internal global i64 143
@__saw_bt_table = constant [33 x i8] c"SAWB\01\00@\00\00\00\00\00 \00\00\00 \00\00\00 \00\00\00\01\00\00\00\00\00\00\00\00", section "__TEXT,__sawbt", align 8
@llvm.used = appending global [1 x ptr] [ptr @__saw_bt_table], section "llvm.metadata"
@.bytes.61 = private unnamed_addr constant [13 x i8] c"try! failed: "

declare void @llvm.memcpy.p0.p0.i64(ptr, ptr, i64, i1)
declare void @llvm.lifetime.start.p0(i64 immarg, ptr nocapture)
declare i64 @__saw_rt_write_line(ptr, i64)
declare void @llvm.lifetime.end.p0(i64 immarg, ptr nocapture)
declare void @__saw_rt_panic(ptr, i64)
declare { i64, i1 } @llvm.ssub.with.overflow.i64(i64, i64)
declare i64 @__saw_rt_last_raw_code()
declare { i64, i1 } @llvm.sadd.with.overflow.i64(i64, i64)
declare void @__saw_rt_dealloc(ptr, i64, i64)
declare { i64, i1 } @llvm.smul.with.overflow.i64(i64, i64)
declare ptr @__saw_rt_alloc(i64, i64)
declare void @__saw_rt_main_start()

define internal void @"saw hello.main()"() #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %t0 = alloca [16 x i8], align 8
  br label %bb0
bb0:
  call void @llvm.lifetime.start.p0(i64 16, ptr %t0)
  store ptr @.bytes.0, ptr %t0
  %t1 = getelementptr i8, ptr %t0, i64 8
  store i64 12, ptr %t1
  %t2 = call i64 @__saw_rt_write_line(ptr %t0, i64 1)
  %t3 = icmp ne i64 %t2, 0
  br i1 %t3, label %print.failed.0, label %print.written.1
print.failed.0:
  call void @__saw_fail_print(ptr @.bytes.1, i64 9, i64 5, i64 %t2)
  unreachable
print.written.1:
  call void @llvm.lifetime.end.p0(i64 16, ptr %t0)
  br label %bb1
bb1:
  ret void
}

define internal void @"saw std.panic.panic_sink(message: UnsafePointer<Int8>, length: Int)"(ptr %p1, i64 %p2) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca i8, align 1
  %l5 = alloca ptr, align 8
  %l6 = alloca i64, align 8
  %l7 = alloca i8, align 1
  %l8 = alloca i8, align 1
  %l9 = alloca i8, align 1
  %l10 = alloca i8, align 1
  %l11 = alloca ptr, align 8
  %l12 = alloca [16 x i8], align 8
  %l13 = alloca ptr, align 8
  %l14 = alloca i8, align 1
  %l15 = alloca ptr, align 8
  %l16 = alloca ptr, align 8
  %l17 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = call i8 @"saw default Atomic.load(order: std.atomic.LoadOrder).order args Int"()
  store i8 %t0, ptr %l4
  br label %bb1
bb1:
  store ptr @"static std.panic.PANIC_REPORT", ptr %l5
  %t1 = load ptr, ptr %l5
  %t2 = load i8, ptr %l4
  %t3 = call i64 @"saw Atomic.load(order: std.atomic.LoadOrder) args Int"(ptr %t1, i8 %t2)
  store i64 %t3, ptr %l6
  br label %bb2
bb2:
  %t4 = load i64, ptr %l6
  store i64 %t4, ptr %l3
  %t5 = load i64, ptr %l3
  %t6 = icmp ne i64 %t5, 0
  %t7 = zext i1 %t6 to i8
  store i8 %t7, ptr %l8
  %t8 = load i8, ptr %l8
  %t9 = icmp ne i8 %t8, 0
  br i1 %t9, label %bb5, label %bb6
bb3:
  %t10 = load ptr, ptr %l1
  %t11 = load i64, ptr %l2
  call void @__saw_rt_panic(ptr %t10, i64 %t11)
  unreachable
bb4:
  %t12 = load i8, ptr %l7
  %t13 = icmp ne i8 %t12, 0
  br i1 %t13, label %bb11, label %bb12
bb5:
  %t14 = call i8 @"saw default Atomic.compare_exchange(expected: T, desired: T, success: std.atomic.MemoryOrder, failure: std.atomic.LoadOrder).success args Int"()
  store i8 %t14, ptr %l9
  br label %bb7
bb6:
  store i8 0, ptr %l7
  br label %bb4
bb7:
  %t15 = call i8 @"saw default Atomic.compare_exchange(expected: T, desired: T, success: std.atomic.MemoryOrder, failure: std.atomic.LoadOrder).failure args Int"()
  store i8 %t15, ptr %l10
  br label %bb8
bb8:
  store ptr @"static std.panic.PANIC_REPORTING", ptr %l11
  %t16 = load ptr, ptr %l11
  %t17 = load i8, ptr %l9
  %t18 = load i8, ptr %l10
  call void @"saw Atomic.compare_exchange(expected: T, desired: T, success: std.atomic.MemoryOrder, failure: std.atomic.LoadOrder) args Int"(ptr %l12, ptr %t16, i64 0, i64 1, i8 %t17, i8 %t18)
  br label %bb9
bb9:
  store ptr %l12, ptr %l13
  %t19 = load ptr, ptr %l13
  %t20 = call i8 @"saw Result.is_ok() args Int Int"(ptr %t19)
  store i8 %t20, ptr %l14
  br label %bb10
bb10:
  %t21 = load i8, ptr %l14
  store i8 %t21, ptr %l7
  call void @"saw drop glue Result<Int, Int>"(ptr %l12)
  br label %bb4
bb11:
  %t22 = load i64, ptr %l3
  %t23 = inttoptr i64 %t22 to ptr
  store ptr %t23, ptr %l16
  %t24 = load ptr, ptr %l16
  store ptr %t24, ptr %l17
  %t25 = load ptr, ptr %l17
  store ptr %t25, ptr %l15
  %t26 = load ptr, ptr %l15
  %t27 = load ptr, ptr %l1
  %t28 = load i64, ptr %l2
  call void %t26(ptr %t27, i64 %t28)
  br label %bb13
bb12:
  br label %bb3
bb13:
  %t29 = load ptr, ptr %l1
  call void @__saw_rt_panic(ptr %t29, i64 0)
  unreachable
}

define internal void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr align 8 dereferenceable(8) %ret, ptr %p1) #0 {
entry:
  %l0 = alloca [8 x i8], align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca [8 x i8], align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  store ptr %t0, ptr %l2
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l0, ptr align 8 %l2, i64 8, i1 false)
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 8, i1 false)
  ret void
}

define internal ptr @"saw std.string.string_bytes(text: &String)"(ptr noalias %p1) #0 {
entry:
  %l0 = alloca ptr, align 8
  %l1 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = load ptr, ptr %t0
  store ptr %t1, ptr %l0
  %t2 = load ptr, ptr %l0
  ret ptr %t2
}

define internal i64 @"saw std.string.string_length(text: &String)"(ptr noalias %p1) #0 {
entry:
  %l0 = alloca i64, align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca ptr, align 8
  %l3 = alloca i64, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  store ptr %t0, ptr %l2
  %t1 = load ptr, ptr %l2
  %t2 = call i64 @"saw std.string.String.len()"(ptr %t1)
  store i64 %t2, ptr %l3
  br label %bb1
bb1:
  %t3 = load i64, ptr %l3
  store i64 %t3, ptr %l0
  %t4 = load i64, ptr %l0
  ret i64 %t4
}

define internal i8 @"saw default Atomic.load(order: std.atomic.LoadOrder).order args Int"() #0 {
entry:
  %l0 = alloca i8, align 1
  %l1 = alloca i8, align 1
  br label %bb0
bb0:
  store i8 4, ptr %l1
  %t0 = load i8, ptr %l1
  store i8 %t0, ptr %l0
  %t1 = load i8, ptr %l0
  ret i8 %t1
}

define internal i64 @"saw Atomic.load(order: std.atomic.LoadOrder) args Int"(ptr %p1, i8 %p2) #0 {
entry:
  %l0 = alloca i64, align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca i8, align 1
  %l3 = alloca ptr, align 8
  %l4 = alloca i8, align 1
  %l5 = alloca i64, align 8
  store ptr %p1, ptr %l1
  store i8 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  store ptr %t0, ptr %l3
  %t1 = load i8, ptr %l2
  %t2 = icmp eq i8 %t1, %t1
  store i8 %t1, ptr %l4
  %t3 = load ptr, ptr %l3
  %t4 = load i8, ptr %l4
  %t5 = call i64 @"saw atomic_load(a: &Atomic<T>, order: UInt8) inst Int"(ptr %t3, i8 %t4)
  store i64 %t5, ptr %l5
  br label %bb1
bb1:
  %t6 = load i64, ptr %l5
  store i64 %t6, ptr %l0
  %t7 = load i64, ptr %l0
  ret i64 %t7
}

define internal i8 @"saw default Atomic.compare_exchange(expected: T, desired: T, success: std.atomic.MemoryOrder, failure: std.atomic.LoadOrder).success args Int"() #0 {
entry:
  %l0 = alloca i8, align 1
  %l1 = alloca i8, align 1
  br label %bb0
bb0:
  store i8 4, ptr %l1
  %t0 = load i8, ptr %l1
  store i8 %t0, ptr %l0
  %t1 = load i8, ptr %l0
  ret i8 %t1
}

define internal i8 @"saw default Atomic.compare_exchange(expected: T, desired: T, success: std.atomic.MemoryOrder, failure: std.atomic.LoadOrder).failure args Int"() #0 {
entry:
  %l0 = alloca i8, align 1
  %l1 = alloca i8, align 1
  br label %bb0
bb0:
  store i8 4, ptr %l1
  %t0 = load i8, ptr %l1
  store i8 %t0, ptr %l0
  %t1 = load i8, ptr %l0
  ret i8 %t1
}

define internal void @"saw Atomic.compare_exchange(expected: T, desired: T, success: std.atomic.MemoryOrder, failure: std.atomic.LoadOrder) args Int"(ptr align 8 dereferenceable(16) %ret, ptr %p1, i64 %p2, i64 %p3, i8 %p4, i8 %p5) #0 {
entry:
  %l0 = alloca [16 x i8], align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca i8, align 1
  %l5 = alloca i8, align 1
  %l6 = alloca ptr, align 8
  %l7 = alloca i64, align 8
  %l8 = alloca i64, align 8
  %l9 = alloca i8, align 1
  %l10 = alloca i8, align 1
  %l11 = alloca [16 x i8], align 8
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  store i64 %p3, ptr %l3
  store i8 %p4, ptr %l4
  store i8 %p5, ptr %l5
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  store ptr %t0, ptr %l6
  %t1 = load i64, ptr %l2
  store i64 %t1, ptr %l7
  %t2 = load i64, ptr %l3
  store i64 %t2, ptr %l8
  %t3 = load i8, ptr %l4
  %t4 = icmp eq i8 %t3, %t3
  store i8 %t3, ptr %l9
  %t5 = load i8, ptr %l5
  %t6 = icmp eq i8 %t5, %t5
  store i8 %t5, ptr %l10
  %t7 = load ptr, ptr %l6
  %t8 = load i64, ptr %l7
  %t9 = load i64, ptr %l8
  %t10 = load i8, ptr %l9
  %t11 = load i8, ptr %l10
  call void @"saw atomic_compare_exchange(a: &Atomic<T>, expected: T, desired: T, success: UInt8, failure: UInt8) inst Int"(ptr %l11, ptr %t7, i64 %t8, i64 %t9, i8 %t10, i8 %t11)
  br label %bb1
bb1:
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l0, ptr align 8 %l11, i64 16, i1 false)
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 16, i1 false)
  ret void
}

define internal i8 @"saw Result.is_ok() args Int Int"(ptr noalias %p1) #0 {
entry:
  %l0 = alloca i8, align 1
  %l1 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = load i32, ptr %t0
  %t2 = zext i32 %t1 to i64
  switch i64 %t2, label %bb3 [ i64 0, label %bb2 ]
bb1:
  %t3 = load i8, ptr %l0
  ret i8 %t3
bb2:
  br label %bb4
bb3:
  br label %bb5
bb4:
  store i8 1, ptr %l0
  br label %bb1
bb5:
  store i8 0, ptr %l0
  br label %bb1
}

define internal void @"saw drop glue Result<Int, Int>"(ptr noalias %p1) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = load i32, ptr %t0
  %t2 = zext i32 %t1 to i64
  switch i64 %t2, label %nocase.0 [ i64 0, label %bb2 i64 1, label %bb3 ]
nocase.0:
  unreachable
bb1:
  ret void
bb2:
  br label %bb1
bb3:
  br label %bb1
}

define internal i64 @"saw std.string.String.len()"(ptr noalias %p1) #0 {
entry:
  %l0 = alloca i64, align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca ptr, align 8
  %l3 = alloca ptr, align 8
  %l4 = alloca i64, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = load ptr, ptr %t0
  store ptr %t1, ptr %l3
  %t2 = load ptr, ptr %l3
  store ptr %t2, ptr %l2
  %t3 = load i64, ptr @"static std.string.LENGTH_SLOT"
  store i64 %t3, ptr %l4
  %t4 = load ptr, ptr %l2
  %t5 = load i64, ptr %l4
  %t6 = mul i64 %t5, 8
  %t7 = getelementptr i8, ptr %t4, i64 %t6
  %t8 = load i64, ptr %t7
  store i64 %t8, ptr %l0
  %t9 = load i64, ptr %l0
  ret i64 %t9
}

define internal i64 @"saw atomic_load(a: &Atomic<T>, order: UInt8) inst Int"(ptr %p1, i8 %p2) #0 {
entry:
  %l0 = alloca i64, align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca i8, align 1
  %l3 = alloca ptr, align 8
  %l4 = alloca ptr, align 8
  %l5 = alloca i64, align 8
  store ptr %p1, ptr %l1
  store i8 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  store ptr %t0, ptr %l3
  %t1 = load ptr, ptr %l3
  %t2 = call ptr @"saw UnsafeMutableInterior.ptr() args Int"(ptr %t1)
  store ptr %t2, ptr %l4
  br label %bb1
bb1:
  %t3 = load ptr, ptr %l4
  %t4 = load i8, ptr %l2
  switch i8 %t4, label %atomic.3 [ i8 0, label %atomic.1 i8 1, label %atomic.2 ]
atomic.1:
  %t5 = load atomic i64, ptr %t3 monotonic, align 8
  store i64 %t5, ptr %l5
  br label %atomic_end.0
atomic.2:
  %t6 = load atomic i64, ptr %t3 acquire, align 8
  store i64 %t6, ptr %l5
  br label %atomic_end.0
atomic.3:
  %t7 = load atomic i64, ptr %t3 seq_cst, align 8
  store i64 %t7, ptr %l5
  br label %atomic_end.0
atomic_end.0:
  br label %bb2
bb2:
  %t8 = load i64, ptr %l5
  store i64 %t8, ptr %l0
  %t9 = load i64, ptr %l0
  ret i64 %t9
}

define internal void @"saw atomic_compare_exchange(a: &Atomic<T>, expected: T, desired: T, success: UInt8, failure: UInt8) inst Int"(ptr align 8 dereferenceable(16) %ret, ptr %p1, i64 %p2, i64 %p3, i8 %p4, i8 %p5) #0 {
entry:
  %l0 = alloca [16 x i8], align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca i8, align 1
  %l5 = alloca i8, align 1
  %l6 = alloca ptr, align 8
  %l7 = alloca ptr, align 8
  %l8 = alloca [16 x i8], align 8
  %l9 = alloca i64, align 8
  %l10 = alloca i8, align 1
  %l11 = alloca [16 x i8], align 8
  %l12 = alloca [16 x i8], align 8
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  store i64 %p3, ptr %l3
  store i8 %p4, ptr %l4
  store i8 %p5, ptr %l5
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  store ptr %t0, ptr %l6
  %t1 = load ptr, ptr %l6
  %t2 = call ptr @"saw UnsafeMutableInterior.ptr() args Int"(ptr %t1)
  store ptr %t2, ptr %l7
  br label %bb1
bb1:
  %t3 = load ptr, ptr %l7
  %t4 = load i64, ptr %l2
  %t5 = load i64, ptr %l3
  %t6 = load i8, ptr %l4
  %t7 = load i8, ptr %l5
  switch i8 %t6, label %atomic.5 [ i8 0, label %atomic.1 i8 1, label %atomic.2 i8 2, label %atomic.3 i8 3, label %atomic.4 ]
atomic.1:
  switch i8 %t7, label %atomic.8 [ i8 0, label %atomic.6 i8 1, label %atomic.7 ]
atomic.6:
  %t8 = cmpxchg ptr %t3, i64 %t4, i64 %t5 monotonic monotonic
  %t9 = extractvalue { i64, i1 } %t8, 0
  %t10 = extractvalue { i64, i1 } %t8, 1
  %t11 = zext i1 %t10 to i8
  %t12 = getelementptr i8, ptr %l8, i64 8
  store i64 %t9, ptr %l8
  store i8 %t11, ptr %t12
  br label %atomic_end.0
atomic.7:
  %t13 = cmpxchg ptr %t3, i64 %t4, i64 %t5 monotonic acquire
  %t14 = extractvalue { i64, i1 } %t13, 0
  %t15 = extractvalue { i64, i1 } %t13, 1
  %t16 = zext i1 %t15 to i8
  %t17 = getelementptr i8, ptr %l8, i64 8
  store i64 %t14, ptr %l8
  store i8 %t16, ptr %t17
  br label %atomic_end.0
atomic.8:
  %t18 = cmpxchg ptr %t3, i64 %t4, i64 %t5 monotonic seq_cst
  %t19 = extractvalue { i64, i1 } %t18, 0
  %t20 = extractvalue { i64, i1 } %t18, 1
  %t21 = zext i1 %t20 to i8
  %t22 = getelementptr i8, ptr %l8, i64 8
  store i64 %t19, ptr %l8
  store i8 %t21, ptr %t22
  br label %atomic_end.0
atomic.2:
  switch i8 %t7, label %atomic.11 [ i8 0, label %atomic.9 i8 1, label %atomic.10 ]
atomic.9:
  %t23 = cmpxchg ptr %t3, i64 %t4, i64 %t5 acquire monotonic
  %t24 = extractvalue { i64, i1 } %t23, 0
  %t25 = extractvalue { i64, i1 } %t23, 1
  %t26 = zext i1 %t25 to i8
  %t27 = getelementptr i8, ptr %l8, i64 8
  store i64 %t24, ptr %l8
  store i8 %t26, ptr %t27
  br label %atomic_end.0
atomic.10:
  %t28 = cmpxchg ptr %t3, i64 %t4, i64 %t5 acquire acquire
  %t29 = extractvalue { i64, i1 } %t28, 0
  %t30 = extractvalue { i64, i1 } %t28, 1
  %t31 = zext i1 %t30 to i8
  %t32 = getelementptr i8, ptr %l8, i64 8
  store i64 %t29, ptr %l8
  store i8 %t31, ptr %t32
  br label %atomic_end.0
atomic.11:
  %t33 = cmpxchg ptr %t3, i64 %t4, i64 %t5 acquire seq_cst
  %t34 = extractvalue { i64, i1 } %t33, 0
  %t35 = extractvalue { i64, i1 } %t33, 1
  %t36 = zext i1 %t35 to i8
  %t37 = getelementptr i8, ptr %l8, i64 8
  store i64 %t34, ptr %l8
  store i8 %t36, ptr %t37
  br label %atomic_end.0
atomic.3:
  switch i8 %t7, label %atomic.14 [ i8 0, label %atomic.12 i8 1, label %atomic.13 ]
atomic.12:
  %t38 = cmpxchg ptr %t3, i64 %t4, i64 %t5 release monotonic
  %t39 = extractvalue { i64, i1 } %t38, 0
  %t40 = extractvalue { i64, i1 } %t38, 1
  %t41 = zext i1 %t40 to i8
  %t42 = getelementptr i8, ptr %l8, i64 8
  store i64 %t39, ptr %l8
  store i8 %t41, ptr %t42
  br label %atomic_end.0
atomic.13:
  %t43 = cmpxchg ptr %t3, i64 %t4, i64 %t5 release acquire
  %t44 = extractvalue { i64, i1 } %t43, 0
  %t45 = extractvalue { i64, i1 } %t43, 1
  %t46 = zext i1 %t45 to i8
  %t47 = getelementptr i8, ptr %l8, i64 8
  store i64 %t44, ptr %l8
  store i8 %t46, ptr %t47
  br label %atomic_end.0
atomic.14:
  %t48 = cmpxchg ptr %t3, i64 %t4, i64 %t5 release seq_cst
  %t49 = extractvalue { i64, i1 } %t48, 0
  %t50 = extractvalue { i64, i1 } %t48, 1
  %t51 = zext i1 %t50 to i8
  %t52 = getelementptr i8, ptr %l8, i64 8
  store i64 %t49, ptr %l8
  store i8 %t51, ptr %t52
  br label %atomic_end.0
atomic.4:
  switch i8 %t7, label %atomic.17 [ i8 0, label %atomic.15 i8 1, label %atomic.16 ]
atomic.15:
  %t53 = cmpxchg ptr %t3, i64 %t4, i64 %t5 acq_rel monotonic
  %t54 = extractvalue { i64, i1 } %t53, 0
  %t55 = extractvalue { i64, i1 } %t53, 1
  %t56 = zext i1 %t55 to i8
  %t57 = getelementptr i8, ptr %l8, i64 8
  store i64 %t54, ptr %l8
  store i8 %t56, ptr %t57
  br label %atomic_end.0
atomic.16:
  %t58 = cmpxchg ptr %t3, i64 %t4, i64 %t5 acq_rel acquire
  %t59 = extractvalue { i64, i1 } %t58, 0
  %t60 = extractvalue { i64, i1 } %t58, 1
  %t61 = zext i1 %t60 to i8
  %t62 = getelementptr i8, ptr %l8, i64 8
  store i64 %t59, ptr %l8
  store i8 %t61, ptr %t62
  br label %atomic_end.0
atomic.17:
  %t63 = cmpxchg ptr %t3, i64 %t4, i64 %t5 acq_rel seq_cst
  %t64 = extractvalue { i64, i1 } %t63, 0
  %t65 = extractvalue { i64, i1 } %t63, 1
  %t66 = zext i1 %t65 to i8
  %t67 = getelementptr i8, ptr %l8, i64 8
  store i64 %t64, ptr %l8
  store i8 %t66, ptr %t67
  br label %atomic_end.0
atomic.5:
  switch i8 %t7, label %atomic.20 [ i8 0, label %atomic.18 i8 1, label %atomic.19 ]
atomic.18:
  %t68 = cmpxchg ptr %t3, i64 %t4, i64 %t5 seq_cst monotonic
  %t69 = extractvalue { i64, i1 } %t68, 0
  %t70 = extractvalue { i64, i1 } %t68, 1
  %t71 = zext i1 %t70 to i8
  %t72 = getelementptr i8, ptr %l8, i64 8
  store i64 %t69, ptr %l8
  store i8 %t71, ptr %t72
  br label %atomic_end.0
atomic.19:
  %t73 = cmpxchg ptr %t3, i64 %t4, i64 %t5 seq_cst acquire
  %t74 = extractvalue { i64, i1 } %t73, 0
  %t75 = extractvalue { i64, i1 } %t73, 1
  %t76 = zext i1 %t75 to i8
  %t77 = getelementptr i8, ptr %l8, i64 8
  store i64 %t74, ptr %l8
  store i8 %t76, ptr %t77
  br label %atomic_end.0
atomic.20:
  %t78 = cmpxchg ptr %t3, i64 %t4, i64 %t5 seq_cst seq_cst
  %t79 = extractvalue { i64, i1 } %t78, 0
  %t80 = extractvalue { i64, i1 } %t78, 1
  %t81 = zext i1 %t80 to i8
  %t82 = getelementptr i8, ptr %l8, i64 8
  store i64 %t79, ptr %l8
  store i8 %t81, ptr %t82
  br label %atomic_end.0
atomic_end.0:
  br label %bb2
bb2:
  %t83 = load i64, ptr %l8
  store i64 %t83, ptr %l9
  %t84 = getelementptr i8, ptr %l8, i64 8
  %t85 = load i8, ptr %t84
  store i8 %t85, ptr %l10
  %t86 = load i8, ptr %l10
  %t87 = icmp ne i8 %t86, 0
  br i1 %t87, label %bb4, label %bb5
bb3:
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 16, i1 false)
  ret void
bb4:
  store i32 0, ptr %l11
  %t88 = getelementptr i8, ptr %l11, i64 8
  %t89 = load i64, ptr %l9
  store i64 %t89, ptr %t88
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l0, ptr align 8 %l11, i64 16, i1 false)
  br label %bb3
bb5:
  store i32 1, ptr %l12
  %t90 = getelementptr i8, ptr %l12, i64 8
  %t91 = load i64, ptr %l9
  store i64 %t91, ptr %t90
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l0, ptr align 8 %l12, i64 16, i1 false)
  br label %bb3
}

define internal ptr @"saw UnsafeMutableInterior.ptr() args Int"(ptr %p1) #0 {
entry:
  %l0 = alloca ptr, align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca ptr, align 8
  %l3 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  store ptr %t0, ptr %l2
  %t1 = load ptr, ptr %l2
  store ptr %t1, ptr %l3
  %t2 = load ptr, ptr %l3
  store ptr %t2, ptr %l0
  %t3 = load ptr, ptr %l0
  ret ptr %t3
}

define internal i64 @"saw std.panic.print_failure(status: Int, bytes: UnsafePointer<Int8>, capacity: Int)"(i64 %p1, ptr %p2, i64 %p3) #0 {
entry:
  %l0 = alloca i64, align 8
  %l1 = alloca i64, align 8
  %l2 = alloca ptr, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca [40 x i8], align 8
  %l5 = alloca i64, align 8
  %l6 = alloca [40 x i8], align 8
  %l7 = alloca [40 x i8], align 8
  %l8 = alloca [40 x i8], align 8
  %l9 = alloca ptr, align 8
  %l10 = alloca [24 x i8], align 8
  %l11 = alloca [0 x i8], align 1
  %l12 = alloca ptr, align 8
  %l13 = alloca ptr, align 8
  %l14 = alloca ptr, align 8
  %l15 = alloca i64, align 8
  %t4 = alloca [8 x i8], align 8
  %t10 = alloca [8 x i8], align 8
  store i64 %p1, ptr %l1
  store ptr %p2, ptr %l2
  store i64 %p3, ptr %l3
  br label %bb0
bb0:
  %t0 = load i64, ptr %l1
  %t1 = call { i64, i1 } @llvm.ssub.with.overflow.i64(i64 0, i64 %t0)
  %t2 = extractvalue { i64, i1 } %t1, 0
  %t3 = extractvalue { i64, i1 } %t1, 1
  br i1 %t3, label %check.0, label %checked.1
check.0:
  call void @__saw_fail_overflow(ptr @.bytes.2, i64 9, i64 47)
  unreachable
checked.1:
  store i64 %t2, ptr %l5
  %t5 = getelementptr i8, ptr @.bytes.3, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %t4, ptr %t5)
  %t6 = load i64, ptr %l5
  call void @"saw std.systemerror.SystemError.of(operation: String, tag: Int)"(ptr %l6, ptr %t4, i64 %t6)
  br label %bb1
bb1:
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l4, ptr align 8 %l6, i64 40, i1 false)
  %t7 = load ptr, ptr %l2
  %t8 = load i64, ptr %l3
  call void @"saw std.stringbuilder.StringBuilder.init(bytes: UnsafePointer<Int8>, capacity: Int)"(ptr %l8, ptr %t7, i64 %t8)
  br label %bb2
bb2:
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l7, ptr align 8 %l8, i64 40, i1 false)
  store ptr %l7, ptr %l9
  %t9 = load ptr, ptr %l9
  %t11 = getelementptr i8, ptr @.bytes.4, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %t10, ptr %t11)
  call void @"saw std.stringbuilder.StringBuilder.append(s: String)"(ptr %l10, ptr %t9, ptr %t10)
  br label %bb3
bb3:
  %t12 = load i32, ptr %l10
  %t13 = zext i32 %t12 to i64
  %t14 = icmp eq i64 %t13, 0
  br i1 %t14, label %forced.2, label %unforced.3
unforced.3:
  %t15 = getelementptr i8, ptr %l10, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.2, i64 9, i64 49, ptr %t15)
  unreachable
forced.2:
  %t16 = getelementptr i8, ptr %l10, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l10)
  store ptr %l7, ptr %l12
  store ptr %l4, ptr %l13
  %t17 = load ptr, ptr %l13
  %t18 = load ptr, ptr %l12
  call void @"saw std.systemerror.SystemError.format(into: &var std.stringbuilder.StringBuilder)"(ptr %t17, ptr %t18)
  br label %bb4
bb4:
  store ptr %l7, ptr %l14
  %t19 = load ptr, ptr %l14
  %t20 = call i64 @"saw std.stringbuilder.StringBuilder.len()"(ptr %t19)
  store i64 %t20, ptr %l15
  br label %bb5
bb5:
  %t21 = load i64, ptr %l15
  store i64 %t21, ptr %l0
  call void @"saw drop glue std.stringbuilder.StringBuilder"(ptr %l7)
  call void @"saw drop glue std.systemerror.SystemError"(ptr %l4)
  %t22 = load i64, ptr %l0
  ret i64 %t22
}

define internal void @"saw std.stringbuilder.StringBuilder.init(bytes: UnsafePointer<Int8>, capacity: Int)"(ptr align 8 dereferenceable(40) %ret, ptr %p1, i64 %p2) #0 {
entry:
  %l0 = alloca [40 x i8], align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i8, align 1
  %l4 = alloca i64, align 8
  %l5 = alloca [16 x i8], align 8
  %l6 = alloca [40 x i8], align 8
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load i64, ptr %l2
  %t1 = load i64, ptr @"static std.stringbuilder.MIN_FIXED_CAPACITY"
  %t2 = icmp slt i64 %t0, %t1
  %t3 = zext i1 %t2 to i8
  store i8 %t3, ptr %l3
  %t4 = load i8, ptr %l3
  %t5 = icmp ne i8 %t4, 0
  br i1 %t5, label %bb2, label %bb3
bb1:
  store i64 0, ptr %l4
  %t6 = load ptr, ptr %l1
  %t7 = load i64, ptr %l4
  %t8 = mul i64 %t7, 1
  %t9 = getelementptr i8, ptr %t6, i64 %t8
  store i8 0, ptr %t9
  store i8 1, ptr %l5
  %t10 = getelementptr i8, ptr %l5, i64 8
  %t11 = load ptr, ptr %l1
  store ptr %t11, ptr %t10
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l6, ptr align 8 %l5, i64 16, i1 false)
  %t12 = getelementptr i8, ptr %l6, i64 16
  store i64 0, ptr %t12
  %t13 = getelementptr i8, ptr %l6, i64 24
  %t14 = load i64, ptr %l2
  store i64 %t14, ptr %t13
  %t15 = getelementptr i8, ptr %l6, i64 32
  store i8 1, ptr %t15
  %t16 = getelementptr i8, ptr %l6, i64 33
  store i8 0, ptr %t16
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l0, ptr align 8 %l6, i64 40, i1 false)
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 40, i1 false)
  ret void
bb2:
  call void @__saw_fail(ptr @.bytes.5, i64 17, i64 102, ptr @.bytes.6, i64 68)
  unreachable
  unreachable
bb3:
  br label %bb1
}

define internal i64 @"saw std.stringbuilder.StringBuilder.len()"(ptr noalias %p1) #0 {
entry:
  %l0 = alloca i64, align 8
  %l1 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = getelementptr i8, ptr %t0, i64 16
  %t2 = load i64, ptr %t1
  store i64 %t2, ptr %l0
  %t3 = load i64, ptr %l0
  ret i64 %t3
}

define internal void @"saw drop glue std.stringbuilder.StringBuilder"(ptr noalias %p1) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  store ptr %t0, ptr %l2
  %t1 = load ptr, ptr %l2
  call void @"saw std.stringbuilder.StringBuilder.deinit()"(ptr %t1)
  br label %bb1
bb1:
  ret void
}

define internal void @"saw std.alloc.AllocError.format(into: &var std.stringbuilder.StringBuilder)"(ptr noalias %p1, ptr noalias %p2) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca ptr, align 8
  %l3 = alloca ptr, align 8
  %l4 = alloca [24 x i8], align 8
  %l5 = alloca [0 x i8], align 1
  %l6 = alloca i64, align 8
  %l7 = alloca ptr, align 8
  %l8 = alloca [24 x i8], align 8
  %l9 = alloca [0 x i8], align 1
  %l10 = alloca ptr, align 8
  %l11 = alloca [24 x i8], align 8
  %l12 = alloca [0 x i8], align 1
  %l13 = alloca i64, align 8
  %l14 = alloca ptr, align 8
  %l15 = alloca [24 x i8], align 8
  %l16 = alloca [0 x i8], align 1
  %l17 = alloca ptr, align 8
  %l18 = alloca [24 x i8], align 8
  %l19 = alloca [0 x i8], align 1
  %t2 = alloca [8 x i8], align 8
  %t21 = alloca [8 x i8], align 8
  %t41 = alloca [8 x i8], align 8
  store ptr %p1, ptr %l1
  store ptr %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l2
  store ptr %t0, ptr %l3
  %t1 = load ptr, ptr %l3
  %t3 = getelementptr i8, ptr @.bytes.7, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %t2, ptr %t3)
  call void @"saw std.stringbuilder.StringBuilder.append(s: String)"(ptr %l4, ptr %t1, ptr %t2)
  br label %bb1
bb1:
  %t4 = load i32, ptr %l4
  %t5 = zext i32 %t4 to i64
  %t6 = icmp eq i64 %t5, 0
  br i1 %t6, label %forced.0, label %unforced.1
unforced.1:
  %t7 = getelementptr i8, ptr %l4, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.8, i64 9, i64 57, ptr %t7)
  unreachable
forced.0:
  %t8 = getelementptr i8, ptr %l4, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l4)
  %t9 = load ptr, ptr %l1
  %t10 = load i64, ptr %t9
  store i64 %t10, ptr %l6
  %t11 = load ptr, ptr %l2
  store ptr %t11, ptr %l7
  %t12 = load ptr, ptr %l7
  %t13 = load i64, ptr %l6
  call void @"saw std.stringbuilder.StringBuilder.append(value: Int)"(ptr %l8, ptr %t12, i64 %t13)
  br label %bb2
bb2:
  %t14 = load i32, ptr %l8
  %t15 = zext i32 %t14 to i64
  %t16 = icmp eq i64 %t15, 0
  br i1 %t16, label %forced.2, label %unforced.3
unforced.3:
  %t17 = getelementptr i8, ptr %l8, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.8, i64 9, i64 58, ptr %t17)
  unreachable
forced.2:
  %t18 = getelementptr i8, ptr %l8, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l8)
  %t19 = load ptr, ptr %l2
  store ptr %t19, ptr %l10
  %t20 = load ptr, ptr %l10
  %t22 = getelementptr i8, ptr @.bytes.9, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %t21, ptr %t22)
  call void @"saw std.stringbuilder.StringBuilder.append(s: String)"(ptr %l11, ptr %t20, ptr %t21)
  br label %bb3
bb3:
  %t23 = load i32, ptr %l11
  %t24 = zext i32 %t23 to i64
  %t25 = icmp eq i64 %t24, 0
  br i1 %t25, label %forced.4, label %unforced.5
unforced.5:
  %t26 = getelementptr i8, ptr %l11, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.8, i64 9, i64 59, ptr %t26)
  unreachable
forced.4:
  %t27 = getelementptr i8, ptr %l11, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l11)
  %t28 = load ptr, ptr %l1
  %t29 = getelementptr i8, ptr %t28, i64 8
  %t30 = load i64, ptr %t29
  store i64 %t30, ptr %l13
  %t31 = load ptr, ptr %l2
  store ptr %t31, ptr %l14
  %t32 = load ptr, ptr %l14
  %t33 = load i64, ptr %l13
  call void @"saw std.stringbuilder.StringBuilder.append(value: Int)"(ptr %l15, ptr %t32, i64 %t33)
  br label %bb4
bb4:
  %t34 = load i32, ptr %l15
  %t35 = zext i32 %t34 to i64
  %t36 = icmp eq i64 %t35, 0
  br i1 %t36, label %forced.6, label %unforced.7
unforced.7:
  %t37 = getelementptr i8, ptr %l15, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.8, i64 9, i64 60, ptr %t37)
  unreachable
forced.6:
  %t38 = getelementptr i8, ptr %l15, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l15)
  %t39 = load ptr, ptr %l2
  store ptr %t39, ptr %l17
  %t40 = load ptr, ptr %l17
  %t42 = getelementptr i8, ptr @.bytes.10, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %t41, ptr %t42)
  call void @"saw std.stringbuilder.StringBuilder.append(s: String)"(ptr %l18, ptr %t40, ptr %t41)
  br label %bb5
bb5:
  %t43 = load i32, ptr %l18
  %t44 = zext i32 %t43 to i64
  %t45 = icmp eq i64 %t44, 0
  br i1 %t45, label %forced.8, label %unforced.9
unforced.9:
  %t46 = getelementptr i8, ptr %l18, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.8, i64 9, i64 61, ptr %t46)
  unreachable
forced.8:
  %t47 = getelementptr i8, ptr %l18, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l18)
  ret void
}

define internal void @"saw std.systemerror.SystemError.of(operation: String, tag: Int)"(ptr align 8 dereferenceable(40) %ret, ptr align 8 dereferenceable(8) %p1, i64 %p2) #0 {
entry:
  %l0 = alloca [40 x i8], align 8
  %l1 = alloca [8 x i8], align 8
  %l2 = alloca i64, align 8
  %l3 = alloca ptr, align 8
  %l4 = alloca [8 x i8], align 8
  %l5 = alloca [16 x i8], align 8
  %l6 = alloca [4 x i8], align 4
  %l7 = alloca i64, align 8
  %l8 = alloca [40 x i8], align 8
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l1, ptr align 8 %p1, i64 8, i1 false)
  store i64 %p2, ptr %l2
  br label %bb0
bb0:
  store ptr %l1, ptr %l3
  %t0 = load ptr, ptr %l3
  call void @"saw std.string.String.copy()"(ptr %l4, ptr %t0)
  br label %bb1
bb1:
  store i8 0, ptr %l5
  %t1 = load i64, ptr %l2
  call void @"saw std.systemerror.system_error_kind(tag: Int)"(ptr %l6, i64 %t1)
  br label %bb2
bb2:
  %t2 = load i64, ptr %l2
  %t3 = call i64 @"saw std.systemerror.raw_code_behind(tag: Int)"(i64 %t2)
  store i64 %t3, ptr %l7
  br label %bb3
bb3:
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l8, ptr align 8 %l4, i64 8, i1 false)
  %t4 = getelementptr i8, ptr %l8, i64 8
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %t4, ptr align 8 %l5, i64 16, i1 false)
  %t5 = getelementptr i8, ptr %l8, i64 24
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %t5, ptr align 4 %l6, i64 4, i1 false)
  %t6 = getelementptr i8, ptr %l8, i64 32
  %t7 = load i64, ptr %l7
  store i64 %t7, ptr %t6
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l0, ptr align 8 %l8, i64 40, i1 false)
  call void @"saw drop glue String"(ptr %l1)
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 40, i1 false)
  ret void
}

define internal void @"saw std.stringbuilder.StringBuilder.append(s: String)"(ptr align 8 dereferenceable(24) %ret, ptr noalias %p1, ptr align 8 dereferenceable(8) %p2) #0 {
entry:
  %l0 = alloca [24 x i8], align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca [8 x i8], align 8
  %l3 = alloca ptr, align 8
  %l4 = alloca ptr, align 8
  %l5 = alloca [24 x i8], align 8
  store ptr %p1, ptr %l1
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l2, ptr align 8 %p2, i64 8, i1 false)
  br label %bb0
bb0:
  store ptr %l2, ptr %l3
  %t0 = load ptr, ptr %l1
  store ptr %t0, ptr %l4
  %t1 = load ptr, ptr %l4
  %t2 = load ptr, ptr %l3
  call void @"saw std.stringbuilder.StringBuilder.append_text(s: &String)"(ptr %l5, ptr %t1, ptr %t2)
  br label %bb1
bb1:
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l0, ptr align 8 %l5, i64 24, i1 false)
  call void @"saw drop glue String"(ptr %l2)
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 24, i1 false)
  ret void
}

define internal void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr noalias %p1) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = load i32, ptr %t0
  %t2 = zext i32 %t1 to i64
  switch i64 %t2, label %nocase.0 [ i64 0, label %bb2 i64 1, label %bb3 ]
nocase.0:
  unreachable
bb1:
  ret void
bb2:
  br label %bb1
bb3:
  br label %bb1
}

define internal void @"saw std.systemerror.SystemError.format(into: &var std.stringbuilder.StringBuilder)"(ptr noalias %p1, ptr noalias %p2) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca ptr, align 8
  %l3 = alloca ptr, align 8
  %l4 = alloca [8 x i8], align 8
  %l5 = alloca ptr, align 8
  %l6 = alloca [24 x i8], align 8
  %l7 = alloca [0 x i8], align 1
  %l8 = alloca [8 x i8], align 8
  %l9 = alloca ptr, align 8
  %l10 = alloca [8 x i8], align 8
  %l11 = alloca ptr, align 8
  %l12 = alloca [24 x i8], align 8
  %l13 = alloca [0 x i8], align 1
  %l14 = alloca ptr, align 8
  %l15 = alloca ptr, align 8
  %l16 = alloca [8 x i8], align 8
  %l17 = alloca ptr, align 8
  %l18 = alloca [24 x i8], align 8
  %l19 = alloca [0 x i8], align 1
  %l20 = alloca ptr, align 8
  %l21 = alloca [24 x i8], align 8
  %l22 = alloca [0 x i8], align 1
  %l23 = alloca ptr, align 8
  %l24 = alloca [8 x i8], align 8
  %l25 = alloca ptr, align 8
  %l26 = alloca [24 x i8], align 8
  %l27 = alloca [0 x i8], align 1
  %l28 = alloca i8, align 1
  %l29 = alloca i8, align 1
  %l30 = alloca i8, align 1
  %l31 = alloca ptr, align 8
  %l32 = alloca [24 x i8], align 8
  %l33 = alloca [0 x i8], align 1
  %l34 = alloca i64, align 8
  %l35 = alloca ptr, align 8
  %l36 = alloca [24 x i8], align 8
  %l37 = alloca [0 x i8], align 1
  %l38 = alloca ptr, align 8
  %l39 = alloca [24 x i8], align 8
  %l40 = alloca [0 x i8], align 1
  %t15 = alloca [8 x i8], align 8
  %t23 = alloca [8 x i8], align 8
  %t35 = alloca [8 x i8], align 8
  %t65 = alloca [8 x i8], align 8
  %t77 = alloca [8 x i8], align 8
  store ptr %p1, ptr %l1
  store ptr %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  store ptr %t0, ptr %l3
  %t1 = load ptr, ptr %l3
  call void @"saw std.string.String.copy()"(ptr %l4, ptr %t1)
  br label %bb1
bb1:
  %t2 = load ptr, ptr %l2
  store ptr %t2, ptr %l5
  %t3 = load ptr, ptr %l5
  call void @"saw std.stringbuilder.StringBuilder.append(s: String)"(ptr %l6, ptr %t3, ptr %l4)
  br label %bb2
bb2:
  %t4 = load i32, ptr %l6
  %t5 = zext i32 %t4 to i64
  %t6 = icmp eq i64 %t5, 0
  br i1 %t6, label %forced.0, label %unforced.1
unforced.1:
  %t7 = getelementptr i8, ptr %l6, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.11, i64 15, i64 383, ptr %t7)
  unreachable
forced.0:
  %t8 = getelementptr i8, ptr %l6, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l6)
  %t9 = load ptr, ptr %l1
  %t10 = getelementptr i8, ptr %t9, i64 8
  %t11 = load i8, ptr %t10
  %t12 = zext i8 %t11 to i64
  switch i64 %t12, label %nocase.2 [ i64 1, label %bb4 i64 0, label %bb5 ]
nocase.2:
  unreachable
bb3:
  %t13 = load ptr, ptr %l2
  store ptr %t13, ptr %l20
  %t14 = load ptr, ptr %l20
  %t16 = getelementptr i8, ptr @.bytes.12, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %t15, ptr %t16)
  call void @"saw std.stringbuilder.StringBuilder.append(s: String)"(ptr %l21, ptr %t14, ptr %t15)
  br label %bb11
bb4:
  %t17 = load ptr, ptr %l1
  %t18 = getelementptr i8, ptr %t17, i64 8
  %t19 = getelementptr i8, ptr %t18, i64 8
  store ptr %t19, ptr %l9
  %t20 = load ptr, ptr %l9
  call void @"saw std.string.String.copy()"(ptr %l10, ptr %t20)
  br label %bb6
bb5:
  br label %bb3
bb6:
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l8, ptr align 8 %l10, i64 8, i1 false)
  %t21 = load ptr, ptr %l2
  store ptr %t21, ptr %l11
  %t22 = load ptr, ptr %l11
  %t24 = getelementptr i8, ptr @.bytes.13, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %t23, ptr %t24)
  call void @"saw std.stringbuilder.StringBuilder.append(s: String)"(ptr %l12, ptr %t22, ptr %t23)
  br label %bb7
bb7:
  %t25 = load i32, ptr %l12
  %t26 = zext i32 %t25 to i64
  %t27 = icmp eq i64 %t26, 0
  br i1 %t27, label %forced.3, label %unforced.4
unforced.4:
  %t28 = getelementptr i8, ptr %l12, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.11, i64 15, i64 385, ptr %t28)
  unreachable
forced.3:
  %t29 = getelementptr i8, ptr %l12, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l12)
  %t30 = load ptr, ptr %l2
  store ptr %t30, ptr %l14
  store ptr %l8, ptr %l15
  %t31 = load ptr, ptr %l15
  call void @"saw std.string.String.copy()"(ptr %l16, ptr %t31)
  br label %bb8
bb8:
  %t32 = load ptr, ptr %l14
  call void @"saw std.systemerror.append_subject(into: &var std.stringbuilder.StringBuilder, subject: String)"(ptr %t32, ptr %l16)
  br label %bb9
bb9:
  %t33 = load ptr, ptr %l2
  store ptr %t33, ptr %l17
  %t34 = load ptr, ptr %l17
  %t36 = getelementptr i8, ptr @.bytes.14, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %t35, ptr %t36)
  call void @"saw std.stringbuilder.StringBuilder.append(s: String)"(ptr %l18, ptr %t34, ptr %t35)
  br label %bb10
bb10:
  %t37 = load i32, ptr %l18
  %t38 = zext i32 %t37 to i64
  %t39 = icmp eq i64 %t38, 0
  br i1 %t39, label %forced.5, label %unforced.6
unforced.6:
  %t40 = getelementptr i8, ptr %l18, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.11, i64 15, i64 387, ptr %t40)
  unreachable
forced.5:
  %t41 = getelementptr i8, ptr %l18, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l18)
  call void @"saw drop glue String"(ptr %l8)
  br label %bb3
bb11:
  %t42 = load i32, ptr %l21
  %t43 = zext i32 %t42 to i64
  %t44 = icmp eq i64 %t43, 0
  br i1 %t44, label %forced.7, label %unforced.8
unforced.8:
  %t45 = getelementptr i8, ptr %l21, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.11, i64 15, i64 389, ptr %t45)
  unreachable
forced.7:
  %t46 = getelementptr i8, ptr %l21, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l21)
  %t47 = load ptr, ptr %l1
  %t48 = getelementptr i8, ptr %t47, i64 24
  store ptr %t48, ptr %l23
  %t49 = load ptr, ptr %l23
  call void @"saw std.systemerror.SystemErrorKind.describe()"(ptr %l24, ptr %t49)
  br label %bb12
bb12:
  %t50 = load ptr, ptr %l2
  store ptr %t50, ptr %l25
  %t51 = load ptr, ptr %l25
  call void @"saw std.stringbuilder.StringBuilder.append(s: String)"(ptr %l26, ptr %t51, ptr %l24)
  br label %bb13
bb13:
  %t52 = load i32, ptr %l26
  %t53 = zext i32 %t52 to i64
  %t54 = icmp eq i64 %t53, 0
  br i1 %t54, label %forced.9, label %unforced.10
unforced.10:
  %t55 = getelementptr i8, ptr %l26, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.11, i64 15, i64 390, ptr %t55)
  unreachable
forced.9:
  %t56 = getelementptr i8, ptr %l26, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l26)
  %t57 = load ptr, ptr %l1
  %t58 = getelementptr i8, ptr %t57, i64 24
  %t59 = load i32, ptr %t58
  %t60 = zext i32 %t59 to i64
  switch i64 %t60, label %bb16 [ i64 15, label %bb15 ]
bb14:
  %t61 = load i8, ptr %l28
  %t62 = icmp ne i8 %t61, 0
  br i1 %t62, label %bb21, label %bb22
bb15:
  br label %bb17
bb16:
  br label %bb18
bb17:
  store i8 1, ptr %l28
  br label %bb14
bb18:
  store i8 0, ptr %l28
  br label %bb14
bb19:
  %t63 = load ptr, ptr %l2
  store ptr %t63, ptr %l38
  %t64 = load ptr, ptr %l38
  %t66 = getelementptr i8, ptr @.bytes.15, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %t65, ptr %t66)
  call void @"saw std.stringbuilder.StringBuilder.append(s: String)"(ptr %l39, ptr %t64, ptr %t65)
  br label %bb27
bb20:
  %t67 = load i8, ptr %l29
  %t68 = icmp ne i8 %t67, 0
  br i1 %t68, label %bb23, label %bb24
bb21:
  %t69 = load ptr, ptr %l1
  %t70 = getelementptr i8, ptr %t69, i64 32
  %t71 = load i64, ptr %t70
  %t72 = icmp ne i64 %t71, 0
  %t73 = zext i1 %t72 to i8
  store i8 %t73, ptr %l30
  %t74 = load i8, ptr %l30
  store i8 %t74, ptr %l29
  br label %bb20
bb22:
  store i8 0, ptr %l29
  br label %bb20
bb23:
  %t75 = load ptr, ptr %l2
  store ptr %t75, ptr %l31
  %t76 = load ptr, ptr %l31
  %t78 = getelementptr i8, ptr @.bytes.16, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %t77, ptr %t78)
  call void @"saw std.stringbuilder.StringBuilder.append(s: String)"(ptr %l32, ptr %t76, ptr %t77)
  br label %bb25
bb24:
  br label %bb19
bb25:
  %t79 = load i32, ptr %l32
  %t80 = zext i32 %t79 to i64
  %t81 = icmp eq i64 %t80, 0
  br i1 %t81, label %forced.11, label %unforced.12
unforced.12:
  %t82 = getelementptr i8, ptr %l32, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.11, i64 15, i64 396, ptr %t82)
  unreachable
forced.11:
  %t83 = getelementptr i8, ptr %l32, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l32)
  %t84 = load ptr, ptr %l1
  %t85 = getelementptr i8, ptr %t84, i64 32
  %t86 = load i64, ptr %t85
  store i64 %t86, ptr %l34
  %t87 = load ptr, ptr %l2
  store ptr %t87, ptr %l35
  %t88 = load ptr, ptr %l35
  %t89 = load i64, ptr %l34
  call void @"saw std.stringbuilder.StringBuilder.append(value: Int)"(ptr %l36, ptr %t88, i64 %t89)
  br label %bb26
bb26:
  %t90 = load i32, ptr %l36
  %t91 = zext i32 %t90 to i64
  %t92 = icmp eq i64 %t91, 0
  br i1 %t92, label %forced.13, label %unforced.14
unforced.14:
  %t93 = getelementptr i8, ptr %l36, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.11, i64 15, i64 397, ptr %t93)
  unreachable
forced.13:
  %t94 = getelementptr i8, ptr %l36, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l36)
  br label %bb19
bb27:
  %t95 = load i32, ptr %l39
  %t96 = zext i32 %t95 to i64
  %t97 = icmp eq i64 %t96, 0
  br i1 %t97, label %forced.15, label %unforced.16
unforced.16:
  %t98 = getelementptr i8, ptr %l39, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.11, i64 15, i64 399, ptr %t98)
  unreachable
forced.15:
  %t99 = getelementptr i8, ptr %l39, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l39)
  ret void
}

define internal void @"saw drop glue std.systemerror.SystemError"(ptr noalias %p1) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = getelementptr i8, ptr %t0, i64 8
  call void @"saw drop glue String?"(ptr %t1)
  %t2 = load ptr, ptr %l1
  call void @"saw drop glue String"(ptr %t2)
  ret void
}

define internal void @"saw std.stringbuilder.StringBuilder.deinit()"(ptr noalias %p1) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca ptr, align 8
  %l3 = alloca [0 x i8], align 1
  %l4 = alloca ptr, align 8
  %l5 = alloca i64, align 8
  %l6 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = getelementptr i8, ptr %t0, i64 32
  %t2 = load i8, ptr %t1
  %t3 = icmp ne i8 %t2, 0
  br i1 %t3, label %bb2, label %bb3
bb1:
  %t4 = load ptr, ptr %l1
  %t5 = load i8, ptr %t4
  %t6 = zext i8 %t5 to i64
  switch i64 %t6, label %nocase.0 [ i64 1, label %bb5 i64 0, label %bb6 ]
nocase.0:
  unreachable
bb2:
  ret void
bb3:
  br label %bb1
bb4:
  ret void
bb5:
  %t7 = load ptr, ptr %l1
  %t8 = getelementptr i8, ptr %t7, i64 8
  %t9 = load ptr, ptr %t8
  store ptr %t9, ptr %l2
  %t10 = load ptr, ptr %l2
  store ptr %t10, ptr %l4
  %t11 = load ptr, ptr %l1
  %t12 = getelementptr i8, ptr %t11, i64 24
  %t13 = load i64, ptr %t12
  store i64 %t13, ptr %l5
  store ptr %l3, ptr %l6
  %t14 = load ptr, ptr %l6
  %t15 = load ptr, ptr %l4
  %t16 = load i64, ptr %l5
  call void @"saw std.alloc.GlobalAllocator.dealloc(ptr: UnsafePointer<Int8>, size: Int, align: Int)"(ptr %t14, ptr %t15, i64 %t16, i64 1)
  br label %bb7
bb6:
  br label %bb4
bb7:
  br label %bb4
}

define internal void @"saw std.stringbuilder.StringBuilder.append(value: Int)"(ptr align 8 dereferenceable(24) %ret, ptr noalias %p1, i64 %p2) #0 {
entry:
  %l0 = alloca [24 x i8], align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca ptr, align 8
  %l5 = alloca [24 x i8], align 8
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load i64, ptr %l2
  store i64 %t0, ptr %l3
  %t1 = load ptr, ptr %l1
  store ptr %t1, ptr %l4
  %t2 = load ptr, ptr %l4
  %t3 = load i64, ptr %l3
  call void @"saw std.stringbuilder.StringBuilder.append_decimal(value: Int)"(ptr %l5, ptr %t2, i64 %t3)
  br label %bb1
bb1:
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l0, ptr align 8 %l5, i64 24, i1 false)
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 24, i1 false)
  ret void
}

define internal void @"saw std.string.String.copy()"(ptr align 8 dereferenceable(8) %ret, ptr noalias %p1) #0 {
entry:
  %l0 = alloca [8 x i8], align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca ptr, align 8
  %l3 = alloca ptr, align 8
  %l4 = alloca ptr, align 8
  %l5 = alloca i64, align 8
  %l6 = alloca ptr, align 8
  %l7 = alloca ptr, align 8
  %l8 = alloca i64, align 8
  %l9 = alloca i8, align 1
  %l10 = alloca i64, align 8
  %l11 = alloca [8 x i8], align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = load ptr, ptr %t0
  store ptr %t1, ptr %l3
  %t2 = load ptr, ptr %l3
  store ptr %t2, ptr %l2
  %t3 = load i64, ptr @"static std.string.REFCOUNT_SLOT"
  store i64 %t3, ptr %l5
  %t4 = load ptr, ptr %l2
  %t5 = load i64, ptr %l5
  %t6 = mul i64 %t5, 8
  %t7 = getelementptr i8, ptr %t4, i64 %t6
  store ptr %t7, ptr %l6
  %t8 = load ptr, ptr %l6
  store ptr %t8, ptr %l7
  %t9 = load ptr, ptr %l7
  store ptr %t9, ptr %l4
  %t10 = load ptr, ptr %l4
  %t11 = load atomic i64, ptr %t10 monotonic, align 8
  store i64 %t11, ptr %l8
  br label %bb2
bb1:
  %t12 = load ptr, ptr %l1
  %t13 = load ptr, ptr %t12
  store ptr %t13, ptr %l11
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l0, ptr align 8 %l11, i64 8, i1 false)
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 8, i1 false)
  ret void
bb2:
  %t14 = load i64, ptr %l8
  %t15 = load i64, ptr @"static std.string.IMMORTAL"
  %t16 = icmp ne i64 %t14, %t15
  %t17 = zext i1 %t16 to i8
  store i8 %t17, ptr %l9
  %t18 = load i8, ptr %l9
  %t19 = icmp ne i8 %t18, 0
  br i1 %t19, label %bb3, label %bb4
bb3:
  %t20 = load ptr, ptr %l4
  %t21 = atomicrmw add ptr %t20, i64 1 monotonic
  store i64 %t21, ptr %l10
  br label %bb5
bb4:
  br label %bb1
bb5:
  br label %bb1
}

define internal void @"saw std.systemerror.system_error_kind(tag: Int)"(ptr align 4 dereferenceable(4) %ret, i64 %p1) #0 {
entry:
  %l0 = alloca [4 x i8], align 4
  %l1 = alloca i64, align 8
  %l2 = alloca i8, align 1
  %l3 = alloca [4 x i8], align 4
  %l4 = alloca i8, align 1
  %l5 = alloca [4 x i8], align 4
  %l6 = alloca i8, align 1
  %l7 = alloca [4 x i8], align 4
  %l8 = alloca i8, align 1
  %l9 = alloca [4 x i8], align 4
  %l10 = alloca i8, align 1
  %l11 = alloca [4 x i8], align 4
  %l12 = alloca i8, align 1
  %l13 = alloca [4 x i8], align 4
  %l14 = alloca i8, align 1
  %l15 = alloca [4 x i8], align 4
  %l16 = alloca i8, align 1
  %l17 = alloca [4 x i8], align 4
  %l18 = alloca i8, align 1
  %l19 = alloca [4 x i8], align 4
  %l20 = alloca i8, align 1
  %l21 = alloca [4 x i8], align 4
  %l22 = alloca i8, align 1
  %l23 = alloca [4 x i8], align 4
  %l24 = alloca i8, align 1
  %l25 = alloca [4 x i8], align 4
  %l26 = alloca i8, align 1
  %l27 = alloca [4 x i8], align 4
  %l28 = alloca i8, align 1
  %l29 = alloca [4 x i8], align 4
  %l30 = alloca i8, align 1
  %l31 = alloca [4 x i8], align 4
  %l32 = alloca i8, align 1
  %l33 = alloca [4 x i8], align 4
  %l34 = alloca i8, align 1
  %l35 = alloca [4 x i8], align 4
  %l36 = alloca i8, align 1
  %l37 = alloca [4 x i8], align 4
  %l38 = alloca i8, align 1
  %l39 = alloca [4 x i8], align 4
  %l40 = alloca i8, align 1
  %l41 = alloca [4 x i8], align 4
  %l42 = alloca i8, align 1
  %l43 = alloca [4 x i8], align 4
  %l44 = alloca i8, align 1
  %l45 = alloca [4 x i8], align 4
  %l46 = alloca i8, align 1
  %l47 = alloca [4 x i8], align 4
  %l48 = alloca i8, align 1
  %l49 = alloca [4 x i8], align 4
  %l50 = alloca i8, align 1
  %l51 = alloca [4 x i8], align 4
  %l52 = alloca i8, align 1
  %l53 = alloca [4 x i8], align 4
  %l54 = alloca i8, align 1
  %l55 = alloca [4 x i8], align 4
  %l56 = alloca i8, align 1
  %l57 = alloca [4 x i8], align 4
  %l58 = alloca i8, align 1
  %l59 = alloca [4 x i8], align 4
  %l60 = alloca i8, align 1
  %l61 = alloca [4 x i8], align 4
  %l62 = alloca i8, align 1
  %l63 = alloca [4 x i8], align 4
  %l64 = alloca [4 x i8], align 4
  store i64 %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load i64, ptr %l1
  %t1 = load i64, ptr @"static std.systemerror.TAG_WOULD_BLOCK"
  %t2 = icmp eq i64 %t0, %t1
  %t3 = zext i1 %t2 to i8
  store i8 %t3, ptr %l2
  %t4 = load i8, ptr %l2
  %t5 = icmp ne i8 %t4, 0
  br i1 %t5, label %bb2, label %bb3
bb1:
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %ret, ptr align 4 %l0, i64 4, i1 false)
  ret void
bb2:
  store i32 0, ptr %l3
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l3, i64 4, i1 false)
  br label %bb1
bb3:
  %t6 = load i64, ptr %l1
  %t7 = load i64, ptr @"static std.systemerror.TAG_IN_PROGRESS"
  %t8 = icmp eq i64 %t6, %t7
  %t9 = zext i1 %t8 to i8
  store i8 %t9, ptr %l4
  %t10 = load i8, ptr %l4
  %t11 = icmp ne i8 %t10, 0
  br i1 %t11, label %bb4, label %bb5
bb4:
  store i32 1, ptr %l5
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l5, i64 4, i1 false)
  br label %bb1
bb5:
  %t12 = load i64, ptr %l1
  %t13 = load i64, ptr @"static std.systemerror.TAG_ALREADY_CONNECTED"
  %t14 = icmp eq i64 %t12, %t13
  %t15 = zext i1 %t14 to i8
  store i8 %t15, ptr %l6
  %t16 = load i8, ptr %l6
  %t17 = icmp ne i8 %t16, 0
  br i1 %t17, label %bb6, label %bb7
bb6:
  store i32 2, ptr %l7
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l7, i64 4, i1 false)
  br label %bb1
bb7:
  %t18 = load i64, ptr %l1
  %t19 = load i64, ptr @"static std.systemerror.TAG_INTERRUPTED"
  %t20 = icmp eq i64 %t18, %t19
  %t21 = zext i1 %t20 to i8
  store i8 %t21, ptr %l8
  %t22 = load i8, ptr %l8
  %t23 = icmp ne i8 %t22, 0
  br i1 %t23, label %bb8, label %bb9
bb8:
  store i32 3, ptr %l9
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l9, i64 4, i1 false)
  br label %bb1
bb9:
  %t24 = load i64, ptr %l1
  %t25 = load i64, ptr @"static std.systemerror.TAG_CONNECTION_RESET"
  %t26 = icmp eq i64 %t24, %t25
  %t27 = zext i1 %t26 to i8
  store i8 %t27, ptr %l10
  %t28 = load i8, ptr %l10
  %t29 = icmp ne i8 %t28, 0
  br i1 %t29, label %bb10, label %bb11
bb10:
  store i32 4, ptr %l11
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l11, i64 4, i1 false)
  br label %bb1
bb11:
  %t30 = load i64, ptr %l1
  %t31 = load i64, ptr @"static std.systemerror.TAG_CONNECTION_REFUSED"
  %t32 = icmp eq i64 %t30, %t31
  %t33 = zext i1 %t32 to i8
  store i8 %t33, ptr %l12
  %t34 = load i8, ptr %l12
  %t35 = icmp ne i8 %t34, 0
  br i1 %t35, label %bb12, label %bb13
bb12:
  store i32 5, ptr %l13
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l13, i64 4, i1 false)
  br label %bb1
bb13:
  %t36 = load i64, ptr %l1
  %t37 = load i64, ptr @"static std.systemerror.TAG_CONNECTION_ABORTED"
  %t38 = icmp eq i64 %t36, %t37
  %t39 = zext i1 %t38 to i8
  store i8 %t39, ptr %l14
  %t40 = load i8, ptr %l14
  %t41 = icmp ne i8 %t40, 0
  br i1 %t41, label %bb14, label %bb15
bb14:
  store i32 6, ptr %l15
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l15, i64 4, i1 false)
  br label %bb1
bb15:
  %t42 = load i64, ptr %l1
  %t43 = load i64, ptr @"static std.systemerror.TAG_BROKEN_PIPE"
  %t44 = icmp eq i64 %t42, %t43
  %t45 = zext i1 %t44 to i8
  store i8 %t45, ptr %l16
  %t46 = load i8, ptr %l16
  %t47 = icmp ne i8 %t46, 0
  br i1 %t47, label %bb16, label %bb17
bb16:
  store i32 7, ptr %l17
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l17, i64 4, i1 false)
  br label %bb1
bb17:
  %t48 = load i64, ptr %l1
  %t49 = load i64, ptr @"static std.systemerror.TAG_NOT_CONNECTED"
  %t50 = icmp eq i64 %t48, %t49
  %t51 = zext i1 %t50 to i8
  store i8 %t51, ptr %l18
  %t52 = load i8, ptr %l18
  %t53 = icmp ne i8 %t52, 0
  br i1 %t53, label %bb18, label %bb19
bb18:
  store i32 8, ptr %l19
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l19, i64 4, i1 false)
  br label %bb1
bb19:
  %t54 = load i64, ptr %l1
  %t55 = load i64, ptr @"static std.systemerror.TAG_NOT_FOUND"
  %t56 = icmp eq i64 %t54, %t55
  %t57 = zext i1 %t56 to i8
  store i8 %t57, ptr %l20
  %t58 = load i8, ptr %l20
  %t59 = icmp ne i8 %t58, 0
  br i1 %t59, label %bb20, label %bb21
bb20:
  store i32 9, ptr %l21
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l21, i64 4, i1 false)
  br label %bb1
bb21:
  %t60 = load i64, ptr %l1
  %t61 = load i64, ptr @"static std.systemerror.TAG_PERMISSION_DENIED"
  %t62 = icmp eq i64 %t60, %t61
  %t63 = zext i1 %t62 to i8
  store i8 %t63, ptr %l22
  %t64 = load i8, ptr %l22
  %t65 = icmp ne i8 %t64, 0
  br i1 %t65, label %bb22, label %bb23
bb22:
  store i32 10, ptr %l23
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l23, i64 4, i1 false)
  br label %bb1
bb23:
  %t66 = load i64, ptr %l1
  %t67 = load i64, ptr @"static std.systemerror.TAG_ALREADY_EXISTS"
  %t68 = icmp eq i64 %t66, %t67
  %t69 = zext i1 %t68 to i8
  store i8 %t69, ptr %l24
  %t70 = load i8, ptr %l24
  %t71 = icmp ne i8 %t70, 0
  br i1 %t71, label %bb24, label %bb25
bb24:
  store i32 11, ptr %l25
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l25, i64 4, i1 false)
  br label %bb1
bb25:
  %t72 = load i64, ptr %l1
  %t73 = load i64, ptr @"static std.systemerror.TAG_ADDRESS_IN_USE"
  %t74 = icmp eq i64 %t72, %t73
  %t75 = zext i1 %t74 to i8
  store i8 %t75, ptr %l26
  %t76 = load i8, ptr %l26
  %t77 = icmp ne i8 %t76, 0
  br i1 %t77, label %bb26, label %bb27
bb26:
  store i32 12, ptr %l27
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l27, i64 4, i1 false)
  br label %bb1
bb27:
  %t78 = load i64, ptr %l1
  %t79 = load i64, ptr @"static std.systemerror.TAG_INVALID_ARGUMENT"
  %t80 = icmp eq i64 %t78, %t79
  %t81 = zext i1 %t80 to i8
  store i8 %t81, ptr %l28
  %t82 = load i8, ptr %l28
  %t83 = icmp ne i8 %t82, 0
  br i1 %t83, label %bb28, label %bb29
bb28:
  store i32 13, ptr %l29
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l29, i64 4, i1 false)
  br label %bb1
bb29:
  %t84 = load i64, ptr %l1
  %t85 = load i64, ptr @"static std.systemerror.TAG_RESOURCES_EXHAUSTED"
  %t86 = icmp eq i64 %t84, %t85
  %t87 = zext i1 %t86 to i8
  store i8 %t87, ptr %l30
  %t88 = load i8, ptr %l30
  %t89 = icmp ne i8 %t88, 0
  br i1 %t89, label %bb30, label %bb31
bb30:
  store i32 14, ptr %l31
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l31, i64 4, i1 false)
  br label %bb1
bb31:
  %t90 = load i64, ptr %l1
  %t91 = load i64, ptr @"static std.systemerror.TAG_HOST_UNREACHABLE"
  %t92 = icmp eq i64 %t90, %t91
  %t93 = zext i1 %t92 to i8
  store i8 %t93, ptr %l32
  %t94 = load i8, ptr %l32
  %t95 = icmp ne i8 %t94, 0
  br i1 %t95, label %bb32, label %bb33
bb32:
  store i32 16, ptr %l33
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l33, i64 4, i1 false)
  br label %bb1
bb33:
  %t96 = load i64, ptr %l1
  %t97 = load i64, ptr @"static std.systemerror.TAG_NETWORK_UNREACHABLE"
  %t98 = icmp eq i64 %t96, %t97
  %t99 = zext i1 %t98 to i8
  store i8 %t99, ptr %l34
  %t100 = load i8, ptr %l34
  %t101 = icmp ne i8 %t100, 0
  br i1 %t101, label %bb34, label %bb35
bb34:
  store i32 17, ptr %l35
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l35, i64 4, i1 false)
  br label %bb1
bb35:
  %t102 = load i64, ptr %l1
  %t103 = load i64, ptr @"static std.systemerror.TAG_TIMED_OUT"
  %t104 = icmp eq i64 %t102, %t103
  %t105 = zext i1 %t104 to i8
  store i8 %t105, ptr %l36
  %t106 = load i8, ptr %l36
  %t107 = icmp ne i8 %t106, 0
  br i1 %t107, label %bb36, label %bb37
bb36:
  store i32 18, ptr %l37
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l37, i64 4, i1 false)
  br label %bb1
bb37:
  %t108 = load i64, ptr %l1
  %t109 = load i64, ptr @"static std.systemerror.TAG_HOST_DOWN"
  %t110 = icmp eq i64 %t108, %t109
  %t111 = zext i1 %t110 to i8
  store i8 %t111, ptr %l38
  %t112 = load i8, ptr %l38
  %t113 = icmp ne i8 %t112, 0
  br i1 %t113, label %bb38, label %bb39
bb38:
  store i32 19, ptr %l39
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l39, i64 4, i1 false)
  br label %bb1
bb39:
  %t114 = load i64, ptr %l1
  %t115 = load i64, ptr @"static std.systemerror.TAG_NETWORK_DOWN"
  %t116 = icmp eq i64 %t114, %t115
  %t117 = zext i1 %t116 to i8
  store i8 %t117, ptr %l40
  %t118 = load i8, ptr %l40
  %t119 = icmp ne i8 %t118, 0
  br i1 %t119, label %bb40, label %bb41
bb40:
  store i32 20, ptr %l41
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l41, i64 4, i1 false)
  br label %bb1
bb41:
  %t120 = load i64, ptr %l1
  %t121 = load i64, ptr @"static std.systemerror.TAG_INVALID_DESCRIPTOR"
  %t122 = icmp eq i64 %t120, %t121
  %t123 = zext i1 %t122 to i8
  store i8 %t123, ptr %l42
  %t124 = load i8, ptr %l42
  %t125 = icmp ne i8 %t124, 0
  br i1 %t125, label %bb42, label %bb43
bb42:
  store i32 21, ptr %l43
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l43, i64 4, i1 false)
  br label %bb1
bb43:
  %t126 = load i64, ptr %l1
  %t127 = load i64, ptr @"static std.systemerror.TAG_INPUT_OUTPUT_FAILED"
  %t128 = icmp eq i64 %t126, %t127
  %t129 = zext i1 %t128 to i8
  store i8 %t129, ptr %l44
  %t130 = load i8, ptr %l44
  %t131 = icmp ne i8 %t130, 0
  br i1 %t131, label %bb44, label %bb45
bb44:
  store i32 22, ptr %l45
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l45, i64 4, i1 false)
  br label %bb1
bb45:
  %t132 = load i64, ptr %l1
  %t133 = load i64, ptr @"static std.systemerror.TAG_NOT_EXECUTABLE"
  %t134 = icmp eq i64 %t132, %t133
  %t135 = zext i1 %t134 to i8
  store i8 %t135, ptr %l46
  %t136 = load i8, ptr %l46
  %t137 = icmp ne i8 %t136, 0
  br i1 %t137, label %bb46, label %bb47
bb46:
  store i32 24, ptr %l47
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l47, i64 4, i1 false)
  br label %bb1
bb47:
  %t138 = load i64, ptr %l1
  %t139 = load i64, ptr @"static std.systemerror.TAG_UNSUPPORTED"
  %t140 = icmp eq i64 %t138, %t139
  %t141 = zext i1 %t140 to i8
  store i8 %t141, ptr %l48
  %t142 = load i8, ptr %l48
  %t143 = icmp ne i8 %t142, 0
  br i1 %t143, label %bb48, label %bb49
bb48:
  store i32 27, ptr %l49
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l49, i64 4, i1 false)
  br label %bb1
bb49:
  %t144 = load i64, ptr %l1
  %t145 = load i64, ptr @"static std.systemerror.TAG_IS_DIRECTORY"
  %t146 = icmp eq i64 %t144, %t145
  %t147 = zext i1 %t146 to i8
  store i8 %t147, ptr %l50
  %t148 = load i8, ptr %l50
  %t149 = icmp ne i8 %t148, 0
  br i1 %t149, label %bb50, label %bb51
bb50:
  store i32 28, ptr %l51
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l51, i64 4, i1 false)
  br label %bb1
bb51:
  %t150 = load i64, ptr %l1
  %t151 = load i64, ptr @"static std.systemerror.TAG_NOT_DIRECTORY"
  %t152 = icmp eq i64 %t150, %t151
  %t153 = zext i1 %t152 to i8
  store i8 %t153, ptr %l52
  %t154 = load i8, ptr %l52
  %t155 = icmp ne i8 %t154, 0
  br i1 %t155, label %bb52, label %bb53
bb52:
  store i32 29, ptr %l53
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l53, i64 4, i1 false)
  br label %bb1
bb53:
  %t156 = load i64, ptr %l1
  %t157 = load i64, ptr @"static std.systemerror.TAG_DIRECTORY_NOT_EMPTY"
  %t158 = icmp eq i64 %t156, %t157
  %t159 = zext i1 %t158 to i8
  store i8 %t159, ptr %l54
  %t160 = load i8, ptr %l54
  %t161 = icmp ne i8 %t160, 0
  br i1 %t161, label %bb54, label %bb55
bb54:
  store i32 30, ptr %l55
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l55, i64 4, i1 false)
  br label %bb1
bb55:
  %t162 = load i64, ptr %l1
  %t163 = load i64, ptr @"static std.systemerror.TAG_DIFFERENT_FILE_SYSTEM"
  %t164 = icmp eq i64 %t162, %t163
  %t165 = zext i1 %t164 to i8
  store i8 %t165, ptr %l56
  %t166 = load i8, ptr %l56
  %t167 = icmp ne i8 %t166, 0
  br i1 %t167, label %bb56, label %bb57
bb56:
  store i32 31, ptr %l57
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l57, i64 4, i1 false)
  br label %bb1
bb57:
  %t168 = load i64, ptr %l1
  %t169 = load i64, ptr @"static std.systemerror.TAG_READ_ONLY_FILE_SYSTEM"
  %t170 = icmp eq i64 %t168, %t169
  %t171 = zext i1 %t170 to i8
  store i8 %t171, ptr %l58
  %t172 = load i8, ptr %l58
  %t173 = icmp ne i8 %t172, 0
  br i1 %t173, label %bb58, label %bb59
bb58:
  store i32 32, ptr %l59
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l59, i64 4, i1 false)
  br label %bb1
bb59:
  %t174 = load i64, ptr %l1
  %t175 = load i64, ptr @"static std.systemerror.TAG_STORAGE_FULL"
  %t176 = icmp eq i64 %t174, %t175
  %t177 = zext i1 %t176 to i8
  store i8 %t177, ptr %l60
  %t178 = load i8, ptr %l60
  %t179 = icmp ne i8 %t178, 0
  br i1 %t179, label %bb60, label %bb61
bb60:
  store i32 33, ptr %l61
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l61, i64 4, i1 false)
  br label %bb1
bb61:
  %t180 = load i64, ptr %l1
  %t181 = load i64, ptr @"static std.systemerror.TAG_FILE_TOO_LARGE"
  %t182 = icmp eq i64 %t180, %t181
  %t183 = zext i1 %t182 to i8
  store i8 %t183, ptr %l62
  %t184 = load i8, ptr %l62
  %t185 = icmp ne i8 %t184, 0
  br i1 %t185, label %bb62, label %bb63
bb62:
  store i32 34, ptr %l63
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l63, i64 4, i1 false)
  br label %bb1
bb63:
  store i32 15, ptr %l64
  call void @llvm.memcpy.p0.p0.i64(ptr align 4 %l0, ptr align 4 %l64, i64 4, i1 false)
  br label %bb1
}

define internal i64 @"saw std.systemerror.raw_code_behind(tag: Int)"(i64 %p1) #0 {
entry:
  %l0 = alloca i64, align 8
  %l1 = alloca i64, align 8
  %l2 = alloca i8, align 1
  %l3 = alloca i64, align 8
  store i64 %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load i64, ptr %l1
  %t1 = load i64, ptr @"static std.systemerror.TAG_UNSUPPORTED"
  %t2 = icmp eq i64 %t0, %t1
  %t3 = zext i1 %t2 to i8
  store i8 %t3, ptr %l2
  %t4 = load i8, ptr %l2
  %t5 = icmp ne i8 %t4, 0
  br i1 %t5, label %bb2, label %bb3
bb1:
  %t6 = call i64 @__saw_rt_last_raw_code()
  store i64 %t6, ptr %l3
  br label %bb4
bb2:
  store i64 0, ptr %l0
  %t7 = load i64, ptr %l0
  ret i64 %t7
bb3:
  br label %bb1
bb4:
  %t8 = load i64, ptr %l3
  store i64 %t8, ptr %l0
  %t9 = load i64, ptr %l0
  ret i64 %t9
}

define internal void @"saw drop glue String"(ptr noalias %p1) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  store ptr %t0, ptr %l2
  %t1 = load ptr, ptr %l2
  call void @"saw std.string.String.deinit()"(ptr %t1)
  br label %bb1
bb1:
  ret void
}

define internal void @"saw std.stringbuilder.StringBuilder.append_text(s: &String)"(ptr align 8 dereferenceable(24) %ret, ptr noalias %p1, ptr noalias %p2) #0 {
entry:
  %l0 = alloca [24 x i8], align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca ptr, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca ptr, align 8
  %l5 = alloca i64, align 8
  %l6 = alloca i8, align 1
  %l7 = alloca i64, align 8
  %l8 = alloca i64, align 8
  %l9 = alloca i64, align 8
  %l10 = alloca i64, align 8
  %l11 = alloca ptr, align 8
  %l12 = alloca i8, align 1
  %l13 = alloca i8, align 1
  %l14 = alloca ptr, align 8
  %l15 = alloca i64, align 8
  %l16 = alloca ptr, align 8
  %l17 = alloca i64, align 8
  %l18 = alloca ptr, align 8
  %l19 = alloca i64, align 8
  %l20 = alloca [16 x i8], align 8
  %l21 = alloca [24 x i8], align 8
  %l22 = alloca ptr, align 8
  %l23 = alloca ptr, align 8
  %l24 = alloca ptr, align 8
  %l25 = alloca i64, align 8
  %l26 = alloca ptr, align 8
  %l27 = alloca ptr, align 8
  %l28 = alloca i64, align 8
  %l29 = alloca i64, align 8
  store ptr %p1, ptr %l1
  store ptr %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l2
  store ptr %t0, ptr %l4
  %t1 = load ptr, ptr %l4
  %t2 = call i64 @"saw std.string.String.len()"(ptr %t1)
  store i64 %t2, ptr %l5
  br label %bb1
bb1:
  %t3 = load i64, ptr %l5
  store i64 %t3, ptr %l3
  %t4 = load i64, ptr %l3
  %t5 = icmp eq i64 %t4, 0
  %t6 = zext i1 %t5 to i8
  store i8 %t6, ptr %l6
  %t7 = load i8, ptr %l6
  %t8 = icmp ne i8 %t7, 0
  br i1 %t8, label %bb3, label %bb4
bb2:
  %t9 = load ptr, ptr %l1
  %t10 = getelementptr i8, ptr %t9, i64 16
  %t11 = load i64, ptr %t10
  %t12 = load i64, ptr %l3
  %t13 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t11, i64 %t12)
  %t14 = extractvalue { i64, i1 } %t13, 0
  %t15 = extractvalue { i64, i1 } %t13, 1
  br i1 %t15, label %check.0, label %checked.1
check.0:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 148)
  unreachable
checked.1:
  store i64 %t14, ptr %l8
  %t16 = load i64, ptr %l8
  %t17 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t16, i64 1)
  %t18 = extractvalue { i64, i1 } %t17, 0
  %t19 = extractvalue { i64, i1 } %t17, 1
  br i1 %t19, label %check.2, label %checked.3
check.2:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 148)
  unreachable
checked.3:
  store i64 %t18, ptr %l9
  %t20 = load i64, ptr %l9
  store i64 %t20, ptr %l7
  %t21 = load i64, ptr %l7
  store i64 %t21, ptr %l10
  %t22 = load ptr, ptr %l1
  store ptr %t22, ptr %l11
  %t23 = load ptr, ptr %l11
  %t24 = load i64, ptr %l10
  %t25 = call i8 @"saw std.stringbuilder.StringBuilder.reserve_bytes(wanted: Int)"(ptr %t23, i64 %t24)
  store i8 %t25, ptr %l12
  br label %bb6
bb3:
  store i32 0, ptr %l0
  %t26 = getelementptr i8, ptr %l0, i64 8
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 24, i1 false)
  ret void
bb4:
  br label %bb2
bb5:
  %t27 = load ptr, ptr %l1
  %t28 = load i8, ptr %t27
  %t29 = zext i8 %t28 to i64
  switch i64 %t29, label %nocase.4 [ i64 1, label %bb15 i64 0, label %bb16 ]
nocase.4:
  unreachable
bb6:
  %t30 = load i8, ptr %l12
  %t31 = xor i8 %t30, 1
  store i8 %t31, ptr %l13
  %t32 = load i8, ptr %l13
  %t33 = icmp ne i8 %t32, 0
  br i1 %t33, label %bb7, label %bb8
bb7:
  %t34 = load ptr, ptr %l1
  %t35 = getelementptr i8, ptr %t34, i64 32
  %t36 = load i8, ptr %t35
  %t37 = icmp ne i8 %t36, 0
  br i1 %t37, label %bb10, label %bb11
bb8:
  br label %bb5
bb9:
  %t38 = load i64, ptr %l7
  store i64 %t38, ptr %l17
  %t39 = load ptr, ptr %l1
  store ptr %t39, ptr %l18
  %t40 = load ptr, ptr %l18
  %t41 = load i64, ptr %l17
  %t42 = call i64 @"saw std.stringbuilder.StringBuilder.grow_target(wanted: Int)"(ptr %t40, i64 %t41)
  store i64 %t42, ptr %l19
  br label %bb13
bb10:
  %t43 = load ptr, ptr %l2
  store ptr %t43, ptr %l14
  %t44 = load i64, ptr %l3
  store i64 %t44, ptr %l15
  %t45 = load ptr, ptr %l1
  store ptr %t45, ptr %l16
  %t46 = load ptr, ptr %l16
  %t47 = load ptr, ptr %l14
  %t48 = load i64, ptr %l15
  call void @"saw std.stringbuilder.StringBuilder.overflow(s: &String, n: Int)"(ptr %t46, ptr %t47, i64 %t48)
  br label %bb12
bb11:
  br label %bb9
bb12:
  store i32 0, ptr %l0
  %t49 = getelementptr i8, ptr %l0, i64 8
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 24, i1 false)
  ret void
bb13:
  %t50 = load i64, ptr %l19
  store i64 %t50, ptr %l20
  %t51 = getelementptr i8, ptr %l20, i64 8
  store i64 1, ptr %t51
  store i32 1, ptr %l21
  %t52 = getelementptr i8, ptr %l21, i64 8
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %t52, ptr align 8 %l20, i64 16, i1 false)
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l0, ptr align 8 %l21, i64 24, i1 false)
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 24, i1 false)
  ret void
bb14:
  store i32 0, ptr %l0
  %t53 = getelementptr i8, ptr %l0, i64 8
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 24, i1 false)
  ret void
bb15:
  %t54 = load ptr, ptr %l1
  %t55 = getelementptr i8, ptr %t54, i64 8
  %t56 = load ptr, ptr %t55
  store ptr %t56, ptr %l22
  %t57 = load ptr, ptr %l2
  store ptr %t57, ptr %l23
  %t58 = load ptr, ptr %l23
  %t59 = call ptr @"saw std.string.String.c_bytes()"(ptr %t58)
  store ptr %t59, ptr %l24
  br label %bb17
bb16:
  br label %bb14
bb17:
  %t60 = load ptr, ptr %l1
  %t61 = getelementptr i8, ptr %t60, i64 16
  %t62 = load i64, ptr %t61
  store i64 %t62, ptr %l25
  %t63 = load ptr, ptr %l22
  %t64 = load i64, ptr %l25
  %t65 = mul i64 %t64, 1
  %t66 = getelementptr i8, ptr %t63, i64 %t65
  store ptr %t66, ptr %l26
  %t67 = load ptr, ptr %l26
  store ptr %t67, ptr %l27
  %t68 = load ptr, ptr %l24
  %t69 = load ptr, ptr %l27
  %t70 = load i64, ptr %l3
  call void @"saw std.mem.copy_bytes(source: UnsafePointer<Int8>, target: UnsafePointer<Int8>, count: Int)"(ptr %t68, ptr %t69, i64 %t70)
  br label %bb18
bb18:
  %t71 = load ptr, ptr %l1
  %t72 = getelementptr i8, ptr %t71, i64 16
  %t73 = load i64, ptr %t72
  %t74 = load i64, ptr %l3
  %t75 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t73, i64 %t74)
  %t76 = extractvalue { i64, i1 } %t75, 0
  %t77 = extractvalue { i64, i1 } %t75, 1
  br i1 %t77, label %check.5, label %checked.6
check.5:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 158)
  unreachable
checked.6:
  store i64 %t76, ptr %l28
  %t78 = load ptr, ptr %l1
  %t79 = getelementptr i8, ptr %t78, i64 16
  %t80 = load i64, ptr %l28
  store i64 %t80, ptr %t79
  %t81 = load ptr, ptr %l1
  %t82 = getelementptr i8, ptr %t81, i64 16
  %t83 = load i64, ptr %t82
  store i64 %t83, ptr %l29
  %t84 = load ptr, ptr %l22
  %t85 = load i64, ptr %l29
  %t86 = mul i64 %t85, 1
  %t87 = getelementptr i8, ptr %t84, i64 %t86
  store i8 0, ptr %t87
  br label %bb14
}

define internal void @"saw std.systemerror.append_subject(into: &var std.stringbuilder.StringBuilder, subject: String)"(ptr noalias %p1, ptr align 8 dereferenceable(8) %p2) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca [8 x i8], align 8
  %l3 = alloca i8, align 1
  %l4 = alloca i64, align 8
  %l5 = alloca i64, align 8
  %l6 = alloca ptr, align 8
  %l7 = alloca i64, align 8
  %l8 = alloca i8, align 1
  %l9 = alloca i64, align 8
  %l10 = alloca ptr, align 8
  %l11 = alloca i8, align 1
  %l12 = alloca i8, align 1
  %l13 = alloca i8, align 1
  %l14 = alloca i64, align 8
  %l15 = alloca ptr, align 8
  %l16 = alloca [8 x i8], align 8
  %l17 = alloca ptr, align 8
  %l18 = alloca [24 x i8], align 8
  %l19 = alloca [0 x i8], align 1
  %l20 = alloca i64, align 8
  %l21 = alloca i64, align 8
  %l22 = alloca ptr, align 8
  %l23 = alloca i64, align 8
  %l24 = alloca i8, align 1
  %l25 = alloca i8, align 1
  %l26 = alloca i64, align 8
  %l27 = alloca ptr, align 8
  %l28 = alloca i8, align 1
  %l29 = alloca i8, align 1
  %l30 = alloca i8, align 1
  %l31 = alloca ptr, align 8
  %l32 = alloca [24 x i8], align 8
  %l33 = alloca [0 x i8], align 1
  %l34 = alloca i8, align 1
  %l35 = alloca ptr, align 8
  %l36 = alloca [24 x i8], align 8
  %l37 = alloca [0 x i8], align 1
  %l38 = alloca i64, align 8
  %t61 = alloca [8 x i8], align 8
  store ptr %p1, ptr %l1
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l2, ptr align 8 %p2, i64 8, i1 false)
  br label %bb0
bb0:
  store i8 1, ptr %l3
  store i64 0, ptr %l4
  br label %bb1
bb1:
  %t0 = load i64, ptr %l4
  store i64 %t0, ptr %l5
  store ptr %l2, ptr %l6
  %t1 = load ptr, ptr %l6
  %t2 = call i64 @"saw std.string.String.len()"(ptr %t1)
  store i64 %t2, ptr %l7
  br label %bb3
bb2:
  %t3 = load i8, ptr %l3
  %t4 = icmp ne i8 %t3, 0
  br i1 %t4, label %bb11, label %bb12
bb3:
  %t5 = load i64, ptr %l5
  %t6 = load i64, ptr %l7
  %t7 = icmp slt i64 %t5, %t6
  %t8 = zext i1 %t7 to i8
  store i8 %t8, ptr %l8
  %t9 = load i8, ptr %l8
  %t10 = icmp ne i8 %t9, 0
  br i1 %t10, label %bb4, label %bb2
bb4:
  br label %bb5
bb5:
  %t11 = load i64, ptr %l4
  store i64 %t11, ptr %l9
  store ptr %l2, ptr %l10
  %t12 = load ptr, ptr %l10
  %t13 = load i64, ptr %l9
  %t14 = call i8 @"saw std.string.String.byte_at(index: Int)"(ptr %t12, i64 %t13)
  store i8 %t14, ptr %l11
  br label %bb7
bb6:
  %t15 = load i64, ptr %l4
  %t16 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t15, i64 1)
  %t17 = extractvalue { i64, i1 } %t16, 0
  %t18 = extractvalue { i64, i1 } %t16, 1
  br i1 %t18, label %check.0, label %checked.1
check.0:
  call void @__saw_fail_overflow(ptr @.bytes.11, i64 15, i64 414)
  unreachable
checked.1:
  store i64 %t17, ptr %l14
  %t19 = load i64, ptr %l14
  store i64 %t19, ptr %l4
  br label %bb1
bb7:
  %t20 = load i8, ptr %l11
  store i8 %t20, ptr %l12
  %t21 = load i8, ptr %l12
  %t22 = icmp eq i8 %t21, 0
  %t23 = zext i1 %t22 to i8
  store i8 %t23, ptr %l13
  %t24 = load i8, ptr %l13
  %t25 = icmp ne i8 %t24, 0
  br i1 %t25, label %bb8, label %bb9
bb8:
  store i8 0, ptr %l3
  br label %bb6
bb9:
  br label %bb6
bb10:
  store i64 0, ptr %l20
  br label %bb15
bb11:
  store ptr %l2, ptr %l15
  %t26 = load ptr, ptr %l15
  call void @"saw std.string.String.copy()"(ptr %l16, ptr %t26)
  br label %bb13
bb12:
  br label %bb10
bb13:
  %t27 = load ptr, ptr %l1
  store ptr %t27, ptr %l17
  %t28 = load ptr, ptr %l17
  call void @"saw std.stringbuilder.StringBuilder.append(s: String)"(ptr %l18, ptr %t28, ptr %l16)
  br label %bb14
bb14:
  %t29 = load i32, ptr %l18
  %t30 = zext i32 %t29 to i64
  %t31 = icmp eq i64 %t30, 0
  br i1 %t31, label %forced.2, label %unforced.3
unforced.3:
  %t32 = getelementptr i8, ptr %l18, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.11, i64 15, i64 417, ptr %t32)
  unreachable
forced.2:
  %t33 = getelementptr i8, ptr %l18, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l18)
  call void @"saw drop glue String"(ptr %l2)
  ret void
bb15:
  %t34 = load i64, ptr %l20
  store i64 %t34, ptr %l21
  store ptr %l2, ptr %l22
  %t35 = load ptr, ptr %l22
  %t36 = call i64 @"saw std.string.String.len()"(ptr %t35)
  store i64 %t36, ptr %l23
  br label %bb17
bb16:
  call void @"saw drop glue String"(ptr %l2)
  ret void
bb17:
  %t37 = load i64, ptr %l21
  %t38 = load i64, ptr %l23
  %t39 = icmp slt i64 %t37, %t38
  %t40 = zext i1 %t39 to i8
  store i8 %t40, ptr %l24
  %t41 = load i8, ptr %l24
  %t42 = icmp ne i8 %t41, 0
  br i1 %t42, label %bb18, label %bb16
bb18:
  br label %bb19
bb19:
  %t43 = load i64, ptr %l20
  store i64 %t43, ptr %l26
  store ptr %l2, ptr %l27
  %t44 = load ptr, ptr %l27
  %t45 = load i64, ptr %l26
  %t46 = call i8 @"saw std.string.String.byte_at(index: Int)"(ptr %t44, i64 %t45)
  store i8 %t46, ptr %l28
  br label %bb20
bb20:
  %t47 = load i8, ptr %l28
  store i8 %t47, ptr %l25
  %t48 = load i8, ptr %l25
  store i8 %t48, ptr %l29
  %t49 = load i8, ptr %l29
  %t50 = icmp eq i8 %t49, 0
  %t51 = zext i1 %t50 to i8
  store i8 %t51, ptr %l30
  %t52 = load i8, ptr %l30
  %t53 = icmp ne i8 %t52, 0
  br i1 %t53, label %bb22, label %bb23
bb21:
  %t54 = load i64, ptr %l20
  %t55 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t54, i64 1)
  %t56 = extractvalue { i64, i1 } %t55, 0
  %t57 = extractvalue { i64, i1 } %t55, 1
  br i1 %t57, label %check.4, label %checked.5
check.4:
  call void @__saw_fail_overflow(ptr @.bytes.11, i64 15, i64 428)
  unreachable
checked.5:
  store i64 %t56, ptr %l38
  %t58 = load i64, ptr %l38
  store i64 %t58, ptr %l20
  br label %bb15
bb22:
  %t59 = load ptr, ptr %l1
  store ptr %t59, ptr %l31
  %t60 = load ptr, ptr %l31
  %t62 = getelementptr i8, ptr @.bytes.17, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %t61, ptr %t62)
  call void @"saw std.stringbuilder.StringBuilder.append(s: String)"(ptr %l32, ptr %t60, ptr %t61)
  br label %bb24
bb23:
  %t63 = load i8, ptr %l25
  store i8 %t63, ptr %l34
  %t64 = load ptr, ptr %l1
  store ptr %t64, ptr %l35
  %t65 = load ptr, ptr %l35
  %t66 = load i8, ptr %l34
  call void @"saw std.stringbuilder.StringBuilder.append(b: Byte)"(ptr %l36, ptr %t65, i8 %t66)
  br label %bb25
bb24:
  %t67 = load i32, ptr %l32
  %t68 = zext i32 %t67 to i64
  %t69 = icmp eq i64 %t68, 0
  br i1 %t69, label %forced.6, label %unforced.7
unforced.7:
  %t70 = getelementptr i8, ptr %l32, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.11, i64 15, i64 424, ptr %t70)
  unreachable
forced.6:
  %t71 = getelementptr i8, ptr %l32, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l32)
  br label %bb21
bb25:
  %t72 = load i32, ptr %l36
  %t73 = zext i32 %t72 to i64
  %t74 = icmp eq i64 %t73, 0
  br i1 %t74, label %forced.8, label %unforced.9
unforced.9:
  %t75 = getelementptr i8, ptr %l36, i64 8
  call void @"saw try failure std.alloc.AllocError"(ptr @.bytes.11, i64 15, i64 426, ptr %t75)
  unreachable
forced.8:
  %t76 = getelementptr i8, ptr %l36, i64 8
  call void @"saw drop glue Result<Void, std.alloc.AllocError>"(ptr %l36)
  br label %bb21
}

define internal void @"saw std.systemerror.SystemErrorKind.describe()"(ptr align 8 dereferenceable(8) %ret, ptr noalias %p1) #0 {
entry:
  %l0 = alloca [8 x i8], align 8
  %l1 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = load i32, ptr %t0
  %t2 = zext i32 %t1 to i64
  switch i64 %t2, label %nocase.0 [ i64 0, label %bb2 i64 1, label %bb3 i64 2, label %bb4 i64 3, label %bb5 i64 4, label %bb6 i64 5, label %bb7 i64 6, label %bb8 i64 7, label %bb9 i64 8, label %bb10 i64 9, label %bb11 i64 10, label %bb12 i64 11, label %bb13 i64 12, label %bb14 i64 13, label %bb15 i64 14, label %bb16 i64 15, label %bb17 i64 16, label %bb18 i64 17, label %bb19 i64 18, label %bb20 i64 19, label %bb21 i64 20, label %bb22 i64 21, label %bb23 i64 22, label %bb24 i64 23, label %bb25 i64 24, label %bb26 i64 25, label %bb27 i64 26, label %bb28 i64 27, label %bb29 i64 28, label %bb30 i64 29, label %bb31 i64 30, label %bb32 i64 31, label %bb33 i64 32, label %bb34 i64 33, label %bb35 i64 34, label %bb36 ]
nocase.0:
  unreachable
bb1:
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 8, i1 false)
  ret void
bb2:
  br label %bb37
bb3:
  br label %bb38
bb4:
  br label %bb39
bb5:
  br label %bb40
bb6:
  br label %bb41
bb7:
  br label %bb42
bb8:
  br label %bb43
bb9:
  br label %bb44
bb10:
  br label %bb45
bb11:
  br label %bb46
bb12:
  br label %bb47
bb13:
  br label %bb48
bb14:
  br label %bb49
bb15:
  br label %bb50
bb16:
  br label %bb51
bb17:
  br label %bb52
bb18:
  br label %bb53
bb19:
  br label %bb54
bb20:
  br label %bb55
bb21:
  br label %bb56
bb22:
  br label %bb57
bb23:
  br label %bb58
bb24:
  br label %bb59
bb25:
  br label %bb60
bb26:
  br label %bb61
bb27:
  br label %bb62
bb28:
  br label %bb63
bb29:
  br label %bb64
bb30:
  br label %bb65
bb31:
  br label %bb66
bb32:
  br label %bb67
bb33:
  br label %bb68
bb34:
  br label %bb69
bb35:
  br label %bb70
bb36:
  br label %bb71
bb37:
  %t3 = getelementptr i8, ptr @.bytes.18, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t3)
  br label %bb1
bb38:
  %t4 = getelementptr i8, ptr @.bytes.19, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t4)
  br label %bb1
bb39:
  %t5 = getelementptr i8, ptr @.bytes.20, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t5)
  br label %bb1
bb40:
  %t6 = getelementptr i8, ptr @.bytes.21, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t6)
  br label %bb1
bb41:
  %t7 = getelementptr i8, ptr @.bytes.22, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t7)
  br label %bb1
bb42:
  %t8 = getelementptr i8, ptr @.bytes.23, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t8)
  br label %bb1
bb43:
  %t9 = getelementptr i8, ptr @.bytes.24, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t9)
  br label %bb1
bb44:
  %t10 = getelementptr i8, ptr @.bytes.25, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t10)
  br label %bb1
bb45:
  %t11 = getelementptr i8, ptr @.bytes.26, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t11)
  br label %bb1
bb46:
  %t12 = getelementptr i8, ptr @.bytes.27, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t12)
  br label %bb1
bb47:
  %t13 = getelementptr i8, ptr @.bytes.28, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t13)
  br label %bb1
bb48:
  %t14 = getelementptr i8, ptr @.bytes.29, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t14)
  br label %bb1
bb49:
  %t15 = getelementptr i8, ptr @.bytes.30, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t15)
  br label %bb1
bb50:
  %t16 = getelementptr i8, ptr @.bytes.31, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t16)
  br label %bb1
bb51:
  %t17 = getelementptr i8, ptr @.bytes.32, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t17)
  br label %bb1
bb52:
  %t18 = getelementptr i8, ptr @.bytes.33, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t18)
  br label %bb1
bb53:
  %t19 = getelementptr i8, ptr @.bytes.34, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t19)
  br label %bb1
bb54:
  %t20 = getelementptr i8, ptr @.bytes.35, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t20)
  br label %bb1
bb55:
  %t21 = getelementptr i8, ptr @.bytes.36, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t21)
  br label %bb1
bb56:
  %t22 = getelementptr i8, ptr @.bytes.37, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t22)
  br label %bb1
bb57:
  %t23 = getelementptr i8, ptr @.bytes.38, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t23)
  br label %bb1
bb58:
  %t24 = getelementptr i8, ptr @.bytes.39, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t24)
  br label %bb1
bb59:
  %t25 = getelementptr i8, ptr @.bytes.40, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t25)
  br label %bb1
bb60:
  %t26 = getelementptr i8, ptr @.bytes.41, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t26)
  br label %bb1
bb61:
  %t27 = getelementptr i8, ptr @.bytes.42, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t27)
  br label %bb1
bb62:
  %t28 = getelementptr i8, ptr @.bytes.43, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t28)
  br label %bb1
bb63:
  %t29 = getelementptr i8, ptr @.bytes.44, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t29)
  br label %bb1
bb64:
  %t30 = getelementptr i8, ptr @.bytes.45, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t30)
  br label %bb1
bb65:
  %t31 = getelementptr i8, ptr @.bytes.46, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t31)
  br label %bb1
bb66:
  %t32 = getelementptr i8, ptr @.bytes.47, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t32)
  br label %bb1
bb67:
  %t33 = getelementptr i8, ptr @.bytes.48, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t33)
  br label %bb1
bb68:
  %t34 = getelementptr i8, ptr @.bytes.49, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t34)
  br label %bb1
bb69:
  %t35 = getelementptr i8, ptr @.bytes.50, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t35)
  br label %bb1
bb70:
  %t36 = getelementptr i8, ptr @.bytes.51, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t36)
  br label %bb1
bb71:
  %t37 = getelementptr i8, ptr @.bytes.52, i64 16
  call void @"saw std.string.string_literal(bytes: UnsafePointer<Int8>)"(ptr %l0, ptr %t37)
  br label %bb1
}

define internal void @"saw drop glue String?"(ptr noalias %p1) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = load i8, ptr %t0
  %t2 = zext i8 %t1 to i64
  switch i64 %t2, label %nocase.0 [ i64 1, label %bb2 i64 0, label %bb3 ]
nocase.0:
  unreachable
bb1:
  ret void
bb2:
  %t3 = load ptr, ptr %l1
  %t4 = getelementptr i8, ptr %t3, i64 8
  call void @"saw drop glue String"(ptr %t4)
  br label %bb1
bb3:
  br label %bb1
}

define internal void @"saw std.alloc.GlobalAllocator.dealloc(ptr: UnsafePointer<Int8>, size: Int, align: Int)"(ptr noalias %p1, ptr %p2, i64 %p3, i64 %p4) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca ptr, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca i64, align 8
  store ptr %p1, ptr %l1
  store ptr %p2, ptr %l2
  store i64 %p3, ptr %l3
  store i64 %p4, ptr %l4
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l2
  %t1 = load i64, ptr %l3
  %t2 = load i64, ptr %l4
  call void @__saw_rt_dealloc(ptr %t0, i64 %t1, i64 %t2)
  br label %bb1
bb1:
  ret void
}

define internal void @"saw std.stringbuilder.StringBuilder.append_decimal(value: Int)"(ptr align 8 dereferenceable(24) %ret, ptr noalias %p1, i64 %p2) #0 {
entry:
  %l0 = alloca [24 x i8], align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca i8, align 1
  %l5 = alloca i64, align 8
  %l6 = alloca i64, align 8
  %l7 = alloca i64, align 8
  %l8 = alloca i64, align 8
  %l9 = alloca i64, align 8
  %l10 = alloca i8, align 1
  %l11 = alloca i64, align 8
  %l12 = alloca i64, align 8
  %l13 = alloca i64, align 8
  %l14 = alloca i64, align 8
  %l15 = alloca i8, align 1
  %l16 = alloca i64, align 8
  %l17 = alloca i64, align 8
  %l18 = alloca i64, align 8
  %l19 = alloca i64, align 8
  %l20 = alloca i8, align 1
  %l21 = alloca i64, align 8
  %l22 = alloca ptr, align 8
  %l23 = alloca i8, align 1
  %l24 = alloca i8, align 1
  %l25 = alloca i8, align 1
  %l26 = alloca i64, align 8
  %l27 = alloca ptr, align 8
  %l28 = alloca i64, align 8
  %l29 = alloca [16 x i8], align 8
  %l30 = alloca [24 x i8], align 8
  %l31 = alloca i8, align 1
  %l32 = alloca i64, align 8
  %l33 = alloca ptr, align 8
  %l34 = alloca i8, align 1
  %l35 = alloca i64, align 8
  %l36 = alloca i64, align 8
  %l37 = alloca i64, align 8
  %l38 = alloca i64, align 8
  %l39 = alloca i64, align 8
  %l40 = alloca ptr, align 8
  %l41 = alloca i64, align 8
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load i64, ptr %l2
  %t1 = icmp slt i64 %t0, 0
  %t2 = zext i1 %t1 to i8
  store i8 %t2, ptr %l4
  %t3 = load i8, ptr %l4
  %t4 = icmp ne i8 %t3, 0
  br i1 %t4, label %bb2, label %bb3
bb1:
  store i64 1, ptr %l6
  store i64 1, ptr %l7
  %t5 = load i64, ptr %l3
  store i64 %t5, ptr %l8
  br label %bb4
bb2:
  %t6 = load i64, ptr %l2
  store i64 %t6, ptr %l3
  br label %bb1
bb3:
  %t7 = load i64, ptr %l2
  %t8 = call { i64, i1 } @llvm.ssub.with.overflow.i64(i64 0, i64 %t7)
  %t9 = extractvalue { i64, i1 } %t8, 0
  %t10 = extractvalue { i64, i1 } %t8, 1
  br i1 %t10, label %check.0, label %checked.1
check.0:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 279)
  unreachable
checked.1:
  store i64 %t9, ptr %l5
  %t11 = load i64, ptr %l5
  store i64 %t11, ptr %l3
  br label %bb1
bb4:
  store i64 -10, ptr %l9
  %t12 = load i64, ptr %l8
  %t13 = load i64, ptr %l9
  %t14 = icmp sle i64 %t12, %t13
  %t15 = zext i1 %t14 to i8
  store i8 %t15, ptr %l10
  %t16 = load i8, ptr %l10
  %t17 = icmp ne i8 %t16, 0
  br i1 %t17, label %bb6, label %bb5
bb5:
  %t18 = load i64, ptr %l2
  %t19 = icmp slt i64 %t18, 0
  %t20 = zext i1 %t19 to i8
  store i8 %t20, ptr %l15
  %t21 = load i8, ptr %l15
  %t22 = icmp ne i8 %t21, 0
  br i1 %t22, label %bb9, label %bb10
bb6:
  br label %bb7
bb7:
  %t23 = load i64, ptr %l8
  %t24 = icmp eq i64 10, 0
  br i1 %t24, label %check.2, label %checked.3
check.2:
  call void @__saw_fail_divide(ptr @.bytes.5, i64 17, i64 284)
  unreachable
checked.3:
  %t25 = icmp eq i64 %t23, -9223372036854775808
  %t26 = icmp eq i64 10, -1
  %t27 = and i1 %t25, %t26
  br i1 %t27, label %check.4, label %checked.5
check.4:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 284)
  unreachable
checked.5:
  %t28 = sdiv i64 %t23, 10
  store i64 %t28, ptr %l11
  %t29 = load i64, ptr %l11
  store i64 %t29, ptr %l8
  %t30 = load i64, ptr %l7
  %t31 = call { i64, i1 } @llvm.smul.with.overflow.i64(i64 %t30, i64 10)
  %t32 = extractvalue { i64, i1 } %t31, 0
  %t33 = extractvalue { i64, i1 } %t31, 1
  br i1 %t33, label %check.6, label %checked.7
check.6:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 285)
  unreachable
checked.7:
  store i64 %t32, ptr %l12
  %t34 = load i64, ptr %l12
  store i64 %t34, ptr %l7
  %t35 = load i64, ptr %l6
  %t36 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t35, i64 1)
  %t37 = extractvalue { i64, i1 } %t36, 0
  %t38 = extractvalue { i64, i1 } %t36, 1
  br i1 %t38, label %check.8, label %checked.9
check.8:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 286)
  unreachable
checked.9:
  store i64 %t37, ptr %l13
  %t39 = load i64, ptr %l13
  store i64 %t39, ptr %l6
  br label %bb4
bb8:
  %t40 = load ptr, ptr %l1
  %t41 = getelementptr i8, ptr %t40, i64 16
  %t42 = load i64, ptr %t41
  %t43 = load i64, ptr %l14
  %t44 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t42, i64 %t43)
  %t45 = extractvalue { i64, i1 } %t44, 0
  %t46 = extractvalue { i64, i1 } %t44, 1
  br i1 %t46, label %check.10, label %checked.11
check.10:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 289)
  unreachable
checked.11:
  store i64 %t45, ptr %l17
  %t47 = load i64, ptr %l17
  %t48 = load i64, ptr %l6
  %t49 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t47, i64 %t48)
  %t50 = extractvalue { i64, i1 } %t49, 0
  %t51 = extractvalue { i64, i1 } %t49, 1
  br i1 %t51, label %check.12, label %checked.13
check.12:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 289)
  unreachable
checked.13:
  store i64 %t50, ptr %l18
  %t52 = load i64, ptr %l18
  %t53 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t52, i64 1)
  %t54 = extractvalue { i64, i1 } %t53, 0
  %t55 = extractvalue { i64, i1 } %t53, 1
  br i1 %t55, label %check.14, label %checked.15
check.14:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 289)
  unreachable
checked.15:
  store i64 %t54, ptr %l19
  %t56 = load i64, ptr %l19
  store i64 %t56, ptr %l16
  %t57 = load i64, ptr %l16
  store i64 %t57, ptr %l21
  %t58 = load ptr, ptr %l1
  store ptr %t58, ptr %l22
  %t59 = load ptr, ptr %l22
  %t60 = load i64, ptr %l21
  %t61 = call i8 @"saw std.stringbuilder.StringBuilder.reserve_bytes(wanted: Int)"(ptr %t59, i64 %t60)
  store i8 %t61, ptr %l23
  br label %bb13
bb9:
  store i64 1, ptr %l14
  br label %bb8
bb10:
  store i64 0, ptr %l14
  br label %bb8
bb11:
  %t62 = load i64, ptr %l2
  %t63 = icmp slt i64 %t62, 0
  %t64 = zext i1 %t63 to i8
  store i8 %t64, ptr %l31
  %t65 = load i8, ptr %l31
  %t66 = icmp ne i8 %t65, 0
  br i1 %t66, label %bb20, label %bb21
bb12:
  %t67 = load i8, ptr %l20
  %t68 = icmp ne i8 %t67, 0
  br i1 %t68, label %bb16, label %bb17
bb13:
  %t69 = load i8, ptr %l23
  %t70 = xor i8 %t69, 1
  store i8 %t70, ptr %l24
  %t71 = load i8, ptr %l24
  %t72 = icmp ne i8 %t71, 0
  br i1 %t72, label %bb14, label %bb15
bb14:
  %t73 = load ptr, ptr %l1
  %t74 = getelementptr i8, ptr %t73, i64 32
  %t75 = load i8, ptr %t74
  %t76 = xor i8 %t75, 1
  store i8 %t76, ptr %l25
  %t77 = load i8, ptr %l25
  store i8 %t77, ptr %l20
  br label %bb12
bb15:
  store i8 0, ptr %l20
  br label %bb12
bb16:
  %t78 = load i64, ptr %l16
  store i64 %t78, ptr %l26
  %t79 = load ptr, ptr %l1
  store ptr %t79, ptr %l27
  %t80 = load ptr, ptr %l27
  %t81 = load i64, ptr %l26
  %t82 = call i64 @"saw std.stringbuilder.StringBuilder.grow_target(wanted: Int)"(ptr %t80, i64 %t81)
  store i64 %t82, ptr %l28
  br label %bb18
bb17:
  br label %bb11
bb18:
  %t83 = load i64, ptr %l28
  store i64 %t83, ptr %l29
  %t84 = getelementptr i8, ptr %l29, i64 8
  store i64 1, ptr %t84
  store i32 1, ptr %l30
  %t85 = getelementptr i8, ptr %l30, i64 8
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %t85, ptr align 8 %l29, i64 16, i1 false)
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l0, ptr align 8 %l30, i64 24, i1 false)
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 24, i1 false)
  ret void
bb19:
  br label %bb23
bb20:
  %t86 = load i64, ptr @"static std.stringbuilder.MINUS_SIGN"
  store i64 %t86, ptr %l32
  %t87 = load ptr, ptr %l1
  store ptr %t87, ptr %l33
  %t88 = load ptr, ptr %l33
  %t89 = load i64, ptr %l32
  call void @"saw std.stringbuilder.StringBuilder.place_byte(b: Int)"(ptr %t88, i64 %t89)
  br label %bb22
bb21:
  br label %bb19
bb22:
  br label %bb19
bb23:
  %t90 = load i64, ptr %l7
  %t91 = icmp sgt i64 %t90, 0
  %t92 = zext i1 %t91 to i8
  store i8 %t92, ptr %l34
  %t93 = load i8, ptr %l34
  %t94 = icmp ne i8 %t93, 0
  br i1 %t94, label %bb25, label %bb24
bb24:
  store i32 0, ptr %l0
  %t95 = getelementptr i8, ptr %l0, i64 8
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 24, i1 false)
  ret void
bb25:
  br label %bb26
bb26:
  %t96 = load i64, ptr %l3
  %t97 = load i64, ptr %l7
  %t98 = icmp eq i64 %t97, 0
  br i1 %t98, label %check.16, label %checked.17
check.16:
  call void @__saw_fail_divide(ptr @.bytes.5, i64 17, i64 297)
  unreachable
checked.17:
  %t99 = icmp eq i64 %t96, -9223372036854775808
  %t100 = icmp eq i64 %t97, -1
  %t101 = and i1 %t99, %t100
  br i1 %t101, label %check.18, label %checked.19
check.18:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 297)
  unreachable
checked.19:
  %t102 = sdiv i64 %t96, %t97
  store i64 %t102, ptr %l36
  %t103 = load i64, ptr %l36
  %t104 = icmp eq i64 10, 0
  br i1 %t104, label %check.20, label %checked.21
check.20:
  call void @__saw_fail_divide(ptr @.bytes.5, i64 17, i64 297)
  unreachable
checked.21:
  %t105 = icmp eq i64 %t103, -9223372036854775808
  %t106 = icmp eq i64 10, -1
  %t107 = and i1 %t105, %t106
  br i1 %t107, label %check.22, label %checked.23
check.22:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 297)
  unreachable
checked.23:
  %t108 = srem i64 %t103, 10
  store i64 %t108, ptr %l37
  %t109 = load i64, ptr %l37
  %t110 = call { i64, i1 } @llvm.ssub.with.overflow.i64(i64 0, i64 %t109)
  %t111 = extractvalue { i64, i1 } %t110, 0
  %t112 = extractvalue { i64, i1 } %t110, 1
  br i1 %t112, label %check.24, label %checked.25
check.24:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 297)
  unreachable
checked.25:
  store i64 %t111, ptr %l38
  %t113 = load i64, ptr %l38
  store i64 %t113, ptr %l35
  %t114 = load i64, ptr @"static std.stringbuilder.ASCII_ZERO"
  %t115 = load i64, ptr %l35
  %t116 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t114, i64 %t115)
  %t117 = extractvalue { i64, i1 } %t116, 0
  %t118 = extractvalue { i64, i1 } %t116, 1
  br i1 %t118, label %check.26, label %checked.27
check.26:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 298)
  unreachable
checked.27:
  store i64 %t117, ptr %l39
  %t119 = load ptr, ptr %l1
  store ptr %t119, ptr %l40
  %t120 = load ptr, ptr %l40
  %t121 = load i64, ptr %l39
  call void @"saw std.stringbuilder.StringBuilder.place_byte(b: Int)"(ptr %t120, i64 %t121)
  br label %bb27
bb27:
  %t122 = load i64, ptr %l7
  %t123 = icmp eq i64 10, 0
  br i1 %t123, label %check.28, label %checked.29
check.28:
  call void @__saw_fail_divide(ptr @.bytes.5, i64 17, i64 299)
  unreachable
checked.29:
  %t124 = icmp eq i64 %t122, -9223372036854775808
  %t125 = icmp eq i64 10, -1
  %t126 = and i1 %t124, %t125
  br i1 %t126, label %check.30, label %checked.31
check.30:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 299)
  unreachable
checked.31:
  %t127 = sdiv i64 %t122, 10
  store i64 %t127, ptr %l41
  %t128 = load i64, ptr %l41
  store i64 %t128, ptr %l7
  br label %bb23
}

define internal void @"saw std.string.String.deinit()"(ptr noalias %p1) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca ptr, align 8
  %l3 = alloca ptr, align 8
  %l4 = alloca ptr, align 8
  %l5 = alloca i64, align 8
  %l6 = alloca ptr, align 8
  %l7 = alloca ptr, align 8
  %l8 = alloca i64, align 8
  %l9 = alloca i8, align 1
  %l10 = alloca i64, align 8
  %l11 = alloca i64, align 8
  %l12 = alloca i8, align 1
  %l13 = alloca i8, align 1
  %l14 = alloca i64, align 8
  %l15 = alloca i64, align 8
  %l16 = alloca i64, align 8
  %l17 = alloca i64, align 8
  %l18 = alloca ptr, align 8
  %l19 = alloca ptr, align 8
  %l20 = alloca ptr, align 8
  %l21 = alloca i64, align 8
  %l22 = alloca i64, align 8
  %l23 = alloca i64, align 8
  %l24 = alloca i64, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = load ptr, ptr %t0
  store ptr %t1, ptr %l3
  %t2 = load ptr, ptr %l3
  store ptr %t2, ptr %l2
  %t3 = load i64, ptr @"static std.string.REFCOUNT_SLOT"
  store i64 %t3, ptr %l5
  %t4 = load ptr, ptr %l2
  %t5 = load i64, ptr %l5
  %t6 = mul i64 %t5, 8
  %t7 = getelementptr i8, ptr %t4, i64 %t6
  store ptr %t7, ptr %l6
  %t8 = load ptr, ptr %l6
  store ptr %t8, ptr %l7
  %t9 = load ptr, ptr %l7
  store ptr %t9, ptr %l4
  %t10 = load ptr, ptr %l4
  %t11 = load atomic i64, ptr %t10 monotonic, align 8
  store i64 %t11, ptr %l8
  br label %bb2
bb1:
  %t12 = load ptr, ptr %l4
  %t13 = atomicrmw sub ptr %t12, i64 1 release
  store i64 %t13, ptr %l11
  br label %bb5
bb2:
  %t14 = load i64, ptr %l8
  %t15 = load i64, ptr @"static std.string.IMMORTAL"
  %t16 = icmp eq i64 %t14, %t15
  %t17 = zext i1 %t16 to i8
  store i8 %t17, ptr %l9
  %t18 = load i8, ptr %l9
  %t19 = icmp ne i8 %t18, 0
  br i1 %t19, label %bb3, label %bb4
bb3:
  ret void
bb4:
  br label %bb1
bb5:
  %t20 = load i64, ptr %l11
  store i64 %t20, ptr %l10
  %t21 = load i64, ptr %l10
  %t22 = icmp slt i64 %t21, 1
  %t23 = zext i1 %t22 to i8
  store i8 %t23, ptr %l12
  %t24 = load i8, ptr %l12
  %t25 = icmp ne i8 %t24, 0
  br i1 %t25, label %bb7, label %bb8
bb6:
  %t26 = load i64, ptr %l10
  %t27 = icmp eq i64 %t26, 1
  %t28 = zext i1 %t27 to i8
  store i8 %t28, ptr %l13
  %t29 = load i8, ptr %l13
  %t30 = icmp ne i8 %t29, 0
  br i1 %t30, label %bb10, label %bb11
bb7:
  call void @__saw_fail(ptr @.bytes.53, i64 10, i64 1220, ptr @.bytes.54, i64 63)
  unreachable
  unreachable
bb8:
  br label %bb6
bb9:
  ret void
bb10:
  fence acquire
  br label %bb12
bb11:
  br label %bb9
bb12:
  %t31 = load i64, ptr @"static std.string.HEADER_WORDS"
  store i64 %t31, ptr %l15
  store i64 8, ptr %l16
  br label %bb13
bb13:
  %t32 = load i64, ptr %l15
  %t33 = load i64, ptr %l16
  %t34 = call { i64, i1 } @llvm.smul.with.overflow.i64(i64 %t32, i64 %t33)
  %t35 = extractvalue { i64, i1 } %t34, 0
  %t36 = extractvalue { i64, i1 } %t34, 1
  br i1 %t36, label %check.0, label %checked.1
check.0:
  call void @__saw_fail_overflow(ptr @.bytes.53, i64 10, i64 1224)
  unreachable
checked.1:
  store i64 %t35, ptr %l17
  %t37 = load i64, ptr %l17
  store i64 %t37, ptr %l14
  %t38 = load ptr, ptr %l4
  store ptr %t38, ptr %l19
  %t39 = load ptr, ptr %l19
  store ptr %t39, ptr %l18
  %t40 = load ptr, ptr %l18
  store ptr %t40, ptr %l20
  %t41 = load i64, ptr %l14
  store i64 %t41, ptr %l21
  %t42 = load i64, ptr @"static std.string.LENGTH_SLOT"
  store i64 %t42, ptr %l22
  %t43 = load i64, ptr %l21
  %t44 = load ptr, ptr %l2
  %t45 = load i64, ptr %l22
  %t46 = mul i64 %t45, 8
  %t47 = getelementptr i8, ptr %t44, i64 %t46
  %t48 = load i64, ptr %t47
  %t49 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t43, i64 %t48)
  %t50 = extractvalue { i64, i1 } %t49, 0
  %t51 = extractvalue { i64, i1 } %t49, 1
  br i1 %t51, label %check.2, label %checked.3
check.2:
  call void @__saw_fail_overflow(ptr @.bytes.53, i64 10, i64 1226)
  unreachable
checked.3:
  store i64 %t50, ptr %l23
  %t52 = load i64, ptr %l23
  %t53 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t52, i64 1)
  %t54 = extractvalue { i64, i1 } %t53, 0
  %t55 = extractvalue { i64, i1 } %t53, 1
  br i1 %t55, label %check.4, label %checked.5
check.4:
  call void @__saw_fail_overflow(ptr @.bytes.53, i64 10, i64 1226)
  unreachable
checked.5:
  store i64 %t54, ptr %l24
  %t56 = load ptr, ptr %l20
  %t57 = load i64, ptr %l24
  %t58 = load i64, ptr @"static std.string.BLOCK_ALIGN"
  call void @__saw_rt_dealloc(ptr %t56, i64 %t57, i64 %t58)
  br label %bb14
bb14:
  br label %bb9
}

define internal i8 @"saw std.stringbuilder.StringBuilder.reserve_bytes(wanted: Int)"(ptr noalias %p1, i64 %p2) #0 {
entry:
  %l0 = alloca i8, align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca i64, align 8
  %l5 = alloca i8, align 1
  %l6 = alloca i8, align 1
  %l7 = alloca i64, align 8
  %l8 = alloca i64, align 8
  %l9 = alloca ptr, align 8
  %l10 = alloca i64, align 8
  %l11 = alloca [0 x i8], align 1
  %l12 = alloca i64, align 8
  %l13 = alloca ptr, align 8
  %l14 = alloca [16 x i8], align 8
  %l15 = alloca ptr, align 8
  %l16 = alloca ptr, align 8
  %l17 = alloca [0 x i8], align 1
  %l18 = alloca ptr, align 8
  %l19 = alloca i64, align 8
  %l20 = alloca ptr, align 8
  %l21 = alloca i64, align 8
  %l22 = alloca [16 x i8], align 8
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = getelementptr i8, ptr %t0, i64 32
  %t2 = load i8, ptr %t1
  %t3 = icmp ne i8 %t2, 0
  br i1 %t3, label %bb2, label %bb3
bb1:
  %t4 = load ptr, ptr %l1
  %t5 = getelementptr i8, ptr %t4, i64 24
  %t6 = load i64, ptr %t5
  %t7 = load i64, ptr %l2
  %t8 = icmp sge i64 %t6, %t7
  %t9 = zext i1 %t8 to i8
  store i8 %t9, ptr %l6
  %t10 = load i8, ptr %l6
  %t11 = icmp ne i8 %t10, 0
  br i1 %t11, label %bb5, label %bb6
bb2:
  %t12 = load i64, ptr %l2
  store i64 %t12, ptr %l3
  %t13 = load ptr, ptr %l1
  %t14 = getelementptr i8, ptr %t13, i64 24
  %t15 = load i64, ptr %t14
  %t16 = load i64, ptr @"static std.stringbuilder.MARKER_LEN"
  %t17 = call { i64, i1 } @llvm.ssub.with.overflow.i64(i64 %t15, i64 %t16)
  %t18 = extractvalue { i64, i1 } %t17, 0
  %t19 = extractvalue { i64, i1 } %t17, 1
  br i1 %t19, label %check.0, label %checked.1
check.0:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 518)
  unreachable
checked.1:
  store i64 %t18, ptr %l4
  %t20 = load i64, ptr %l3
  %t21 = load i64, ptr %l4
  %t22 = icmp sle i64 %t20, %t21
  %t23 = zext i1 %t22 to i8
  store i8 %t23, ptr %l5
  %t24 = load i8, ptr %l5
  store i8 %t24, ptr %l0
  %t25 = load i8, ptr %l0
  ret i8 %t25
bb3:
  br label %bb1
bb4:
  %t26 = load i64, ptr %l2
  store i64 %t26, ptr %l8
  %t27 = load ptr, ptr %l1
  store ptr %t27, ptr %l9
  %t28 = load ptr, ptr %l9
  %t29 = load i64, ptr %l8
  %t30 = call i64 @"saw std.stringbuilder.StringBuilder.grow_target(wanted: Int)"(ptr %t28, i64 %t29)
  store i64 %t30, ptr %l10
  br label %bb7
bb5:
  store i8 1, ptr %l0
  %t31 = load i8, ptr %l0
  ret i8 %t31
bb6:
  br label %bb4
bb7:
  %t32 = load i64, ptr %l10
  store i64 %t32, ptr %l7
  %t33 = load i64, ptr %l7
  store i64 %t33, ptr %l12
  store ptr %l11, ptr %l13
  %t34 = load ptr, ptr %l13
  %t35 = load i64, ptr %l12
  call void @"saw std.alloc.GlobalAllocator.alloc(size: Int, align: Int)"(ptr %l14, ptr %t34, i64 %t35, i64 1)
  br label %bb8
bb8:
  %t36 = load i8, ptr %l14
  %t37 = zext i8 %t36 to i64
  switch i64 %t37, label %nocase.2 [ i64 1, label %bb9 i64 0, label %bb10 ]
nocase.2:
  unreachable
bb9:
  %t38 = getelementptr i8, ptr %l14, i64 8
  %t39 = load ptr, ptr %t38
  store ptr %t39, ptr %l15
  %t40 = load ptr, ptr %l1
  %t41 = load i8, ptr %t40
  %t42 = zext i8 %t41 to i64
  switch i64 %t42, label %nocase.3 [ i64 1, label %bb12 i64 0, label %bb13 ]
nocase.3:
  unreachable
bb10:
  store i8 0, ptr %l0
  %t43 = load i8, ptr %l0
  ret i8 %t43
bb11:
  store i8 1, ptr %l22
  %t44 = getelementptr i8, ptr %l22, i64 8
  %t45 = load ptr, ptr %l15
  store ptr %t45, ptr %t44
  %t46 = load ptr, ptr %l1
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %t46, ptr align 8 %l22, i64 16, i1 false)
  %t47 = load ptr, ptr %l1
  %t48 = getelementptr i8, ptr %t47, i64 24
  %t49 = load i64, ptr %l7
  store i64 %t49, ptr %t48
  store i8 1, ptr %l0
  %t50 = load i8, ptr %l0
  ret i8 %t50
bb12:
  %t51 = load ptr, ptr %l1
  %t52 = getelementptr i8, ptr %t51, i64 8
  %t53 = load ptr, ptr %t52
  store ptr %t53, ptr %l16
  %t54 = load ptr, ptr %l16
  %t55 = load ptr, ptr %l15
  %t56 = load ptr, ptr %l1
  %t57 = getelementptr i8, ptr %t56, i64 16
  %t58 = load i64, ptr %t57
  call void @"saw std.mem.copy_bytes(source: UnsafePointer<Int8>, target: UnsafePointer<Int8>, count: Int)"(ptr %t54, ptr %t55, i64 %t58)
  br label %bb14
bb13:
  store i64 0, ptr %l21
  %t59 = load ptr, ptr %l15
  %t60 = load i64, ptr %l21
  %t61 = mul i64 %t60, 1
  %t62 = getelementptr i8, ptr %t59, i64 %t61
  store i8 0, ptr %t62
  br label %bb11
bb14:
  %t63 = load ptr, ptr %l16
  store ptr %t63, ptr %l18
  %t64 = load ptr, ptr %l1
  %t65 = getelementptr i8, ptr %t64, i64 24
  %t66 = load i64, ptr %t65
  store i64 %t66, ptr %l19
  store ptr %l17, ptr %l20
  %t67 = load ptr, ptr %l20
  %t68 = load ptr, ptr %l18
  %t69 = load i64, ptr %l19
  call void @"saw std.alloc.GlobalAllocator.dealloc(ptr: UnsafePointer<Int8>, size: Int, align: Int)"(ptr %t67, ptr %t68, i64 %t69, i64 1)
  br label %bb15
bb15:
  br label %bb11
}

define internal i64 @"saw std.stringbuilder.StringBuilder.grow_target(wanted: Int)"(ptr noalias %p1, i64 %p2) #0 {
entry:
  %l0 = alloca i64, align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca i8, align 1
  %l5 = alloca i64, align 8
  %l6 = alloca i8, align 1
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = getelementptr i8, ptr %t0, i64 24
  %t2 = load i64, ptr %t1
  %t3 = icmp eq i64 %t2, 0
  %t4 = zext i1 %t3 to i8
  store i8 %t4, ptr %l4
  %t5 = load i8, ptr %l4
  %t6 = icmp ne i8 %t5, 0
  br i1 %t6, label %bb2, label %bb3
bb1:
  %t7 = load i64, ptr %l3
  %t8 = load i64, ptr %l2
  %t9 = icmp slt i64 %t7, %t8
  %t10 = zext i1 %t9 to i8
  store i8 %t10, ptr %l6
  %t11 = load i8, ptr %l6
  %t12 = icmp ne i8 %t11, 0
  br i1 %t12, label %bb5, label %bb6
bb2:
  %t13 = load i64, ptr @"static std.stringbuilder.FIRST_CAPACITY"
  store i64 %t13, ptr %l3
  br label %bb1
bb3:
  %t14 = load ptr, ptr %l1
  %t15 = getelementptr i8, ptr %t14, i64 24
  %t16 = load i64, ptr %t15
  %t17 = call { i64, i1 } @llvm.smul.with.overflow.i64(i64 %t16, i64 2)
  %t18 = extractvalue { i64, i1 } %t17, 0
  %t19 = extractvalue { i64, i1 } %t17, 1
  br i1 %t19, label %check.0, label %checked.1
check.0:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 505)
  unreachable
checked.1:
  store i64 %t18, ptr %l5
  %t20 = load i64, ptr %l5
  store i64 %t20, ptr %l3
  br label %bb1
bb4:
  %t21 = load i64, ptr %l0
  ret i64 %t21
bb5:
  %t22 = load i64, ptr %l2
  store i64 %t22, ptr %l0
  br label %bb4
bb6:
  %t23 = load i64, ptr %l3
  store i64 %t23, ptr %l0
  br label %bb4
}

define internal void @"saw std.stringbuilder.StringBuilder.overflow(s: &String, n: Int)"(ptr noalias %p1, ptr noalias %p2, i64 %p3) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca ptr, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca ptr, align 8
  %l5 = alloca i8, align 1
  %l6 = alloca ptr, align 8
  %l7 = alloca i64, align 8
  %l8 = alloca i64, align 8
  %l9 = alloca i64, align 8
  %l10 = alloca i64, align 8
  %l11 = alloca i8, align 1
  %l12 = alloca i8, align 1
  %l13 = alloca i8, align 1
  %l14 = alloca i64, align 8
  %l15 = alloca ptr, align 8
  %l16 = alloca i8, align 1
  %l17 = alloca i64, align 8
  %l18 = alloca ptr, align 8
  %l19 = alloca i8, align 1
  %l20 = alloca i64, align 8
  %l21 = alloca i64, align 8
  %l22 = alloca i8, align 1
  %l23 = alloca i64, align 8
  %l24 = alloca i64, align 8
  %l25 = alloca ptr, align 8
  %l26 = alloca i8, align 1
  %l27 = alloca i8, align 1
  %l28 = alloca i64, align 8
  %l29 = alloca i64, align 8
  %l30 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  store ptr %p2, ptr %l2
  store i64 %p3, ptr %l3
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  store ptr %t0, ptr %l4
  %t1 = load ptr, ptr %l4
  %t2 = call i8 @"saw std.stringbuilder.StringBuilder.is_truncated()"(ptr %t1)
  store i8 %t2, ptr %l5
  br label %bb2
bb1:
  %t3 = load ptr, ptr %l1
  %t4 = load i8, ptr %t3
  %t5 = zext i8 %t4 to i64
  switch i64 %t5, label %nocase.0 [ i64 1, label %bb6 i64 0, label %bb7 ]
nocase.0:
  unreachable
bb2:
  %t6 = load i8, ptr %l5
  %t7 = icmp ne i8 %t6, 0
  br i1 %t7, label %bb3, label %bb4
bb3:
  ret void
bb4:
  br label %bb1
bb5:
  %t8 = load ptr, ptr %l1
  store ptr %t8, ptr %l30
  %t9 = load ptr, ptr %l30
  call void @"saw std.stringbuilder.StringBuilder.mark_truncated()"(ptr %t9)
  br label %bb25
bb6:
  %t10 = load ptr, ptr %l1
  %t11 = getelementptr i8, ptr %t10, i64 8
  %t12 = load ptr, ptr %t11
  store ptr %t12, ptr %l6
  %t13 = load ptr, ptr %l1
  %t14 = getelementptr i8, ptr %t13, i64 24
  %t15 = load i64, ptr %t14
  %t16 = call { i64, i1 } @llvm.ssub.with.overflow.i64(i64 %t15, i64 1)
  %t17 = extractvalue { i64, i1 } %t16, 0
  %t18 = extractvalue { i64, i1 } %t16, 1
  br i1 %t18, label %check.1, label %checked.2
check.1:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 449)
  unreachable
checked.2:
  store i64 %t17, ptr %l8
  %t19 = load i64, ptr %l8
  %t20 = load i64, ptr @"static std.stringbuilder.MARKER_LEN"
  %t21 = call { i64, i1 } @llvm.ssub.with.overflow.i64(i64 %t19, i64 %t20)
  %t22 = extractvalue { i64, i1 } %t21, 0
  %t23 = extractvalue { i64, i1 } %t21, 1
  br i1 %t23, label %check.3, label %checked.4
check.3:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 449)
  unreachable
checked.4:
  store i64 %t22, ptr %l9
  %t24 = load i64, ptr %l9
  %t25 = load ptr, ptr %l1
  %t26 = getelementptr i8, ptr %t25, i64 16
  %t27 = load i64, ptr %t26
  %t28 = call { i64, i1 } @llvm.ssub.with.overflow.i64(i64 %t24, i64 %t27)
  %t29 = extractvalue { i64, i1 } %t28, 0
  %t30 = extractvalue { i64, i1 } %t28, 1
  br i1 %t30, label %check.5, label %checked.6
check.5:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 449)
  unreachable
checked.6:
  store i64 %t29, ptr %l10
  %t31 = load i64, ptr %l10
  store i64 %t31, ptr %l7
  %t32 = load i64, ptr %l7
  %t33 = load i64, ptr %l3
  %t34 = icmp sgt i64 %t32, %t33
  %t35 = zext i1 %t34 to i8
  store i8 %t35, ptr %l11
  %t36 = load i8, ptr %l11
  %t37 = icmp ne i8 %t36, 0
  br i1 %t37, label %bb9, label %bb10
bb7:
  br label %bb5
bb8:
  br label %bb11
bb9:
  %t38 = load i64, ptr %l3
  store i64 %t38, ptr %l7
  br label %bb8
bb10:
  br label %bb8
bb11:
  %t39 = load i64, ptr %l7
  %t40 = icmp sgt i64 %t39, 0
  %t41 = zext i1 %t40 to i8
  store i8 %t41, ptr %l13
  %t42 = load i8, ptr %l13
  %t43 = icmp ne i8 %t42, 0
  br i1 %t43, label %bb14, label %bb15
bb12:
  store i64 0, ptr %l21
  br label %bb20
bb13:
  %t44 = load i8, ptr %l12
  %t45 = icmp ne i8 %t44, 0
  br i1 %t45, label %bb18, label %bb12
bb14:
  %t46 = load i64, ptr %l7
  store i64 %t46, ptr %l14
  %t47 = load ptr, ptr %l2
  store ptr %t47, ptr %l15
  %t48 = load ptr, ptr %l15
  %t49 = load i64, ptr %l14
  %t50 = call i8 @"saw std.string.String.byte_at(index: Int)"(ptr %t48, i64 %t49)
  store i8 %t50, ptr %l16
  br label %bb16
bb15:
  store i8 0, ptr %l12
  br label %bb13
bb16:
  %t51 = load i8, ptr %l16
  %t52 = zext i8 %t51 to i64
  %t53 = trunc i64 %t52 to i8
  %t54 = icmp eq i8 %t53, %t51
  %t55 = icmp sge i64 %t52, 0
  %t56 = and i1 %t54, %t55
  %t57 = zext i8 %t51 to i64
  store i64 %t57, ptr %l17
  %t58 = load ptr, ptr %l1
  store ptr %t58, ptr %l18
  %t59 = load ptr, ptr %l18
  %t60 = load i64, ptr %l17
  %t61 = call i8 @"saw std.stringbuilder.StringBuilder.is_continuation(b: Int)"(ptr %t59, i64 %t60)
  store i8 %t61, ptr %l19
  br label %bb17
bb17:
  %t62 = load i8, ptr %l19
  store i8 %t62, ptr %l12
  br label %bb13
bb18:
  br label %bb19
bb19:
  %t63 = load i64, ptr %l7
  %t64 = call { i64, i1 } @llvm.ssub.with.overflow.i64(i64 %t63, i64 1)
  %t65 = extractvalue { i64, i1 } %t64, 0
  %t66 = extractvalue { i64, i1 } %t64, 1
  br i1 %t66, label %check.7, label %checked.8
check.7:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 454)
  unreachable
checked.8:
  store i64 %t65, ptr %l20
  %t67 = load i64, ptr %l20
  store i64 %t67, ptr %l7
  br label %bb11
bb20:
  %t68 = load i64, ptr %l21
  %t69 = load i64, ptr %l7
  %t70 = icmp slt i64 %t68, %t69
  %t71 = zext i1 %t70 to i8
  store i8 %t71, ptr %l22
  %t72 = load i8, ptr %l22
  %t73 = icmp ne i8 %t72, 0
  br i1 %t73, label %bb22, label %bb21
bb21:
  %t74 = load ptr, ptr %l1
  %t75 = getelementptr i8, ptr %t74, i64 16
  %t76 = load i64, ptr %t75
  %t77 = load i64, ptr %l7
  %t78 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t76, i64 %t77)
  %t79 = extractvalue { i64, i1 } %t78, 0
  %t80 = extractvalue { i64, i1 } %t78, 1
  br i1 %t80, label %check.9, label %checked.10
check.9:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 461)
  unreachable
checked.10:
  store i64 %t79, ptr %l29
  %t81 = load ptr, ptr %l1
  %t82 = getelementptr i8, ptr %t81, i64 16
  %t83 = load i64, ptr %l29
  store i64 %t83, ptr %t82
  br label %bb5
bb22:
  br label %bb23
bb23:
  %t84 = load ptr, ptr %l1
  %t85 = getelementptr i8, ptr %t84, i64 16
  %t86 = load i64, ptr %t85
  %t87 = load i64, ptr %l21
  %t88 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t86, i64 %t87)
  %t89 = extractvalue { i64, i1 } %t88, 0
  %t90 = extractvalue { i64, i1 } %t88, 1
  br i1 %t90, label %check.11, label %checked.12
check.11:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 458)
  unreachable
checked.12:
  store i64 %t89, ptr %l23
  %t91 = load i64, ptr %l21
  store i64 %t91, ptr %l24
  %t92 = load ptr, ptr %l2
  store ptr %t92, ptr %l25
  %t93 = load ptr, ptr %l25
  %t94 = load i64, ptr %l24
  %t95 = call i8 @"saw std.string.String.byte_at(index: Int)"(ptr %t93, i64 %t94)
  store i8 %t95, ptr %l26
  br label %bb24
bb24:
  %t96 = load i8, ptr %l26
  store i8 %t96, ptr %l27
  %t97 = load ptr, ptr %l6
  %t98 = load i64, ptr %l23
  %t99 = mul i64 %t98, 1
  %t100 = getelementptr i8, ptr %t97, i64 %t99
  %t101 = load i8, ptr %l27
  store i8 %t101, ptr %t100
  %t102 = load i64, ptr %l21
  %t103 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t102, i64 1)
  %t104 = extractvalue { i64, i1 } %t103, 0
  %t105 = extractvalue { i64, i1 } %t103, 1
  br i1 %t105, label %check.13, label %checked.14
check.13:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 459)
  unreachable
checked.14:
  store i64 %t104, ptr %l28
  %t106 = load i64, ptr %l28
  store i64 %t106, ptr %l21
  br label %bb20
bb25:
  ret void
}

define internal ptr @"saw std.string.String.c_bytes()"(ptr noalias %p1) #0 {
entry:
  %l0 = alloca ptr, align 8
  %l1 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = load ptr, ptr %t0
  store ptr %t1, ptr %l0
  %t2 = load ptr, ptr %l0
  ret ptr %t2
}

define internal void @"saw std.mem.copy_bytes(source: UnsafePointer<Int8>, target: UnsafePointer<Int8>, count: Int)"(ptr %p1, ptr %p2, i64 %p3) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca ptr, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca i64, align 8
  %l5 = alloca i8, align 1
  %l6 = alloca i64, align 8
  %l7 = alloca i64, align 8
  %l8 = alloca i64, align 8
  store ptr %p1, ptr %l1
  store ptr %p2, ptr %l2
  store i64 %p3, ptr %l3
  br label %bb0
bb0:
  store i64 0, ptr %l4
  br label %bb1
bb1:
  %t0 = load i64, ptr %l4
  %t1 = load i64, ptr %l3
  %t2 = icmp slt i64 %t0, %t1
  %t3 = zext i1 %t2 to i8
  store i8 %t3, ptr %l5
  %t4 = load i8, ptr %l5
  %t5 = icmp ne i8 %t4, 0
  br i1 %t5, label %bb3, label %bb2
bb2:
  ret void
bb3:
  br label %bb4
bb4:
  %t6 = load i64, ptr %l4
  store i64 %t6, ptr %l6
  %t7 = load i64, ptr %l4
  store i64 %t7, ptr %l7
  %t8 = load ptr, ptr %l2
  %t9 = load i64, ptr %l6
  %t10 = mul i64 %t9, 1
  %t11 = getelementptr i8, ptr %t8, i64 %t10
  %t12 = load ptr, ptr %l1
  %t13 = load i64, ptr %l7
  %t14 = mul i64 %t13, 1
  %t15 = getelementptr i8, ptr %t12, i64 %t14
  %t16 = load i8, ptr %t15
  store i8 %t16, ptr %t11
  %t17 = load i64, ptr %l4
  %t18 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t17, i64 1)
  %t19 = extractvalue { i64, i1 } %t18, 0
  %t20 = extractvalue { i64, i1 } %t18, 1
  br i1 %t20, label %check.0, label %checked.1
check.0:
  call void @__saw_fail_overflow(ptr @.bytes.55, i64 7, i64 17)
  unreachable
checked.1:
  store i64 %t19, ptr %l8
  %t21 = load i64, ptr %l8
  store i64 %t21, ptr %l4
  br label %bb1
}

define internal i8 @"saw std.string.String.byte_at(index: Int)"(ptr noalias %p1, i64 %p2) alwaysinline #0 {
entry:
  %l0 = alloca i8, align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i8, align 1
  %l4 = alloca i8, align 1
  %l5 = alloca i64, align 8
  %l6 = alloca ptr, align 8
  %l7 = alloca i64, align 8
  %l8 = alloca i8, align 1
  %l9 = alloca i64, align 8
  %l10 = alloca ptr, align 8
  %l11 = alloca i64, align 8
  %l12 = alloca i64, align 8
  %l13 = alloca i8, align 1
  %l14 = alloca i8, align 1
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load i64, ptr %l2
  %t1 = icmp slt i64 %t0, 0
  %t2 = zext i1 %t1 to i8
  store i8 %t2, ptr %l4
  %t3 = load i8, ptr %l4
  %t4 = icmp ne i8 %t3, 0
  br i1 %t4, label %bb4, label %bb3
bb1:
  %t5 = load i64, ptr %l2
  store i64 %t5, ptr %l12
  %t6 = load ptr, ptr %l1
  %t7 = load ptr, ptr %t6
  %t8 = load i64, ptr %l12
  %t9 = mul i64 %t8, 1
  %t10 = getelementptr i8, ptr %t7, i64 %t9
  %t11 = load i8, ptr %t10
  store i8 %t11, ptr %l13
  %t12 = load i8, ptr %l13
  store i8 %t12, ptr %l14
  %t13 = load i8, ptr %l14
  store i8 %t13, ptr %l0
  %t14 = load i8, ptr %l0
  ret i8 %t14
bb2:
  %t15 = load i8, ptr %l3
  %t16 = icmp ne i8 %t15, 0
  br i1 %t16, label %bb6, label %bb7
bb3:
  %t17 = load i64, ptr %l2
  store i64 %t17, ptr %l5
  %t18 = load ptr, ptr %l1
  store ptr %t18, ptr %l6
  %t19 = load ptr, ptr %l6
  %t20 = call i64 @"saw std.string.String.len()"(ptr %t19)
  store i64 %t20, ptr %l7
  br label %bb5
bb4:
  store i8 1, ptr %l3
  br label %bb2
bb5:
  %t21 = load i64, ptr %l5
  %t22 = load i64, ptr %l7
  %t23 = icmp sge i64 %t21, %t22
  %t24 = zext i1 %t23 to i8
  store i8 %t24, ptr %l8
  %t25 = load i8, ptr %l8
  store i8 %t25, ptr %l3
  br label %bb2
bb6:
  %t26 = load i64, ptr %l2
  store i64 %t26, ptr %l9
  %t27 = load ptr, ptr %l1
  store ptr %t27, ptr %l10
  %t28 = load ptr, ptr %l10
  %t29 = call i64 @"saw std.string.String.len()"(ptr %t28)
  store i64 %t29, ptr %l11
  br label %bb8
bb7:
  br label %bb1
bb8:
  %t30 = load i64, ptr %l9
  %t31 = load i64, ptr %l11
  call void @"saw std.string.string_byte_out_of_range(index: Int, length: Int)"(i64 %t30, i64 %t31)
  unreachable
}

define internal void @"saw std.stringbuilder.StringBuilder.append(b: Byte)"(ptr align 8 dereferenceable(24) %ret, ptr noalias %p1, i8 %p2) #0 {
entry:
  %l0 = alloca [24 x i8], align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca i8, align 1
  %l3 = alloca i64, align 8
  %l4 = alloca ptr, align 8
  %l5 = alloca [24 x i8], align 8
  store ptr %p1, ptr %l1
  store i8 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load i8, ptr %l2
  %t1 = zext i8 %t0 to i64
  %t2 = trunc i64 %t1 to i8
  %t3 = icmp eq i8 %t2, %t0
  %t4 = icmp sge i64 %t1, 0
  %t5 = and i1 %t3, %t4
  %t6 = zext i8 %t0 to i64
  store i64 %t6, ptr %l3
  %t7 = load ptr, ptr %l1
  store ptr %t7, ptr %l4
  %t8 = load ptr, ptr %l4
  %t9 = load i64, ptr %l3
  call void @"saw std.stringbuilder.StringBuilder.append_byte(b: Int)"(ptr %l5, ptr %t8, i64 %t9)
  br label %bb1
bb1:
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l0, ptr align 8 %l5, i64 24, i1 false)
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 24, i1 false)
  ret void
}

define internal void @"saw std.stringbuilder.StringBuilder.place_byte(b: Int)"(ptr noalias %p1, i64 %p2) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i8, align 1
  %l4 = alloca i64, align 8
  %l5 = alloca i64, align 8
  %l6 = alloca i8, align 1
  %l7 = alloca ptr, align 8
  %l8 = alloca ptr, align 8
  %l9 = alloca i64, align 8
  %l10 = alloca i8, align 1
  %l11 = alloca i64, align 8
  %l12 = alloca i64, align 8
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = getelementptr i8, ptr %t0, i64 32
  %t2 = load i8, ptr %t1
  %t3 = icmp ne i8 %t2, 0
  br i1 %t3, label %bb3, label %bb4
bb1:
  %t4 = load ptr, ptr %l1
  %t5 = load i8, ptr %t4
  %t6 = zext i8 %t5 to i64
  switch i64 %t6, label %nocase.0 [ i64 1, label %bb9 i64 0, label %bb10 ]
nocase.0:
  unreachable
bb2:
  %t7 = load i8, ptr %l3
  %t8 = icmp ne i8 %t7, 0
  br i1 %t8, label %bb5, label %bb6
bb3:
  %t9 = load ptr, ptr %l1
  %t10 = getelementptr i8, ptr %t9, i64 16
  %t11 = load i64, ptr %t10
  %t12 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t11, i64 2)
  %t13 = extractvalue { i64, i1 } %t12, 0
  %t14 = extractvalue { i64, i1 } %t12, 1
  br i1 %t14, label %check.1, label %checked.2
check.1:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 430)
  unreachable
checked.2:
  store i64 %t13, ptr %l4
  %t15 = load ptr, ptr %l1
  %t16 = getelementptr i8, ptr %t15, i64 24
  %t17 = load i64, ptr %t16
  %t18 = load i64, ptr @"static std.stringbuilder.MARKER_LEN"
  %t19 = call { i64, i1 } @llvm.ssub.with.overflow.i64(i64 %t17, i64 %t18)
  %t20 = extractvalue { i64, i1 } %t19, 0
  %t21 = extractvalue { i64, i1 } %t19, 1
  br i1 %t21, label %check.3, label %checked.4
check.3:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 430)
  unreachable
checked.4:
  store i64 %t20, ptr %l5
  %t22 = load i64, ptr %l4
  %t23 = load i64, ptr %l5
  %t24 = icmp sgt i64 %t22, %t23
  %t25 = zext i1 %t24 to i8
  store i8 %t25, ptr %l6
  %t26 = load i8, ptr %l6
  store i8 %t26, ptr %l3
  br label %bb2
bb4:
  store i8 0, ptr %l3
  br label %bb2
bb5:
  %t27 = load ptr, ptr %l1
  store ptr %t27, ptr %l7
  %t28 = load ptr, ptr %l7
  call void @"saw std.stringbuilder.StringBuilder.mark_truncated()"(ptr %t28)
  br label %bb7
bb6:
  br label %bb1
bb7:
  ret void
bb8:
  ret void
bb9:
  %t29 = load ptr, ptr %l1
  %t30 = getelementptr i8, ptr %t29, i64 8
  %t31 = load ptr, ptr %t30
  store ptr %t31, ptr %l8
  %t32 = load ptr, ptr %l1
  %t33 = getelementptr i8, ptr %t32, i64 16
  %t34 = load i64, ptr %t33
  store i64 %t34, ptr %l9
  %t35 = load i64, ptr %l2
  %t36 = trunc i64 %t35 to i8
  store i8 %t36, ptr %l10
  %t37 = load ptr, ptr %l8
  %t38 = load i64, ptr %l9
  %t39 = mul i64 %t38, 1
  %t40 = getelementptr i8, ptr %t37, i64 %t39
  %t41 = load i8, ptr %l10
  store i8 %t41, ptr %t40
  %t42 = load ptr, ptr %l1
  %t43 = getelementptr i8, ptr %t42, i64 16
  %t44 = load i64, ptr %t43
  %t45 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t44, i64 1)
  %t46 = extractvalue { i64, i1 } %t45, 0
  %t47 = extractvalue { i64, i1 } %t45, 1
  br i1 %t47, label %check.5, label %checked.6
check.5:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 436)
  unreachable
checked.6:
  store i64 %t46, ptr %l11
  %t48 = load ptr, ptr %l1
  %t49 = getelementptr i8, ptr %t48, i64 16
  %t50 = load i64, ptr %l11
  store i64 %t50, ptr %t49
  %t51 = load ptr, ptr %l1
  %t52 = getelementptr i8, ptr %t51, i64 16
  %t53 = load i64, ptr %t52
  store i64 %t53, ptr %l12
  %t54 = load ptr, ptr %l8
  %t55 = load i64, ptr %l12
  %t56 = mul i64 %t55, 1
  %t57 = getelementptr i8, ptr %t54, i64 %t56
  store i8 0, ptr %t57
  br label %bb8
bb10:
  br label %bb8
}

define internal void @"saw std.alloc.GlobalAllocator.alloc(size: Int, align: Int)"(ptr align 8 dereferenceable(16) %ret, ptr noalias %p1, i64 %p2, i64 %p3) #0 {
entry:
  %l0 = alloca [16 x i8], align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca [16 x i8], align 8
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  store i64 %p3, ptr %l3
  br label %bb0
bb0:
  %t0 = load i64, ptr %l2
  %t1 = load i64, ptr %l3
  %t2 = call ptr @__saw_rt_alloc(i64 %t0, i64 %t1)
  %t3 = icmp ne ptr %t2, null
  %t4 = zext i1 %t3 to i8
  store i8 %t4, ptr %l4
  %t5 = getelementptr i8, ptr %l4, i64 8
  store ptr %t2, ptr %t5
  br label %bb1
bb1:
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l0, ptr align 8 %l4, i64 16, i1 false)
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 16, i1 false)
  ret void
}

define internal i8 @"saw std.stringbuilder.StringBuilder.is_truncated()"(ptr noalias %p1) #0 {
entry:
  %l0 = alloca i8, align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca i8, align 1
  %l3 = alloca ptr, align 8
  %l4 = alloca i8, align 1
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  store i8 1, ptr %l2
  %t0 = load ptr, ptr %l1
  store ptr %t0, ptr %l3
  %t1 = load ptr, ptr %l3
  %t2 = load i8, ptr %l2
  %t3 = call i8 @"saw std.stringbuilder.StringBuilder.has(mark: std.stringbuilder.BuilderMark)"(ptr %t1, i8 %t2)
  store i8 %t3, ptr %l4
  br label %bb1
bb1:
  %t4 = load i8, ptr %l4
  store i8 %t4, ptr %l0
  %t5 = load i8, ptr %l0
  ret i8 %t5
}

define internal void @"saw std.stringbuilder.StringBuilder.mark_truncated()"(ptr noalias %p1) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca ptr, align 8
  %l3 = alloca i8, align 1
  %l4 = alloca i8, align 1
  %l5 = alloca ptr, align 8
  %l6 = alloca ptr, align 8
  %l7 = alloca i64, align 8
  %l8 = alloca i8, align 1
  %l9 = alloca i64, align 8
  %l10 = alloca i8, align 1
  %l11 = alloca i64, align 8
  %l12 = alloca i8, align 1
  %l13 = alloca i64, align 8
  %l14 = alloca i64, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  store ptr %t0, ptr %l2
  %t1 = load ptr, ptr %l2
  %t2 = call i8 @"saw std.stringbuilder.StringBuilder.is_truncated()"(ptr %t1)
  store i8 %t2, ptr %l3
  br label %bb2
bb1:
  store i8 1, ptr %l4
  %t3 = load ptr, ptr %l1
  store ptr %t3, ptr %l5
  %t4 = load ptr, ptr %l5
  %t5 = load i8, ptr %l4
  call void @"saw std.stringbuilder.StringBuilder.set(mark: std.stringbuilder.BuilderMark)"(ptr %t4, i8 %t5)
  br label %bb5
bb2:
  %t6 = load i8, ptr %l3
  %t7 = icmp ne i8 %t6, 0
  br i1 %t7, label %bb3, label %bb4
bb3:
  ret void
bb4:
  br label %bb1
bb5:
  %t8 = load ptr, ptr %l1
  %t9 = load i8, ptr %t8
  %t10 = zext i8 %t9 to i64
  switch i64 %t10, label %nocase.0 [ i64 1, label %bb7 i64 0, label %bb8 ]
nocase.0:
  unreachable
bb6:
  ret void
bb7:
  %t11 = load ptr, ptr %l1
  %t12 = getelementptr i8, ptr %t11, i64 8
  %t13 = load ptr, ptr %t12
  store ptr %t13, ptr %l6
  %t14 = load ptr, ptr %l1
  %t15 = getelementptr i8, ptr %t14, i64 16
  %t16 = load i64, ptr %t15
  store i64 %t16, ptr %l7
  %t17 = load i64, ptr @"static std.stringbuilder.MARKER_BYTE_0"
  %t18 = trunc i64 %t17 to i8
  store i8 %t18, ptr %l8
  %t19 = load ptr, ptr %l6
  %t20 = load i64, ptr %l7
  %t21 = mul i64 %t20, 1
  %t22 = getelementptr i8, ptr %t19, i64 %t21
  %t23 = load i8, ptr %l8
  store i8 %t23, ptr %t22
  %t24 = load ptr, ptr %l1
  %t25 = getelementptr i8, ptr %t24, i64 16
  %t26 = load i64, ptr %t25
  %t27 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t26, i64 1)
  %t28 = extractvalue { i64, i1 } %t27, 0
  %t29 = extractvalue { i64, i1 } %t27, 1
  br i1 %t29, label %check.1, label %checked.2
check.1:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 491)
  unreachable
checked.2:
  store i64 %t28, ptr %l9
  %t30 = load i64, ptr @"static std.stringbuilder.MARKER_BYTE_1"
  %t31 = trunc i64 %t30 to i8
  store i8 %t31, ptr %l10
  %t32 = load ptr, ptr %l6
  %t33 = load i64, ptr %l9
  %t34 = mul i64 %t33, 1
  %t35 = getelementptr i8, ptr %t32, i64 %t34
  %t36 = load i8, ptr %l10
  store i8 %t36, ptr %t35
  %t37 = load ptr, ptr %l1
  %t38 = getelementptr i8, ptr %t37, i64 16
  %t39 = load i64, ptr %t38
  %t40 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t39, i64 2)
  %t41 = extractvalue { i64, i1 } %t40, 0
  %t42 = extractvalue { i64, i1 } %t40, 1
  br i1 %t42, label %check.3, label %checked.4
check.3:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 492)
  unreachable
checked.4:
  store i64 %t41, ptr %l11
  %t43 = load i64, ptr @"static std.stringbuilder.MARKER_BYTE_2"
  %t44 = trunc i64 %t43 to i8
  store i8 %t44, ptr %l12
  %t45 = load ptr, ptr %l6
  %t46 = load i64, ptr %l11
  %t47 = mul i64 %t46, 1
  %t48 = getelementptr i8, ptr %t45, i64 %t47
  %t49 = load i8, ptr %l12
  store i8 %t49, ptr %t48
  %t50 = load ptr, ptr %l1
  %t51 = getelementptr i8, ptr %t50, i64 16
  %t52 = load i64, ptr %t51
  %t53 = load i64, ptr @"static std.stringbuilder.MARKER_LEN"
  %t54 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t52, i64 %t53)
  %t55 = extractvalue { i64, i1 } %t54, 0
  %t56 = extractvalue { i64, i1 } %t54, 1
  br i1 %t56, label %check.5, label %checked.6
check.5:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 493)
  unreachable
checked.6:
  store i64 %t55, ptr %l13
  %t57 = load ptr, ptr %l1
  %t58 = getelementptr i8, ptr %t57, i64 16
  %t59 = load i64, ptr %l13
  store i64 %t59, ptr %t58
  %t60 = load ptr, ptr %l1
  %t61 = getelementptr i8, ptr %t60, i64 16
  %t62 = load i64, ptr %t61
  store i64 %t62, ptr %l14
  %t63 = load ptr, ptr %l6
  %t64 = load i64, ptr %l14
  %t65 = mul i64 %t64, 1
  %t66 = getelementptr i8, ptr %t63, i64 %t65
  store i8 0, ptr %t66
  br label %bb6
bb8:
  br label %bb6
}

define internal i8 @"saw std.stringbuilder.StringBuilder.is_continuation(b: Int)"(ptr noalias %p1, i64 %p2) #0 {
entry:
  %l0 = alloca i8, align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i8, align 1
  %l4 = alloca i8, align 1
  %l5 = alloca i8, align 1
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load i64, ptr %l2
  %t1 = load i64, ptr @"static std.stringbuilder.CONTINUATION_FIRST"
  %t2 = icmp sge i64 %t0, %t1
  %t3 = zext i1 %t2 to i8
  store i8 %t3, ptr %l4
  %t4 = load i8, ptr %l4
  %t5 = icmp ne i8 %t4, 0
  br i1 %t5, label %bb2, label %bb3
bb1:
  %t6 = load i8, ptr %l3
  store i8 %t6, ptr %l0
  %t7 = load i8, ptr %l0
  ret i8 %t7
bb2:
  %t8 = load i64, ptr %l2
  %t9 = load i64, ptr @"static std.stringbuilder.CONTINUATION_END"
  %t10 = icmp slt i64 %t8, %t9
  %t11 = zext i1 %t10 to i8
  store i8 %t11, ptr %l5
  %t12 = load i8, ptr %l5
  store i8 %t12, ptr %l3
  br label %bb1
bb3:
  store i8 0, ptr %l3
  br label %bb1
}

define internal void @"saw std.string.string_byte_out_of_range(index: Int, length: Int)"(i64 %p1, i64 %p2) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca i64, align 8
  %l2 = alloca i64, align 8
  store i64 %p1, ptr %l1
  store i64 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load i64, ptr %l1
  %t1 = load i64, ptr %l2
  notail call void @"saw fail site 0,1,0,1,0,"(ptr @.bytes.53, i64 10, i64 44, ptr @.bytes.59, i64 0, ptr @.bytes.56, i64 36, i64 %t0, ptr @.bytes.57, i64 6, i64 %t1, ptr @.bytes.58, i64 1)
  unreachable
  unreachable
}

define internal void @"saw std.stringbuilder.StringBuilder.append_byte(b: Int)"(ptr align 8 dereferenceable(24) %ret, ptr noalias %p1, i64 %p2) #0 {
entry:
  %l0 = alloca [24 x i8], align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca i64, align 8
  %l5 = alloca i64, align 8
  %l6 = alloca ptr, align 8
  %l7 = alloca i8, align 1
  %l8 = alloca i8, align 1
  %l9 = alloca i64, align 8
  %l10 = alloca ptr, align 8
  %l11 = alloca i64, align 8
  %l12 = alloca ptr, align 8
  %l13 = alloca i64, align 8
  %l14 = alloca [16 x i8], align 8
  %l15 = alloca [24 x i8], align 8
  %l16 = alloca i8, align 1
  %l17 = alloca i8, align 1
  %l18 = alloca ptr, align 8
  %l19 = alloca ptr, align 8
  %l20 = alloca i64, align 8
  %l21 = alloca i8, align 1
  %l22 = alloca i64, align 8
  %l23 = alloca i64, align 8
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = getelementptr i8, ptr %t0, i64 16
  %t2 = load i64, ptr %t1
  %t3 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t2, i64 2)
  %t4 = extractvalue { i64, i1 } %t3, 0
  %t5 = extractvalue { i64, i1 } %t3, 1
  br i1 %t5, label %check.0, label %checked.1
check.0:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 335)
  unreachable
checked.1:
  store i64 %t4, ptr %l4
  %t6 = load i64, ptr %l4
  store i64 %t6, ptr %l3
  %t7 = load i64, ptr %l3
  store i64 %t7, ptr %l5
  %t8 = load ptr, ptr %l1
  store ptr %t8, ptr %l6
  %t9 = load ptr, ptr %l6
  %t10 = load i64, ptr %l5
  %t11 = call i8 @"saw std.stringbuilder.StringBuilder.reserve_bytes(wanted: Int)"(ptr %t9, i64 %t10)
  store i8 %t11, ptr %l7
  br label %bb2
bb1:
  %t12 = load i64, ptr %l2
  %t13 = load i64, ptr @"static std.stringbuilder.ONE_BYTE_END"
  %t14 = icmp sge i64 %t12, %t13
  %t15 = zext i1 %t14 to i8
  store i8 %t15, ptr %l16
  %t16 = load i8, ptr %l16
  %t17 = icmp ne i8 %t16, 0
  br i1 %t17, label %bb11, label %bb12
bb2:
  %t18 = load i8, ptr %l7
  %t19 = xor i8 %t18, 1
  store i8 %t19, ptr %l8
  %t20 = load i8, ptr %l8
  %t21 = icmp ne i8 %t20, 0
  br i1 %t21, label %bb3, label %bb4
bb3:
  %t22 = load ptr, ptr %l1
  %t23 = getelementptr i8, ptr %t22, i64 32
  %t24 = load i8, ptr %t23
  %t25 = icmp ne i8 %t24, 0
  br i1 %t25, label %bb6, label %bb7
bb4:
  br label %bb1
bb5:
  %t26 = load i64, ptr %l3
  store i64 %t26, ptr %l11
  %t27 = load ptr, ptr %l1
  store ptr %t27, ptr %l12
  %t28 = load ptr, ptr %l12
  %t29 = load i64, ptr %l11
  %t30 = call i64 @"saw std.stringbuilder.StringBuilder.grow_target(wanted: Int)"(ptr %t28, i64 %t29)
  store i64 %t30, ptr %l13
  br label %bb9
bb6:
  %t31 = load i64, ptr %l2
  store i64 %t31, ptr %l9
  %t32 = load ptr, ptr %l1
  store ptr %t32, ptr %l10
  %t33 = load ptr, ptr %l10
  %t34 = load i64, ptr %l9
  call void @"saw std.stringbuilder.StringBuilder.cut_before(b: Int)"(ptr %t33, i64 %t34)
  br label %bb8
bb7:
  br label %bb5
bb8:
  store i32 0, ptr %l0
  %t35 = getelementptr i8, ptr %l0, i64 8
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 24, i1 false)
  ret void
bb9:
  %t36 = load i64, ptr %l13
  store i64 %t36, ptr %l14
  %t37 = getelementptr i8, ptr %l14, i64 8
  store i64 1, ptr %t37
  store i32 1, ptr %l15
  %t38 = getelementptr i8, ptr %l15, i64 8
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %t38, ptr align 8 %l14, i64 16, i1 false)
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %l0, ptr align 8 %l15, i64 24, i1 false)
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 24, i1 false)
  ret void
bb10:
  %t39 = load ptr, ptr %l1
  %t40 = load i8, ptr %t39
  %t41 = zext i8 %t40 to i64
  switch i64 %t41, label %nocase.2 [ i64 1, label %bb15 i64 0, label %bb16 ]
nocase.2:
  unreachable
bb11:
  store i8 2, ptr %l17
  %t42 = load ptr, ptr %l1
  store ptr %t42, ptr %l18
  %t43 = load ptr, ptr %l18
  %t44 = load i8, ptr %l17
  call void @"saw std.stringbuilder.StringBuilder.set(mark: std.stringbuilder.BuilderMark)"(ptr %t43, i8 %t44)
  br label %bb13
bb12:
  br label %bb10
bb13:
  br label %bb10
bb14:
  store i32 0, ptr %l0
  %t45 = getelementptr i8, ptr %l0, i64 8
  call void @llvm.memcpy.p0.p0.i64(ptr align 8 %ret, ptr align 8 %l0, i64 24, i1 false)
  ret void
bb15:
  %t46 = load ptr, ptr %l1
  %t47 = getelementptr i8, ptr %t46, i64 8
  %t48 = load ptr, ptr %t47
  store ptr %t48, ptr %l19
  %t49 = load ptr, ptr %l1
  %t50 = getelementptr i8, ptr %t49, i64 16
  %t51 = load i64, ptr %t50
  store i64 %t51, ptr %l20
  %t52 = load i64, ptr %l2
  %t53 = trunc i64 %t52 to i8
  store i8 %t53, ptr %l21
  %t54 = load ptr, ptr %l19
  %t55 = load i64, ptr %l20
  %t56 = mul i64 %t55, 1
  %t57 = getelementptr i8, ptr %t54, i64 %t56
  %t58 = load i8, ptr %l21
  store i8 %t58, ptr %t57
  %t59 = load ptr, ptr %l1
  %t60 = getelementptr i8, ptr %t59, i64 16
  %t61 = load i64, ptr %t60
  %t62 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t61, i64 1)
  %t63 = extractvalue { i64, i1 } %t62, 0
  %t64 = extractvalue { i64, i1 } %t62, 1
  br i1 %t64, label %check.3, label %checked.4
check.3:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 348)
  unreachable
checked.4:
  store i64 %t63, ptr %l22
  %t65 = load ptr, ptr %l1
  %t66 = getelementptr i8, ptr %t65, i64 16
  %t67 = load i64, ptr %l22
  store i64 %t67, ptr %t66
  %t68 = load ptr, ptr %l1
  %t69 = getelementptr i8, ptr %t68, i64 16
  %t70 = load i64, ptr %t69
  store i64 %t70, ptr %l23
  %t71 = load ptr, ptr %l19
  %t72 = load i64, ptr %l23
  %t73 = mul i64 %t72, 1
  %t74 = getelementptr i8, ptr %t71, i64 %t73
  store i8 0, ptr %t74
  br label %bb14
bb16:
  br label %bb14
}

define internal i8 @"saw std.stringbuilder.StringBuilder.has(mark: std.stringbuilder.BuilderMark)"(ptr noalias %p1, i8 %p2) #0 {
entry:
  %l0 = alloca i8, align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca i8, align 1
  %l3 = alloca i8, align 1
  %l4 = alloca i8, align 1
  %l5 = alloca i8, align 1
  %l6 = alloca i8, align 1
  store ptr %p1, ptr %l1
  store i8 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = getelementptr i8, ptr %t0, i64 33
  %t2 = load i8, ptr %t1
  store i8 %t2, ptr %l3
  %t3 = load i8, ptr %l2
  %t4 = icmp eq i8 %t3, %t3
  store i8 %t3, ptr %l4
  %t5 = load i8, ptr %l3
  %t6 = load i8, ptr %l4
  %t7 = and i8 %t5, %t6
  store i8 %t7, ptr %l5
  %t8 = load i8, ptr %l5
  %t9 = icmp ne i8 %t8, 0
  %t10 = zext i1 %t9 to i8
  store i8 %t10, ptr %l6
  %t11 = load i8, ptr %l6
  store i8 %t11, ptr %l0
  %t12 = load i8, ptr %l0
  ret i8 %t12
}

define internal void @"saw std.stringbuilder.StringBuilder.set(mark: std.stringbuilder.BuilderMark)"(ptr noalias %p1, i8 %p2) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca i8, align 1
  %l3 = alloca i8, align 1
  %l4 = alloca i8, align 1
  %l5 = alloca i8, align 1
  store ptr %p1, ptr %l1
  store i8 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = getelementptr i8, ptr %t0, i64 33
  %t2 = load i8, ptr %t1
  store i8 %t2, ptr %l3
  %t3 = load i8, ptr %l2
  %t4 = icmp eq i8 %t3, %t3
  store i8 %t3, ptr %l4
  %t5 = load i8, ptr %l3
  %t6 = load i8, ptr %l4
  %t7 = or i8 %t5, %t6
  store i8 %t7, ptr %l5
  %t8 = load ptr, ptr %l1
  %t9 = getelementptr i8, ptr %t8, i64 33
  %t10 = load i8, ptr %l5
  store i8 %t10, ptr %t9
  ret void
}

define internal void @"saw std.stringbuilder.StringBuilder.cut_before(b: Int)"(ptr noalias %p1, i64 %p2) #0 {
entry:
  %l0 = alloca [0 x i8], align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca ptr, align 8
  %l4 = alloca i8, align 1
  %l5 = alloca ptr, align 8
  %l6 = alloca i64, align 8
  %l7 = alloca i8, align 1
  %l8 = alloca ptr, align 8
  %l9 = alloca i64, align 8
  %l10 = alloca i64, align 8
  %l11 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  store ptr %t0, ptr %l3
  %t1 = load ptr, ptr %l3
  %t2 = call i8 @"saw std.stringbuilder.StringBuilder.is_truncated()"(ptr %t1)
  store i8 %t2, ptr %l4
  br label %bb2
bb1:
  %t3 = load ptr, ptr %l1
  %t4 = load i8, ptr %t3
  %t5 = zext i8 %t4 to i64
  switch i64 %t5, label %nocase.0 [ i64 1, label %bb6 i64 0, label %bb7 ]
nocase.0:
  unreachable
bb2:
  %t6 = load i8, ptr %l4
  %t7 = icmp ne i8 %t6, 0
  br i1 %t7, label %bb3, label %bb4
bb3:
  ret void
bb4:
  br label %bb1
bb5:
  %t8 = load ptr, ptr %l1
  store ptr %t8, ptr %l11
  %t9 = load ptr, ptr %l11
  call void @"saw std.stringbuilder.StringBuilder.mark_truncated()"(ptr %t9)
  br label %bb9
bb6:
  %t10 = load ptr, ptr %l1
  %t11 = getelementptr i8, ptr %t10, i64 8
  %t12 = load ptr, ptr %t11
  store ptr %t12, ptr %l5
  %t13 = load ptr, ptr %l1
  %t14 = getelementptr i8, ptr %t13, i64 16
  %t15 = load i64, ptr %t14
  store i64 %t15, ptr %l6
  %t16 = load i64, ptr %l2
  %t17 = trunc i64 %t16 to i8
  store i8 %t17, ptr %l7
  %t18 = load ptr, ptr %l5
  %t19 = load i64, ptr %l6
  %t20 = mul i64 %t19, 1
  %t21 = getelementptr i8, ptr %t18, i64 %t20
  %t22 = load i8, ptr %l7
  store i8 %t22, ptr %t21
  %t23 = load ptr, ptr %l5
  store ptr %t23, ptr %l8
  %t24 = load ptr, ptr %l1
  %t25 = getelementptr i8, ptr %t24, i64 16
  %t26 = load i64, ptr %t25
  %t27 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t26, i64 1)
  %t28 = extractvalue { i64, i1 } %t27, 0
  %t29 = extractvalue { i64, i1 } %t27, 1
  br i1 %t29, label %check.1, label %checked.2
check.1:
  call void @__saw_fail_overflow(ptr @.bytes.5, i64 17, i64 476)
  unreachable
checked.2:
  store i64 %t28, ptr %l9
  %t30 = load ptr, ptr %l8
  %t31 = load i64, ptr %l9
  %t32 = call i64 @"saw std.utf8.utf8_cut_before_last(bytes: UnsafeConstPointer<Int8>, count: Int)"(ptr %t30, i64 %t31)
  store i64 %t32, ptr %l10
  br label %bb8
bb7:
  br label %bb5
bb8:
  %t33 = load ptr, ptr %l1
  %t34 = getelementptr i8, ptr %t33, i64 16
  %t35 = load i64, ptr %l10
  store i64 %t35, ptr %t34
  br label %bb5
bb9:
  ret void
}

define internal i64 @"saw std.utf8.utf8_cut_before_last(bytes: UnsafeConstPointer<Int8>, count: Int)"(ptr %p1, i64 %p2) #0 {
entry:
  %l0 = alloca i64, align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca i64, align 8
  %l5 = alloca i64, align 8
  %l6 = alloca i8, align 1
  %l7 = alloca i8, align 1
  %l8 = alloca i64, align 8
  %l9 = alloca i64, align 8
  %l10 = alloca i8, align 1
  %l11 = alloca i8, align 1
  %l12 = alloca i64, align 8
  %l13 = alloca i64, align 8
  %l14 = alloca i64, align 8
  %l15 = alloca i64, align 8
  %l16 = alloca i64, align 8
  %l17 = alloca i64, align 8
  %l18 = alloca i8, align 1
  %l19 = alloca i64, align 8
  %l20 = alloca i64, align 8
  %l21 = alloca i8, align 1
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load i64, ptr %l2
  %t1 = call { i64, i1 } @llvm.ssub.with.overflow.i64(i64 %t0, i64 1)
  %t2 = extractvalue { i64, i1 } %t1, 0
  %t3 = extractvalue { i64, i1 } %t1, 1
  br i1 %t3, label %check.0, label %checked.1
check.0:
  call void @__saw_fail_overflow(ptr @.bytes.60, i64 8, i64 102)
  unreachable
checked.1:
  store i64 %t2, ptr %l4
  %t4 = load i64, ptr %l4
  store i64 %t4, ptr %l3
  %t5 = load i64, ptr %l3
  store i64 %t5, ptr %l5
  br label %bb1
bb1:
  %t6 = load i64, ptr %l5
  %t7 = icmp sgt i64 %t6, 0
  %t8 = zext i1 %t7 to i8
  store i8 %t8, ptr %l7
  %t9 = load i8, ptr %l7
  %t10 = icmp ne i8 %t9, 0
  br i1 %t10, label %bb4, label %bb5
bb2:
  %t11 = load ptr, ptr %l1
  %t12 = load i64, ptr %l2
  %t13 = load i64, ptr %l5
  %t14 = call i64 @"saw std.utf8.utf8_sequence_width(bytes: UnsafeConstPointer<Int8>, count: Int, at: Int)"(ptr %t11, i64 %t12, i64 %t13)
  store i64 %t14, ptr %l14
  br label %bb11
bb3:
  %t15 = load i8, ptr %l6
  %t16 = icmp ne i8 %t15, 0
  br i1 %t16, label %bb9, label %bb2
bb4:
  %t17 = load i64, ptr %l3
  %t18 = load i64, ptr %l5
  %t19 = call { i64, i1 } @llvm.ssub.with.overflow.i64(i64 %t17, i64 %t18)
  %t20 = extractvalue { i64, i1 } %t19, 0
  %t21 = extractvalue { i64, i1 } %t19, 1
  br i1 %t21, label %check.2, label %checked.3
check.2:
  call void @__saw_fail_overflow(ptr @.bytes.60, i64 8, i64 104)
  unreachable
checked.3:
  store i64 %t20, ptr %l8
  %t22 = load i64, ptr @"static std.utf8.LONGEST_SEQUENCE"
  %t23 = call { i64, i1 } @llvm.ssub.with.overflow.i64(i64 %t22, i64 1)
  %t24 = extractvalue { i64, i1 } %t23, 0
  %t25 = extractvalue { i64, i1 } %t23, 1
  br i1 %t25, label %check.4, label %checked.5
check.4:
  call void @__saw_fail_overflow(ptr @.bytes.60, i64 8, i64 104)
  unreachable
checked.5:
  store i64 %t24, ptr %l9
  %t26 = load i64, ptr %l8
  %t27 = load i64, ptr %l9
  %t28 = icmp slt i64 %t26, %t27
  %t29 = zext i1 %t28 to i8
  store i8 %t29, ptr %l10
  %t30 = load i8, ptr %l10
  %t31 = icmp ne i8 %t30, 0
  br i1 %t31, label %bb6, label %bb7
bb5:
  store i8 0, ptr %l6
  br label %bb3
bb6:
  %t32 = load ptr, ptr %l1
  %t33 = load i64, ptr %l5
  %t34 = load i64, ptr @"static std.utf8.CONTINUATION_LOW"
  %t35 = load i64, ptr @"static std.utf8.CONTINUATION_HIGH"
  %t36 = call i8 @"saw std.utf8.utf8_byte_in(bytes: UnsafeConstPointer<Int8>, at: Int, low: Int, high: Int)"(ptr %t32, i64 %t33, i64 %t34, i64 %t35)
  store i8 %t36, ptr %l11
  br label %bb8
bb7:
  store i8 0, ptr %l6
  br label %bb3
bb8:
  %t37 = load i8, ptr %l11
  store i8 %t37, ptr %l6
  br label %bb3
bb9:
  br label %bb10
bb10:
  %t38 = load i64, ptr %l5
  %t39 = call { i64, i1 } @llvm.ssub.with.overflow.i64(i64 %t38, i64 1)
  %t40 = extractvalue { i64, i1 } %t39, 0
  %t41 = extractvalue { i64, i1 } %t39, 1
  br i1 %t41, label %check.6, label %checked.7
check.6:
  call void @__saw_fail_overflow(ptr @.bytes.60, i64 8, i64 105)
  unreachable
checked.7:
  store i64 %t40, ptr %l12
  %t42 = load i64, ptr %l12
  store i64 %t42, ptr %l5
  br label %bb1
bb11:
  %t43 = load i64, ptr %l14
  store i64 %t43, ptr %l13
  %t44 = load i64, ptr %l5
  store i64 %t44, ptr %l16
  %t45 = load i64, ptr %l13
  %t46 = icmp slt i64 %t45, 0
  %t47 = zext i1 %t46 to i8
  store i8 %t47, ptr %l18
  %t48 = load i8, ptr %l18
  %t49 = icmp ne i8 %t48, 0
  br i1 %t49, label %bb13, label %bb14
bb12:
  %t50 = load i64, ptr %l16
  %t51 = load i64, ptr %l17
  %t52 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t50, i64 %t51)
  %t53 = extractvalue { i64, i1 } %t52, 0
  %t54 = extractvalue { i64, i1 } %t52, 1
  br i1 %t54, label %check.8, label %checked.9
check.8:
  call void @__saw_fail_overflow(ptr @.bytes.60, i64 8, i64 108)
  unreachable
checked.9:
  store i64 %t53, ptr %l20
  %t55 = load i64, ptr %l20
  store i64 %t55, ptr %l15
  %t56 = load i64, ptr %l15
  %t57 = load i64, ptr %l2
  %t58 = icmp eq i64 %t56, %t57
  %t59 = zext i1 %t58 to i8
  store i8 %t59, ptr %l21
  %t60 = load i8, ptr %l21
  %t61 = icmp ne i8 %t60, 0
  br i1 %t61, label %bb16, label %bb17
bb13:
  %t62 = load i64, ptr %l13
  %t63 = call { i64, i1 } @llvm.ssub.with.overflow.i64(i64 0, i64 %t62)
  %t64 = extractvalue { i64, i1 } %t63, 0
  %t65 = extractvalue { i64, i1 } %t63, 1
  br i1 %t65, label %check.10, label %checked.11
check.10:
  call void @__saw_fail_overflow(ptr @.bytes.60, i64 8, i64 108)
  unreachable
checked.11:
  store i64 %t64, ptr %l19
  %t66 = load i64, ptr %l19
  store i64 %t66, ptr %l17
  br label %bb12
bb14:
  %t67 = load i64, ptr %l13
  store i64 %t67, ptr %l17
  br label %bb12
bb15:
  %t68 = load i64, ptr %l0
  ret i64 %t68
bb16:
  %t69 = load i64, ptr %l5
  store i64 %t69, ptr %l0
  br label %bb15
bb17:
  %t70 = load i64, ptr %l3
  store i64 %t70, ptr %l0
  br label %bb15
}

define internal i64 @"saw std.utf8.utf8_sequence_width(bytes: UnsafeConstPointer<Int8>, count: Int, at: Int)"(ptr %p1, i64 %p2, i64 %p3) #0 {
entry:
  %l0 = alloca i64, align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca i64, align 8
  %l5 = alloca i64, align 8
  %l6 = alloca i8, align 1
  %l7 = alloca i8, align 1
  %l8 = alloca i8, align 1
  %l9 = alloca i8, align 1
  %l10 = alloca i64, align 8
  %l11 = alloca i64, align 8
  %l12 = alloca i8, align 1
  %l13 = alloca i8, align 1
  %l14 = alloca i64, align 8
  %l15 = alloca i64, align 8
  %l16 = alloca i8, align 1
  %l17 = alloca i8, align 1
  %l18 = alloca i8, align 1
  %l19 = alloca i8, align 1
  %l20 = alloca i64, align 8
  %l21 = alloca i8, align 1
  %l22 = alloca i8, align 1
  %l23 = alloca i64, align 8
  %l24 = alloca i8, align 1
  %l25 = alloca ptr, align 8
  %l26 = alloca i64, align 8
  %l27 = alloca i8, align 1
  %l28 = alloca i8, align 1
  %l29 = alloca i64, align 8
  %l30 = alloca i64, align 8
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  store i64 %p3, ptr %l3
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = load i64, ptr %l3
  %t2 = call i64 @"saw std.utf8.utf8_byte(bytes: UnsafeConstPointer<Int8>, at: Int)"(ptr %t0, i64 %t1)
  store i64 %t2, ptr %l5
  br label %bb1
bb1:
  %t3 = load i64, ptr %l5
  store i64 %t3, ptr %l4
  %t4 = load i64, ptr %l4
  %t5 = load i64, ptr @"static std.utf8.ASCII_END"
  %t6 = icmp slt i64 %t4, %t5
  %t7 = zext i1 %t6 to i8
  store i8 %t7, ptr %l6
  %t8 = load i8, ptr %l6
  %t9 = icmp ne i8 %t8, 0
  br i1 %t9, label %bb3, label %bb4
bb2:
  %t10 = load i64, ptr %l4
  %t11 = load i64, ptr @"static std.utf8.TWO_BYTE_LEAD_LOW"
  %t12 = icmp slt i64 %t10, %t11
  %t13 = zext i1 %t12 to i8
  store i8 %t13, ptr %l8
  %t14 = load i8, ptr %l8
  %t15 = icmp ne i8 %t14, 0
  br i1 %t15, label %bb8, label %bb7
bb3:
  store i64 1, ptr %l0
  %t16 = load i64, ptr %l0
  ret i64 %t16
bb4:
  br label %bb2
bb5:
  %t17 = load i64, ptr %l4
  %t18 = load i64, ptr @"static std.utf8.THREE_BYTE_LEAD_LOW"
  %t19 = icmp slt i64 %t17, %t18
  %t20 = zext i1 %t19 to i8
  store i8 %t20, ptr %l12
  %t21 = load i8, ptr %l12
  %t22 = icmp ne i8 %t21, 0
  br i1 %t22, label %bb12, label %bb13
bb6:
  %t23 = load i8, ptr %l7
  %t24 = icmp ne i8 %t23, 0
  br i1 %t24, label %bb9, label %bb10
bb7:
  %t25 = load i64, ptr %l4
  %t26 = load i64, ptr @"static std.utf8.LEAD_END"
  %t27 = icmp sge i64 %t25, %t26
  %t28 = zext i1 %t27 to i8
  store i8 %t28, ptr %l9
  %t29 = load i8, ptr %l9
  store i8 %t29, ptr %l7
  br label %bb6
bb8:
  store i8 1, ptr %l7
  br label %bb6
bb9:
  store i64 -1, ptr %l10
  %t30 = load i64, ptr %l10
  store i64 %t30, ptr %l0
  %t31 = load i64, ptr %l0
  ret i64 %t31
bb10:
  br label %bb5
bb11:
  %t32 = load i64, ptr @"static std.utf8.CONTINUATION_LOW"
  store i64 %t32, ptr %l14
  %t33 = load i64, ptr @"static std.utf8.CONTINUATION_HIGH"
  store i64 %t33, ptr %l15
  %t34 = load i64, ptr %l4
  %t35 = load i64, ptr @"static std.utf8.OVERLONG_THREE_LEAD"
  %t36 = icmp eq i64 %t34, %t35
  %t37 = zext i1 %t36 to i8
  store i8 %t37, ptr %l16
  %t38 = load i8, ptr %l16
  %t39 = icmp ne i8 %t38, 0
  br i1 %t39, label %bb17, label %bb18
bb12:
  store i64 2, ptr %l11
  br label %bb11
bb13:
  %t40 = load i64, ptr %l4
  %t41 = load i64, ptr @"static std.utf8.FOUR_BYTE_LEAD_LOW"
  %t42 = icmp slt i64 %t40, %t41
  %t43 = zext i1 %t42 to i8
  store i8 %t43, ptr %l13
  %t44 = load i8, ptr %l13
  %t45 = icmp ne i8 %t44, 0
  br i1 %t45, label %bb14, label %bb15
bb14:
  store i64 3, ptr %l11
  br label %bb11
bb15:
  store i64 4, ptr %l11
  br label %bb11
bb16:
  store i64 1, ptr %l20
  br label %bb25
bb17:
  %t46 = load i64, ptr @"static std.utf8.OVERLONG_THREE_LOW"
  store i64 %t46, ptr %l14
  br label %bb16
bb18:
  %t47 = load i64, ptr %l4
  %t48 = load i64, ptr @"static std.utf8.SURROGATE_LEAD"
  %t49 = icmp eq i64 %t47, %t48
  %t50 = zext i1 %t49 to i8
  store i8 %t50, ptr %l17
  %t51 = load i8, ptr %l17
  %t52 = icmp ne i8 %t51, 0
  br i1 %t52, label %bb19, label %bb20
bb19:
  %t53 = load i64, ptr @"static std.utf8.SURROGATE_HIGH"
  store i64 %t53, ptr %l15
  br label %bb16
bb20:
  %t54 = load i64, ptr %l4
  %t55 = load i64, ptr @"static std.utf8.OVERLONG_FOUR_LEAD"
  %t56 = icmp eq i64 %t54, %t55
  %t57 = zext i1 %t56 to i8
  store i8 %t57, ptr %l18
  %t58 = load i8, ptr %l18
  %t59 = icmp ne i8 %t58, 0
  br i1 %t59, label %bb21, label %bb22
bb21:
  %t60 = load i64, ptr @"static std.utf8.OVERLONG_FOUR_LOW"
  store i64 %t60, ptr %l14
  br label %bb16
bb22:
  %t61 = load i64, ptr %l4
  %t62 = load i64, ptr @"static std.utf8.MAX_SCALAR_LEAD"
  %t63 = icmp eq i64 %t61, %t62
  %t64 = zext i1 %t63 to i8
  store i8 %t64, ptr %l19
  %t65 = load i8, ptr %l19
  %t66 = icmp ne i8 %t65, 0
  br i1 %t66, label %bb23, label %bb24
bb23:
  %t67 = load i64, ptr @"static std.utf8.MAX_SCALAR_HIGH"
  store i64 %t67, ptr %l15
  br label %bb16
bb24:
  br label %bb16
bb25:
  %t68 = load i64, ptr %l20
  %t69 = load i64, ptr %l11
  %t70 = icmp slt i64 %t68, %t69
  %t71 = zext i1 %t70 to i8
  store i8 %t71, ptr %l21
  %t72 = load i8, ptr %l21
  %t73 = icmp ne i8 %t72, 0
  br i1 %t73, label %bb27, label %bb26
bb26:
  %t74 = load i64, ptr %l11
  store i64 %t74, ptr %l0
  %t75 = load i64, ptr %l0
  ret i64 %t75
bb27:
  br label %bb28
bb28:
  %t76 = load i64, ptr %l3
  %t77 = load i64, ptr %l20
  %t78 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t76, i64 %t77)
  %t79 = extractvalue { i64, i1 } %t78, 0
  %t80 = extractvalue { i64, i1 } %t78, 1
  br i1 %t80, label %check.0, label %checked.1
check.0:
  call void @__saw_fail_overflow(ptr @.bytes.60, i64 8, i64 88)
  unreachable
checked.1:
  store i64 %t79, ptr %l23
  %t81 = load i64, ptr %l23
  %t82 = load i64, ptr %l2
  %t83 = icmp sge i64 %t81, %t82
  %t84 = zext i1 %t83 to i8
  store i8 %t84, ptr %l24
  %t85 = load i8, ptr %l24
  %t86 = icmp ne i8 %t85, 0
  br i1 %t86, label %bb32, label %bb31
bb29:
  %t87 = load i64, ptr @"static std.utf8.CONTINUATION_LOW"
  store i64 %t87, ptr %l14
  %t88 = load i64, ptr @"static std.utf8.CONTINUATION_HIGH"
  store i64 %t88, ptr %l15
  %t89 = load i64, ptr %l20
  %t90 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t89, i64 1)
  %t91 = extractvalue { i64, i1 } %t90, 0
  %t92 = extractvalue { i64, i1 } %t90, 1
  br i1 %t92, label %check.2, label %checked.3
check.2:
  call void @__saw_fail_overflow(ptr @.bytes.60, i64 8, i64 93)
  unreachable
checked.3:
  store i64 %t91, ptr %l30
  %t93 = load i64, ptr %l30
  store i64 %t93, ptr %l20
  br label %bb25
bb30:
  %t94 = load i8, ptr %l22
  %t95 = icmp ne i8 %t94, 0
  br i1 %t95, label %bb34, label %bb35
bb31:
  %t96 = load ptr, ptr %l1
  store ptr %t96, ptr %l25
  %t97 = load i64, ptr %l3
  %t98 = load i64, ptr %l20
  %t99 = call { i64, i1 } @llvm.sadd.with.overflow.i64(i64 %t97, i64 %t98)
  %t100 = extractvalue { i64, i1 } %t99, 0
  %t101 = extractvalue { i64, i1 } %t99, 1
  br i1 %t101, label %check.4, label %checked.5
check.4:
  call void @__saw_fail_overflow(ptr @.bytes.60, i64 8, i64 88)
  unreachable
checked.5:
  store i64 %t100, ptr %l26
  %t102 = load ptr, ptr %l25
  %t103 = load i64, ptr %l26
  %t104 = load i64, ptr %l14
  %t105 = load i64, ptr %l15
  %t106 = call i8 @"saw std.utf8.utf8_byte_in(bytes: UnsafeConstPointer<Int8>, at: Int, low: Int, high: Int)"(ptr %t102, i64 %t103, i64 %t104, i64 %t105)
  store i8 %t106, ptr %l27
  br label %bb33
bb32:
  store i8 1, ptr %l22
  br label %bb30
bb33:
  %t107 = load i8, ptr %l27
  %t108 = xor i8 %t107, 1
  store i8 %t108, ptr %l28
  %t109 = load i8, ptr %l28
  store i8 %t109, ptr %l22
  br label %bb30
bb34:
  %t110 = load i64, ptr %l20
  %t111 = call { i64, i1 } @llvm.ssub.with.overflow.i64(i64 0, i64 %t110)
  %t112 = extractvalue { i64, i1 } %t111, 0
  %t113 = extractvalue { i64, i1 } %t111, 1
  br i1 %t113, label %check.6, label %checked.7
check.6:
  call void @__saw_fail_overflow(ptr @.bytes.60, i64 8, i64 89)
  unreachable
checked.7:
  store i64 %t112, ptr %l29
  %t114 = load i64, ptr %l29
  store i64 %t114, ptr %l0
  %t115 = load i64, ptr %l0
  ret i64 %t115
bb35:
  br label %bb29
}

define internal i8 @"saw std.utf8.utf8_byte_in(bytes: UnsafeConstPointer<Int8>, at: Int, low: Int, high: Int)"(ptr %p1, i64 %p2, i64 %p3, i64 %p4) #0 {
entry:
  %l0 = alloca i8, align 1
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca i64, align 8
  %l5 = alloca i64, align 8
  %l6 = alloca i64, align 8
  %l7 = alloca i8, align 1
  %l8 = alloca i8, align 1
  %l9 = alloca i8, align 1
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  store i64 %p3, ptr %l3
  store i64 %p4, ptr %l4
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = load i64, ptr %l2
  %t2 = call i64 @"saw std.utf8.utf8_byte(bytes: UnsafeConstPointer<Int8>, at: Int)"(ptr %t0, i64 %t1)
  store i64 %t2, ptr %l6
  br label %bb1
bb1:
  %t3 = load i64, ptr %l6
  store i64 %t3, ptr %l5
  %t4 = load i64, ptr %l5
  %t5 = load i64, ptr %l3
  %t6 = icmp sge i64 %t4, %t5
  %t7 = zext i1 %t6 to i8
  store i8 %t7, ptr %l8
  %t8 = load i8, ptr %l8
  %t9 = icmp ne i8 %t8, 0
  br i1 %t9, label %bb3, label %bb4
bb2:
  %t10 = load i8, ptr %l7
  store i8 %t10, ptr %l0
  %t11 = load i8, ptr %l0
  ret i8 %t11
bb3:
  %t12 = load i64, ptr %l5
  %t13 = load i64, ptr %l4
  %t14 = icmp sle i64 %t12, %t13
  %t15 = zext i1 %t14 to i8
  store i8 %t15, ptr %l9
  %t16 = load i8, ptr %l9
  store i8 %t16, ptr %l7
  br label %bb2
bb4:
  store i8 0, ptr %l7
  br label %bb2
}

define internal i64 @"saw std.utf8.utf8_byte(bytes: UnsafeConstPointer<Int8>, at: Int)"(ptr %p1, i64 %p2) #0 {
entry:
  %l0 = alloca i64, align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca i64, align 8
  %l3 = alloca i64, align 8
  %l4 = alloca i8, align 1
  %l5 = alloca i64, align 8
  store ptr %p1, ptr %l1
  store i64 %p2, ptr %l2
  br label %bb0
bb0:
  %t0 = load i64, ptr %l2
  store i64 %t0, ptr %l3
  %t1 = load ptr, ptr %l1
  %t2 = load i64, ptr %l3
  %t3 = mul i64 %t2, 1
  %t4 = getelementptr i8, ptr %t1, i64 %t3
  %t5 = load i8, ptr %t4
  store i8 %t5, ptr %l4
  %t6 = load i8, ptr %l4
  %t7 = zext i8 %t6 to i64
  %t8 = trunc i64 %t7 to i8
  %t9 = icmp eq i8 %t8, %t6
  %t10 = icmp sge i64 %t7, 0
  %t11 = and i1 %t9, %t10
  %t12 = zext i8 %t6 to i64
  store i64 %t12, ptr %l5
  %t13 = load i64, ptr %l5
  store i64 %t13, ptr %l0
  %t14 = load i64, ptr %l0
  ret i64 %t14
}

define internal void @"saw try failure std.alloc.AllocError"(ptr %file, i64 %file_len, i64 %line, ptr %error) noinline noreturn #0 {
entry:
  %t0 = alloca [512 x i8], align 1
  %t1 = alloca [40 x i8], align 8
  %t8 = alloca [24 x i8], align 8
  call void @"saw std.stringbuilder.StringBuilder.init(bytes: UnsafePointer<Int8>, capacity: Int)"(ptr %t1, ptr %t0, i64 512)
  call void @"saw std.alloc.AllocError.format(into: &var std.stringbuilder.StringBuilder)"(ptr %error, ptr %t1)
  %t2 = call i64 @"saw std.stringbuilder.StringBuilder.len()"(ptr %t1)
  %t3 = load i8, ptr %t1
  %t4 = getelementptr i8, ptr %t1, i64 8
  %t5 = load ptr, ptr %t4
  %t6 = icmp ne i8 %t3, 0
  %t7 = select i1 %t6, ptr %t5, ptr %t0
  store i64 0, ptr %t8
  %t9 = getelementptr i8, ptr %t8, i64 8
  store ptr %t7, ptr %t9
  %t10 = getelementptr i8, ptr %t8, i64 16
  store i64 %t2, ptr %t10
  call void @__saw_fail_parts(ptr %file, i64 %file_len, i64 %line, ptr @.bytes.61, i64 13, ptr %t8, i64 1)
  unreachable
}

define internal void @"saw fail site 0,1,0,1,0,"(ptr %file, i64 %file_len, i64 %line, ptr %lead, i64 %lead_len, ptr %p0a, i64 %p0b, i64 %p1a, ptr %p2a, i64 %p2b, i64 %p3a, ptr %p4a, i64 %p4b) noinline noreturn #0 {
entry:
  %t0 = alloca [120 x i8], align 8
  store i64 0, ptr %t0
  %t1 = getelementptr i8, ptr %t0, i64 8
  store ptr %p0a, ptr %t1
  %t2 = getelementptr i8, ptr %t0, i64 16
  store i64 %p0b, ptr %t2
  %t3 = getelementptr i8, ptr %t0, i64 24
  store i64 1, ptr %t3
  %t4 = getelementptr i8, ptr %t0, i64 32
  store i64 %p1a, ptr %t4
  %t5 = getelementptr i8, ptr %t0, i64 48
  store i64 0, ptr %t5
  %t6 = getelementptr i8, ptr %t0, i64 56
  store ptr %p2a, ptr %t6
  %t7 = getelementptr i8, ptr %t0, i64 64
  store i64 %p2b, ptr %t7
  %t8 = getelementptr i8, ptr %t0, i64 72
  store i64 1, ptr %t8
  %t9 = getelementptr i8, ptr %t0, i64 80
  store i64 %p3a, ptr %t9
  %t10 = getelementptr i8, ptr %t0, i64 96
  store i64 0, ptr %t10
  %t11 = getelementptr i8, ptr %t0, i64 104
  store ptr %p4a, ptr %t11
  %t12 = getelementptr i8, ptr %t0, i64 112
  store i64 %p4b, ptr %t12
  call void @__saw_fail_parts(ptr %file, i64 %file_len, i64 %line, ptr %lead, i64 %lead_len, ptr %t0, i64 5)
  unreachable
}

@__saw_argc = internal global i32 0
@__saw_argv = internal global ptr null

define i32 @__saw_rt_get_argc() #0 {
  %v = load i32, ptr @__saw_argc
  ret i32 %v
}

define ptr @__saw_rt_get_argv() #0 {
  %v = load ptr, ptr @__saw_argv
  ret ptr %v
}

define internal i32 @__saw_main() #0 {
entry:
  call void @"saw hello.main()"()
  ret i32 0
}

define i32 @main(i32 %argc, ptr %argv) #0 {
entry:
  store i32 %argc, ptr @__saw_argc
  store ptr %argv, ptr @__saw_argv
  call void @__saw_rt_main_start()
  %status = call i32 @__saw_main()
  ret i32 %status
}

define internal i64 @__saw_render_uint(ptr %out, i64 %v) #0 {
entry:
  %tmp = alloca [24 x i8], align 1
  br label %loop
loop:
  %n = phi i64 [ %v, %entry ], [ %q, %loop ]
  %i = phi i64 [ 24, %entry ], [ %i1, %loop ]
  %q = udiv i64 %n, 10
  %r = urem i64 %n, 10
  %d = trunc i64 %r to i8
  %c = add i8 %d, 48
  %i1 = sub i64 %i, 1
  %p = getelementptr i8, ptr %tmp, i64 %i1
  store i8 %c, ptr %p
  %more = icmp ne i64 %q, 0
  br i1 %more, label %loop, label %done
done:
  %len = sub i64 24, %i1
  %src = getelementptr i8, ptr %tmp, i64 %i1
  call void @llvm.memcpy.p0.p0.i64(ptr align 1 %out, ptr align 1 %src, i64 %len, i1 false)
  ret i64 %len
}

define internal i64 @__saw_render_int(ptr %out, i64 %v) #0 {
entry:
  %neg = icmp slt i64 %v, 0
  br i1 %neg, label %minus, label %plain
minus:
  store i8 45, ptr %out
  %mag = sub i64 0, %v
  %rest = getelementptr i8, ptr %out, i64 1
  %n = call i64 @__saw_render_uint(ptr %rest, i64 %mag)
  %len = add i64 %n, 1
  ret i64 %len
plain:
  %m = call i64 @__saw_render_uint(ptr %out, i64 %v)
  ret i64 %m
}

define internal i64 @__saw_append(ptr %buf, i64 %pos, ptr %src, i64 %len) #0 {
entry:
  %closed = icmp slt i64 %pos, 0
  br i1 %closed, label %keep, label %open
keep:
  ret i64 %pos
open:
  %room = sub i64 508, %pos
  %fits = icmp ule i64 %len, %room
  br i1 %fits, label %whole, label %back
whole:
  %at = getelementptr i8, ptr %buf, i64 %pos
  call void @llvm.memcpy.p0.p0.i64(ptr align 1 %at, ptr align 1 %src, i64 %len, i1 false)
  %end = add i64 %pos, %len
  ret i64 %end
back:
  %n = phi i64 [ %room, %open ], [ %n1, %step ]
  %none = icmp eq i64 %n, 0
  br i1 %none, label %cut, label %test
test:
  %p = getelementptr i8, ptr %src, i64 %n
  %b = load i8, ptr %p
  %hi = and i8 %b, -64
  %inside = icmp eq i8 %hi, -128
  br i1 %inside, label %step, label %cut
step:
  %n1 = sub i64 %n, 1
  br label %back
cut:
  %at2 = getelementptr i8, ptr %buf, i64 %pos
  call void @llvm.memcpy.p0.p0.i64(ptr align 1 %at2, ptr align 1 %src, i64 %n, i1 false)
  %stop = add i64 %pos, %n
  %shut = sub i64 -1, %stop
  ret i64 %shut
}

define internal i64 @__saw_finish(ptr %buf, i64 %pos) #0 {
entry:
  %cut = icmp slt i64 %pos, 0
  br i1 %cut, label %mark, label %line
mark:
  %stop = sub i64 -1, %pos
  %m0 = getelementptr i8, ptr %buf, i64 %stop
  store i8 -30, ptr %m0
  %m1 = getelementptr i8, ptr %m0, i64 1
  store i8 -128, ptr %m1
  %m2 = getelementptr i8, ptr %m0, i64 2
  store i8 -90, ptr %m2
  %marked = add i64 %stop, 3
  br label %line
line:
  %end = phi i64 [ %marked, %mark ], [ %pos, %entry ]
  %nl = getelementptr i8, ptr %buf, i64 %end
  store i8 10, ptr %nl
  %total = add i64 %end, 1
  ret i64 %total
}

define internal i64 @__saw_append_int(ptr %buf, i64 %pos, i64 %v) #0 {
entry:
  %tmp = alloca [24 x i8], align 1
  %n = call i64 @__saw_render_int(ptr %tmp, i64 %v)
  %end = call i64 @__saw_append(ptr %buf, i64 %pos, ptr %tmp, i64 %n)
  ret i64 %end
}

define internal i64 @__saw_append_uint(ptr %buf, i64 %pos, i64 %v) #0 {
entry:
  %tmp = alloca [24 x i8], align 1
  %n = call i64 @__saw_render_uint(ptr %tmp, i64 %v)
  %end = call i64 @__saw_append(ptr %buf, i64 %pos, ptr %tmp, i64 %n)
  ret i64 %end
}

@__saw_fail_at = private unnamed_addr constant [9 x i8] c"panic at "
@__saw_fail_colon = private unnamed_addr constant [2 x i8] c": "
@__saw_fail_true = private unnamed_addr constant [4 x i8] c"true"
@__saw_fail_false = private unnamed_addr constant [5 x i8] c"false"
@__saw_fail_overflow.reason = private unnamed_addr constant [16 x i8] c"integer overflow"
@__saw_fail_divide.reason = private unnamed_addr constant [16 x i8] c"division by zero"
@__saw_fail_shift.reason = private unnamed_addr constant [18 x i8] c"shift out of range"
@__saw_fail_unwrap.reason = private unnamed_addr constant [20 x i8] c"force unwrap of None"
@__saw_fail_try.reason = private unnamed_addr constant [11 x i8] c"try! failed"

define internal i64 @__saw_fail_head(ptr %buf, ptr %file, i64 %file_len, i64 %line) #0 {
entry:
  %at = call i64 @__saw_append(ptr %buf, i64 0, ptr @__saw_fail_at, i64 9)
  %named = call i64 @__saw_append(ptr %buf, i64 %at, ptr %file, i64 %file_len)
  %seen = freeze i64 %line
  %known = icmp sge i64 %seen, 0
  br i1 %known, label %number, label %tail
number:
  %colon = call i64 @__saw_append(ptr %buf, i64 %named, ptr @__saw_fail_colon, i64 1)
  %lined = call i64 @__saw_append_uint(ptr %buf, i64 %colon, i64 %line)
  br label %tail
tail:
  %pos = phi i64 [ %named, %entry ], [ %lined, %number ]
  %end = call i64 @__saw_append(ptr %buf, i64 %pos, ptr @__saw_fail_colon, i64 2)
  ret i64 %end
}

define internal void @__saw_fail(ptr %file, i64 %file_len, i64 %line, ptr %text, i64 %text_len) noinline noreturn #0 {
entry:
  %buf = alloca [512 x i8], align 1
  %head = call i64 @__saw_fail_head(ptr %buf, ptr %file, i64 %file_len, i64 %line)
  %done = call i64 @__saw_append(ptr %buf, i64 %head, ptr %text, i64 %text_len)
  %end = call i64 @__saw_finish(ptr %buf, i64 %done)
  call void @"saw std.panic.panic_sink(message: UnsafePointer<Int8>, length: Int)"(ptr %buf, i64 %end)
  unreachable
}

define internal void @__saw_fail_signed(ptr %file, i64 %file_len, i64 %line, ptr %text, i64 %text_len, i64 %v) noinline noreturn #0 {
entry:
  %buf = alloca [512 x i8], align 1
  %head = call i64 @__saw_fail_head(ptr %buf, ptr %file, i64 %file_len, i64 %line)
  %pos = call i64 @__saw_append(ptr %buf, i64 %head, ptr %text, i64 %text_len)
  %done = call i64 @__saw_append_int(ptr %buf, i64 %pos, i64 %v)
  %end = call i64 @__saw_finish(ptr %buf, i64 %done)
  call void @"saw std.panic.panic_sink(message: UnsafePointer<Int8>, length: Int)"(ptr %buf, i64 %end)
  unreachable
}

define internal void @__saw_fail_unsigned(ptr %file, i64 %file_len, i64 %line, ptr %text, i64 %text_len, i64 %v) noinline noreturn #0 {
entry:
  %buf = alloca [512 x i8], align 1
  %head = call i64 @__saw_fail_head(ptr %buf, ptr %file, i64 %file_len, i64 %line)
  %pos = call i64 @__saw_append(ptr %buf, i64 %head, ptr %text, i64 %text_len)
  %done = call i64 @__saw_append_uint(ptr %buf, i64 %pos, i64 %v)
  %end = call i64 @__saw_finish(ptr %buf, i64 %done)
  call void @"saw std.panic.panic_sink(message: UnsafePointer<Int8>, length: Int)"(ptr %buf, i64 %end)
  unreachable
}

define internal void @__saw_fail_parts(ptr %file, i64 %file_len, i64 %line, ptr %text, i64 %text_len, ptr %parts, i64 %count) noinline noreturn #0 {
entry:
  %buf = alloca [512 x i8], align 1
  %head = call i64 @__saw_fail_head(ptr %buf, ptr %file, i64 %file_len, i64 %line)
  %pos = call i64 @__saw_append(ptr %buf, i64 %head, ptr %text, i64 %text_len)
  br label %loop
loop:
  %i = phi i64 [ 0, %entry ], [ %i1, %next ]
  %at = phi i64 [ %pos, %entry ], [ %after, %next ]
  %more = icmp slt i64 %i, %count
  br i1 %more, label %part, label %last
part:
  %offset = mul i64 %i, 24
  %p = getelementptr i8, ptr %parts, i64 %offset
  %kind = load i64, ptr %p
  %first = getelementptr i8, ptr %p, i64 8
  %second = getelementptr i8, ptr %p, i64 16
  switch i64 %kind, label %run [ i64 1, label %signed i64 2, label %unsigned i64 3, label %bool ]
run:
  %src = load ptr, ptr %first
  %len = load i64, ptr %second
  %ran = call i64 @__saw_append(ptr %buf, i64 %at, ptr %src, i64 %len)
  br label %next
signed:
  %sv = load i64, ptr %first
  %sd = call i64 @__saw_append_int(ptr %buf, i64 %at, i64 %sv)
  br label %next
unsigned:
  %uv = load i64, ptr %first
  %ud = call i64 @__saw_append_uint(ptr %buf, i64 %at, i64 %uv)
  br label %next
bool:
  %byte = load i8, ptr %first
  %yes = icmp ne i8 %byte, 0
  %word = select i1 %yes, ptr @__saw_fail_true, ptr @__saw_fail_false
  %size = select i1 %yes, i64 4, i64 5
  %bd = call i64 @__saw_append(ptr %buf, i64 %at, ptr %word, i64 %size)
  br label %next
next:
  %after = phi i64 [ %ran, %run ], [ %sd, %signed ], [ %ud, %unsigned ], [ %bd, %bool ]
  %i1 = add i64 %i, 1
  br label %loop
last:
  %done = phi i64 [ %at, %loop ]
  %end = call i64 @__saw_finish(ptr %buf, i64 %done)
  call void @"saw std.panic.panic_sink(message: UnsafePointer<Int8>, length: Int)"(ptr %buf, i64 %end)
  unreachable
}

define internal void @__saw_fail_overflow(ptr %file, i64 %file_len, i64 %line) noinline noreturn #0 {
entry:
  call void @__saw_fail(ptr %file, i64 %file_len, i64 %line, ptr @__saw_fail_overflow.reason, i64 16)
  unreachable
}

define internal void @__saw_fail_divide(ptr %file, i64 %file_len, i64 %line) noinline noreturn #0 {
entry:
  call void @__saw_fail(ptr %file, i64 %file_len, i64 %line, ptr @__saw_fail_divide.reason, i64 16)
  unreachable
}

define internal void @__saw_fail_shift(ptr %file, i64 %file_len, i64 %line) noinline noreturn #0 {
entry:
  call void @__saw_fail(ptr %file, i64 %file_len, i64 %line, ptr @__saw_fail_shift.reason, i64 18)
  unreachable
}

define internal void @__saw_fail_unwrap(ptr %file, i64 %file_len, i64 %line) noinline noreturn #0 {
entry:
  call void @__saw_fail(ptr %file, i64 %file_len, i64 %line, ptr @__saw_fail_unwrap.reason, i64 20)
  unreachable
}

define internal void @__saw_fail_try(ptr %file, i64 %file_len, i64 %line) noinline noreturn #0 {
entry:
  call void @__saw_fail(ptr %file, i64 %file_len, i64 %line, ptr @__saw_fail_try.reason, i64 11)
  unreachable
}

define internal void @__saw_fail_print(ptr %file, i64 %file_len, i64 %line, i64 %status) noinline noreturn #0 {
entry:
  %cause = alloca [512 x i8], align 1
  %n = call i64 @"saw std.panic.print_failure(status: Int, bytes: UnsafePointer<Int8>, capacity: Int)"(i64 %status, ptr %cause, i64 512)
  call void @__saw_fail(ptr %file, i64 %file_len, i64 %line, ptr %cause, i64 %n)
  unreachable
}

attributes #0 = { "frame-pointer"="non-leaf" "probe-stack"="inline-asm" }
