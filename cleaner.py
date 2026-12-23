import os
import json
import sys
import job_process as subprocess
import shutil
import re
import numpy as np
from PIL import Image, ImageOps
import uuid
import hashlib
import threading
from datetime import datetime
import tempfile
import saved_work
import storage_utils

_registry_lock = threading.Lock()

# Import imageio_ffmpeg for internal ffmpeg exe
try:
    import imageio_ffmpeg
except ImportError:
    imageio_ffmpeg = None

IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.tiff', '.heic', '.heif'}
VIDEO_EXTENSIONS = {'.mp4', '.mov', '.m4v', '.webm', '.avi', '.mkv'}
NUM_PATTERN = re.compile(r'^photo_(\d+)', re.IGNORECASE)

def should_skip_dir(dir_path):
    parts = dir_path.split(os.sep)
    for part in parts:
        if part.startswith('.') or part == 'desktop.ini':
            return True
    return False

def clean_video(file_path, ffmpeg_exe=None, inject_exif=False):
    if not ffmpeg_exe:
        if imageio_ffmpeg:
            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        else:
            ffmpeg_exe = "ffmpeg"
            
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in VIDEO_EXTENSIONS:
        return False, 'Unsupported video format; original preserved.'
    temp_output = file_path + f".tmp_clean_{uuid.uuid4().hex}{ext}"
    cmd = [
        ffmpeg_exe, "-y", "-i", file_path,
        "-vf", "crop=max(2\\,trunc(in_w*0.995/2)*2):max(2\\,trunc(in_h*0.995/2)*2),noise=alls=1.2:allf=t+u",
        "-map", "0:V:0", "-map", "0:a?",  # keep every audio track, not just the default one
        "-map_chapters", "-1",
        "-pix_fmt", "yuv420p", "-map_metadata", "-1"
    ]
    if ext == '.webm':
        cmd.extend(['-c:v', 'libvpx-vp9', '-crf', '17', '-b:v', '0', '-c:a', 'libopus'])
    else:
        try:
            import hwaccel
            enc_args = hwaccel.get_video_encoder_args(codec='h264', quality='high')
            cmd.extend([*enc_args, '-c:a', 'aac'])
        except Exception:
            cmd.extend(['-c:v', 'libx264', '-crf', '17', '-preset', 'fast', '-c:a', 'aac'])
    if ext in {'.mp4', '.mov', '.m4v'}:
        cmd.extend(['-movflags', '+faststart'])
    
    if inject_exif:
        cmd.extend([
            "-metadata", "creation_time=now",
            "-metadata", "make=Apple",
            "-metadata", "model=iPhone 15 Pro",
            "-metadata", "software=iOS 17.5"
        ])
    else:
        cmd.extend(["-map_metadata", "-1"])
        
    cmd.append(temp_output)
    
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')
        if result.returncode == 0 and os.path.exists(temp_output) and os.path.getsize(temp_output) > 0:
            storage_utils.replace_with_retry(temp_output, file_path)
            return True, "Success"
        else:
            err = result.stderr[-200:] if result.stderr else "Unknown FFmpeg error"
            if os.path.exists(temp_output):
                os.remove(temp_output)
            return False, f"FFmpeg failed: {err}"
    except Exception as e:
        if os.path.exists(temp_output):
            try:
                os.remove(temp_output)
            except Exception:
                pass
        return False, str(e)

def get_fake_exif():
    try:
        import piexif
        from datetime import datetime
        zeroth_ifd = {
            piexif.ImageIFD.Make: u"Apple",
            piexif.ImageIFD.Model: u"iPhone 15 Pro",
            piexif.ImageIFD.Software: u"iOS 17.5",
            piexif.ImageIFD.DateTime: datetime.now().strftime("%Y:%m:%d %H:%M:%S")
        }
        exif_ifd = {
            piexif.ExifIFD.LensMake: u"Apple",
            piexif.ExifIFD.LensModel: u"iPhone 15 Pro back camera 24mm f/1.78",
            piexif.ExifIFD.ISOSpeedRatings: 64,
            piexif.ExifIFD.FocalLength: (24, 1),
            piexif.ExifIFD.FNumber: (178, 100)
        }
        return piexif.dump({"0th": zeroth_ifd, "Exif": exif_ifd})
    except ImportError:
        return None

