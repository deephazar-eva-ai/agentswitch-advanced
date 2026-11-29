"""The vendored pypdf is the exact wheel from PyPI, and the PDF worker loads it."""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import unittest

from intake import pdf_guard


class VendoredPypdf(unittest.TestCase):
    def test_the_wheel_is_the_one_pypi_published(self):
        digest = hashlib.sha256(pdf_guard.PYPDF_WHEEL.read_bytes()).hexdigest()
        self.assertEqual(digest, pdf_guard.PYPDF_WHEEL_SHA256)

    def test_the_worker_loads_the_vendored_copy_with_nothing_installed_or_lent(self):
        # The same start as the real worker: its module, its folder, a bare environment.
        env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT", "TEMP", "TMP") if key in os.environ}
        code = "import intake.pdf_guard, pypdf; print(pypdf.__version__); print(pypdf.__file__)"
        done = subprocess.run([sys.executable, "-c", code], cwd=pdf_guard.PACKAGE_PARENT, env=env,
                              capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(done.returncode, 0, done.stderr[-500:])
        version, location = done.stdout.split()
        self.assertEqual(version, "6.21.4")
        self.assertTrue(location.startswith(str(pdf_guard.PYPDF_WHEEL)), location)

    def test_calling_it_again_adds_nothing(self):
        before = list(sys.path)
        pdf_guard.use_vendored_pypdf()
        self.assertEqual(sys.path, before)


if __name__ == "__main__":
    unittest.main()
