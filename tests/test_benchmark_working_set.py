"""The YCSB read-only benchmark should measure reads of seeded values."""
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from benchmark_ycsb import run_benchmark


def test_ycsb_reads_stay_within_the_preloaded_keyspace():
    values = {}
    reads = []

    class MemoryClient:
        def __init__(self, host, port):
            pass

        def connect(self):
            pass

        def close(self):
            pass

        def set(self, key, value):
            values[key] = value

        def get(self, key):
            reads.append(key)
            return values.get(key)

    for count in (1, 17):
        values.clear()
        reads.clear()
        with patch("benchmark_ycsb.NexusClient", MemoryClient):
            report = run_benchmark(total_ops=count, threads=4, workload="C")
        assert len(reads) == count
        assert all(key in values for key in reads)
        assert report["keyspace_size"] == len(values)
