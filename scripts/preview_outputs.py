"""Stage and safely publish an offline preview PNG and its matching JSON."""
from contextlib import contextmanager
import errno
import json
import os
from pathlib import Path
import tempfile


class PreviewOutputError(OSError):
    """User-readable publish or validation error."""


def _target(path):
    p = Path(path).expanduser()
    try:
        parent = p.parent.resolve(strict=True)
    except OSError as exc:
        raise PreviewOutputError(f"输出目录不存在或无法访问：{p.parent}") from exc
    if not parent.is_dir() or not p.name:
        raise PreviewOutputError(f"请指定有效的输出文件：{p}")
    return parent / p.name


def _claimed_path(path):
    # lexists also refuses a dangling symlink rather than following it.
    if os.path.lexists(path):
        raise PreviewOutputError(f"不会覆盖已有文件，请换名：{path}")


def _identity(path):
    value = path.lstat()
    return value.st_dev, value.st_ino


@contextmanager
def _stage_for(final, suffix):
    fd, raw = tempfile.mkstemp(prefix=".ld-preview-", suffix=suffix, dir=final.parent)
    os.close(fd)
    temp = Path(raw)
    try:
        yield temp
    finally:
        try:
            temp.unlink()
        except FileNotFoundError:  # Windows atomic rename consumes it.
            pass


def _flush(path):
    with path.open("r+b") as dest:
        os.fsync(dest.fileno())


def _publish_new(stage, final):
    """Publish one verified file without an existence-check/overwrite race."""
    try:
        if os.name == "nt":
            # On Windows rename refuses an existing destination.
            stage.rename(final)
        else:
            # POSIX rename may replace; the hard link instead fails if it exists.
            os.link(stage, final)
    except FileExistsError as exc:
        raise PreviewOutputError(f"另一操作已创建该文件；保留原文件，请换名：{final}") from exc
    except OSError as exc:
        unsupported = {errno.EXDEV, errno.ENOSYS, errno.EPERM}
        unsupported.update(getattr(errno, name, -1) for name in ("ENOTSUP", "EOPNOTSUPP"))
        if os.name != "nt" and exc.errno in unsupported:
            raise PreviewOutputError(f"此目录不支持安全发布，请换到普通本地目录：{final.parent}") from exc
        raise


def _validate_png(path):
    try:
        from PIL import Image
        with Image.open(path) as image:
            if image.format != "PNG" or min(image.size) < 1:
                raise ValueError("预览不是有效 PNG")
            image.verify()
        with Image.open(path) as image:
            image.load()
    except (ImportError, OSError, SyntaxError, ValueError) as exc:
        raise PreviewOutputError("PNG 生成失败或内容不完整，未发布参数与预览") from exc


def publish_preview_pair(spec, json_path, png_path, render_png):
    """Publish a pair only after both candidates validate; preserve existing files.

    The caller renders into a private PNG candidate. The two final names are not
    one atomic filesystem operation: if the second fails, roll back the first
    only when its identity still matches the file we created.
    """
    settings, picture = _target(json_path), _target(png_path)
    if str(settings).casefold() == str(picture).casefold():
        raise PreviewOutputError("参数与预览必须使用两个不同的文件名")
    if picture.suffix.lower() != ".png":
        raise PreviewOutputError("预览文件名必须以 .png 结尾")
    _claimed_path(settings)
    _claimed_path(picture)

    try:
        payload = json.dumps(spec, ensure_ascii=False, indent=1, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise PreviewOutputError("参数不是有效 JSON，未生成预览") from exc

    with _stage_for(settings, ".json") as candidate_json, _stage_for(picture, ".png") as candidate_png:
        candidate_json.write_text(payload + "\n", encoding="utf-8")
        # Verify that the staged file can be read as the intended JSON document.
        read_back = json.loads(candidate_json.read_text(encoding="utf-8"))
        if read_back != json.loads(payload):
            raise PreviewOutputError("参数 JSON 回读不一致，未发布参数与预览")
        try:
            render_png(candidate_png)
        except (OSError, RuntimeError, ValueError) as exc:
            raise PreviewOutputError(f"未能生成 PNG，参数与预览未发布：{exc}") from exc
        _validate_png(candidate_png)
        _flush(candidate_json)
        _flush(candidate_png)

        published = []
        try:
            # Commit the preview first; the JSON is the last visible file and
            # therefore cannot refer to a preview we have not published yet.
            for staged, final in ((candidate_png, picture), (candidate_json, settings)):
                inode = _identity(staged)
                published.append((final, inode))
                _publish_new(staged, final)
        except BaseException as exc:
            rollback_failed = []
            for final, inode in reversed(published):
                try:
                    if _identity(final) == inode:
                        final.unlink()
                except FileNotFoundError:
                    pass
                except OSError:
                    rollback_failed.append(final.name)
            if rollback_failed:
                raise PreviewOutputError(
                    "发布失败且清理不完整；请检查本次新建的文件：" + "、".join(rollback_failed)
                ) from exc
            raise
    return settings, picture
