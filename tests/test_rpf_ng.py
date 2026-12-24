"""rpf_ng: read archives through the vendored fivefury backend.

The fixture is a tiny OPEN-encrypted RPF made with fivefury itself - the same
code path as a real archive but without shipping any game file.
"""
import os
import struct
import unittest
import uuid

from gtav_asset_repair import rpf, rpf7, rpf_ng


class RpfNgTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fivefury.crypto import ensure_game_crypto
        from fivefury.rpf import RpfArchive

        a = RpfArchive.empty("t.rpf", crypto=ensure_game_crypto())
        a.file("data/hello.txt", b"hello world")
        cls.data = a.to_bytes()

    def setUp(self):
        base = os.path.join(os.path.dirname(__file__), "_tmp")
        os.makedirs(base, exist_ok=True)
        self.base = os.path.join(base, "rpf_ng_" + uuid.uuid4().hex[:8])
        os.makedirs(self.base)
        self.path = os.path.join(self.base, "t.rpf")
        with open(self.path, "wb") as fh:
            fh.write(self.data)
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        import shutil
        shutil.rmtree(self.base, ignore_errors=True)

    def test_header_encryption(self):
        self.assertNotIn(rpf_ng.header_encryption(self.data),
                         (rpf7.ENCRYPTED_AES, rpf7.ENCRYPTED_NG))
        self.assertFalse(rpf_ng.is_encrypted_file(self.path))
        ng = struct.pack("<IIII", rpf7.MAGIC, 1, 1, rpf7.ENCRYPTED_NG)
        self.assertEqual(rpf_ng.header_encryption(ng), rpf7.ENCRYPTED_NG)
        self.assertNotEqual(rpf_ng.header_encryption(b"nope"), rpf7.ENCRYPTED_NG)

    def test_list_entries(self):
        items = rpf_ng.list_entries(self.path)
        paths = [i["path"] for i in items]
        self.assertIn("data/hello.txt", paths)
        self.assertIn("data", paths)
        sizes = {i["path"]: i["size"] for i in items}
        # hello.txt is stored uncompressed (file_size == 0 internally); the
        # listing must still report its real size, not 0 bytes.
        self.assertEqual(sizes["data/hello.txt"], 11)

    def test_read_entry(self):
        self.assertEqual(rpf_ng.read_entry(self.path, "data/hello.txt"), b"hello world")

    def test_extract(self):
        out = os.path.join(self.base, "out")
        os.makedirs(out)
        written = rpf_ng.extract(self.path, out)
        self.assertEqual(len(written), 1)
        with open(written[0], "rb") as fh:
            self.assertEqual(fh.read(), b"hello world")


