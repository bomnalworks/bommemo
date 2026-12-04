import unittest
from datetime import datetime

from notes import (conflict_original, display_title, initial_of, is_auto_name, is_note_file,
                   matches, new_filename, note_tooltip, preview_of, safe_stem, title_of,
                   tooltip_of, unique_name)


class NotesTest(unittest.TestCase):
    def test_title(self):
        self.assertEqual(title_of("\n  장보기\n우유"), "장보기")
        self.assertEqual(title_of("# 할 일\n- 세금"), "할 일")
        self.assertEqual(title_of("", "메모-20261204-171500.md"), "새 메모")
        self.assertEqual(title_of("", "회의.md"), "회의")
        self.assertEqual(title_of("   \n\n"), "새 메모")

    def test_initial(self):
        self.assertEqual(initial_of("장보기"), "장")
        self.assertEqual(initial_of("  - [x] todo"), "X")
        self.assertEqual(initial_of("apple"), "A")
        self.assertEqual(initial_of("3월 일정"), "3")
        self.assertEqual(initial_of("!!!"), "·")

    def test_preview(self):
        self.assertEqual(preview_of("장보기\n우유\n\n  계란  "), "우유 계란")
        self.assertEqual(preview_of("제목만"), "")
        long = "제목\n" + "가" * 200
        p = preview_of(long, 10)
        self.assertEqual(p, "가" * 10 + "…")
        self.assertEqual(tooltip_of("장보기\n우유"), "장보기\n우유")
        self.assertEqual(tooltip_of("장보기"), "장보기")

    def test_files(self):
        self.assertTrue(is_note_file("장보기.md"))
        self.assertTrue(is_note_file("a.TXT"))
        self.assertFalse(is_note_file(".stfolder"))
        self.assertFalse(is_note_file("그림.png"))
        c = "장보기.sync-conflict-20261204-171500-ABCDEF.md"
        self.assertFalse(is_note_file(c))
        self.assertEqual(conflict_original(c), "장보기.md")
        self.assertIsNone(conflict_original("장보기.md"))

    def test_new_filename(self):
        now = datetime(2026, 12, 4, 17, 15, 0)
        self.assertEqual(new_filename(set(), now), "메모-20261204-171500.md")
        self.assertEqual(new_filename({"메모-20261204-171500.md"}, now), "메모-20261204-171500-2.md")

    def test_matches(self):
        self.assertTrue(matches("장보기\n우유 계란", "우유"))
        self.assertTrue(matches("Meeting Notes", "meeting notes"))
        self.assertTrue(matches("장보기 우유 계란", "계란 장보기"))
        self.assertFalse(matches("장보기", "우유"))
        self.assertFalse(matches("장보기", "  "))

    def test_display_title(self):
        self.assertTrue(is_auto_name("메모-20261204-171500.md"))
        self.assertTrue(is_auto_name("메모-20261204-171500-2.md"))
        self.assertFalse(is_auto_name("메모-장보기.md"))
        self.assertFalse(is_auto_name("테스트.md"))
        # 제목을 정한 메모: 파일 이름이 제목(첫 줄과 상관없이)
        self.assertEqual(display_title("우유\n계란", "장보기.md"), "장보기")
        # 아직 제목 안 정한 메모: 첫 줄이 제목
        self.assertEqual(display_title("우유 사기\n계란", "메모-20261204-171500.md"), "우유 사기")
        self.assertEqual(display_title("", "메모-20261204-171500.md"), "새 메모")

    def test_safe_stem(self):
        self.assertEqual(safe_stem("  장보기 / 마트?  "), "장보기 - 마트-")
        self.assertEqual(safe_stem("..숨김"), "숨김")
        self.assertEqual(safe_stem("a\tb"), "a b")
        self.assertEqual(safe_stem("가" * 100, 10), "가" * 10)
        self.assertEqual(safe_stem("   "), "")
        self.assertEqual(unique_name("장보기", {"장보기.md"}), "장보기 (2).md")
        self.assertEqual(unique_name("장보기", set()), "장보기.md")

    def test_note_tooltip(self):
        self.assertEqual(note_tooltip("우유\n계란", "장보기.md"), "장보기\n우유 계란")
        self.assertEqual(note_tooltip("우유 사기\n계란", "메모-20261204-171500.md"), "우유 사기\n계란")


if __name__ == "__main__":
    unittest.main()
