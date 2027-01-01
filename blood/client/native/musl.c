// AWS-LC comes built for glibc, with the checked forms of a few functions that musl doesn't have. They check here too.
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifndef __GLIBC__
void *__memcpy_chk(void *to, const void *from, size_t n, size_t room) {
    if (n > room) abort();
    return memcpy(to, from, n);
}

void *__memset_chk(void *to, int c, size_t n, size_t room) {
    if (n > room) abort();
    return memset(to, c, n);
}

int __vsnprintf_chk(char *to, size_t n, int flag, size_t room, const char *format, va_list args) {
    (void)flag;
    if (n > room) abort();
    return vsnprintf(to, n, format, args);
}

int __snprintf_chk(char *to, size_t n, int flag, size_t room, const char *format, ...) {
    va_list args;
    va_start(args, format);
    int got = __vsnprintf_chk(to, n, flag, room, format, args);
    va_end(args);
    return got;
}

int __fprintf_chk(FILE *to, int flag, const char *format, ...) {
    (void)flag;
    va_list args;
    va_start(args, format);
    int got = vfprintf(to, format, args);
    va_end(args);
    return got;
}
#endif