class RpfNgReplaceTests(unittest.TestCase):
    """Write-back: archive-level encryption and entry-level form are preserved."""

    def setUp(self):
        base = os.path.join(os.path.dirname(__file__), "_tmp")
        os.makedirs(base, exist_ok=True)
        self.base = os.path.join(base, "rpf_ng_w_" + uuid.uuid4().hex[:8])
        os.makedirs(self.base)
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        import shutil
        shutil.rmtree(self.base, ignore_errors=True)

    def _make_ng(self, name="real.rpf"):
        from fivefury.crypto import ensure_game_crypto
        from fivefury.resource import build_rsc7
        from fivefury.rpf import RpfArchive, RpfEncryption

        a = RpfArchive.empty(name, encryption=RpfEncryption.NG,
                             crypto=ensure_game_crypto())
        a.file("data/stored.txt", b"stored payload", compress_binary=False)
        a.file("data/deflated.txt", b"repeated " * 400, compress_binary=True)
        rsc = build_rsc7(b"system payload " * 8, graphics_data=b"graphics " * 4)
        self.assertEqual(rsc[:4], b"RSC7")
        a.file("data/res.ytd", rsc)
        path = os.path.join(self.base, name)
        a.save(path)
        return path, rsc

    def _read(self, path, member):
        from fivefury.rpf import RpfArchive
        with RpfArchive.from_path(path) as archive:
            entry = archive.find_entry(member)
            self.assertIsNotNone(entry)
            return archive.read_entry_bytes(entry), entry

    def test_replace_refuses_entry_encrypted_inside_open_archive(self):
        from fivefury.crypto import ensure_game_crypto
        from fivefury.rpf import RpfArchive

        a = RpfArchive.empty("half.rpf", crypto=ensure_game_crypto())
        a.file("data/a.txt", b"old payload", compress_binary=False)
        data = bytearray(a.to_bytes())
        _magic, count, nlen, _enc = struct.unpack_from("<IIII", data, 0)
        nlen &= 0x0FFFFFFF
        names_at = 16 + count * 16
        names = bytes(data[names_at:names_at + nlen])
        for index in range(count):
            at = 16 + index * 16
            word = struct.unpack_from("<I", data, at + 4)[0]
            if word == rpf7.DIR_MARK or (word & 0x80000000):
                continue
            packed = struct.unpack_from("<Q", data, at)[0]
            name_off = packed & 0xFFFF
            end = names.find(b"\0", name_off)
            if names[name_off:end].decode("latin-1") == "a.txt":
                struct.pack_into("<I", data, at + 12, 1)  # entry-level encryption flag
                break
        else:
            self.fail("a.txt entry not found in the fixture TOC")
        path = os.path.join(self.base, "half.rpf")
        with open(path, "wb") as fh:
            fh.write(data)
        with RpfArchive.from_path(path) as opened:
            self.assertTrue(opened.find_entry("data/a.txt").is_encrypted)
        before = bytes(data)
        with self.assertRaises(ValueError) as caught:
            rpf_ng.replace_entry(path, "data/a.txt", b"new payload")
        self.assertIn("half-encrypted", str(caught.exception))
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), before)
        self.assertFalse(os.path.exists(path + ".bak"))

    def test_ng_bytes_readback_needs_matching_archive_name(self):
        from fivefury.crypto import ensure_game_crypto
        from fivefury.rpf import RpfArchive, RpfEncryption
        a = RpfArchive.empty("t.rpf", encryption=RpfEncryption.NG,
                             crypto=ensure_game_crypto())
        a.file("a.txt", b"hello")
        data = a.to_bytes()
        self.assertEqual(rpf_ng.header_encryption(data), rpf7.ENCRYPTED_NG)
        ok = RpfArchive.from_bytes(data, name="t.rpf")
        self.assertEqual(ok.read_entry_bytes(ok.find_entry("a.txt")), b"hello")
        ok.close()
        # The NG table key depends on the archive name: from_bytes() defaults
        # to "archive.rpf", which is what used to look like a fivefury bug.
        with self.assertRaises(TypeError):
            RpfArchive.from_bytes(data).close()

    def test_replace_keeps_ng_table_and_deflated_encrypted_form(self):
        path, rsc = self._make_ng()
        with open(path, "rb") as fh:
            original = fh.read()
        new_payload = b"new content " * 100
        info = rpf_ng.replace_entry(path, "data/deflated.txt", new_payload)
        self.assertEqual(info["archive_encryption"], "NG")
        self.assertEqual(info["archive_encryption_after"], "NG")
        self.assertEqual(info["readback_encryption"], "NG")
        self.assertTrue(info["compressed"])
        self.assertTrue(info["entry_encrypted_before"])
        self.assertTrue(info["entry_encrypted_after"])
        self.assertTrue(os.path.isfile(info["backup"]))
        with open(info["backup"], "rb") as fh:
            self.assertEqual(fh.read(), original)
        with open(path, "rb") as fh:
            self.assertEqual(rpf_ng.header_encryption(fh.read(16)), rpf7.ENCRYPTED_NG)
        got, entry = self._read(path, "data/deflated.txt")
        self.assertEqual(got, new_payload)
        self.assertTrue(entry.is_encrypted)
        self.assertGreater(entry.file_size, 0)
        # untouched entries keep content and form
        self.assertEqual(self._read(path, "data/stored.txt")[0], b"stored payload")
        self.assertFalse(self._read(path, "data/stored.txt")[1].is_encrypted)
        self.assertTrue(self._read(path, "data/res.ytd")[0].startswith(b"system payload "))
        self.assertEqual(len(rpf_ng.list_entries(path)), 4)

    def test_replace_stored_entry_stays_stored_and_plain(self):
        path, _ = self._make_ng()
        info = rpf_ng.replace_entry(path, "data/stored.txt", b"short")
        self.assertFalse(info["compressed"])
        self.assertFalse(info["entry_encrypted_before"])
        self.assertFalse(info["entry_encrypted_after"])
        got, entry = self._read(path, "data/stored.txt")
        self.assertEqual(got, b"short")
        self.assertFalse(entry.is_encrypted)
        self.assertEqual(entry.file_size, 0)

    def test_replace_resource_entry_keeps_rsc7_container(self):
        from fivefury.resource import build_rsc7
        from fivefury.rpf import RpfArchive, RpfResourceFileEntry
        path, _ = self._make_ng()
        new_rsc = build_rsc7(b"system two " * 10, graphics_data=b"graphics two " * 3)
        info = rpf_ng.replace_entry(path, "data/res.ytd", new_rsc)
        self.assertEqual(info["entry_kind"], "resource")
        self.assertEqual(info["logical_bytes"], len(new_rsc))
        with RpfArchive.from_path(path) as archive:
            entry = archive.find_entry("data/res.ytd")
            self.assertIsInstance(entry, RpfResourceFileEntry)
            self.assertEqual(archive.read_entry_standalone(entry), new_rsc)
        with open(path, "rb") as fh:
            before = fh.read()
        with self.assertRaises(ValueError):
            rpf_ng.replace_entry(path, "data/res.ytd", b"not an rsc7 container")
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), before)

    def test_replace_unknown_member_leaves_archive_untouched(self):
        path, _ = self._make_ng()
        with open(path, "rb") as fh:
            before = fh.read()
        with self.assertRaises(KeyError):
            rpf_ng.replace_entry(path, "data/missing.bin", b"x")
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), before)
        self.assertFalse(os.path.exists(path + ".bak"))

    def test_replace_to_output_with_new_name_reads_back(self):
        path, _ = self._make_ng()
        with open(path, "rb") as fh:
            original = fh.read()
        out = os.path.join(self.base, "renamed.rpf")
        info = rpf_ng.replace_entry(path, "data/deflated.txt", b"renamed payload",
                                    output=out)
        self.assertEqual(info["output"], out)
        self.assertEqual(info["backup"], "")
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), original)
        with open(out, "rb") as fh:
            self.assertEqual(rpf_ng.header_encryption(fh.read(16)), rpf7.ENCRYPTED_NG)
        got, entry = self._read(out, "data/deflated.txt")
        self.assertEqual(got, b"renamed payload")
        self.assertTrue(entry.is_encrypted)

    def test_replace_no_bak_and_open_archive(self):
        from fivefury.crypto import ensure_game_crypto
        from fivefury.rpf import RpfArchive
        a = RpfArchive.empty("plain.rpf", crypto=ensure_game_crypto())
        a.file("data/a.txt", b"old")
        path = os.path.join(self.base, "plain.rpf")
        a.save(path)
        info = rpf_ng.replace_entry(path, "data/a.txt", b"new", keep_bak=False)
        self.assertEqual(info["archive_encryption"], "OPEN")
        self.assertFalse(os.path.exists(path + ".bak"))
        got, entry = self._read(path, "data/a.txt")
        self.assertEqual(got, b"new")
        self.assertFalse(entry.is_encrypted)


