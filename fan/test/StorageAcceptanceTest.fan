**
** Storage contract checks against literal reference maps and bounded histories.
**
class StorageAcceptanceTest : Test
{
  Void testByteCapacityWithTinyLfu()
  {
    store := PartitionStore(0, 100, 1024, null, 1000)
    payload := "x" * 300
    store.put("a", payload, 0, null, 1000)
    store.put("b", payload, 0, null, 1001)
    verify(store.memoryBytes <= 1024)
    verifyEq(store.size, 1)
    verifyEq(store.evictionCount, 1)
    verifyEq(store.range("a", "z", 100, 1001).size, 1)
  }

  Void testPolicyReturnsVictimWhileNonempty()
  {
    policy := WindowTinyLfuPolicy(100)
    clock := HybridLogicalClock.zero
    policy.recordInsert(CacheEntry("a", 1, clock))
    policy.recordInsert(CacheEntry("b", 2, clock))
    verifyNotNull(policy.evictNext)
    verifyEq(policy.size, 1)
    verifyNotNull(policy.evictNext)
    verifyEq(policy.size, 0)
    verifyNull(policy.evictNext)
  }

  Void testPartitionAgainstLiteralDeadlineMap()
  {
    store := PartitionStore(7, 100, 1024 * 1024, LruPolicy(), 10000)
    values := Str:Int[:]
    deadlines := Str:Int[:]
    keys := Str[,]
    for (i := 0; i < 24; ++i) keys.add("p:" + i.toStr.padl(2, '0'))
    for (step := 0; step < 240; ++step)
    {
      now := 10000 + step * 13
      // Reference semantics: literal full-map expiration, not a wheel.
      values.keys.each |k|
      {
        deadline := deadlines[k]
        if (deadline != 0 && deadline <= now)
        {
          values.remove(k)
          deadlines.remove(k)
        }
      }
      key := keys[(step * 17 + step / 7) % keys.size]
      op := step % 5
      if (op <= 2)
      {
        ttl := op == 0 ? 0 : 1 + (step * 29) % 300
        store.put(key, step, ttl, null, now)
        values[key] = step
        deadlines[key] = ttl == 0 ? 0 : now + ttl
      }
      else if (op == 3)
      {
        // A pending expired physical entry may still exist before the scan.
        store.remove(key)
        values.remove(key)
        deadlines.remove(key)
      }
      else verifyEq(store.get(key, now)?.val, values[key])

      limit := 1 + step % 9
      expected := values.keys.sort
      if (expected.size > limit) expected = expected[0..<limit]
      range := store.range("p:", "q:", limit, now)
      prefix := store.prefixScan("p:", limit, now)
      verifyEq(range.keys.sort, expected)
      verifyEq(prefix.keys.sort, expected)
      expected.each |k|
      {
        verifyEq(range[k]?.val, values[k])
        verifyEq(prefix[k]?.val, values[k])
      }
      verifyEq(store.size, values.size)
      cost := 0
      values.keys.each |k| { cost += 48 + k.size * 2 + 16 }
      verifyEq(store.memoryBytes, cost)
    }
  }

  Void testVacuumAgainstLiteralRevisionHistory()
  {
    store := MvccStore()
    history := Int:Obj?[:]
    for (i := 1; i <= 80; ++i)
    {
      timestamp := i * 7
      if (i % 4 == 0)
      {
        store.delete("k", timestamp)
        history[timestamp] = null
      }
      else
      {
        store.put("k", i, timestamp)
        history[timestamp] = i
      }
    }
    for (floor := 0; floor <= 560; floor += 35)
    {
      store.garbageCollect(floor)
      for (snapshot := floor; snapshot <= 560; snapshot += 7)
      {
        Obj? expected := null
        history.keys.sort.each |t|
        {
          if (t <= snapshot) expected = history[t]
        }
        verifyEq(store.get("k", snapshot), expected)
      }
    }
    verifyEq(store.chainDepth("k"), 1)
    verifyNull(store.getLatest("k"))
  }
}
