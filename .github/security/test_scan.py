"""Regression tests use only synthetic values and never contact a credential provider."""
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


def archive(name, content):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as package:
        package.writestr(name, content)
    return buffer.getvalue()


class ScanTest(unittest.TestCase):
    def check(self, content, expected, name='test.zip'):
        scanner = Path(__file__).with_name('scan.py').resolve()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / name
            path.write_bytes(content)
            run = subprocess.run([sys.executable, str(scanner), 'files', str(path)],
                                 cwd=directory, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertNotIn(b'Q7n8M2kZ', run.stdout)
        self.assertEqual(run.returncode, expected, run.stdout)

    def test_clean(self):
        self.check(archive('classes.jar', archive('App.class', b'\0safe\0')), 0, 'sdk.aar')

    def test_nested_binary(self):
        value = b'cyk_' + b'Q7n8M2kZ' * 5 + b'XYZ'
        self.check(archive('classes.jar', archive('App.class', b'\0' + value + b'\0')), 1, 'sdk.aar')

    def test_framework(self):
        value = b'{"serviceXAPIKEY" : "' + b'Q7n8M2kZp46xAa9dU5Lb3zHEg0cIWts8CJow1FvR' + b'"}'
        self.check(archive('Kit.framework/Kit', b'\0' + value + b'\0'), 1)

    def test_license_file(self):
        self.check(archive('assets/cynopta.json', b'{}'), 1)

    def test_malformed_archive(self):
        self.check(archive('classes.jar', b'invalid'), 2)


if __name__ == '__main__':
    unittest.main()