class RpfNgDefragTests(unittest.TestCase):
    """Encrypted defrag: keeps the archive encryption, reclaims holes, recurses."""

    def setUp(self):
        base = os.path.join(os.path.dirname(__file__), "_tmp")
        os.makedirs(base, exist_ok=True)
        self.base = os.path.join(base, "rpf_defrag_" + uuid.uuid4().hex[:8])
        os.makedirs(self.base)
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        import shutil
        shutil.rmtree(self.base, ignore_errors=True)

    def _write(self, name, data):
        path = os.path.join(self.base, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def _crypto(self):
        from fivefury.crypto import ensure_game_crypto
        return ensure_game_crypto()

    def _open(self, name, files):
        from fivefury.rpf import RpfArchive
        a = RpfArchive.empty(name, crypto=self._crypto())
        for p, d in files.items():
            a.file(p, d)
        return a.to_bytes()

    def _ng_with_gap(self, name, files, pad=8192, compress=False):
        """NG archive with a real trailing hole (tables re-encrypted for the new size)."""
        from fivefury.rpf import RpfArchive, RpfEncryption
        crypto = self._crypto()
        a = RpfArchive.empty(name, encryption=RpfEncryption.NG, crypto=crypto)
        for p, d in files.items():
            if isinstance(d, tuple):
                payload, cb = d
            else:
                payload, cb = d, compress
            a.file(p, payload, compress_binary=cb)
        data = a.to_bytes()
        _m, count, nlen, enc = struct.unpack("<IIII", data[:16])
        nlen &= 0x0FFFFFFF
        toc = bytes(data[16:16 + count * 16])
        names = bytes(data[16 + count * 16:16 + count * 16 + nlen])
        t = crypto.decrypt_archive_table(toc, enc, archive_name=name, archive_size=len(data))
        nm = crypto.decrypt_archive_table(names, enc, archive_name=name, archive_size=len(data))
        new = bytearray(data) + bytearray(pad)
        t2 = crypto.encrypt_archive_table(t, enc, archive_name=name, archive_size=len(new))
        n2 = crypto.encrypt_archive_table(nm, enc, archive_name=name, archive_size=len(new))
        self.assertEqual((len(t2), len(n2)), (len(toc), len(names)))
        new[16:16 + len(t2)] = t2
        new[16 + len(t2):16 + len(t2) + len(n2)] = n2
        return bytes(new)

    def _read_via(self, path, member, name_for_child=None):
        from fivefury.rpf import RpfArchive
        kw = {"crypto": self._crypto()}
        if name_for_child:
            kw["name"] = name_for_child
        with RpfArchive.from_path(path, **kw) as a:
            return a.read_entry_bytes(a.find_entry(member)), a.find_entry(member)

    def test_ng_defrag_reclaims_gap_and_keeps_encryption(self):
        payload = b"hello " * 200
        data = self._ng_with_gap("g.rpf", {"data/a.bin": (payload, True), "b.txt": b"plain"},
                                 compress=False)
        path = self._write("g.rpf", data)
        report = rpf.defrag(path, recursive=False)
        self.assertEqual(report.after, len(data) - 8192)
        with open(path, "rb") as fh:
            self.assertEqual(rpf_ng.header_encryption(fh.read(16)), rpf7.ENCRYPTED_NG)
        got, entry = self._read_via(path, "data/a.bin")
        self.assertEqual(got, payload)
        self.assertTrue(entry.is_encrypted)
        got2, entry2 = self._read_via(path, "b.txt")
        self.assertEqual(got2, b"plain")
        self.assertFalse(entry2.is_encrypted)

    def test_recursive_defrag_compacts_ng_and_plain_children(self):
        from fivefury.crypto import ensure_game_crypto
        from fivefury.rpf import RpfArchive, RpfEncryption
        ng_child = self._ng_with_gap("ngchild.rpf", {"x.bin": b"abc" * 100}, pad=8192,
                                     compress=True)
        open_child = self._open("openchild.rpf", {"y.txt": b"yyy"}) + b"\0" * 4096
        crypto = ensure_game_crypto()
        a = RpfArchive.empty("parent.rpf", encryption=RpfEncryption.NG, crypto=crypto)
        a.file("sub/ngchild.rpf", ng_child)
        a.file("sub/openchild.rpf", open_child)
        path = self._write("parent.rpf", a.to_bytes())
        report = rpf.defrag(path, recursive=True)
        self.assertGreaterEqual(report.children, 2)
        with RpfArchive.from_path(path, crypto=crypto) as p:
            self.assertEqual(p.encryption, RpfEncryption.NG)
            ng_e = p.find_entry("sub/ngchild.rpf")
            new_ng = p.read_entry_bytes(ng_e)
            self.assertEqual(rpf_ng.header_encryption(new_ng[:16]), rpf7.ENCRYPTED_NG)
            self.assertLess(len(new_ng), len(ng_child))
            with RpfArchive.from_bytes(new_ng, name="ngchild.rpf", crypto=crypto) as c:
                self.assertEqual(c.read_entry_bytes(c.find_entry("x.bin")), b"abc" * 100)
            new_open = p.read_entry_bytes(p.find_entry("sub/openchild.rpf"))
            self.assertLess(len(new_open), len(open_child))
            enc = rpf_ng.header_encryption(new_open[:16])
            self.assertNotIn(enc, (rpf7.ENCRYPTED_AES, rpf7.ENCRYPTED_NG))

    def test_output_with_new_name_and_dry_run(self):
        data = self._ng_with_gap("src.rpf", {"a.txt": b"hello"}, pad=4096)
        path = self._write("src.rpf", data)
        with open(path, "rb") as fh:
            original = fh.read()
        plan = rpf.defrag(path, dry_run=True)
        self.assertIn("encrypted", plan.raw)
        self.assertIn("gap", plan.raw)
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), original)
        out = os.path.join(self.base, "renamed.rpf")
        report = rpf.defrag(path, out=out, recursive=False)
        self.assertGreater(report.saved, 0)
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), original)
        with open(out, "rb") as fh:
            self.assertEqual(rpf_ng.header_encryption(fh.read(16)), rpf7.ENCRYPTED_NG)
        got, _e = self._read_via(out, "a.txt")
        self.assertEqual(got, b"hello")


if __name__ == "__main__":
    unittest.main()
