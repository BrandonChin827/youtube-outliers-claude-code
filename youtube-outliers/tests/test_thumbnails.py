import contextlib
import io
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import outliers
from scripts.lib import chat_report, http, notes, notion_page, report
from tests.test_notes import NOTES, PAYLOAD, cand

VID = "Ab12Cd34Ef5"
SCANNED = f"https://i.ytimg.com/vi/{VID}/hq720.jpg?sqp=-oaymwEnCNAF&rs=AOn4CLBj"


def thumb_payload():
    top = {**cand(VID, 19.6, "@demo"), "thumbnail": SCANNED}
    return {**PAYLOAD, "candidates": [top] + PAYLOAD["candidates"][1:]}


def thumb_notes(note="Big red FREE text, face pointing at the screen"):
    b = {**NOTES["breakdowns"][0], "video_id": VID, "thumbnail": note}
    return {**NOTES, "clusters": [{"topic": "Video", "video_ids": [VID, "b", "c"]}], "breakdowns": [b]}


HD = f"https://i.ytimg.com/vi/{VID}/hq720.jpg"
SD = f"https://i.ytimg.com/vi/{VID}/hqdefault.jpg"


class ThumbUrlTests(unittest.TestCase):
    def test_hd_scan_gives_plain_hq720_link(self):
        self.assertEqual(report.thumb_url({"id": VID, "thumbnail": SCANNED}), HD)
        custom = f"https://i.ytimg.com/vi/{VID}/hq720_custom_1.jpg?sqp=x&rs=y"  # stale once the creator swaps it
        self.assertEqual(report.thumb_url({"id": VID, "thumbnail": custom}), HD)

    def test_other_or_unsafe_scans_fall_back_to_hqdefault(self):
        for other in (f"https://i.ytimg.com/vi/{VID}/hqdefault.jpg", "https://evil.example/hq720.jpg",
                      "https://i.ytimg.com.evil.io/vi/x/hq720.jpg", ""):
            self.assertEqual(report.thumb_url({"id": VID, "thumbnail": other}), SD, other)
        self.assertEqual(report.thumb_url({"id": VID, "thumbnail": SCANNED}, fallback=True), SD)

    def test_bad_video_id_gives_no_link(self):
        self.assertEqual(report.thumb_url({"id": "a)b", "thumbnail": SCANNED}), "")
        self.assertEqual(report.thumb_url({"id": "short", "thumbnail": ""}), "")


class NotesThumbnailTests(unittest.TestCase):
    def test_thumbnail_is_optional_but_must_be_text(self):
        self.assertEqual(notes.validate(NOTES), [])
        self.assertEqual(notes.validate(thumb_notes()), [])
        self.assertTrue(any(".thumbnail" in p for p in notes.validate(thumb_notes(note=["x"]))))

    def test_skeleton_has_empty_thumbnail(self):
        self.assertEqual(notes.skeleton(PAYLOAD)["breakdowns"][0]["thumbnail"], "")

    def test_markdown_breakdown_shows_thumbnail_note_without_em_dash(self):
        md = notes.render_markdown_notes(thumb_payload(), thumb_notes("Bold text — face"))
        self.assertIn("- **Thumbnail:** Bold text : face", md)


def top(md):
    return md.split("## All")[0]


def rows(md):
    """The top-5 rows after the header row."""
    return top(md).split("</columns>", 1)[1]


