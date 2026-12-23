"""Speech, vocal isolation and ONNX provider choice (all mocked; no weights, no network)."""
import tests._isolation  # noqa: F401  (must precede application imports)
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np

import job_process
from ai_core import asr, catalog, engines, hardware, models, onnx_runtime, settings
from ai_core.errors import AIUnavailable, ModelMissing
from tests._ai_support import HIGH_INFO, IsolatedAIMixin


def fake_ort(providers, preload=True):
    module = types.ModuleType('onnxruntime')
    module.get_available_providers = lambda: providers
    if preload:
        module.preload_dlls = MagicMock()
    return module


class ProviderTests(IsolatedAIMixin, unittest.TestCase):
    def test_provider_selection_cuda_directml_cpu(self):
        cuda = fake_ort(['CUDAExecutionProvider', 'CPUExecutionProvider'])
        fake_torch = types.ModuleType('torch')
        with patch.dict(sys.modules, {'onnxruntime': cuda, 'torch': fake_torch}):
            self.assertEqual(onnx_runtime.select_providers(), ['CUDAExecutionProvider', 'CPUExecutionProvider'])
        cuda.preload_dlls.assert_called_once()
        failing = fake_ort(['CUDAExecutionProvider'])
        failing.preload_dlls.side_effect = OSError('missing cudnn')
        with patch.dict(sys.modules, {'onnxruntime': failing, 'torch': fake_torch}):
            self.assertEqual(onnx_runtime.select_providers()[0], 'CUDAExecutionProvider')
        with patch.dict(sys.modules, {'onnxruntime': fake_ort(['DmlExecutionProvider', 'CPUExecutionProvider'], preload=False)}):
            self.assertEqual(onnx_runtime.select_providers(), ['DmlExecutionProvider', 'CPUExecutionProvider'])
        with patch.dict(sys.modules, {'onnxruntime': fake_ort(['AzureExecutionProvider', 'CPUExecutionProvider'], preload=False)}):
            self.assertEqual(onnx_runtime.select_providers(), ['CPUExecutionProvider'])
        with patch.dict(sys.modules, {'onnxruntime': None}):
            with self.assertRaises(AIUnavailable):
                onnx_runtime.select_providers()
        # When local nvidia runtime wheels are present, preload_dlls() is called directly.
        nv_root = self.root / 'site-packages' / 'nvidia'
        nv_bin = nv_root / 'cu13' / 'bin' / 'x86_64'
        nv_bin.mkdir(parents=True)
        (nv_bin / 'cublasLt64_13.dll').write_bytes(b'dll')
        nv_spec = types.SimpleNamespace(submodule_search_locations=[str(nv_root)])
        cuda13_local = fake_ort(['CUDAExecutionProvider', 'CPUExecutionProvider'])
        cuda13_local.cuda_version = '13.0'
        with patch('importlib.util.find_spec', return_value=nv_spec), \
                patch.dict(sys.modules, {'onnxruntime': cuda13_local}):
            self.assertEqual(onnx_runtime.select_providers(), ['CUDAExecutionProvider', 'CPUExecutionProvider'])
        cuda13_local.preload_dlls.assert_called_once_with()

    def _images(self):
        import cv2
        source = self.root / 'source.png'
        target = self.root / 'target.png'
        cv2.imwrite(str(source), np.full((40, 40, 3), 100, np.uint8))
        cv2.imwrite(str(target), np.full((40, 40, 3), 50, np.uint8))
        return source, target

    def _video(self, frames=12, size=(64, 48)):
        import imageio_ffmpeg
        path = self.root / 'clip.mp4'
        writer = imageio_ffmpeg.write_frames(str(path), size, fps=12, codec='libx264', pix_fmt_in='bgr24',
                                             macro_block_size=1)
        writer.send(None)
        for index in range(frames):
            writer.send(np.full((size[1], size[0], 3), 20 + index, np.uint8).tobytes())
        writer.close()
        return path

