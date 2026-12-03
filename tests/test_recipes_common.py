"""Tests for for_kit in tools/recipes_common.py: what the kit says differently from the maintainer's port.

    python3 -I -m unittest discover -s tests
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from recipes_common import for_kit  # noqa: E402


class ForKitTest(unittest.TestCase):
    def test_app_id_is_generic(self):
        self.assertEqual(for_kit("id: com.xenon.indestructible.port\n"), "id: com.example.indestructible\n")

    def test_scripting_defines_are_dropped(self):
        settings = ("  webGLThreadsSupport: 0\n"
                    "  scriptingDefineSymbols:\n"
                    "    Android: PORT_FREE_SHOP;PORT_MAX_STATS\n"
                    "    iPhone: PORT_FREE_SHOP\n"
                    "  additionalCompilerArguments: {}\n")
        self.assertEqual(for_kit(settings), "  webGLThreadsSupport: 0\n"
                                            "  scriptingDefineSymbols: {}\n"
                                            "  additionalCompilerArguments: {}\n")

    def test_empty_defines_unchanged(self):
        settings = "  scriptingDefineSymbols: {}\n  additionalCompilerArguments: {}\n"
        self.assertEqual(for_kit(settings), settings)


if __name__ == "__main__":
    unittest.main()
