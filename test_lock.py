"""python3 -m unittest test_lock"""
import unittest

import lock


class LockTest(unittest.TestCase):
    def setUp(self):
        self.rec, self.key = lock.new_master("봄날1234")

    def test_master_check(self):
        self.assertIsNotNone(lock.check_master(self.rec, "봄날1234"))
        self.assertIsNone(lock.check_master(self.rec, "봄날1235"))
        self.assertNotIn("봄날1234", str(self.rec))

    def test_roundtrip(self):
        plain = "장보기\n우유 2개\n비밀 메모 ♥"
        data = lock.encrypt(plain, self.key)
        self.assertTrue(lock.is_locked(data))
        self.assertNotIn("우유", data)
        self.assertEqual(lock.decrypt(data, self.key), plain)
        self.assertNotEqual(lock.encrypt(plain, self.key), data)  # 저장할 때마다 새 난수

    def test_empty(self):
        self.assertEqual(lock.decrypt(lock.encrypt("", self.key), self.key), "")

    def test_wrong_password(self):
        data = lock.encrypt("비밀", self.key)
        with self.assertRaises(lock.WrongPassword):
            lock.open_with(data, "틀린암호", self.rec)
        with self.assertRaises(lock.WrongPassword):
            lock.open_with(data, "틀린암호")  # 마스터가 없는 다른 PC
        self.assertEqual(lock.open_with(data, "봄날1234")[0], "비밀")

    def test_tamper(self):
        data = lock.encrypt("비밀 내용입니다", self.key)
        lines = data.splitlines()
        b = lines[4]
        lines[4] = b[:10] + ("A" if b[10] != "A" else "B") + b[11:]
        with self.assertRaises(lock.WrongPassword):
            lock.decrypt("\n".join(lines), self.key)

    def test_other_pc_salt(self):
        rec2, key2 = lock.new_master("봄날1234")  # 같은 암호, 다른 소금(다른 PC)
        data = lock.encrypt("폰에서 넘어온 메모", self.key)
        plain, k = lock.open_with(data, "봄날1234", rec2)
        self.assertEqual(plain, "폰에서 넘어온 메모")

    def test_cache(self):
        cache = {}
        data = lock.encrypt("x", self.key)
        lock.open_with(data, "봄날1234", self.rec, cache)
        self.assertIn(self.key.salt, cache)


if __name__ == "__main__":
    unittest.main()
