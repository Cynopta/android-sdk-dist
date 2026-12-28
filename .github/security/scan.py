"""Check Git history and tracked files, or the exact inputs to publication.

Exit 0 for clean, 1 for findings and 2 for an incomplete check. Never execute
archive members or use member names as paths. Requires Python 3, curl and Git.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tarfile
import tempfile
import zipfile

VERSION = '8.30.1'
DIGEST = {
    'linux_x64': '551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb',
    'darwin_arm64': 'b40ab0ae55c505963e365f271a8d3846efbc170aa17f2607f13df610a9aeb6a5',
    'darwin_x64': 'dfe101a4db2255fc85120ac7f3d25e4342c3c20cf749f2c20a18081af1952709',
}
RULES = r"""
[extend]
useDefault = true

[[rules]]
id = "sdk-api-key"
regex = 'cyk_[A-Za-z0-9_-]{32,}'

[[rules]]
id = "sdk-license"
regex = '(?i)"license"\s*:\s*"[A-Za-z0-9_.-]{60,}"'

[[rules]]
id = "sdk-config-file"
path = '(?i)(^|/)cynopta\.json$'
"""


def install(tmp):
    arch = {'x86_64': 'x64', 'aarch64': 'arm64'}.get(platform.machine(), platform.machine())
    target = platform.system().lower() + '_' + arch
    expected = DIGEST[target]
    name = f'gitleaks_{VERSION}_{target}.tar.gz'
    package = tmp / name
    cached = os.environ.get('GITLEAKS_ARCHIVE')
    if cached:
        package = Path(cached)
    else:
        subprocess.run(['curl', '--proto', '=https', '--proto-redir', '=https', '-fsSL',
                        '--retry', '3', '--max-time', '120', '-o', str(package),
                        f'https://github.com/gitleaks/gitleaks/releases/download/v{VERSION}/{name}'],
                       check=True)
    if hashlib.sha256(package.read_bytes()).hexdigest() != expected:
        raise ValueError('Gitleaks checksum mismatch')
    binary = tmp / 'gitleaks'
    with tarfile.open(package) as tar:
        binary.write_bytes(tar.extractfile('gitleaks').read())
    binary.chmod(0o700)
    return binary


def scan(tmp, binary, mode, *args, names=None):
    report = tmp / 'report.json'
    report.unlink(missing_ok=True)
    status = subprocess.run([binary, mode, '--config', tmp / 'rules.toml',
                             '--gitleaks-ignore-path', tmp / 'empty', '--ignore-gitleaks-allow',
                             '--redact=100', '--no-banner', '--report-path', report,
                             '--exit-code', '42', *args]).returncode
    if status == 42:
        for finding in json.loads(report.read_text()):
            path = finding['File']
            if names:
                path = names[Path(path).name]
            print('Blocked by', finding['RuleID'], 'at', ascii(path), finding['StartLine'])
        raise SystemExit(1)
    if status or json.loads(report.read_text()):
        raise RuntimeError('incomplete Gitleaks scan')


class Corpus:
    """Limit decompression and scan printable strings even in native binaries."""
    def __init__(self, root):
        self.root = root
        root.mkdir()
        self.remaining = 512 * 1024 * 1024
        self.count = 0
        self.names = {}

    def add(self, name, data, depth=0):
        self.remaining -= len(data)
        self.count += 1
        if self.remaining < 0 or self.count > 25000 or depth > 6:
            raise ValueError('archive limit exceeded')
        if Path(name).name.lower() == 'cynopta.json':
            sys.exit('Blocked SDK license file')
        if data.startswith(b'version https://git-lfs.github.com/spec/'):
            raise ValueError('unresolved LFS object')
        if name.lower().endswith(('.jar', '.aar', '.zip')) or data.startswith(b'PK\x03\x04'):
            with zipfile.ZipFile(io.BytesIO(data)) as package:
                if not package.infolist():
                    raise ValueError('empty archive')
                for item in package.infolist():
                    if not item.is_dir():
                        if item.file_size > self.remaining:
                            raise ValueError('archive too large')
                        self.add(name + '/' + item.filename, package.read(item), depth + 1)
            return
        if b'\0' in data:
            ascii_text = re.findall(rb'[ -~]{4,}', data)
            wide = re.findall(rb'(?:[ -~]\x00){5,}', data)
            data = b'\n'.join(ascii_text + [s.replace(b'\0', b'') for s in wide])
        filename = f'{self.count}.txt'
        self.names[filename] = name
        (self.root / filename).write_bytes(data)


def main(tmp, mode, *paths):
    (tmp / 'rules.toml').write_text(RULES)
    (tmp / 'empty').touch()
    binary = install(tmp)
    if mode == 'history':
        if subprocess.check_output(['git', 'rev-parse', '--is-shallow-repository']).strip() != b'false':
            raise ValueError('full checkout required')
        scan(tmp, binary, 'git', '--log-opts=--all --full-history -m', '.')
        paths = os.fsdecode(subprocess.check_output(['git', 'ls-files', '-z'])).rstrip('\0').split('\0')
    elif mode != 'files' or not paths:
        raise ValueError('expected history or files PATH ...')
    corpus = Corpus(tmp / 'files')
    for path in paths:
        file = Path(path)
        if mode == 'files' and file.stat().st_size == 0:
            raise ValueError('empty release input')
        if file.is_symlink() or not file.is_file() or file.stat().st_size > corpus.remaining:
            raise ValueError('missing, linked or oversized input')
        corpus.add(path, file.read_bytes())
    if not corpus.names:
        raise ValueError('no scannable files')
    scan(tmp, binary, 'dir', corpus.root, names=corpus.names)


if __name__ == '__main__':
    try:
        with tempfile.TemporaryDirectory() as directory:
            main(Path(directory), *sys.argv[1:])
    except Exception as error:
        print('Secret scan could not complete:', type(error).__name__, file=sys.stderr)
        sys.exit(2)
