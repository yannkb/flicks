#ifdef __linux__
#define _GNU_SOURCE
#endif
#include "server.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

typedef struct {
    char text[256];
} Name;

// Answers 0 for what isn't one part of a path.
static int take(Name *to, const uint8_t *name, size_t len) {
    if (len == 0 || len >= sizeof to->text || memchr(name, 0, len) || memchr(name, '/', len)) return 0;
    memcpy(to->text, name, len);
    to->text[len] = 0;
    return strcmp(to->text, ".") != 0 && strcmp(to->text, "..") != 0;
}

static int32_t result(int got) { return got < 0 ? -errno : got; }

int32_t sv_folder_in(int32_t dir, const uint8_t *name, size_t name_len, int32_t create) {
    Name n;
    if (!take(&n, name, name_len)) return -EINVAL;
    if (create && mkdirat(dir, n.text, 0755) != 0 && errno != EEXIST) return -errno;
    return result(openat(dir, n.text, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC));
}

int32_t sv_folder(const uint8_t *path, size_t path_len) {
    if (path_len == 0 || path[0] != '/') return -EINVAL;
    int32_t dir = result(open("/", O_RDONLY | O_DIRECTORY | O_CLOEXEC));
    for (size_t at = 1; dir >= 0 && at < path_len;) {
        const uint8_t *end = memchr(path + at, '/', path_len - at);
        size_t len = end ? (size_t)(end - path) - at : path_len - at;
        if (len > 0) {
            int32_t next = sv_folder_in(dir, path + at, len, 0);
            close(dir);
            dir = next;
        }
        at += len + 1;
    }
    return dir;
}

int32_t sv_file_in(int32_t dir, const uint8_t *name, size_t name_len, int32_t create) {
    Name n;
    if (!take(&n, name, name_len)) return -EINVAL;
    int flags = create ? O_RDWR | O_CREAT | O_EXCL : O_RDONLY | O_NONBLOCK;
    return result(openat(dir, n.text, flags | O_NOFOLLOW | O_CLOEXEC, 0600));
}

int32_t sv_remove_in(int32_t dir, const uint8_t *name, size_t name_len) {
    Name n;
    return take(&n, name, name_len) ? result(unlinkat(dir, n.text, 0)) : -EINVAL;
}

int32_t sv_is_link_in(int32_t dir, const uint8_t *name, size_t name_len) {
    Name n;
    struct stat s;
    if (!take(&n, name, name_len)) return -EINVAL;
    return fstatat(dir, n.text, &s, AT_SYMLINK_NOFOLLOW) != 0 ? -errno : S_ISLNK(s.st_mode);
}

int32_t sv_move_new(int32_t from, const uint8_t *name, size_t name_len, int32_t to, const uint8_t *as, size_t as_len) {
    Name n, m;
    if (!take(&n, name, name_len) || !take(&m, as, as_len)) return -EINVAL;
#ifdef __APPLE__
    return result(renameatx_np(from, n.text, to, m.text, RENAME_EXCL));
#else
    return result(renameat2(from, n.text, to, m.text, RENAME_NOREPLACE));
#endif
}

int32_t sv_same(int32_t a, int32_t b) {
    struct stat x, y;
    if (fstat(a, &x) != 0 || fstat(b, &y) != 0) return -errno;
    return x.st_dev == y.st_dev && x.st_ino == y.st_ino;
}
