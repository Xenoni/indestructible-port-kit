"""Tests for tools/check_recipes.py with made-up data: the "game" below is invented for the tests.

    python3 -I -m unittest discover -s tests
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import check_recipes  # noqa: E402
from check_recipes import Piece, scan  # noqa: E402

# An invented game file: a made-up routine with enough distinct tokens to be recognisable.
GAME_CS = """using System;
using System.Collections.Generic;

public class HoverboardGarage
{
	private readonly Dictionary<string, int> _paintStock = new Dictionary<string, int>();

	public int RepaintHull(string colourName, int coats, float humidity)
	{
		int applied = 0;
		while (coats > 0 && humidity < 0.85f)
		{
			if (!_paintStock.ContainsKey(colourName) || _paintStock[colourName] <= 0)
			{
				Debug.LogWarning("Out of " + colourName + " paint after " + applied + " coats");
				break;
			}
			_paintStock[colourName] -= 1;
			applied += 1;
			coats -= 1;
			humidity += 0.02f * applied;
		}
		return applied * 17 + (int)(humidity * 100f);
	}
}
"""
GAME_TXT = 'msgid "IDS_WELCOME"\nmsgstr "The quartz hovercraft hums softly beneath the violet harbour lights tonight"\n'
GAME = [("Assets/Scripts/HoverboardGarage.cs", ".cs", GAME_CS), ("Assets/Resources/localization/en.txt", ".txt", GAME_TXT)]
BODY = GAME_CS[GAME_CS.index("\t\tint applied"):GAME_CS.index("\t\treturn")]


def recipe_piece(text, ext=".cs", where="recipes/Assets/Scripts/Other.cs (op 0, piece 0)"):
    return Piece(where, text, ext, True)


def kinds(findings):
    return sorted({f["kind"] for f in findings if not f["unity_generated"]})


class ScanTests(unittest.TestCase):
    def test_own_text_passes(self):
        own = "\t// Port: the LAN host answers here.\n\tLanSession.Join(address);\n\tif (count > 3) { Retry(); }\n"
        self.assertEqual(kinds(scan([recipe_piece(own)], GAME)), [])

    def test_exact_copy_is_found(self):
        self.assertIn("run", kinds(scan([recipe_piece(BODY)], GAME)))

    def test_reformatted_copy_is_found(self):
        squashed = " ".join(BODY.split())  # one line, other spaces
        found = scan([recipe_piece(squashed)], GAME)
        self.assertIn("run", kinds(found))

    def test_renamed_copy_is_found(self):
        renamed = BODY
        for old, new in (("applied", "done"), ("coats", "layers"), ("humidity", "damp"), ("_paintStock", "_cans"),
                         ("colourName", "shade"), ("0.85f", "0.9f"), ("0.02f", "0.03f")):
            renamed = renamed.replace(old, new)
        # Twice the routine so the run is long enough for the shape check.
        found = scan([recipe_piece(renamed + renamed)], [("Assets/Scripts/HoverboardGarage.cs", ".cs", GAME_CS + GAME_CS)])
        self.assertIn("renamed", kinds(found))
        self.assertNotIn("run", kinds(found))

    def test_copy_cut_into_short_pieces_is_found(self):
        toks = check_recipes.tokens(BODY, ".cs")
        pieces = []
        for n, start in enumerate(range(0, len(toks), 9)):
            chunk = " ".join(toks[start:start + 9])
            pieces.append(recipe_piece(chunk, where="recipes/Assets/Scripts/Part%d.cs (op 0, piece 0)" % n))
        found = scan(pieces, GAME)
        self.assertNotIn("run", kinds(found))
        self.assertIn("spread", kinds(found))

    def test_copied_prose_line_is_found(self):
        line = 'msgstr "The quartz hovercraft hums softly beneath the violet harbour lights tonight"\n'
        self.assertIn("line", kinds(scan([recipe_piece(line, ".txt")], GAME)))

    def test_copied_sentence_inside_other_text_is_found(self):
        text = 'msgstr "Bienvenido: the quartz hovercraft hums softly beneath the violet harbour lights"\n'
        self.assertIn("run", kinds(scan([recipe_piece(text, ".txt")], GAME)))

    def test_file_paths_in_docs_pass(self):
        game = [("ProjectSettings/EditorBuildSettings.asset", ".asset",
                 "  - enabled: 1\n    path: Assets/Scenes/Hangar/HangarSceneMain.unity\n")]
        doc = Piece("docs/notes.md", "The button is in `Assets/Scenes/Hangar/HangarSceneMain.unity`.\n", ".md", False)
        self.assertEqual(kinds(scan([doc], game)), [])

    def test_own_file_with_copied_code_is_found(self):
        own = Piece("files/Assets/Scripts/Compat/Mine.cs", "public class Mine {\n" + BODY + "}\n", ".cs", False)
        self.assertIn("run", kinds(scan([own], GAME)))

    def test_using_lines_and_short_idioms_pass(self):
        own = "using System;\nusing System.Collections.Generic;\nfor (int i = 0; i < count; i++) { Tick(i); }\n"
        piece = Piece("files/Assets/Scripts/Compat/Mine.cs", own, ".cs", False)
        self.assertEqual(kinds(scan([piece], GAME)), [])

    def test_literal_lists_are_not_renamed_copies(self):
        game_list = "string[] a = { " + ", ".join('"g%d"' % i for i in range(60)) + " };"
        own_list = "string[] b = { " + ", ".join('"k%d"' % i for i in range(60)) + " };"
        found = scan([Piece("files/Assets/Mine.cs", own_list, ".cs", False)], [("Assets/G.cs", ".cs", game_list)])
        self.assertEqual(kinds(found), [])

    def test_unity_generated_files_are_reported_but_not_failing(self):
        yaml = "%YAML 1.1\n" + "\n".join("  m_Setting%d: %d" % (i, i) for i in range(40))
        piece = Piece("files/ProjectSettings/Some.asset", yaml, ".asset", False)
        found = scan([piece], [("ProjectSettings/Some.asset", ".asset", yaml)])
        self.assertTrue(found)
        self.assertTrue(all(f["unity_generated"] for f in found))


class CommandTests(unittest.TestCase):
    def test_command_fails_on_a_leaking_recipe(self):
        with tempfile.TemporaryDirectory() as tmp:
            export = os.path.join(tmp, "export")
            os.makedirs(os.path.join(export, "Assets", "Scripts"))
            with open(os.path.join(export, "Assets", "Scripts", "HoverboardGarage.cs"), "w") as f:
                f.write(GAME_CS)
            recipes = os.path.join(tmp, "kit", "recipes", "Assets", "Scripts")
            os.makedirs(recipes)
            recipe = {"path": "Assets/Scripts/Other.cs", "base": "0" * 64, "result": "1" * 64,
                      "ops": [{"at": 0, "del": 0, "ins": [BODY]}]}
            with open(os.path.join(recipes, "Other.cs.json"), "w") as f:
                json.dump(recipe, f)
            argv = sys.argv
            sys.argv = ["check_recipes.py", os.path.join(tmp, "kit", "recipes"), export]
            try:
                with self.assertRaises(SystemExit) as stop, contextlib.redirect_stdout(io.StringIO()):
                    check_recipes.main()
            finally:
                sys.argv = argv
            self.assertEqual(stop.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
