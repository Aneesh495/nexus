# Cache deadline and vacuum invariants

The timer index contains exactly one live record per key. Each record belongs to one wheel bucket, and its level and slot identify that bucket even for already-due records. Cancellation removes the record from both structures; replacing a key first cancels its previous timer. A bucket traversal ignores any record that is no longer the indexed identity for its key.

For a nonnegative epoch time t, the fine slot starts at floor(t/10)*10. Each advance visits all slots from the previous cursor through this slot. Cascading proceeds level 2, level 1, then level 0, so a deadline at exactly 5120 or 327680 milliseconds is not deferred an entire rotation. Interior fine slots are processed through their final millisecond; the last slot is processed only through the supplied timestamp and remains open. Therefore expiry cannot precede the deadline, repeated advancement is idempotent, and the result includes every live deadline at or before the requested time. A backward advance is ignored. This timer structure does not promise real-time delivery between calls to advance.

Placement and cancellation use hash-indexed buckets, expected constant time. Advancement visits O(delta/10) fine ticks plus visited timer records and cascades; a very long idle interval still costs work proportional to elapsed ticks. The baseline native tests exposed unaligned deadlines, exact coarse boundaries, and stale cancellation. A deterministic 192-timer map oracle checks membership and remaining size across irregular advances.

MVCC records represent half-open visibility intervals [commit, expire), with a zero expiration sentinel for the current version. Given monotonically appended commit timestamps, once a predecessor expires at or before the oldest retained snapshot, its whole older suffix is unreachable to all retained readers. Vacuum cuts that suffix and counts every discarded record, including those beyond the severed link. This costs O(retained traversed records + discarded records) per key and leaves all valid snapshot reads unchanged. The test checks exactly two reclaimed records and three retained revisions from a five-version chain.

References: Varghese and Lauck, *Hashed and Hierarchical Timing Wheels* (1987); Bernstein and Goodman, *Concurrency Control in Distributed Database Systems* (1981). Run the native Fantom checks using `make test`.

## Ordered live-key queries

Range and prefix scans advance the same partition deadline index before traversing the skip list. Expired keys are removed from the primary map, ordered index, timer and eviction accounting together. The result limit therefore applies to live rows rather than raw index entries, including when an expired predecessor would otherwise consume the final result slot. The caller may supply a deterministic time for test workloads; the normal default is the current clock. Scans retain the existing ordered index traversal and inherit the timing wheel's elapsed-tick cost. Historical scans cannot resurrect entries already physically evicted; this is a live cache, not an MVCC snapshot reader.

## Byte-budget eviction

The partition enforces both entry-count and estimated-byte budgets. Policy-internal migration from the admission window to probation does not remove a primary-map entry and cannot satisfy either budget. The eviction interface returns a victim key or null only for an empty policy. TinyLFU therefore continues moving eligible window candidates into the main cache before selecting an actual victim; if no probation or window victim exists, it falls back to the protected segment. Each iteration either transfers one window entry or removes a tracked entry, bounding migration by the current window size. The partition removes the victim from its primary map, skip list and timing wheel and subtracts its estimated cost. The bytes are the engine's accounting estimate, not JVM heap usage.

The native storage acceptance test compares 240 ordered-key operations against a literal deadline map and checks exact byte accounting after every step. A separate 80-revision oracle checks historical visibility at each retained snapshot before and after vacuum. These are deterministic bounded workloads, not claims about distributed consensus or production latency.

## Reproducible source acceptance

With Fantom 1.0.84 and a JDK, run `make test`. A versioned source distribution can be reproduced with `python3 scripts/package_source.py /tmp/nexus-source.tar` from a Git checkout. The package contains the explicit manifest of tracked source and documentation (excluding CI workflows), fixed tar metadata, and SHA-256 checksums. The CI job builds twice, compares the archives, extracts into a clean directory and runs native Fantom tests including the independent storage histories. The archive does not include a runtime or imply a distributed deployment certification.
