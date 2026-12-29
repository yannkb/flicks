#include "client.h"
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>

#define ADDRESS 21
#define MOST 64

typedef struct {
    /// The caller and the thread. The last one frees it.
    atomic_int users;
    /// The thread closes its end when it is done.
    int end;
    int status, count;
    uint8_t found[MOST][ADDRESS];
    char name[256];
} Lookup;

static void leave(Lookup *l) {
    if (atomic_fetch_sub(&l->users, 1) == 1) free(l);
}

static void *look(void *arg) {
    Lookup *l = arg;
    struct addrinfo hints = {.ai_socktype = SOCK_STREAM}, *list = NULL;
    l->status = getaddrinfo(l->name, NULL, &hints, &list);
    for (struct addrinfo *a = l->status == 0 ? list : NULL; a && l->count < MOST; a = a->ai_next) {
        uint8_t *to = l->found[l->count];
        if (a->ai_family == AF_INET) {
            to[0] = 4;
            memcpy(to + 1, &((struct sockaddr_in *)a->ai_addr)->sin_addr, 4);
        } else if (a->ai_family == AF_INET6) {
            const struct sockaddr_in6 *six = (struct sockaddr_in6 *)a->ai_addr;
            uint32_t scope = htonl(six->sin6_scope_id);
            to[0] = 6;
            memcpy(to + 1, &six->sin6_addr, 16);
            memcpy(to + 17, &scope, 4);
        } else {
            continue;
        }
        l->count++;
    }
    if (l->status == 0) freeaddrinfo(list);
    close(l->end);
    leave(l);
    return NULL;
}

uint64_t cl_lookup_open(const uint8_t *name, size_t name_len, int32_t *fd) {
    Lookup *l = calloc(1, sizeof *l);
    int ends[2];
    if (!l || name_len >= sizeof l->name || pipe(ends)) {
        free(l);
        return 0;
    }
    fcntl(ends[0], F_SETFD, FD_CLOEXEC);
    fcntl(ends[1], F_SETFD, FD_CLOEXEC);
    memcpy(l->name, name, name_len);
    atomic_init(&l->users, 2);
    l->end = ends[1];
    pthread_t thread;
    if (pthread_create(&thread, NULL, look, l)) {
        close(ends[0]);
        close(ends[1]);
        free(l);
        return 0;
    }
    pthread_detach(thread);
    *fd = ends[0];
    return (uint64_t)(uintptr_t)l;
}

int32_t cl_lookup_take(uint64_t lookup, uint8_t *out, size_t len) {
    Lookup *l = (Lookup *)(uintptr_t)lookup;
    if (l->status) return l->status > 0 ? -l->status : l->status;
    int32_t n = l->count;
    if ((size_t)n > len / ADDRESS) n = (int32_t)(len / ADDRESS);
    memcpy(out, l->found, (size_t)n * ADDRESS);
    return n;
}

void cl_lookup_close(uint64_t lookup) { leave((Lookup *)(uintptr_t)lookup); }

int32_t cl_make_private(const uint8_t *path, size_t path_len) {
    char *text = malloc(path_len + 1);
    if (!text) return ENOMEM;
    memcpy(text, path, path_len);
    text[path_len] = 0;
    int failed = strlen(text) != path_len ? EINVAL : chmod(text, 0700) ? errno : 0;
    free(text);
    return failed;
}