def backup_file(file_path, save_dir):
    # A failed backup must stop the caller before it changes the source.
    stem, extension = os.path.splitext(os.path.basename(file_path))
    backup_path = saved_work.place_copy(file_path, os.path.join(save_dir, saved_work.EXPORTS, saved_work.ORIGINALS),
                                        stem, extension, link=False)
    if os.path.getsize(backup_path) != os.path.getsize(file_path):
        raise OSError('Backup verification failed; original was not processed.')
    return backup_path

def clean_photo(file_path, inject_exif=False):
    ext = os.path.splitext(file_path)[1].lower()
    temp_output = file_path + f'.tmp_{uuid.uuid4().hex}{ext}'
    try:
        with Image.open(file_path) as img:
            # Do not silently flatten animation or multipage images.
            if getattr(img, 'n_frames', 1) > 1:
                return False, 'Animated/multipage images are not supported by the cleaner; original preserved.'
            icc_profile = img.info.get('icc_profile')
            img = ImageOps.exif_transpose(img)
            if img.mode.startswith('I;16'):
                # Pillow clips 16-bit grayscale to white on conversion; scale it instead.
                img = Image.fromarray((np.asarray(img) >> 8).astype(np.uint8))
            if img.mode not in ('RGB', 'RGBA'):
                img = img.convert('RGBA' if img.has_transparency_data else 'RGB')
                
            width, height = img.size
            crop_w = min(max(int(width * 0.005), 2), (width - 1) // 2)
            crop_h = min(max(int(height * 0.005), 2), (height - 1) // 2)
            cropped_img = img.crop((crop_w, crop_h, width - crop_w, height - crop_h))
            
            arr = np.array(cropped_img, dtype=np.float32)
            h, w, c = arr.shape
            noise = np.random.normal(0, 1.2, (h, w))
            
            for i in range(min(c, 3)):
                arr[:, :, i] += noise
                
            clean_arr = np.clip(arr, 0, 255).astype(np.uint8)
            scrambled_img = Image.fromarray(clean_arr)
            
            exif_bytes = get_fake_exif() if inject_exif else None
            save_options = {'icc_profile': icc_profile} if icc_profile else {}
            
            if ext in ('.jpg', '.jpeg'):
                if exif_bytes:
                    scrambled_img.save(temp_output, 'JPEG', quality=98, exif=exif_bytes, **save_options)
                else:
                    scrambled_img.save(temp_output, 'JPEG', quality=98, **save_options)
            elif ext == '.png':
                scrambled_img.save(temp_output, 'PNG', **save_options)
            else:
                scrambled_img.save(temp_output, **save_options)
        storage_utils.replace_with_retry(temp_output, file_path)
        return True, 'Success'
    except Exception as e:
        return False, str(e)
    finally:
        if os.path.exists(temp_output):
            os.remove(temp_output)

def clean_private(file_path):
    """Remove private metadata without re-encoding. Returns (ok, message, AI label kept or None)."""
    from privacy_clean import clean_private_metadata
    try:
        return True, 'Success', clean_private_metadata(file_path)
    except Exception as e:
        return False, str(e), None

def make_sse(status_msg, done=False):
    data = {"status": status_msg}
    if done:
        data["done"] = True
    return "data: " + json.dumps(data) + "\n\n"

def run_batch_cleaner(target_dirs, output_dir, is_upload=False, inject_exif=False, privacy_only=False, on_saved=None, skip_dirs=()):
    """Create a separate output per source; never modify selected originals.

    One file is saved straight into ``output_dir``; several go into a folder named after the date
    and time. ``on_saved`` is called with each new file. ``skip_dirs`` are left out of folder scans.
    """
    from media_safety import contained_path, safe_media_name
    output_dir = os.path.realpath(output_dir)
    os.makedirs(output_dir, exist_ok=True)
    yield make_sse('Starting batch; originals will be preserved.')
    sources = []
    unsupported = []
    seen = set()
    for selected in target_dirs:
        selected = os.path.realpath(selected)
        if not is_upload and contained_path(selected, output_dir):
            yield make_sse('Skipping cleaner output: ' + selected)
            continue
        if os.path.isfile(selected):
            candidates = [selected]
            if os.path.splitext(selected)[1].lower() not in IMAGE_EXTENSIONS | VIDEO_EXTENSIONS:
                unsupported.append(os.path.basename(selected))
        else:
            candidates = []
            for root, dirs, names in os.walk(selected):
                dirs[:] = [d for d in dirs if not d.startswith('.') and d != saved_work.DETAILS
                           and not any(contained_path(os.path.join(root, d), skipped) for skipped in (output_dir, *skip_dirs))]
                candidates.extend(os.path.join(root, name) for name in names)
        for source in candidates:
            key = os.path.normcase(os.path.realpath(source))
            if key in seen or os.path.splitext(source)[1].lower() not in IMAGE_EXTENSIONS | VIDEO_EXTENSIONS:
                continue
            seen.add(key)
            sources.append(source)
    batch_dir = output_dir
    if len(sources) > 1:
        batch_dir = os.path.join(output_dir, datetime.now().strftime('%Y-%m-%d %H.%M.%S'))
    last_output = None
    # Removed when the batch ends, also when it is stopped half-way.
    workspace = tempfile.TemporaryDirectory(prefix='.working-', dir=output_dir, ignore_cleanup_errors=True)
    for name in unsupported:
        yield make_sse(f'[Not cleaned] {name}: this file type is not supported.')
    registry_path = os.path.join(output_dir, '.cleaner_registry.json')
    def read_registry():
        try:
            with open(registry_path, encoding='utf-8') as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    succeeded = failed = skipped = 0
    for index, source in enumerate(sources, 1):
        subprocess.check_cancelled()
        name = safe_media_name(os.path.basename(source))
        stem, ext = os.path.splitext(name)
        working = os.path.join(workspace.name, uuid.uuid4().hex + ext)
        yield make_sse(f'[{index}/{len(sources)}] Processing {name}...')
        try:
            digest = hashlib.sha256()
            with open(source, 'rb') as f:
                for chunk in iter(lambda: f.read(1024 * 1024), b''):
                    digest.update(chunk)
            mode = 'privacy1' if privacy_only else bool(inject_exif)
            key = f'v2:{ext}:{mode}:{digest.hexdigest()}'
            with _registry_lock:
                previous = read_registry().get(key)
            if isinstance(previous, str):
                previous = os.path.join(output_dir, previous)
                if contained_path(previous, output_dir) and os.path.isfile(previous):
                    skipped += 1
                    last_output = last_output or previous
                    yield make_sse('Already processed; existing output: ' + previous)
                    continue
            shutil.copyfile(source, working) if privacy_only else shutil.copy2(source, working)
            if privacy_only:
                ok, message, label = clean_private(working)
                if label:
                    yield make_sse(f'{name}: kept its AI label or Content Credentials link.')
            elif ext in IMAGE_EXTENSIONS:
                ok, message = clean_photo(working, inject_exif)
            else:
                ok, message = clean_video(working, inject_exif=inject_exif)
            if not ok:
                os.remove(working)
                raise RuntimeError(message)
            # Only a finished, cleaned file ever appears in the output folder.
            target = saved_work.move_into(working, batch_dir, stem, ext)
            succeeded += 1
            last_output = target
            if on_saved:
                on_saved(target)
            with _registry_lock:
                registry = read_registry()
                registry[key] = os.path.relpath(target, output_dir)
                temp_registry = registry_path + '.' + uuid.uuid4().hex
                with open(temp_registry, 'w', encoding='utf-8') as f:
                    json.dump(registry, f)
                os.replace(temp_registry, registry_path)
            yield make_sse('Saved: ' + target)
        except Exception as e:
            failed += 1
            yield make_sse(f'[Error] {name}: {e}')
    workspace.cleanup()
    if not sources:
        yield 'data: ' + json.dumps({'error': 'No supported source media found.', 'done': True}) + '\n\n'
    else:
        yield 'data: ' + json.dumps({'status': f'Finished: {succeeded} saved, {skipped} already processed, {failed} failed, {len(unsupported)} not supported. Originals preserved.', 'done': True, 'failed_count': failed, **({'error': f'{failed} item(s) failed. Originals preserved.'} if failed else {}), 'output_path': batch_dir if succeeded > 1 else last_output or output_dir}) + '\n\n'
