import py_compile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestOmniglotDeckSmoke(unittest.TestCase):
    def test_all_python_modules_compile(self) -> None:
        py_files = list(ROOT.glob("*.py"))
        self.assertGreaterEqual(len(py_files), 2)
        for path in py_files:
            py_compile.compile(str(path), doraise=True)

    def test_modules_import(self) -> None:
        import apkg_builder  # noqa: F401
        import omniglot_fetcher  # noqa: F401
        self.assertTrue(hasattr(apkg_builder, "__file__"))


if __name__ == "__main__":
    unittest.main()
