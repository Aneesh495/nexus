/*
 * Copyright (c) 2026, Nexus Distributed Data Grid Authors
 * Licensed under the Apache License, Version 2.0
 */

#include "nexus_accel.h"
#include <stdio.h>
#include <assert.h>
#include <string.h>

void test_crc32c_vectors(void)
{
    /* Known standard Castagnoli CRC32C test vector for "123456789" is 0xE3069283 */
    const char *test_str = "123456789";
    uint32_t crc = nexus_crc32c(0, test_str, strlen(test_str));
    printf("[test_crc32c] '123456789' -> 0x%08X (expected 0xE3069283)\n", crc);
    assert(crc == 0xE3069283);

    /* Empty string CRC */
    uint32_t empty_crc = nexus_crc32c(0, "", 0);
    assert(empty_crc == 0);
}

/* Reference values from the canonical implementations (MurmurHash3_x64_128
 * low word, as returned by mmh3.hash64; XXH64 from xxHash). */
static const struct {
    size_t len;      /* prefix length of the byte pattern 0, 1, 2, ... */
    uint64_t seed;
    uint64_t murmur3;
    uint64_t xxh64;
} HASH_KATS[] = {
    {0,   0,     0x0000000000000000ULL, 0xEF46DB3751D8E999ULL},
    {0,   12345, 0x230E8369E0320EAFULL, 0x95584AF7701F808DULL},
    {100, 0,     0xB06F9999C14051CAULL, 0x6AC1E58032166597ULL},
    {100, 12345, 0x58BC782D9DCB6575ULL, 0x028BA1AE2DE4DE27ULL},
};

void test_hash_known_answers(void)
{
    uint8_t pattern[100];
    for (size_t i = 0; i < sizeof pattern; i++) pattern[i] = (uint8_t)i;

    for (size_t i = 0; i < sizeof HASH_KATS / sizeof HASH_KATS[0]; i++) {
        uint64_t m = nexus_murmur3_64(pattern, HASH_KATS[i].len, HASH_KATS[i].seed);
        uint64_t x = nexus_xxhash64(pattern, HASH_KATS[i].len, HASH_KATS[i].seed);
        assert(m == HASH_KATS[i].murmur3);
        assert(x == HASH_KATS[i].xxh64);
    }

    /* Inputs of 32+ bytes take the striped path; these exercise its tail. */
    const char *fox = "The quick brown fox jumps over the lazy dog";
    assert(nexus_xxhash64(fox, strlen(fox), 0) == 0x0B242D361FDA71BCULL);
    assert(nexus_xxhash64(fox, strlen(fox), 12345) == 0xD1B38DDC85A6FBA1ULL);
    assert(nexus_murmur3_64(fox, strlen(fox), 0) == 0xE34BBC7BBC071B6CULL);
    printf("[test_hash_kats] murmur3 and xxhash64 match reference vectors\n");
}

void test_murmur3_vectors(void)
{
    const char *key = "nexus:cluster:partition:101";
    uint64_t h1 = nexus_murmur3_64(key, strlen(key), 0);
    uint64_t h2 = nexus_murmur3_64(key, strlen(key), 0);
    assert(h1 == h2);
    assert(h1 == 0x5414FE40B9844357ULL);
    printf("[test_murmur3] '%s' -> 0x%016llX\n", key, (unsigned long long)h1);
}

void test_xxhash64_vectors(void)
{
    const char *data = "The quick brown fox jumps over the lazy dog";
    uint64_t h = nexus_xxhash64(data, strlen(data), 0);
    assert(h == 0x0B242D361FDA71BCULL);
    printf("[test_xxhash64] hash -> 0x%016llX\n", (unsigned long long)h);
}

void test_bloom_probe(void)
{
    uint64_t words[4] = {0, 0, 0, 0};
    /* Set bit 5 and bit 70 */
    words[0] |= (1ULL << 5);
    words[1] |= (1ULL << 6); /* 64 + 6 = 70 */

    /* If probe hits bit 5 and 70, contains should be true */
    /* Check popcount */
    assert(nexus_popcount64(words[0]) == 1);
    assert(nexus_popcount64(words[1]) == 1);
    assert(nexus_ctz64(words[0]) == 5);
    assert(nexus_ctz64(words[1]) == 6);
    printf("[test_bloom] bit operations verified\n");
}

int main(void)
{
    printf("Running Nexus Native Acceleration Engine Test Suite...\n");
    test_crc32c_vectors();
    test_murmur3_vectors();
    test_xxhash64_vectors();
    test_bloom_probe();
    test_hash_known_answers();
    printf("ALL NATIVE TESTS PASSED CLEANLY!\n");
    return 0;
}
