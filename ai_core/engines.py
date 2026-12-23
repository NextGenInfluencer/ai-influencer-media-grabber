"""Background engines: Ollama and the built-in llama.cpp engine.

Engines are started hidden when needed and never installed implicitly: missing
engines raise ``ModelMissing`` with the catalog id that installs them.
"""
import importlib.util
import json
import logging
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

import requests

from . import gpu, paths
from .errors import AIUnavailable, ModelMissing

log = logging.getLogger(__name__)
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0


def _spawn(args, *, cwd=None, env=None):
    return subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, creationflags=_NO_WINDOW)


def _terminate(process):
    if process is None or process.poll() is not None:
        return
    if os.name == 'nt':
        try:
            subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True, timeout=2,
                           creationflags=_NO_WINDOW)
        except (subprocess.SubprocessError, OSError):
            pass
    if process.poll() is None:
        process.kill()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


def _wait_until(check, timeout, interval=0.5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(interval)
    return check()


class OllamaEngine:
    """Local Ollama server. Always 127.0.0.1 so lyrics cannot be routed elsewhere."""

    base_url = 'http://127.0.0.1:11434'

    def __init__(self):
        self._process = None
        self._lock = threading.Lock()
        self.used = set()  # models this app asked for; others belong to other programs

    def executable(self):
        candidates = [shutil.which('ollama')]
        local_app_data = os.environ.get('LOCALAPPDATA')
        if local_app_data:
            candidates.append(str(Path(local_app_data) / 'Programs' / 'Ollama' / 'ollama.exe'))
        candidates.append(str(paths.ENGINES_DIR / 'ollama' / ('ollama.exe' if os.name == 'nt' else 'ollama')))
        for candidate in candidates:
            if candidate and Path(candidate).is_file():
                return Path(candidate)
        return None

    def version(self):
        try:
            response = requests.get(self.base_url + '/api/version', timeout=2, allow_redirects=False)
            if response.status_code == 200:
                return response.json().get('version') or 'unknown'
        except (requests.RequestException, ValueError, AttributeError):
            pass
        return None

    def running(self):
        return self.version() is not None

    def status(self):
        executable = self.executable()
        version = self.version()
        return {'name': 'ollama', 'installed': bool(executable) or version is not None, 'running': version is not None,
                'version': version, 'executable': str(executable) if executable else None,
                'managed': self._process is not None and self._process.poll() is None,
                'base_url': self.base_url, 'setup_hint': None if executable or version else 'engine-ollama'}

    def ensure_running(self, timeout=30):
        if self.running():
            return True
        with self._lock:
            if self.running():
                return True
            executable = self.executable()
            if not executable:
                raise ModelMissing('Ollama is not installed on this PC. Install it from AI Setup to use GPU models.',
                                   setup_hint='engine-ollama')
            env = dict(os.environ, OLLAMA_HOST='127.0.0.1:11434')
            self._process = _spawn([str(executable), 'serve'], env=env)
        if not _wait_until(self.running, timeout):
            raise AIUnavailable('Ollama did not start. Open AI Engines to retry or restart the PC.', setup_hint='engines')
        return True

    def stop(self):
        """Stop only a server this app started; never an Ollama the user runs."""
        with self._lock:
            _terminate(self._process)
            self._process = None

    def tags(self):
        """Locally installed, non-remote model entries.

        Uses the running server; when it is stopped, reads the on-disk manifests so
        the app can still show what is installed without starting anything.
        """
        try:
            response = requests.get(self.base_url + '/api/tags', timeout=3, allow_redirects=False)
            response.raise_for_status()
            entries = response.json().get('models', [])
        except (requests.RequestException, ValueError, AttributeError):
            return self.disk_tags()
        if not isinstance(entries, list):
            return []
        return [entry for entry in entries if isinstance(entry, dict) and isinstance(entry.get('name'), str)
                and entry['name'] and not entry.get('remote_host') and not entry.get('remote_model')]

    def models_dir(self):
        configured = os.environ.get('OLLAMA_MODELS')
        return Path(configured) if configured else paths.HOME_DIR / '.ollama' / 'models'

    def disk_tags(self):
        library = self.models_dir() / 'manifests' / 'registry.ollama.ai' / 'library'
        if not library.is_dir():
            return []
        entries = []
        for manifest in library.glob('*/*'):
            if not manifest.is_file():
                continue
            try:
                layers = json.loads(manifest.read_text(encoding='utf-8')).get('layers', [])
                size = sum(int(layer.get('size', 0)) for layer in layers if isinstance(layer, dict))
            except (OSError, ValueError, TypeError, AttributeError):
                continue
            entries.append({'name': f'{manifest.parent.name}:{manifest.name}', 'size': size, 'source': 'disk'})
        return entries

    def show(self, model):
        try:
            response = requests.post(self.base_url + '/api/show', json={'model': model}, timeout=(3, 10), allow_redirects=False)
            response.raise_for_status()
            data = response.json()
        except (requests.RequestException, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def loaded_models(self, timeout=3):
        try:
            response = requests.get(self.base_url + '/api/ps', timeout=timeout, allow_redirects=False)
            response.raise_for_status()
            entries = response.json().get('models', [])
        except (requests.RequestException, ValueError, AttributeError):
            return []
        return [entry.get('name') or entry.get('model') for entry in entries if isinstance(entry, dict)
                and (entry.get('name') or entry.get('model'))]

    def unload(self, model, timeout=(3, 30)):
        requests.post(self.base_url + '/api/generate', json={'model': model, 'keep_alive': 0},
                      timeout=timeout, allow_redirects=False)

    def unload_used(self, timeout=2):
        """On exit: free the models this app loaded. Ollama and other programs' models are left alone."""
        used = {tag if ':' in tag else f'{tag}:latest' for tag in self.used}
        for model in self.loaded_models(timeout) if used else []:
            if model in used:
                try:
                    self.unload(model, timeout)
                except requests.RequestException as exc:
                    log.warning('Could not unload Ollama model %s: %s', model, exc)

    def unload_all(self):
        for model in self.loaded_models():
            try:
                self.unload(model)
            except requests.RequestException as exc:
                log.warning('Could not unload Ollama model %s: %s', model, exc)


class BuiltinEngine:
    """llama.cpp CPU wheel from the AI pack; models are GGUF files from the catalog."""

    def available(self):
        return importlib.util.find_spec('llama_cpp') is not None

    def status(self):
        available = self.available()
        return {'name': 'builtin', 'installed': available, 'running': available,
                'setup_hint': None if available else 'ai_pack'}


class RetiredCreativeEngine:
    """ComfyUI install left by versions before 6.0. Never started; kept so it can be found and removed."""

    def install_dir(self):
        return paths.ENGINES_DIR / 'comfyui'

    def root(self):
        for candidate in (self.install_dir() / 'ComfyUI_windows_portable' / 'ComfyUI', self.install_dir() / 'ComfyUI'):
            if (candidate / 'main.py').is_file():
                return candidate
        return None

    def installed(self):
        return self.root() is not None


ollama = OllamaEngine()
builtin = BuiltinEngine()
comfy = RetiredCreativeEngine()
ENGINES = {'ollama': ollama, 'builtin': builtin}


def _evict_ollama():
    if ollama.running():
        ollama.unload_all()


gpu.register_evictor('ollama', _evict_ollama)


def status():
    return {name: engine.status() for name, engine in ENGINES.items()}
