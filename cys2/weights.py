"""Restore the original single cys2 weight from a file or GitHub Release parts."""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
SPEC = json.loads((PACKAGE / "manifest.json").read_bytes())
DEFAULT = PACKAGE.parent / "weights" / "model.safetensors"
REPO = "beijixiong258/zhilinganquanpinggu"
TAG = "cys2"
BLOCK = 4 * 1024 ** 2


class UserError(Exception):
    """A message that is safe to display on the local page."""


def check_assets():
    folder = PACKAGE / "model"
    entries = list(folder.iterdir())
    if {p.name for p in entries} != set(SPEC["files"]):
        raise UserError("模型配置目录有缺失或多余的文件，请重新解压程序。")
    for p in entries:
        if p.is_symlink() or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != SPEC["files"][p.name]:
            raise UserError("分词器或模型配置已变化，请使用仓库中的原文件。")


def local_path(value):
    value = value.strip().strip('"')
    if not value or value.startswith(("\\\\", "//")) or "\0" in value:
        raise UserError("请在本机选择 cys2 权重文件。")
    path = Path(value).expanduser()
    if path.is_symlink() or not path.is_file():
        raise UserError("找不到这个本地文件，请重新选择。")
    return path.resolve(strict=True)


def _copy(stream, out, digest, count, progress, label):
    last = -1
    while data := stream.read(BLOCK):
        count += len(data)
        if count > SPEC["size"]:
            raise UserError("文件过大，请确认选择的是 cys2 权重。")
        digest.update(data)
        if out is not None:
            out.write(data)
        percent = count * 100 // SPEC["size"]
        if percent != last:
            progress(f"{label} {percent}%")
            last = percent
    return count


def _check(total, digest):
    if total != SPEC["size"] or digest.hexdigest() != SPEC["sha256"]:
        raise UserError("权重校验未通过，请使用本项目 Release 中的完整 cys2 权重。")


def _verify(path, progress):
    if path.suffix.lower() != ".safetensors" or path.stat().st_size != SPEC["size"]:
        raise UserError("请选择完整的 cys2 .safetensors 文件，或下载齐所有分卷后选择第一卷。")
    digest = hashlib.sha256()
    with path.open("rb") as f:
        total = _copy(f, None, digest, 0, progress, "正在校验权重")
    _check(total, digest)
    return path


def _fetch(name, out, digest, count, progress):
    if not shutil.which("gh"):
        raise UserError("自动下载需要 GitHub CLI。也可以在 Release 页面下载所有分卷，再选择第一卷。")
    args = ["gh", "release", "download", TAG, "-R", REPO, "-p", name, "-O", "-"]
    env = dict(os.environ, GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1")
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          stdin=subprocess.DEVNULL, env=env) as proc:
        try:
            count = _copy(proc.stdout, out, digest, count, progress, "正在下载权重")
            if proc.wait() != 0:
                raise UserError("下载失败。请确认 gh 已登录且能访问私仓，或手动下载全部分卷。")
        finally:
            if proc.poll() is None:
                proc.terminate()
    return count


def restore(selection, progress):
    """Return one verified local path. Never fetch a base model or accept adapters."""
    check_assets()
    if selection == "github":
        source = None
    else:
        source = local_path(selection)
        if source.suffix.lower() == ".safetensors":
            return _verify(source, progress)

    names = [p["name"] for p in SPEC["parts"]]
    if source and source.name not in names:
        raise UserError("请选择 model.safetensors 或原始文件名的 cys2 分卷。")
    if DEFAULT.exists():
        return _verify(local_path(str(DEFAULT)), progress)
    if source:
        for part in SPEC["parts"]:
            item = source.with_name(part["name"])
            if not item.is_file() or item.is_symlink() or item.stat().st_size != part["size"]:
                raise UserError(f"请把所有分卷放在同一目录。缺少或不完整的文件为 {item.name}。")
    DEFAULT.parent.mkdir(exist_ok=True)
    if shutil.disk_usage(DEFAULT.parent).free < SPEC["size"]:
        raise UserError("程序所在磁盘需要至少 4.69 GiB 的可用空间。")
    digest = hashlib.sha256()
    count = 0
    with tempfile.TemporaryDirectory(dir=DEFAULT.parent) as scratch:
        temp = Path(scratch) / "assembled.tmp"
        with temp.open("xb") as out:
            for part in SPEC["parts"]:
                before = count
                if source:
                    with source.with_name(part["name"]).open("rb") as f:
                        count = _copy(f, out, digest, count, progress, "正在合并权重")
                else:
                    count = _fetch(part["name"], out, digest, count, progress)
                if count - before != part["size"]:
                    raise UserError(f"分卷 {part['name']} 长度不符，请重新下载该文件。")
        _check(count, digest)
        if DEFAULT.exists():
            raise UserError("目标权重已经存在，请选择已有的 model.safetensors。")
        temp.rename(DEFAULT)
    return DEFAULT
