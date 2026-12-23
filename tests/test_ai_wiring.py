"""v5 AI wiring: every AI feature goes through ai_core (no silent downloads), plus the setup UI hooks."""
import tests._isolation  # Must precede application imports.
import ast
import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch

import ai_runtime
from ai_core import settings
from ai_core import translate as ai_translate
from ai_core.errors import AIUnavailable, ModelMissing
from flask import Flask
from routes_ai import register_ai_routes
from tests import test_lyric_tracks
from tests._ai_support import IsolatedAIMixin

ROOT = Path(__file__).resolve().parents[1]
APP_SOURCES = [p for p in [*ROOT.glob('*.py'), *(ROOT / 'assets').glob('*.py'), *(ROOT / 'ai_core').glob('*.py')]]


def read(relative):
    return (ROOT / relative).read_text(encoding='utf-8')


def absent(test, needle, text, where):
    test.assertFalse(needle in text, f'{needle!r} must not appear in {where}')


def present(test, needle, text, where):
    test.assertTrue(needle in text, f'{needle!r} missing from {where}')


class NoSilentDownloadTests(unittest.TestCase):
    def test_legacy_download_paths_are_gone_from_app_code(self):
        patterns = {'whisper.load_model(': re.compile(r'(?<![\w.])whisper\.load_model\('),
                    'hf_hub_download(': re.compile(r'hf_hub_download\('),
                    'BLIP-large': re.compile(r'blip-image-captioning-large')}
        for source in APP_SOURCES:
            text = source.read_text(encoding='utf-8')
            for name, pattern in patterns.items():
                with self.subTest(file=source.name, pattern=name):
                    self.assertIsNone(pattern.search(text))

    def test_legacy_llama_stack_is_removed(self):
        app = read('app_local.py')
        for name in ('def get_llm', 'def llm_generate', 'def get_whisper', 'llama-3.2-1b', 'llama-3-8b', 'Llama('):
            absent(self, name, app, 'app')
        index = read('templates/index.html')
        absent(self, 'llama-3.2-1b', index, 'index')
        absent(self, 'llama-3-8b', index, 'index')
        absent(self, 'llmModelDownloader', index, 'index')

    def test_captions_use_ai_core_speech_and_translation(self):
        captions = read('captions.py')
        present(self, 'from ai_core import asr', captions, 'captions')
        absent(self, 'get_whisper', captions, 'captions')
        absent(self, 'lyric_translation', captions, 'captions')
        absent(self, 'translation-setup', captions, 'captions')


class HelperAndSubtitleTests(unittest.TestCase):
    def helper_generate(self):
        tree = ast.parse(read('app_local.py'))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'helper_generate')
        namespace = {}
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'app_local.py', 'exec'), namespace)
        return namespace['helper_generate']

    def test_translate_srt_keeps_cue_numbers_and_times_out_of_the_model(self):
        srt = '1\n00:00:00,000 --> 00:00:01,000\nΓεια σου\n\n2\n00:00:01,000 --> 00:00:02,000\nHello\n\n'
        def translate(lines, target, **options):
            self.assertEqual(target, 'English')
            self.assertNotIn('-->', json.dumps(lines))
            return {line['id']: {'text': f'T{line["id"]}', 'note': '', 'route': 'translator'} for line in lines}
        with patch.object(ai_translate, 'translate_lines', side_effect=translate):
            result = ai_runtime.translate_srt(srt, 'English')
        self.assertEqual(result, '1\n00:00:00,000 --> 00:00:01,000\nT0\n\n2\n00:00:01,000 --> 00:00:02,000\nT1\n\n')
        with patch.object(ai_translate, 'translate_lines', return_value={'0': {'text': '00:01 --> 00:02'}, '1': {'text': 'x'}}):
            with self.assertRaises(RuntimeError):
                ai_runtime.translate_srt(srt, 'English')

    def test_segments_to_srt(self):
        stamp = lambda s: f'{s:.1f}'
        text = ai_runtime.segments_to_srt([{'start': 0, 'end': 1, 'text': ' Hi '}, {'text': ' '}, 'bad'], stamp)
        self.assertEqual(text, '1\n0.0 --> 1.0\nHi\n\n')


