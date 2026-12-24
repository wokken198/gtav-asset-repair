import json
import os
import re
import unittest


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read_text(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def project_version():
    return re.search(r'^version = "([^"]+)"', read_text("pyproject.toml"), re.M).group(1)


class VersionTest(unittest.TestCase):
    def test_gui_version_matches_pyproject(self):
        from gtav_asset_repair import gui

        self.assertEqual(gui.VERSION, project_version())

    def test_plugin_version_matches_pyproject(self):
        pkg = json.loads(read_text("dsh-plugin", "package.json"))
        self.assertEqual(pkg["version"], project_version())

    def test_package_version_matches_pyproject(self):
        import gtav_asset_repair

        self.assertEqual(gtav_asset_repair.__version__, project_version())


class GuiImportTest(unittest.TestCase):
    def test_gui_module_imports_without_display(self):
        from gtav_asset_repair import gui

        self.assertTrue(callable(gui.main))
        self.assertIn("en", gui.LANG)
        self.assertIn("zh", gui.LANG)
        for theme in ("light", "dark"):
            self.assertIn(theme, gui.THEMES)

    def test_language_tables_have_same_keys(self):
        from gtav_asset_repair import gui

        self.assertEqual(set(gui.LANG["en"]), set(gui.LANG["zh"]))

    def test_language_literals_have_no_duplicate_keys(self):
        import ast
        from gtav_asset_repair import gui

        with open(gui.__file__, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        found = {}
        for node in tree.body:
            if (isinstance(node, ast.Assign) and len(node.targets) == 1
                    and isinstance(node.targets[0], ast.Name)
                    and node.targets[0].id in ("LANG", "PED_TEXT", "RPFDIAG_TEXT")):
                found[node.targets[0].id] = node.value
        self.assertEqual(set(found), {"LANG", "PED_TEXT", "RPFDIAG_TEXT"})
        for name, table in found.items():
            for lang, section in zip(table.keys, table.values):
                keys = [k.value for k in section.keys
                        if isinstance(k, ast.Constant) and isinstance(k.value, str)]
                self.assertTrue(keys, name)
                self.assertEqual(len(keys), len(set(keys)),
                                 "%s[%s] repeats a key" % (name, lang.value))

    def test_english_language_values_have_no_chinese(self):
        from gtav_asset_repair import gui

        offenders = [key for key, value in gui.LANG["en"].items()
                     if isinstance(value, str) and re.search(r"[\u4e00-\u9fff]", value)]
        self.assertEqual(offenders, [])

    def test_every_page_has_a_localised_title_and_subtitle(self):
        from gtav_asset_repair import gui

        for lang in ("en", "zh"):
            for page in ("normals", "mips", "ytd", "convert", "ped", "rpf", "rpfdiag"):
                for part in ("title", "sub"):
                    key = "page.%s.%s" % (page, part)
                    self.assertTrue(gui.LANG[lang].get(key), key)
        self.assertEqual(gui.LANG["zh"]["page.rpf.title"], "整理碎片（RPF）")
        self.assertEqual(gui.LANG["zh"]["page.rpfdiag.title"], "RPF 诊断")
        self.assertNotIn("Defragment", gui.LANG["zh"]["page.rpf.title"])

    def test_rpf_pages_describe_encryption_support_in_both_languages(self):
        from gtav_asset_repair import gui

        for lang in ("en", "zh"):
            for key in ("page.rpf.sub", "page.rpfdiag.sub"):
                text = gui.LANG[lang][key]
                self.assertIn("AES", text, "%s %s" % (lang, key))
                self.assertIn("NG", text, "%s %s" % (lang, key))
            self.assertIn("encrypt" if lang == "en" else "加密",
                          gui.LANG[lang]["page.rpf.sub"].lower())

    def test_theme_tables_have_same_keys(self):
        from gtav_asset_repair import gui

        self.assertEqual(set(gui.THEMES["light"]), set(gui.THEMES["dark"]))

    def test_help_text_covers_every_parameter(self):
        from gtav_asset_repair import gui

        wanted = {"en": ("Strength", "Blur", "Alpha"), "zh": ("强度", "模糊", "Alpha")}
        for lang, words in wanted.items():
            text = gui.LANG[lang]["help.params"]
            for word in words:
                self.assertIn(word, text, "%s help is missing %s" % (lang, word))

    def test_log_lines_are_english(self):
        from gtav_asset_repair import gui

        for lang in ("en", "zh"):
            for key, value in gui.LANG[lang].items():
                if key.startswith("log."):
                    self.assertTrue(value.isascii(), "%s is not English" % key)


class RpfDefragReportTest(unittest.TestCase):
    class _App:
        def __init__(self, lang):
            self.lang = lang

        def t(self, key, **kw):
            from gtav_asset_repair import gui

            text = gui.LANG[self.lang].get(key, key)
            return text.format(**kw) if kw else text

    def _page(self, lang):
        from gtav_asset_repair import gui_pages

        page = object.__new__(gui_pages.RpfPage)
        page.app = self._App(lang)
        page._rows = []
        page._post = lambda text, tag=None: page._rows.append((tag, text))
        return page

    def _report(self, **kw):
        from gtav_asset_repair import rpf

        base = dict(leaf="update.rpf", before=3194911232, after=3182348262, pct=-0.3929,
                    ms=1234, entries=1809, children=2, recursive=True)
        base.update(kw)
        return rpf.Report(**base)

    def test_report_shows_locked_and_no_double_minus_in_both_languages(self):
        from gtav_asset_repair import gui_pages

        for lang, word in (("en", "locked"), ("zh", "锁定")):
            page = self._page(lang)
            gui_pages.RpfPage._write_report(page, self._report(locked=220), "")
            text = "\n".join(line for _tag, line in page._rows)
            self.assertIn("220", text)
            self.assertIn(word, text)
            self.assertIn("-0.4%", text)
            self.assertNotIn("--", text)
            if lang == "zh":
                for english in ("entries", "children rebuilt", "recursive",
                                "nothing to reclaim", "backup"):
                    self.assertNotIn(english, text)

    def test_report_locked_line_is_absent_when_nothing_is_locked(self):
        from gtav_asset_repair import gui_pages

        page = self._page("en")
        gui_pages.RpfPage._write_report(page, self._report(locked=0), "")
        text = "\n".join(line for _tag, line in page._rows)
        self.assertNotIn("locked", text)
        self.assertIn("children rebuilt 2", text)

    def test_report_str_describes_locked_items_generically(self):
        text = str(self._report(locked=220))
        self.assertIn("220 item(s) left untouched", text)
        self.assertNotIn("child archive(s)", text)


if __name__ == "__main__":
    unittest.main()