class SpeechTests(IsolatedAIMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        for target, attribute, value in ((hardware, 'detect', MagicMock(return_value=HIGH_INFO)),
                                         (engines.ollama, 'tags', MagicMock(return_value=[]))):
            patcher = patch.object(target, attribute, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(asr.release)

    def test_model_choice_and_missing_hint(self):
        with self.assertRaises(ModelMissing) as raised:
            asr.whisper_model_name()
        self.assertEqual(raised.exception.setup_hint, 'whisper-large-v3-turbo')
        with patch.object(models, 'installed', side_effect=lambda i: i == 'whisper-base'):
            self.assertEqual(asr.whisper_model_name(), 'base')
        settings.update(lambda d: d['roles'].__setitem__('speech', 'small'))
        with self.assertRaises(ModelMissing) as raised:
            asr.whisper_model_name()
        self.assertEqual(raised.exception.setup_hint, 'whisper-small')
        settings.update(lambda d: d['roles'].__setitem__('speech', 'nonsense'))
        with self.assertRaises(ModelMissing):
            asr.whisper_model_name()

    def test_speech_model_is_light_on_laptops_and_large_on_strong_graphics_cards(self):
        def chosen(profile, *installed):
            with patch.object(asr.hardware, 'current_profile', return_value=profile), \
                 patch.object(asr.hardware, 'detect', return_value=dict(HIGH_INFO)), \
                 patch.object(asr.models, 'installed', side_effect=lambda item: item in installed):
                return asr.speech_item()['id']
        everything = ('whisper-base', 'whisper-small', 'whisper-large-v3-turbo', 'whisper-large-v3')
        self.assertEqual(chosen('laptop', *everything), 'whisper-small')
        self.assertEqual(chosen('gpu_mid', *everything), 'whisper-large-v3-turbo')
        self.assertEqual(chosen('gpu_high', *everything), 'whisper-large-v3-turbo')
        self.assertEqual(chosen('gpu_ultra', *everything), 'whisper-large-v3')
        # Without the recommended one, a laptop takes the lighter of what is there.
        self.assertEqual(chosen('laptop', 'whisper-large-v3', 'whisper-large-v3-turbo'), 'whisper-large-v3-turbo')
        self.assertEqual(chosen('essentials', *everything), 'whisper-small')

    def test_loads_from_local_download_root_only(self):
        local = self.root / 'models' / 'whisper' / 'large-v3-turbo.pt'
        fake_model = MagicMock()
        stable = types.ModuleType('stable_whisper')
        stable.load_model = MagicMock(return_value=fake_model)
        with patch.object(models, 'installed', side_effect=lambda i: i == 'whisper-large-v3-turbo'), \
                patch.object(models, 'ensure', return_value=local), patch.dict(sys.modules, {'stable_whisper': stable}), \
                patch.object(asr, '_device', return_value='cpu'):
            self.assertIs(asr.get_model(), fake_model)
            self.assertIs(asr.get_model(), fake_model)
        stable.load_model.assert_called_once_with('large-v3-turbo', device='cpu', download_root=str(local.parent))

    def heard(self, *windows, levels=None):
        """Language chosen when each 30 s of a recording sounds like the given {code: probability}."""
        size = asr.WINDOW_SECONDS * asr.SAMPLE_RATE
        samples = np.concatenate([np.full(size, level, dtype=np.float32) for level in levels or [0.5] * len(windows)])
        with patch.object(asr, '_language_probabilities', side_effect=windows):
            return asr.detect_main_language(samples)

    def test_main_language_comes_from_the_whole_song(self):
        greek, english = {'el': 0.99, 'en': 0.01}, {'en': 0.95, 'el': 0.02}
        self.assertEqual(self.heard({'en': 0.55, 'ru': 0.12}, greek, greek, greek), 'el')  # instrumental intro
        # Real numbers from a song that is half Greek, half English.
        self.assertEqual(self.heard({'el': .47, 'en': .43}, {'en': .56, 'el': .4}, {'en': .45, 'el': .42},
                                    {'el': .49, 'en': .46}, {'en': .86, 'el': .11}, {'en': .55, 'el': .39}), 'el')
        self.assertEqual(self.heard(english, {'ja': 0.6, 'en': 0.2}, english, english), 'en')  # one misheard part
        self.assertEqual(self.heard(greek), 'el')
        self.assertIsNone(self.heard({'en': 0.2, 'fr': 0.15}))
        self.assertEqual(self.heard(english, levels=[0.0, 0.5]), 'en')  # silence is not asked about

    def test_transcribe_detects_the_language_only_on_auto(self):
        model = MagicMock()
        model.transcribe.return_value.to_dict.return_value = {'segments': [], 'text': ''}
        with patch.object(asr, 'get_model', return_value=model), patch.object(asr, '_load_audio', side_effect=lambda audio: audio), \
                patch.object(asr, 'detect_main_language', return_value='el') as detect:
            asr.transcribe('a.wav')
            self.assertEqual(model.transcribe.call_args.kwargs['language'], 'el')
            asr.transcribe('a.wav', language='en')
            self.assertEqual(model.transcribe.call_args.kwargs['language'], 'en')
        detect.assert_called_once()

    def test_release_frees_a_model_that_refers_to_itself(self):
        import weakref

        class Model:
            pass

        model = Model()
        model.itself = model
        alive = weakref.ref(model)
        asr._state.update(name='x', model=model, device='cpu')
        del model
        asr.release()
        self.assertIsNone(alive())

    def test_only_invented_subtitle_credits_are_dropped(self):
        for text in ('Υπότιτλοι AUTHORWAVE', ' Subtitles by the Amara.org community. '):
            self.assertTrue(asr._is_invented_credit(text), text)
        for text in ('Μέσα στο σκοτάδι ψάχνω τη φωνή σου', 'Subtitles by my heart', ''):
            self.assertFalse(asr._is_invented_credit(text), text)

    def test_transcribe_uses_vad_only_when_cached_and_never_conditions(self):
        model = MagicMock()
        model.transcribe.return_value.to_dict.return_value = {'segments': [], 'text': ''}
        asr._state.update(name='base', model=model, device='cpu')
        with patch.object(asr, 'get_model', return_value=model), patch.object(asr, '_silero_cached', return_value=False):
            result = asr.transcribe('a.wav', language='el')
        kwargs = model.transcribe.call_args.kwargs
        self.assertFalse(kwargs['vad'])
        self.assertFalse(kwargs['condition_on_previous_text'])
        self.assertIn('vad_note', result['meta'])
        with patch.object(asr, 'get_model', return_value=model), patch.object(asr, '_silero_cached', return_value=True), \
                patch.object(asr, 'detect_main_language', return_value='en'):
            result = asr.transcribe('a.wav')
        self.assertTrue(model.transcribe.call_args.kwargs['vad'])
        self.assertNotIn('vad_note', result['meta'])
        with self.assertRaisesRegex(RuntimeError, 'Cancelled'):
            with job_process.cancellation_scope(lambda: True):
                asr._progress(1, 2)

    def test_load_audio_decodes_existing_file_via_imageio_ffmpeg(self):
        import wave
        wav_path = self.root / 'sample.wav'
        with wave.open(str(wav_path), 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes((np.ones(1600, dtype=np.int16) * 8192).tobytes())
        samples = asr._load_audio(str(wav_path))
        self.assertIsInstance(samples, np.ndarray)
        self.assertEqual(samples.dtype, np.float32)
        self.assertEqual(samples.shape, (1600,))
        self.assertAlmostEqual(float(samples[0]), 0.25, places=2)
        with patch.object(job_process, 'run', return_value=types.SimpleNamespace(returncode=1, stdout=b'', stderr=b'err')):
            with self.assertRaisesRegex(AIUnavailable, 'Could not decode audio'):
                asr._load_audio(wav_path)

    def test_most_voiced_window_and_candidate_language(self):
        samples = np.zeros(16000 * 90, dtype=np.float32)
        samples[16000 * 50:16000 * 80] = 0.5
        self.assertEqual(asr.most_voiced_window(samples), 16000 * 50)
        self.assertEqual(asr.most_voiced_window(np.zeros(100)), 0)
        model = MagicMock()
        model.dims.n_mels = 80
        model.detect_language.return_value = (None, {'en': 0.6, 'el': 0.3, 'ko': 0.1})
        whisper = types.ModuleType('whisper')
        whisper.log_mel_spectrogram = MagicMock()
        whisper.pad_or_trim = MagicMock(side_effect=lambda clip: clip)
        with patch.object(asr, 'get_model', return_value=model), patch.dict(sys.modules, {'whisper': whisper}):
            self.assertEqual(asr.detect_language(samples), 'en')
            self.assertEqual(asr.detect_language(samples, candidates=['el', 'ko']), 'el')
            with self.assertRaises(AIUnavailable):
                asr.detect_language(samples, candidates=['zz'])
        clip = whisper.pad_or_trim.call_args.args[0]
        self.assertEqual(len(clip), 16000 * 30)
        self.assertGreater(float(clip.mean()), 0.4)

    def test_alignment_wrappers(self):
        model = MagicMock()
        alignment = types.ModuleType('stable_whisper.alignment')
        alignment.align = MagicMock(return_value=MagicMock(to_dict=lambda: {'segments': [1]}))
        alignment.align_words = MagicMock(return_value=MagicMock(to_dict=lambda: {'segments': [2]}))
        stable = types.ModuleType('stable_whisper')
        stable.alignment = alignment
        with patch.object(asr, 'get_model', return_value=model), \
                patch.dict(sys.modules, {'stable_whisper': stable, 'stable_whisper.alignment': alignment}):
            self.assertEqual(asr.align('a.wav', 'text', 'el'), {'segments': [1]})
            self.assertEqual(asr.align_words(np.zeros(32000), 'text', 'el'), {'segments': [2]})
            self.assertEqual(alignment.align_words.call_args.args[2][0]['end'], 2.0)
            alignment.align.return_value = None
            with self.assertRaises(AIUnavailable):
                asr.align('a.wav', 'text', 'el')

    def test_vocal_isolation_requires_pack_and_model(self):
        with patch.object(asr.importlib.util, 'find_spec', return_value=None):
            with self.assertRaises(AIUnavailable) as raised:
                asr.isolate_vocals('song.wav')
        self.assertEqual(raised.exception.setup_hint, 'ai_pack')
        with patch.object(asr.importlib.util, 'find_spec', return_value=object()):
            with self.assertRaises(ModelMissing) as raised:
                asr.isolate_vocals('song.wav')
        self.assertEqual(raised.exception.setup_hint, 'uvr-kim-vocal-2')

    def test_vocal_isolation_runs_separator(self):
        model_path = self.root / 'models' / 'separator' / 'Kim_Vocal_2.onnx'
        separator_cls = MagicMock()

        def separate(path):
            out_dir = Path(separator_cls.call_args.kwargs['output_dir'])
            (out_dir / 'song_(Vocals).wav').write_bytes(b'v')
            return ['song_(Vocals).wav']
        separator_cls.return_value.separate.side_effect = separate
        module = types.ModuleType('audio_separator.separator')
        module.Separator = separator_cls
        with patch.object(asr.importlib.util, 'find_spec', return_value=object()), \
                patch.object(models, 'ensure', return_value=model_path), \
                patch.dict(sys.modules, {'audio_separator': types.ModuleType('audio_separator'), 'audio_separator.separator': module}):
            result = asr.isolate_vocals('song.wav')
        self.assertEqual(result.read_bytes(), b'v')
        separator_cls.return_value.load_model.assert_called_once_with(model_filename='Kim_Vocal_2.onnx')
        self.assertTrue((model_path.parent / 'download_checks.json').is_file())
        mdx_meta = json.loads((model_path.parent / 'mdx_model_data.json').read_text(encoding='utf-8'))
        self.assertIn(asr._KIM_VOCAL_2_MD5, mdx_meta)
        self.assertEqual(mdx_meta[asr._KIM_VOCAL_2_MD5]['primary_stem'], 'Vocals')
        bundles = catalog.section('bundles')
        self.assertIn('uvr-kim-vocal-2', bundles['gpu_high'])
        self.assertIn('uvr-kim-vocal-2', bundles['gpu_ultra'])


if __name__ == '__main__':
    unittest.main()