class CompareLineTests(unittest.TestCase):
    def test_translator_and_helper_side_by_side(self):
        def resolve(role, model=None):
            return {'model': 'translategemma:12b' if role == 'translator' else 'qwen3:14b', 'backend': 'ollama',
                    'prompt_format': 'translategemma' if role == 'translator' else None}
        def chat(role, messages, **options):
            if role == 'translator':
                return {'content': 'Hello you', 'model': 'translategemma:12b'}
            return {'content': json.dumps({'lines': [{'id': '1', 'text': 'Hi there', 'note': ''}]}), 'model': 'qwen3:14b'}
        with patch.object(ai_translate.llm, 'resolve', side_effect=resolve), patch.object(ai_translate.llm, 'chat', side_effect=chat):
            result = ai_translate.compare_line('Γεια σου', 'en')
        self.assertEqual(result['translator']['text'], 'Hello you')
        self.assertEqual(result['helper']['text'], 'Hi there')
        self.assertEqual(result['source_language'], 'el')

    def test_another_version_comes_from_the_model_that_did_not_write_the_line(self):
        asked = []
        answers = {'translator': 'I miss you tonight', 'helper': 'Tonight I long for you'}

        def resolve(role, model=None):
            return {'model': 'big-one' if role == 'translator' else 'qwen3:14b', 'backend': 'ollama', 'prompt_format': None}

        def chat(role, messages, **options):
            asked.append(role)
            return {'content': json.dumps({'lines': [{'id': '1', 'text': answers[role], 'note': ''}]}), 'model': role}
        with patch.object(ai_translate.llm, 'resolve', side_effect=resolve), patch.object(ai_translate.llm, 'chat', side_effect=chat):
            self.assertEqual(ai_translate.another_version('보고 싶어', 'en', answers['translator']), {'text': answers['helper'], 'model': 'qwen3:14b'})
            self.assertEqual(asked, ['helper'])  # only one model is loaded
            self.assertEqual(ai_translate.another_version('보고 싶어 tonight', 'en', answers['helper'])['text'], answers['translator'])
            # After picking the other one, asking again offers the first model's.
            self.assertEqual(ai_translate.another_version('보고 싶어', 'en', 'tonight I long for you.')['model'], 'big-one')
            answers['helper'] = answers['translator']
            self.assertIsNone(ai_translate.another_version('보고 싶어', 'en', answers['translator'])['text'])
        with patch.object(ai_translate.llm, 'resolve', return_value={'model': 'only', 'backend': 'ollama', 'prompt_format': None}):
            self.assertIsNone(ai_translate.second_model())
            with self.assertRaises(AIUnavailable):
                ai_translate.another_version('보고 싶어', 'en', 'x')

    def test_one_side_missing_is_reported_and_both_missing_raises(self):
        def resolve(role, model=None):
            if role == 'translator':
                raise ModelMissing('No translator', setup_hint='translategemma:12b')
            return {'model': 'qwen3:14b', 'backend': 'ollama', 'prompt_format': None}
        answer = {'content': json.dumps({'lines': [{'id': '1', 'text': 'Hi', 'note': ''}]}), 'model': 'qwen3:14b'}
        with patch.object(ai_translate.llm, 'resolve', side_effect=resolve), patch.object(ai_translate.llm, 'chat', return_value=answer):
            result = ai_translate.compare_line('Γεια', 'en')
        self.assertEqual(result['translator'], {'error': 'No translator', 'setup_hint': 'translategemma:12b'})
        with patch.object(ai_translate.llm, 'resolve', side_effect=ModelMissing('Nothing installed', setup_hint='qwen3-4b')):
            with self.assertRaises(AIUnavailable):
                ai_translate.compare_line('Γεια', 'en')


