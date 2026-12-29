import io, json, tempfile, unittest, contextlib, subprocess, sys, shutil
from pathlib import Path
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject, DictionaryObject
from farsipdf import normalize, audit, Options, extract_pdf, ExtractionError, compare
from farsipdf.cli import main, _range

def make_pdf(path, texts):
    w=PdfWriter()
    for text in texts:
        p=w.add_blank_page(width=400,height=200)
        font=DictionaryObject({NameObject("/Type"):NameObject("/Font"),NameObject("/Subtype"):NameObject("/Type1"),NameObject("/BaseFont"):NameObject("/Helvetica")})
        p[NameObject("/Resources")]=DictionaryObject({NameObject("/Font"):DictionaryObject({NameObject("/F1"):w._add_object(font)})})
        s=DecodedStreamObject()
        s.set_data(("BT /F1 14 Tf 20 100 Td ("+text.replace("\\","\\\\").replace("(","\\(").replace(")","\\)")+") Tj ET").encode("ascii"))
        p[NameObject("/Contents")]=w._add_object(s)
    with path.open("wb") as f: w.write(f)

class TextTests(unittest.TestCase):
    def test_letters(self): self.assertEqual(normalize("كتاب و يار").text,"کتاب و یار")
    def test_keep_letters(self): self.assertEqual(normalize("كي",Options(persian_letters=False)).text,"كي")
    def test_digit_sets(self):
        for target,expected in [("ascii","123"),("persian","۱۲۳"),("arabic","١٢٣"),("keep","1۲٣")]:
            with self.subTest(target=target): self.assertEqual(normalize("1۲٣",Options(digits=target)).text,expected)
    def test_zwnj(self): self.assertEqual(normalize("مي‌روم").text,"می‌روم")
    def test_diacritic(self):
        self.assertIn("ِ",normalize("دلِ").text)
        self.assertEqual(normalize("دلِ",Options(remove_diacritics=True)).text,"دل")
    def test_control_opt_in(self):
        text="a\u202eb\u202c"
        self.assertEqual(normalize(text).text,text)
        self.assertEqual(normalize(text,Options(remove_bidi_controls=True)).text,"ab")
    def test_audit_controls(self): self.assertEqual(audit("\u202e").bidi_controls,{"U+202E":1})
    def test_non_destructive_compatibility(self): self.assertEqual(normalize("Ⅳ ①").text,"Ⅳ ①")
    def test_presentation_forms(self): self.assertEqual(normalize("\ufefb").text,"لا")
    def test_tatweel(self): self.assertEqual(normalize("سـلام",Options(remove_tatweel=True)).text,"سلام")
    def test_audit(self):
        a=audit("كتاب ۱2 \ufffd\ue000")
        self.assertIn("mixed_digit_scripts",a.warnings)
        self.assertEqual(a.replacement_characters,1)
        self.assertEqual(a.private_use,1)
    def test_idempotence(self):
        for sample in ["سلام","كتاب و يار 123","\ufefb", "می‌روم","PDF 2 فارسی"]:
            r=normalize(sample,Options(digits="persian")).text
            self.assertEqual(normalize(r,Options(digits="persian")).text,r)
    def test_invalid_options(self):
        with self.assertRaises(ValueError): Options(digits="bad")
    def test_no_reorder(self): self.assertEqual(normalize("ABC فارسی ۱۲۳ xyz").text,"ABC فارسی ۱۲۳ xyz")
    def test_trim(self): self.assertEqual(normalize("a  \nb\t",Options(trim_trailing_spaces=True)).text,"a\nb")
class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name); self.p=self.root/"a.pdf"
        make_pdf(self.p,["First page has text","Second <script> text",""])
    def tearDown(self): self.tmp.cleanup()
    def test_extract(self):
        d=extract_pdf(self.p)
        self.assertEqual(d.page_count,3)
        self.assertEqual(len(d.pages),3)
        self.assertIn("First page",d.text)
    def test_selection(self): self.assertEqual([p.number for p in extract_pdf(self.p,pages=[2,1,2]).pages],[2,1])
    def test_scan_flag(self): self.assertIn("little_or_no_text_check_for_scan",extract_pdf(self.p,pages=[3]).pages[0].warnings)
    def test_html_safe(self):
        h=extract_pdf(self.p,pages=[2]).html()
        self.assertIn("&lt;script&gt;",h); self.assertNotIn("<script>",h)
    def test_json(self):
        j=json.loads(extract_pdf(self.p).json())
        self.assertIn("raw_text",j["pages"][0]); self.assertEqual(j["pages"][1]["number"],2)
    def test_bad_page(self):
        for s in ([0],[4],[]):
            with self.assertRaises(ExtractionError): extract_pdf(self.p,pages=s)
    def test_limits(self):
        with self.assertRaises(ExtractionError): extract_pdf(self.p,max_bytes=1)
        with self.assertRaises(ExtractionError): extract_pdf(self.p,max_pages=1)
    def test_encrypted(self):
        q=self.root/"protected.pdf"; w=PdfWriter(); w.add_blank_page(20,20); w.encrypt("abc")
        w.write(q)
        with self.assertRaises(ExtractionError): extract_pdf(q)
        self.assertEqual(extract_pdf(q,password="abc").page_count,1)
    @unittest.skipUnless(shutil.which("pdftotext"), "Poppler is optional")
    def test_poppler(self):
        d=extract_pdf(self.p,pages=[1],backend="poppler",cross_check=True)
        self.assertIn("First page",d.text)
        self.assertTrue(d.pages[0].secondary["agreement"])
        self.assertEqual(d.pages[0].secondary["backend"],"pypdf")
    def test_missing(self):
        with self.assertRaises(ExtractionError): extract_pdf(self.root/"missing.pdf")
    def test_cli_no_overwrite(self):
        q=self.root/"out.txt"; q.write_text("KEEP")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["extract",str(self.p),"-o",str(q)]),2)
        self.assertEqual(q.read_text(),"KEEP")
    def test_cli_same_input(self):
        q=self.root/"x.txt"; q.write_text("aaa")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["normalize",str(q),"-o",str(q),"--force"]),2)
        self.assertEqual(q.read_text(),"aaa")
    def test_cli_extract(self):
        q=self.root/"out.json"
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["extract",str(self.p),"--pages","1-2","--format","json","-o",str(q)]),0)
        self.assertEqual(len(json.loads(q.read_text())["pages"]),2)
class CompareTests(unittest.TestCase):
    def test_identity(self): self.assertEqual(compare("سلام دنیا","سلام دنیا")["character_error_rate"],0)
    def test_edits(self): self.assertEqual(compare("abc","axc")["character_edits"],1)
    def test_wer(self): self.assertEqual(compare("one two","one too three")["word_error_rate"],1)
    def test_empty(self): self.assertIsNone(compare("","x")["word_error_rate"])
    def test_normalize_first(self): self.assertEqual(compare("کتاب","كتاب",normalize_first=True)["character_error_rate"],0)
    def test_bounded(self):
        with self.assertRaises(ValueError): compare("abc","abc",max_cells=2)
    def test_range(self): self.assertEqual(_range("1,3-5"),[1,3,4,5])
if __name__=="__main__": unittest.main()
