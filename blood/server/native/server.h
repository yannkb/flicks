// What the server asks of the system that Blood doesn't offer. Every function checks the sizes it is given.
#pragma once
#include <stddef.h>
#include <stdint.h>

// The addresses of this machine, without loopback and those of one line only: 17 bytes each, 4 or 6 and then the octets.
// Answers how many.
int32_t sv_addresses(uint8_t *out, size_t out_len);

// Folders by their open descriptor, so that nothing that is renamed or linked meanwhile leads somewhere else. A name is
// one part of a path, and never a link that is followed. Each answers a new descriptor, 1 or 0, or the error below zero.
int32_t sv_folder(const uint8_t *path, size_t path_len);
int32_t sv_folder_in(int32_t dir, const uint8_t *name, size_t name_len, int32_t create);
// To read, or a new one to read and write.
int32_t sv_file_in(int32_t dir, const uint8_t *name, size_t name_len, int32_t create);
int32_t sv_remove_in(int32_t dir, const uint8_t *name, size_t name_len);
int32_t sv_is_link_in(int32_t dir, const uint8_t *name, size_t name_len);
// Moves it, unless there is something of that name.
int32_t sv_move_new(int32_t from, const uint8_t *name, size_t name_len, int32_t to, const uint8_t *as, size_t as_len);
// Whether two descriptors are of the same file.
int32_t sv_same(int32_t a, int32_t b);