class CaptionsAIWorkflowTests(unittest.TestCase):
    setUp = test_lyric_tracks.TrackWorkflowTests.setUp
    tearDown = test_lyric_tracks.TrackWorkflowTests.tearDown
    wait = test_lyric_tracks.TrackWorkflowTests.wait
    j = test_lyric_tracks.TrackWorkflowTests.j
    karaoke_project = test_lyric_tracks.TrackWorkflowTests.karaoke_project

    def test_translation_models_list_roles_auto_choice_and_setup_item(self):
        models = [{'name': 'qwen3:14b', 'backend': 'ollama', 'item_id': 'qwen3:14b', 'capabilities': ['tools'], 'local': True},
                  {'name': 'custom:7b', 'backend': 'ollama', 'item_id': None, 'capabilities': ['completion', 'vision'], 'local': True}]
        with patch('captions.ai_llm.available_models', return_value=models), \
                patch('captions.ai_llm.resolve', return_value={'model': 'qwen3:14b', 'backend': 'ollama'}), \
                patch('captions.ai_hardware.current_profile', return_value='gpu_high'), \
                patch('captions.ai_hardware.detect', return_value={}):
            data = self.client.get('/api/captions/translation-models').json
        self.assertEqual(data['models'][0]['roles'], ['helper', 'translator'])
        self.assertEqual(data['models'][1]['roles'], ['translator'])
        self.assertEqual(data['auto'], {'available': True, 'model': 'qwen3:14b', 'backend': 'ollama', 'local': True})
        self.assertEqual(data['setup']['item_id'], 'translategemma:12b')

    def test_legacy_setup_route_is_gone_and_legacy_model_maps_to_catalog(self):
        pid, data = self.karaoke_project()
        self.assertEqual(self.client.post(f'/api/captions/{pid}/translation-setup', json={'revision': data['revision']}).status_code, 404)
        data['translation_settings'] = dict(model='qwen3-4b-local')
        data = self.client.put('/api/captions/' + pid, json=data).json
        with patch('captions.ai_translate.translate_lines',
                   side_effect=lambda lines, *a, **k: {l['id']: dict(text='x', note='', route='translator') for l in lines}) as model:
            self.client.post(f'/api/captions/{pid}/translate', json=dict(revision=data['revision'], language='en'))
            proposed = self.wait(pid)
        self.assertEqual(model.call_args.kwargs['model'], 'qwen3-4b')
        self.assertIn('Hello\nworld', model.call_args.kwargs['context'])  # whole song fits
        self.assertEqual(next(iter(proposed['translation_proposal']['lines'].values()))['route'], 'translator')

    def test_translate_ab_returns_both_sides_without_saving(self):
        pid, data = self.karaoke_project()
        cue = data['cues'][1]
        result = {'kind': 'single', 'source_language': 'el', 'translator': {'text': 'A'}, 'helper': {'text': 'B'}}
        with patch('captions.ai_translate.compare_line', return_value=result) as compare:
            response = self.client.post(f'/api/captions/{pid}/translate-ab', json={'cue_id': cue['id'], 'language': 'en'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual((response.json['translator']['text'], response.json['helper']['text']), ('A', 'B'))
        self.assertEqual(compare.call_args.kwargs['before'], data['cues'][0]['text'])
        self.assertEqual(self.client.get('/api/captions/' + pid).json['cues'], data['cues'])
        self.assertEqual(self.client.post(f'/api/captions/{pid}/translate-ab', json={'cue_id': 'nope'}).status_code, 400)
        with patch('captions.ai_translate.compare_line', side_effect=ModelMissing('No local model', setup_hint='qwen3-4b')):
            missing = self.client.post(f'/api/captions/{pid}/translate-ab', json={'cue_id': cue['id']})
        self.assertEqual((missing.status_code, missing.json['setup_hint']), (424, 'qwen3-4b'))

    def test_another_version_route_saves_nothing_and_names_the_model(self):
        pid, data = self.karaoke_project()
        cue = data['cues'][1]
        with patch('captions.ai_translate.another_version', return_value={'text': 'B', 'model': 'qwen3:14b'}) as other:
            response = self.client.post(f'/api/captions/{pid}/another-version', json={'cue_id': cue['id'], 'language': 'en', 'current': 'A'})
        self.assertEqual(response.json, {'text': 'B', 'model': 'Qwen3 14B'})
        self.assertEqual(other.call_args.args, (cue['text'], 'en', 'A'))
        self.assertEqual(self.client.get('/api/captions/' + pid).json['cues'], data['cues'])
        self.assertEqual(self.client.post(f'/api/captions/{pid}/another-version', json={'cue_id': 'nope'}).status_code, 400)
        with patch('captions.ai_translate.second_model', return_value='qwen3:14b'):
            self.assertEqual(self.client.get(f'/api/captions/{pid}/another-version').json, {'model': 'qwen3:14b'})

    def test_missing_speech_model_fails_job_with_setup_hint(self):
        pid, data = self.karaoke_project()
        with patch('captions.asr.align_words', side_effect=ModelMissing('No speech model is installed.', setup_hint='whisper-small')):
            self.client.post(f'/api/captions/{pid}/karaoke', json={'revision': data['revision'], 'language': 'en'})
            failed = self.wait(pid, 'error')
        self.assertIn('No speech model', failed['status'])
        self.assertEqual(failed['setup_hint'], 'whisper-small')
        self.assertEqual(failed['cues'], data['cues'])


class SettingsNoticeTests(IsolatedAIMixin, unittest.TestCase):
    def test_notices_persist(self):
        app = Flask('ai')
        register_ai_routes(app)
        client = app.test_client()
        response = client.post('/api/ai/settings', json={'notices': {'download_copyright': True}})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json['notices']['download_copyright'])
        self.assertTrue(settings.load()['notices']['download_copyright'])
        self.assertEqual(client.post('/api/ai/settings', json={'notices': {'other': True}}).status_code, 400)


class SetupUIStaticTests(unittest.TestCase):
    def test_setup_assets_are_included_on_every_page(self):
        for page in ('templates/index.html', 'templates/captions.html'):
            html = read(page)
            with self.subTest(page=page):
                present(self, '/static/ai_setup.js', html, 'html')
                present(self, '/static/ai_setup.css', html, 'html')

    def test_engine_pack_install_reviews_notice_and_accepts(self):
        script = read('static/ai_setup.js')
        for expected in ('/api/install_ai/notice', 'accept: true', '/api/ai/install', 'accept_license',
                         '/api/ai/notice/', '/api/ai/storage', '/api/ai/remove', '/api/ai/engines',
                         'window.openAISetup', 'window.openAIStorage', 'window.openAIEngines', 'window.ensureNoticeAccepted',
                         'Personal / non-commercial use only'):
            present(self, expected, script, 'script')
        index = read('templates/index.html')
        trigger = index[index.index('function triggerAiInstall'):]
        present(self, 'openAISetup', trigger[:400], 'trigger[:400]')
        absent(self, "fetch('/api/install_ai', { method: 'POST' })", index, 'index')

    def test_sync_tracking_ui_is_hoisted(self):
        index = read('templates/index.html')
        absent(self, "typeof syncTrackingUI === 'function'", index, 'index')
        absent(self, 'Characters (@Airi)', index, 'index')

    def test_shell_assets_and_settings_section(self):
        for page in ('templates/index.html', 'templates/captions.html'):
            html = read(page)
            with self.subTest(page=page):
                present(self, '/static/app_shell.css', html, 'html')
                present(self, '/static/app_shell.js', html, 'html')
        index = read('templates/index.html')
        present(self, 'id="section-settings"', index, 'index')


if __name__ == '__main__':
    unittest.main()
