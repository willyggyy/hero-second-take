// What the programs in this folder need below the C library: calls to the PC, start and memory.
#pragma once
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <sys/reent.h>

static inline int pc_call(int what, int a = 0, int b = 0, int c = 0, int d = 0, int e = 0, int f = 0) {
  register int a0 asm("a0") = a, a1 asm("a1") = b, a2 asm("a2") = c, a3 asm("a3") = d, a4 asm("a4") = e, a5 asm("a5") = f, a7 asm("a7") = what;
  asm volatile("ecall" : "+r"(a0) : "r"(a1), "r"(a2), "r"(a3), "r"(a4), "r"(a5), "r"(a7) : "memory");
  return a0;
}
template <class T> int num(T *p) { return (int)(intptr_t)p; }
enum { END = 1, PRINT = 2, ALLOC = 3, FREE = 4 };

int main();
extern "C" {
extern void (*__init_array_start[])(), (*__init_array_end[])();
// the PC keeps the books, so that forgotten memory and the largest need become visible
void *malloc(size_t n) { return (void *)(intptr_t)pc_call(ALLOC, n); }
void free(void *p) { pc_call(FREE, num(p)); }
void *calloc(size_t n, size_t s) { void *p = malloc(n * s); return p ? memset(p, 0, n * s) : p; }
void *_malloc_r(struct _reent *, size_t n) { return malloc(n); }
void _free_r(struct _reent *, void *p) { free(p); }
static struct _reent library;
struct _reent *__getreent() { return &library; }
int _write(int, const char *p, int n) { return pc_call(PRINT, num(p), n); }
void _exit(int) { asm volatile("ebreak"); for (;;) {} }
void abort() { _exit(1); for (;;) {} }
void start() {
  _REENT_INIT_PTR(&library);
  for (void (**f)() = __init_array_start; f < __init_array_end; f++) (*f)();
  pc_call(END, main());
}
__attribute__((naked, used)) void _start() { asm volatile("j start"); }
}
void operator delete(void *p) noexcept { free(p); }
void operator delete(void *p, size_t) noexcept { free(p); }
void *operator new(size_t n) { return malloc(n); }
