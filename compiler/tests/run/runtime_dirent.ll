; sawc link manifest
; target arm64-apple-darwin
; speed -O2
; runtime none

target triple = "arm64-apple-macosx11.0.0"

@"static dirent.DIRENT_NAME_OFFSET" = internal global i64 21
@"static std.panic.PANIC_REPORT" = internal global i64 0, align 8
@"static std.panic.PANIC_REPORTING" = internal global i64 0, align 8
@"static std.string.LENGTH_SLOT" = internal global i64 -1

declare void @llvm.memcpy.p0.p0.i64(ptr, ptr, i64, i1)
declare void @__saw_rt_panic(ptr, i64)

define ptr @"__saw_rt_fs_dirent_name"(ptr %p1) #0 {
entry:
  %l0 = alloca ptr, align 8
  %l1 = alloca ptr, align 8
  %l2 = alloca ptr, align 8
  store ptr %p1, ptr %l1
  br label %bb0
bb0:
  %t0 = load ptr, ptr %l1
  %t1 = load i64, ptr @"static dirent.DIRENT_NAME_OFFSET"
  %t2 = mul i64 %t1, 1
  %t3 = getelementptr i8, ptr %t0, i64 %t2
  store ptr %t3, ptr %l2
  %t4 = load ptr, ptr %l2
  store ptr %t4, ptr %l0
  %t5 = load ptr, ptr %l0
  ret ptr %t5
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

attributes #0 = { "frame-pointer"="non-leaf" "probe-stack"="inline-asm" }
