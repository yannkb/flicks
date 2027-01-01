#include "server.h"
#include <ifaddrs.h>
#include <netinet/in.h>
#include <string.h>
#include <sys/socket.h>

int32_t sv_addresses(uint8_t *out, size_t out_len) {
    struct ifaddrs *list;
    if (getifaddrs(&list) != 0) return 0;
    size_t n = 0;
    for (struct ifaddrs *i = list; i != NULL && (n + 1) * 17 <= out_len; i = i->ifa_next) {
        if (i->ifa_addr == NULL) continue;
        uint8_t *to = out + n * 17;
        if (i->ifa_addr->sa_family == AF_INET) {
            uint32_t a = ntohl(((struct sockaddr_in *)i->ifa_addr)->sin_addr.s_addr);
            if (a >> 24 == 127 || a >> 16 == 0xa9fe) continue;
            memset(to, 0, 17);
            to[0] = 4;
            for (int k = 0; k < 4; k++) to[1 + k] = a >> (24 - 8 * k);
        } else if (i->ifa_addr->sa_family == AF_INET6) {
            struct in6_addr *a = &((struct sockaddr_in6 *)i->ifa_addr)->sin6_addr;
            if (IN6_IS_ADDR_LOOPBACK(a) || IN6_IS_ADDR_LINKLOCAL(a)) continue;
            to[0] = 6;
            memcpy(to + 1, a, 16);
        } else continue;
        n++;
    }
    freeifaddrs(list);
    return (int32_t)n;
}
