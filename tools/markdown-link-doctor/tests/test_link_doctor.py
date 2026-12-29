import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from link_doctor import anchors, check, main


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, content):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return p

    def kinds(self):
        return [i.kind for i in check(self.root)[1]]

    def test_existing(self):
        self.write("README.md", "[a](docs/guide.md#start) ![i](image.png)")
        self.write("docs/guide.md", "# Start")
        self.write("image.png", "")
        self.assertEqual(self.kinds(), [])

    def test_missing(self):
        self.write("README.md", "[a](no.md) [b](#no)")
        self.assertEqual(self.kinds(), ["missing_path", "missing_anchor"])

    def test_links_in_code(self):
        self.write("README.md", "`[x](missing)`\n~~~md\n[x](missing)\n~~~\n[x](https://example.com)")
        self.assertEqual(self.kinds(), [])

    def test_reference(self):
        self.write("README.md", "[x](#title)\n# Title\n[x]: missing.md\n[one][other]")
        self.assertEqual(self.kinds(), ["missing_path", "undefined_reference"])

    def test_slug(self):
        self.assertEqual(anchors("# Hello, world!\n# Hello, world!\n# فارسی\nTitle\n---\n<a id='manual'></a>"),
                         {"hello-world", "hello-world-1", "فارسی", "title", "manual"})

    def test_inline_code_heading(self):
        self.write("README.md", "# Using `foo`\n[x](#using-foo)")
        self.assertEqual(self.kinds(), [])

    def test_indented_code(self):
        self.write("README.md", "    [x](missing)\n\t[x](missing)")
        self.assertEqual(self.kinds(), [])

    def test_parent(self):
        self.write("README.md", "[x](../outside)")
        self.assertEqual(self.kinds(), ["outside_root"])

    def test_symlink(self):
        self.write("README.md", "[x](link/file.md)")
        (self.root / "link").symlink_to(self.root.parent, target_is_directory=True)
        self.assertEqual(self.kinds(), ["outside_root"])

    def test_paths(self):
        self.write("docs/readme.md", "[x](/a%20b.md#hi) [x](a(b).md)")
        self.write("a b.md", "# Hi")
        self.write("docs/a(b).md", "")
        self.assertEqual(self.kinds(), [])

    def test_json_and_exit(self):
        self.write("README.md", "[x](missing)")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main([str(self.root), "--format", "json"]), 1)
        self.assertEqual(json.loads(out.getvalue())["issues"][0]["kind"], "missing_path")

    def test_invalid_root(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main([str(self.root/"missing")]), 2)


if __name__ == "__main__":
    unittest.main()
