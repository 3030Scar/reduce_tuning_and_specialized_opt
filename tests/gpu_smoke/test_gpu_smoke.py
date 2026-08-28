import os
from pathlib import Path
import subprocess
import unittest


class GpuSmokeTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("REDUCE_GPU_SMOKE_BINARY"), "set REDUCE_GPU_SMOKE_BINARY to run")
    def test_cub_default_fp32_sum(self) -> None:
        binary = Path(os.environ["REDUCE_GPU_SMOKE_BINARY"])
        result = subprocess.run([str(binary)], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
