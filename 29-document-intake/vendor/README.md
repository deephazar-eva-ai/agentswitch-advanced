# Vendored packages

| File | Source | sha256 | Licence |
|---|---|---|---|
| `pypdf-6.21.4-py3-none-any.whl` | [PyPI, pypdf 6.21.4](https://pypi.org/project/pypdf/6.21.4/) | `33e4fb41ca352810eb4e9838aa0d82d6888a5f8bf682f43e99cce5faa666255c`, the value PyPI publishes | BSD-3-Clause, in the wheel's `dist-info/licenses/LICENSE` |

The course runner has Python 3.11 with uv only and no `pypdf`, so the wheel is kept here unchanged. `intake/pdf_guard.py` puts it first on the import path, so the PDF worker and the tests use this exact version on every machine, even where another `pypdf` is installed. Python imports a pure-Python wheel directly, so nothing is unpacked or installed.

On Python 3.11 and later, `pypdf` needs no other package. `tests/test_vendored.py` checks the hash, and checks that the worker loads this copy.

To upgrade: download the new wheel from PyPI, compare its sha256 with the one PyPI shows, replace the file, and change the name and hash in `intake/pdf_guard.py` and in this table.
