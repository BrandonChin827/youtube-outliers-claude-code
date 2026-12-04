import unittest

from scripts.lib import notion_page
from tests.test_notes import NOTES, PAYLOAD


class NotionPageTests(unittest.TestCase):
    def test_title_matches_published_pages(self):
        self.assertEqual(notion_page.page_title(PAYLOAD), "Outliers: b: 2026-09-22")

    def test_section_order(self):
        md = notion_page.render(PAYLOAD, NOTES)
        headings = [line for line in md.splitlines() if line.startswith("#")]
        self.assertEqual(headings, ["## Video ideas: top 1 breakdowns", "## All 4 outliers by topic",
                                    "### Token limits (3 channels · trend)", "### Everything else",
                                    "## Channel coverage notes", "## Files"])

    def test_single_channel_topic_heading_is_singular(self):
        one = PAYLOAD["candidates"][0]["id"]
        md = notion_page.render(PAYLOAD, {**NOTES, "clusters": [{"topic": "Solo", "video_ids": [one]}]})
        self.assertIn("### Solo (1 channel)", md)

    def test_top_row_has_table_columns_and_colored_verdict(self):
        md = notion_page.render(PAYLOAD, NOTES)
        top = md.split("## All")[0]
        self.assertIn('<column ratio="14">\n**[Title a](https://youtu.be/a)**\n\n@x\n\n**12.0x** · #1\n</column>', top)
        self.assertIn('<column ratio="16">\nH\n</column>', top)
        self.assertIn('<column ratio="18">\n- W\n</column>', top)
        self.assertIn('<column ratio="12">\n<span color="green_bg">**Yes**</span>: do it\n</column>', top)
        self.assertIn('<column ratio="14">\n1. T1\n2. T2\n3. T3\n</column>', top)
        self.assertNotIn("<table", top)

    def test_header_row_comes_first_and_matches_row_widths(self):
        top = notion_page.render(PAYLOAD, NOTES).split("## All")[0]
        header = top.split("</columns>")[0]
        for label in notion_page.ROW_HEADER:
            self.assertIn(f"**{label}**", header)
        self.assertEqual(sum(notion_page.ROW_RATIOS), 100)
        self.assertEqual(len(notion_page.ROW_RATIOS), len(notion_page.ROW_HEADER))

    def test_range_rows_line_up_with_topic_columns_and_page_has_no_tables(self):
        payload = {**PAYLOAD, "by_range": {"week": {"label": "This week", "count": 2, "top": ["a"]}}}
        md = notion_page.render(payload, NOTES)
        self.assertNotIn("<table", md)
        self.assertEqual(sum(notion_page.RANGE_RATIOS), 100)
        self.assertEqual(notion_page.RANGE_RATIOS[:4], notion_page.TOPIC_RATIOS[:4])

    def test_topics_are_rows_with_header_not_tables(self):
        rest = notion_page.render(PAYLOAD, NOTES).split("## All")[1]
        self.assertNotIn("<table", rest)
        self.assertIn('<column ratio="16">\n**Thumbnail**\n</column>\n<column ratio="26">\n**Video**', rest)
        self.assertEqual(sum(notion_page.TOPIC_RATIOS), 100)
        self.assertEqual(len(notion_page.TOPIC_RATIOS), len(notion_page.TOPIC_HEADER))

    def test_topic_scores_bold_at_ten_and_above(self):
        md = notion_page.render(PAYLOAD, NOTES)
        self.assertIn('<column ratio="9">\n**12.0x**\n</column>', md)
        self.assertIn('<column ratio="9">\n8.0x\n</column>', md)
        self.assertIn('<column ratio="14">\nbreakout · high confidence · adjacent\n</column>', md)

    def test_tag_column_shows_early_and_confidence(self):
        cands = [{**PAYLOAD["candidates"][0], "age_days": 0.6, "early": True, "confidence": "low"}]
        md = notion_page.render({**PAYLOAD, "candidates": cands}, NOTES)
        self.assertIn('<column ratio="7">\n\\<1d\n</column>', md)  # "<" is escaped in Notion Markdown
        self.assertIn('<column ratio="14">\nbreakout · early · low confidence\n</column>', md)

    def test_escapes_special_characters_but_keeps_links(self):
        payload = {**PAYLOAD, "candidates": [{**PAYLOAD["candidates"][0], "title": "Make $15,000 [fast] | now"}]}
        md = notion_page.render(payload, NOTES)
        self.assertIn(r"[Make \$15,000 \[fast\] \| now](https://youtu.be/a)", md)

    def test_untrusted_text_cannot_inject_markup(self):
        evil = '<span color="red_bg">x</span> **b** `c` ~d~ \n## injected'
        cand = {**PAYLOAD["candidates"][0], "title": evil, "url": "https://x.com/a)b"}
        notes = {**NOTES, "clusters": [{"topic": evil, "video_ids": ["a"]}],
                 "breakdowns": [{**NOTES["breakdowns"][0], "hook": evil}]}
        md = notion_page.render({**PAYLOAD, "candidates": [cand]}, notes)
        self.assertNotIn("\n## injected", md)
        self.assertNotIn('<span color="red_bg">x', md)
        self.assertIn("(https://x.com/a%29b)", md)

    def test_non_https_links_are_dropped(self):
        cand = {**PAYLOAD["candidates"][0], "url": "javascript:alert(1)"}
        md = notion_page.render({**PAYLOAD, "candidates": [cand]}, NOTES)
        self.assertNotIn("javascript:", md)

    def test_generated_copy_has_no_em_dashes(self):
        notes = {**NOTES, "breakdowns": [{**NOTES["breakdowns"][0], "hook": "One — two"}]}
        self.assertNotIn("—", notion_page.render(PAYLOAD, notes).split("## All")[0])

    def test_file_paths_are_code_so_notion_does_not_autolink(self):
        payload = {**PAYLOAD, "paths": {"md": "/r/2026-09-22.md", "csv": "/r/2026-09-22.csv"}}
        md = notion_page.render(payload, NOTES)
        self.assertIn("- Report: `/r/2026-09-22.md`", md)
        self.assertIn("- Spreadsheet: `/r/2026-09-22.csv`", md)

    def test_coverage_notes_and_none(self):
        self.assertIn("- @q: thin", notion_page.render(PAYLOAD, NOTES))
        self.assertIn("- none", notion_page.render({**PAYLOAD, "skipped": []}, NOTES))


if __name__ == "__main__":
    unittest.main()
