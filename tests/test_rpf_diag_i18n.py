"""RPF diagnosis report: switching the UI language rebuilds the report text."""

import unittest

from gtav_asset_repair import gui, gui_pages, rpf_audit


class _FakeApp:
    def __init__(self, lang):
        self.lang = lang

    def t(self, key, **kw):
        text = gui.LANG[self.lang].get(key, gui.LANG["en"].get(key, key))
        return text.format(**kw) if kw else text


class _LabelStub:
    def __init__(self):
        self.text = ""

    def configure(self, **kw):
        if "text" in kw:
            self.text = kw["text"]


class RpfDiagReportLanguageTest(unittest.TestCase):
    def _page(self, lang):
        page = object.__new__(gui_pages.RpfDiagPage)
        page.app = _FakeApp(lang)
        page.busy = False
        page.summary = _LabelStub()
        page._render = lambda: None
        return page

    def _results(self):
        issue = rpf_audit.Issue(
            "WARN", "YFT-OCTANT-EMPTY", "car.yft",
            "phenomenon: octant map has empty octants. possible consequence: crash",
            detail_zh="现象：octant 表有空项。可能的后果：可能崩溃。")
        return [{"name": "dlc.rpf", "count": 3, "issues": [issue]}]

    def test_refresh_report_switches_language_without_a_rescan(self):
        page = self._page("zh")
        page._last_results = self._results()

        gui_pages.RpfDiagPage._refresh_report(page)
        zh = "\n".join(line for _tag, line in page._last_rows)
        self.assertIn("现象", zh)
        self.assertIn("个警告", page.summary.text)

        page.app.lang = "en"
        gui_pages.RpfDiagPage._refresh_report(page)
        en = "\n".join(line for _tag, line in page._last_rows)
        self.assertIn("phenomenon", en)
        self.assertNotIn("现象", en)
        self.assertIn("warning(s)", page.summary.text)
        self.assertIn("archive(s)", page.summary.text)

    def test_refresh_report_is_skipped_while_busy(self):
        page = self._page("zh")
        page._last_results = self._results()
        page.busy = True
        gui_pages.RpfDiagPage._refresh_report(page)
        self.assertEqual(page.summary.text, "")
        self.assertFalse(hasattr(page, "_last_rows"))

    def test_gap_rows_show_and_info_rows_are_skipped(self):
        page = self._page("en")
        gap = rpf_audit.Issue("GAP", "RPF-GAP", "dlc.rpf",
                              "gaps 1 of 2 bytes (50.00%)")
        info = rpf_audit.Issue("INFO", "RPF-ENCRYPTED", "dlc.rpf",
                               "directory table is NG-encrypted")
        rows, _errs, _warns, _notes = gui_pages.RpfDiagPage._rows_for(
            page, [{"name": "dlc.rpf", "count": 1, "issues": [gap, info]}])
        self.assertIn("dim", [tag for tag, _line in rows])
        self.assertTrue(any("RPF-GAP" in line for _tag, line in rows))
        self.assertFalse(any("RPF-ENCRYPTED" in line for _tag, line in rows))

    def test_new_report_strings_exist_in_both_languages(self):
        for lang in ("en", "zh"):
            for key in ("rpfdiag.summary", "rpfdiag.entries", "rpfdiag.ok"):
                self.assertIn(key, gui.LANG[lang])


if __name__ == "__main__":
    unittest.main()
