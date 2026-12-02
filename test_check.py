"""Draws its own artwork. Needs: zbarimg, qrencode, pdftoppm, Pillow.   python3 -m unittest -v"""
import os, subprocess, sys, tempfile, unittest
from PIL import Image, ImageDraw
import check as C

L = '0001101 0011001 0010011 0111101 0100011 0110001 0101111 0111011 0110111 0001011'.split()
P = 'LLLLLL LLGLGG LLGGLG LLGGGL LGLLGG LGGLLG LGGGLL LGLGLG LGLGGL LGGLGL'.split()
inv = lambda s: s.translate(str.maketrans('01', '10'))


def ean13(c, m=4, h=200):
    left = ''.join(L[int(d)] if p == 'L' else inv(L[int(d)])[::-1] for d, p in zip(c[1:7], P[int(c[0])]))
    bars = '101' + left + '01010' + ''.join(inv(L[int(d)]) for d in c[7:]) + '101'
    im = Image.new('L', ((len(bars) + 22) * m, h), 255)
    dr = ImageDraw.Draw(im)
    for i, x in enumerate(bars):
        if x == '1':
            dr.rectangle([(i + 11) * m, 10, (i + 12) * m - 1, h - 10], fill=0)
    return im


def gtin13(p):
    return next(p + str(d) for d in range(10) if C.gtin_ok(p + str(d)))


A, B = gtin13('400123400001'), gtin13('400123400002')
link = lambda g: 'https://example.com/01/' + g.zfill(14)


class Artwork(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)

    def art(self, ean, *qrs, name='a.png'):
        im = Image.new('L', (1500, 700), 235)
        if ean:
            im.paste(ean13(ean), (60, 300))
        for k, q in enumerate(qrs):
            f = self.t.name + '/q.png'
            subprocess.run(['qrencode', '-t', 'PNG32', '-o', f, '-s', '6', '-m', '4', '-l', 'M', q], check=True)
            im.paste(Image.open(f).convert('L'), (620 + 430 * k, 200))
        p = os.path.join(self.t.name, name)
        im.save(p, **({'resolution': 300.0} if name.endswith('pdf') else {}))
        return p

    def t_(self, want, ean, qrs, expected):
        self.assertEqual(C.check(want, self.art(ean, *qrs)), sorted(expected))

    def test_ok(self): self.t_(A, A, [link(A)], [])
    def test_ok_batch_and_date(self): self.t_(A, A, [link(A) + '/10/L1?17=271231'], [])
    def test_ok_company_path(self): self.t_(A, A, ['https://example.com/de/p/01/' + A.zfill(14)], [])
    def test_ok_batch_named_01(self): self.t_(A, A, [link(A) + '/10/01'], [])
    def test_qr_copied(self): self.t_(B, B, [link(A)], ['qr_is_other_article'])
    def test_ean_copied(self): self.t_(B, A, [link(B)], ['ean_is_other_article'])
    def test_both_copied(self): self.t_(B, A, [link(A)], ['ean_is_other_article', 'qr_is_other_article'])
    def test_marketing_link(self): self.t_(A, A, ['https://example.com/promo'], ['no_gtin_key_01'])
    def test_13_digits(self): self.t_(A, A, ['https://example.com/01/' + A], ['gtin_not_14_digits'])
    def test_http(self): self.t_(A, A, [link(A).replace('https', 'http')], ['http_not_https'])
    def test_no_qr(self): self.t_(A, A, [], ['no_readable_qr'])
    def test_no_ean(self): self.t_(A, None, [link(A)], ['no_readable_ean'])
    def test_two_qr(self): self.t_(A, A, [link(A), 'https://example.com/x'], ['different_qr_codes', 'no_gtin_key_01'])
    def test_bracket_text(self): self.t_(A, A, ['(01)' + A.zfill(14)], ['not_a_web_link'])
    def test_repeated_gtin_key(self):
        a, b = A.zfill(14), B.zfill(14)
        for x in ('/01/%s/01/%s' % (a, b), '/01/%s/10/L1/01/%s' % (a, b), '/01/%s/gtin/%s' % (a, b)):
            self.assertEqual(C.parse_link('https://example.com' + x), (None, ['gtin_key_repeated']))
        self.assertEqual(C.parse_link('https://example.com/01/%s/10/01/21/5' % a), (a, []))
    def test_list_not_usable(self):
        with tempfile.TemporaryDirectory() as d:
            with open(d + '/latin.csv', 'wb') as f: f.write(b'sku,gtin,file\n\xff\xfe,1,x.png\n')
            for p in ('/none.csv', '/latin.csv', ''):
                r = subprocess.run([sys.executable, C.__file__, d + p], capture_output=True, text=True)
                self.assertEqual((r.returncode, 'Traceback' in r.stderr), (2, False), p)
    def test_list_with_contradicting_columns(self):
        self.art(B, link(B), name='a.png')
        for text in (f'sku,gtin,gtin,file\n1,{A},{B},a.png\n', f'sku,gtin,file,file\n1,{B},x.png,a.png\n', f'sku,gtin,file\n1,{B},a.png,extra\n', f'sku,gtin,file\n1,{B}\n'):
            p = self.t.name + '/dup.csv'
            with open(p, 'w') as f: f.write(text)
            r = subprocess.run([sys.executable, C.__file__, p], capture_output=True, text=True)
            self.assertEqual((r.returncode, 'Traceback' in r.stderr, r.stdout), (2, False, ''), text)
    def test_old_key(self): self.t_(A, A, ['https://example.com/gtin/' + A.zfill(14)], ['alphabetic_key_removed_from_standard'])

    def test_check_digit(self):
        bad = A[:-1] + str((int(A[-1]) + 1) % 10)
        self.t_(A, A, [link(bad)], ['gtin_check_digit'])
        self.t_(bad, A, [link(A)], ['list_gtin_invalid'])

    def test_pdf(self): self.assertEqual(C.check(A, self.art(A, link(A), name='a.pdf')), [])

    def test_cli(self):
        self.art(A, link(A), name='a.png'); self.art(A, link(A), name='b.png')
        l = self.t.name + '/list.csv'

        def run(rows):
            with open(l, 'w') as f:
                f.write('sku,gtin,file\n' + rows)
            return subprocess.run([sys.executable, C.__file__, l], capture_output=True, text=True)
        self.assertEqual(run(f'1,{A},a.png\n').returncode, 0)
        r = run(f'1,{A},a.png\n2,{B},b.png\n3,{A},a.png\n4,{B},gone.png\n')
        self.assertEqual(r.returncode, 1)
        self.assertIn('3 of 4', r.stderr); self.assertIn('same_gtin_as_1', r.stdout); self.assertIn('file_missing', r.stdout)
        self.assertEqual(run('').returncode, 2)


class Numbers(unittest.TestCase):
    def test_gtin(self):
        for g in ('4006381333931', '036000291452', '96385074'): self.assertTrue(C.gtin_ok(g), g)
        for g in ('4006381333930', '', '123', '4006381333931 ', '٤٠٠٦٣٨١٣٣٣٩٣١'): self.assertFalse(C.gtin_ok(g), g)


if __name__ == '__main__':
    unittest.main()
