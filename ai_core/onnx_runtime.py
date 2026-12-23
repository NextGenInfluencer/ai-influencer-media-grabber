"""Execution provider choice for the ONNX models (vocal isolation)."""
import importlib.util
import logging
from pathlib import Path

from .errors import AIUnavailable

log = logging.getLogger(__name__)


def _has_local_cuda_dll(ort, target_dll):
    ort_file = getattr(ort, '__file__', None)
    if ort_file:
        try:
            site_pkgs = Path(ort_file).resolve().parents[1]
            if (site_pkgs / 'torch' / 'lib' / target_dll).is_file():
                return True
            nvidia_dir = site_pkgs / 'nvidia'
            if nvidia_dir.is_dir() and any(nvidia_dir.glob(f'**/{target_dll}')):
                return True
        except IndexError:
            pass
    for pkg in ('nvidia', 'torch'):
        try:
            spec = importlib.util.find_spec(pkg)
        except (ImportError, ValueError):
            spec = None
        if not spec:
            continue
        locations = list(getattr(spec, 'submodule_search_locations', None) or [])
        if getattr(spec, 'origin', None):
            locations.append(str(Path(spec.origin).parent))
        for loc in locations:
            root = Path(loc)
            if (root / 'lib' / target_dll).is_file() or (root.is_dir() and any(root.glob(f'**/{target_dll}'))):
                return True
    return False


def select_providers():
    """CUDA (after preloading runtime DLLs) → DirectML → CPU, based on the installed onnxruntime build."""
    try:
        import onnxruntime as ort
    except ImportError as exc:
        raise AIUnavailable('This needs the AI pack (onnxruntime). Install it from AI Setup.', setup_hint='ai_pack') from exc
    available = set(ort.get_available_providers())
    if 'CUDAExecutionProvider' in available:
        major = str(getattr(ort, 'cuda_version', '') or '').split('.', 1)[0]
        if not (major.isdigit() and _has_local_cuda_dll(ort, f'cublasLt64_{major}.dll')):
            try:
                import torch  # noqa: F401  (loads the CUDA/cuDNN DLLs onnxruntime-gpu links against)
            except ImportError:
                pass
        if hasattr(ort, 'preload_dlls'):
            try:
                ort.preload_dlls()
            except Exception as exc:  # missing optional DLLs must not block CPU fallback
                log.warning('onnxruntime.preload_dlls failed: %s', exc)
        return ['CUDAExecutionProvider', 'CPUExecutionProvider']
    if 'DmlExecutionProvider' in available:
        return ['DmlExecutionProvider', 'CPUExecutionProvider']
    return ['CPUExecutionProvider']