class NotionThumbnailTests(unittest.TestCase):
    def test_row_puts_large_thumbnail_in_the_first_column(self):
        md = top(notion_page.render(thumb_payload(), thumb_notes()))
        self.assertTrue(md.startswith('## Video ideas: top 1 breakdowns\n<columns>\n<column ratio="26">\n**Thumbnail**'))
        self.assertTrue(rows(md).startswith(
            f'\n\n---\n\n<columns>\n<column ratio="26">\n![#1 · @demo · 19.6x]({HD})\n\n'
            "**Thumbnail:** Big red FREE text, face pointing at the screen\n</column>\n"
            f'<column ratio="14">\n**[Title {VID}](https://youtu.be/{VID})**'))

    def test_rows_are_separated_by_dividers(self):
        second = {**NOTES["breakdowns"][0], "video_id": "c"}
        notes_two = {**thumb_notes(), "breakdowns": thumb_notes()["breakdowns"] + [second]}
        md = top(notion_page.render(thumb_payload(), notes_two))
        self.assertEqual(md.count("\n---\n"), 2)
        self.assertIn('</columns>\n\n---\n\n<columns>\n<column ratio="26">\n \n</column>', md)  # "c": no safe link

    def test_note_is_escaped(self):
        md = top(notion_page.render(thumb_payload(), thumb_notes("<b>$5</b> text")))
        self.assertIn(r"**Thumbnail:** \<b\>\$5\</b\> text", md)

    def test_old_notes_without_thumbnail_still_show_the_image(self):
        md = top(notion_page.render(thumb_payload(), {**thumb_notes(), "breakdowns": [
            {k: v for k, v in thumb_notes()["breakdowns"][0].items() if k != "thumbnail"}]}))
        self.assertNotIn("**Thumbnail:**", md)
        self.assertIn(f"]({HD})\n</column>", md)

    def test_topic_rows_put_thumbnail_left_of_title(self):
        rest = notion_page.render(thumb_payload(), thumb_notes()).split("## All")[1]
        self.assertIn(f'<columns>\n<column ratio="16">\n![]({HD})\n</column>\n<column ratio="26">\n'
                      f"[Title {VID}](https://youtu.be/{VID})\n</column>", rest)

    def test_topic_rows_have_a_divider_above_each(self):
        rest = notion_page.render(PAYLOAD, NOTES).split("## All")[1].split("## Channel")[0]
        self.assertEqual(rest.count("\n---\n"), len(PAYLOAD["candidates"]))
        self.assertNotIn("</columns>\n<columns>", rest)

    def test_no_image_when_no_safe_link(self):
        self.assertNotIn("![", notion_page.render(PAYLOAD, NOTES))


class ChatThumbnailTests(unittest.TestCase):
    def test_card_starts_with_thumbnail_linked_to_video(self):
        md = top(chat_report.render(thumb_payload(), thumb_notes()))
        self.assertIn(f"## Video ideas: top 1 breakdowns\n\n[![#1 · @demo · 19.6x]({HD})](https://youtu.be/{VID})\n\n"
                      f"**[Title {VID}](https://youtu.be/{VID})**", md)
        self.assertIn("- **Thumbnail:** Big red FREE text, face pointing at the screen", md)


class SaveThumbnailsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["CONTENT_HOME"] = self.tmp.name
        out = Path(self.tmp.name) / "b" / "research" / "youtube-outliers"
        out.mkdir(parents=True)
        (out / "2026-09-22.json").write_text(json.dumps(thumb_payload()))
        self.out = out

    def tearDown(self):
        os.environ.pop("CONTENT_HOME", None)
        self.tmp.cleanup()

    def test_saves_known_ids_skips_unknown_and_falls_back(self):
        calls = []

        def fake(url, dest):  # the HD version is missing
            calls.append(url)
            if url == HD:
                return False
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"img")
            return True

        saved = outliers.save_thumbnails("b", [VID, "nope"], download=fake)
        self.assertEqual(calls, [HD, SD])
        self.assertEqual(saved, {VID: str(self.out / "2026-09-22-thumbs" / f"{VID}.jpg"), "nope": None})

    def test_cli_exits_1_when_nothing_saved(self):
        with mock.patch("scripts.outliers.download_image", return_value=False), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            code = outliers.main(["thumbnails", "b", "--ids", VID])
        self.assertEqual(code, 1)
        self.assertIn(f"{VID}: not saved", out.getvalue())


class DownloadImageTests(unittest.TestCase):
    def fake_response(self, ctype, body):
        resp = mock.MagicMock()
        resp.headers = {"Content-Type": ctype}
        resp.read.side_effect = lambda n=-1: body[:n] if n >= 0 else body
        resp.__enter__.return_value = resp
        return resp

    def test_rejects_non_images_and_oversized(self):
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d) / "x.jpg"
            with mock.patch("urllib.request.urlopen", return_value=self.fake_response("text/html", b"<html>")):
                self.assertFalse(http.download_image("https://i.ytimg.com/x", dest))
            with mock.patch("urllib.request.urlopen", return_value=self.fake_response("image/jpeg", b"x" * 20)):
                self.assertFalse(http.download_image("https://i.ytimg.com/x", dest, max_bytes=10))
            self.assertFalse(dest.exists())
            with mock.patch("urllib.request.urlopen", return_value=self.fake_response("image/jpeg", b"img")):
                self.assertTrue(http.download_image("https://i.ytimg.com/x", dest))
            self.assertEqual(dest.read_bytes(), b"img")


if __name__ == "__main__":
    unittest.main()
