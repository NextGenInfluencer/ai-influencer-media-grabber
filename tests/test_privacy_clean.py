import tests._isolation  # Must precede application imports.
import io
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

import imageio_ffmpeg
from PIL import Image, PngImagePlugin

import cleaner
import privacy_clean

SECRET = b'PrivateName'
AI_XMP = (b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><!-- PrivateName --><a>http://cv.iptc.org/newscodes/'
          b'digitalsourcetype/compositeWithTrainedAlgorithmicMedia</a></x:xmpmeta>')


def box(kind, *parts):
    body = b''.join(parts)
    return struct.pack('>I4s', len(body) + 8, kind) + body


class PrivacyCleanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.home = Path(cls.temp.name)
        cls.ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        cls.picture = Image.radial_gradient('L').convert('RGB')

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def clean(self, path):
        label = privacy_clean.clean_private_metadata(str(path))
        self.assertNotIn(SECRET, path.read_bytes())
        return label

    def save(self, name, image=None, **options):
        path = self.home / name
        (image or self.picture).save(path, **options)
        self.assertIn(SECRET, path.read_bytes())
        return path

    def exif(self, orientation=1):
        exif = Image.Exif()
        exif[315] = SECRET.decode()
        exif[274] = orientation
        return exif

    def streams(self, path):
        result = subprocess.run([self.ffmpeg, '-v', 'error', '-i', str(path), '-map', '0:v', '-map', '0:a', '-c', 'copy',
                                 '-f', 'streamhash', '-'], check=True, capture_output=True)
        return result.stdout

    def video(self, name, *options):
        path = self.home / name
        subprocess.run([self.ffmpeg, '-y', '-f', 'lavfi', '-i', 'testsrc2=size=160x120:rate=24', '-f', 'lavfi', '-i', 'sine',
                        '-f', 'lavfi', '-i', 'sine=880', '-map', '0', '-map', '1', '-map', '2', '-t', '1',
                        '-metadata', 'title=PrivateName', *options, str(path)], check=True, capture_output=True)
        return path

    def test_photos_keep_pixels_and_orientation(self):
        for name, options in (('a.jpg', {'quality': 90, 'comment': SECRET}), ('a.png', {}), ('a.webp', {}), ('a.tiff', {})):
            with self.subTest(name):
                path = self.save(name, exif=self.exif(6), **options)
                with Image.open(path) as before:
                    pixels = before.tobytes()
                self.assertIsNone(self.clean(path))
                with Image.open(path) as after:
                    self.assertEqual(after.tobytes(), pixels)
                    self.assertEqual(after.getexif().get(274, 1), 1 if name == 'a.tiff' else 6)

    def test_animations_keep_every_frame(self):
        frames = [Image.new('RGB', (30, 30), color) for color in ('red', 'green', 'blue')]
        path = self.save('a.gif', frames[0], save_all=True, append_images=frames[1:], loop=0, comment=SECRET)
        self.clean(path)
        with Image.open(path) as image:
            self.assertEqual((image.n_frames, image.info.get('loop')), (3, 0))

    def test_ai_label_is_kept(self):
        for name, options in (('ai.jpg', {'xmp': AI_XMP}), ('ai.webp', {'xmp': AI_XMP})):
            with self.subTest(name):
                path = self.save(name, **options)
                self.assertEqual(self.clean(path)[0], 'compositeWithTrainedAlgorithmicMedia')
                with Image.open(path) as image:
                    self.assertIn(b'digitalsourcetype/compositeWithTrainedAlgorithmicMedia', image.info['xmp'])

    def test_generator_prompt_becomes_standard_label(self):
        info = PngImagePlugin.PngInfo()
        info.add_text('parameters', 'PrivateName portrait\nSteps: 20, Sampler: Euler a', zip=True)
        path = self.home / 'prompt.png'
        self.picture.save(path, pnginfo=info)
        self.clean(path)
        with Image.open(path) as image:
            self.assertNotIn('parameters', image.info)
            self.assertIn('trainedAlgorithmicMedia', image.info['XML:com.adobe.xmp'])

    def test_content_credentials_are_kept(self):
        out = io.BytesIO()
        self.picture.save(out, 'JPEG')
        segment = b'\xff\xeb' + struct.pack('>H', 20) + b'JP\0\x01\0\0\0\x01c2pa-manif'
        path = self.home / 'credentials.jpg'
        path.write_bytes(b'\xff\xd8' + segment + b'\xff\xfe\0\x0d' + SECRET + out.getvalue()[2:])
        self.clean(path)
        self.assertIn(segment, path.read_bytes())
        link = b'<x dcterms:provenance="https://example.com/a.c2pa"/>'
        self.assertEqual(privacy_clean.find_ai_label([link]), (None, 'https://example.com/a.c2pa'))

    def test_ordinary_metadata_is_not_labelled_as_ai(self):
        for text in (b'Adobe Photoshop 26.0', b'Sora Tanaka', b'digitalsourcetype/digitalCapture', b'iPhone 15 Pro'):
            self.assertIsNone(privacy_clean.find_ai_label([text]))

    def test_videos_keep_streams(self):
        for name in ('a.mp4', 'a.mov', 'a.mkv', 'a.avi'):
            with self.subTest(name):
                path = self.video(name)
                before = self.streams(path)
                self.assertIsNone(self.clean(path))
                self.assertEqual(self.streams(path), before)

    def test_video_ai_label_is_kept(self):
        for name in ('ai.mp4', 'ai.mkv'):
            with self.subTest(name):
                path = self.video(name, '-metadata', 'comment=Made with Google AI')
                before = self.streams(path)
                self.assertTrue(self.clean(path))
                self.assertIn(b'digitalsourcetype/trainedAlgorithmicMedia', path.read_bytes())
                self.assertEqual(self.streams(path), before)

    def test_hidden_data_track_is_erased(self):
        path = self.video('timecode.mov', '-timecode', '21:22:23:04')
        before = self.streams(path)
        self.assertIn(b'tmcd', path.read_bytes())
        self.clean(path)
        self.assertNotIn(b'tmcd', path.read_bytes())
        self.assertEqual(self.streams(path), before)

    def test_heic_details_are_blanked_in_place(self):
        exif, xmp, picture = b'\0\0\0\0MM\0*PrivateName' + b'x' * 20, AI_XMP + b' ' * 600, b'picture-data'

        def build(offset):
            names = b''.join(box(b'infe', b'\2\0\0\0', struct.pack('>HH', i, 0), kind) for i, kind in (
                (1, b'hvc1\0'), (2, b'Exif\0'), (3, b'mime\0application/rdf+xml\0')))
            places, at = b'', offset
            for item, data in enumerate((picture, exif, xmp), 1):
                places += struct.pack('>HHHII', item, 0, 1, at, len(data))
                at += len(data)
            return box(b'ftyp', b'heic\0\0\0\0mif1') + box(
                b'meta', b'\0' * 4, box(b'hdlr', b'\0' * 8, b'pict', b'\0' * 13),
                box(b'iinf', b'\0' * 4, struct.pack('>H', 3), names),
                box(b'iloc', b'\0' * 4, b'\x44\0', struct.pack('>H', 3), places))
        start = len(build(0)) + 8
        original = build(start) + box(b'mdat', picture, exif, xmp)
        path = self.home / 'a.heic'
        path.write_bytes(original)
        self.assertEqual(self.clean(path)[0], 'compositeWithTrainedAlgorithmicMedia')
        cleaned = path.read_bytes()
        self.assertEqual(len(cleaned), len(original))
        self.assertEqual(cleaned[:start + len(picture)], original[:start + len(picture)])
        self.assertIn(b'digitalsourcetype/compositeWithTrainedAlgorithmicMedia', cleaned)

    def test_batch_keeps_source_and_drops_failed_output(self):
        good = self.save('good.jpg', exif=self.exif())
        bad = self.home / 'bad.jpg'
        bad.write_bytes(good.read_bytes()[:-200])
        output = self.home / 'out'
        before = good.read_bytes()
        log = ''.join(cleaner.run_batch_cleaner([str(good), str(bad)], str(output), privacy_only=True))
        self.assertIn('1 saved, 0 already processed, 1 failed', log)
        self.assertEqual(good.read_bytes(), before)
        results = list(output.rglob('*.jpg'))
        self.assertEqual(len(results), 1)
        self.assertNotIn(SECRET, results[0].read_bytes())


if __name__ == '__main__':
    unittest.main()
