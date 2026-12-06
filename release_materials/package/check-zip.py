# -*- coding: utf-8 -*-
"""Official ZIP checker (S6 final delivery). Verifies, for the frozen-SHA archive:
CRC (zipfile.testzip), exact file-set match against the allow-list, path safety,
case collisions, forbidden segments at all levels, secret material, required files,
size. Prints file names only, never suspected secret content. Exit 0 = all pass."""
import binascii
import codecs
import re
import sys
import zipfile

FORBIDDEN_SEGMENTS = {'.env', '.drivemind', 'node_modules', '.venv', '__pycache__',
                      '.pytest_cache', 'test-results', 'playwright-report'}
PREFIX = 'DriveMind-V3/'
MAX_BYTES = 200 * 1024 * 1024
SECRET_PATTERNS = [re.compile(r'sk-[a-zA-Z0-9]{20}')]
KEY_CONFIG = re.compile(r'(AMAP_WEB_KEY|DEEPSEEK_API_KEY|DASHSCOPE_API_KEY|AMAP_JS_KEY|AMAP_JS_SECURITY_CODE)=\S+')


def read_list(path):
    with codecs.open(path, 'r', 'utf-8-sig') as handle:  # tolerate BOM, never emit it
        return [line.split('#', 1)[0].strip() for line in handle
                if line.split('#', 1)[0].strip() != '']


def main(zip_path, wanted_path, required_path):
    failed = []

    def fail(msg):
        failed.append(msg)
        print('CHECK FAIL: ' + msg)

    wanted = read_list(wanted_path)
    required = read_list(required_path)
    if not wanted:
        fail('allow-list empty')

    import os
    size = os.path.getsize(zip_path)
    print('zip size: %d bytes (%.2f MB)' % (size, size / 1048576))
    if size > MAX_BYTES:
        fail('ZIP exceeds 200MB: %d' % size)

    with zipfile.ZipFile(zip_path) as archive:
        bad = archive.testzip()
        if bad is not None:
            fail('CRC failure at: ' + bad)
        else:
            print('CRC: all entries OK (zipfile.testzip)')

        names = archive.namelist()
        stripped = []
        for name in names:
            if not name.startswith(PREFIX):
                fail('entry outside prefix: ' + name)
            rel = name[len(PREFIX):]
            if rel == '' or rel.endswith('/'):
                # git archive emits explicit directory markers; scan but not in set match
                for seg in rel.split('/'):
                    if seg in FORBIDDEN_SEGMENTS:
                        fail('forbidden segment %r in dir marker: %s' % (seg, rel))
                continue
            stripped.append(rel)

        # exact set match (files only), both directions
        extra = sorted(set(stripped) - set(wanted))
        missing = sorted(set(wanted) - set(stripped))
        for item in extra:
            fail('extra file not on allow-list: ' + item)
        for item in missing:
            fail('allow-list file missing from ZIP: ' + item)
        print('set match: %d file entries, %d expected, extra=%d missing=%d'
              % (len(stripped), len(wanted), len(extra), len(missing)))

        # path safety and forbidden segments
        seen = {}
        for name in names:
            if name.endswith('/'):
                continue
            rel = name[len(PREFIX):]
            if rel.startswith('/') or '\\' in rel or '..' in rel.split('/') or re.match(r'^[A-Za-z]:', rel):
                fail('unsafe path: ' + rel)
            key = rel.lower()
            if key in seen:
                fail('case collision: %s vs %s' % (seen[key], rel))
            seen[key] = rel
            for seg in rel.split('/'):
                if seg in FORBIDDEN_SEGMENTS:
                    fail('forbidden segment %r in: %s' % (seg, rel))
            # symlink/bit-unsafe modes via external attrs
            info = archive.getinfo(name)
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                fail('symlink entry: ' + rel)

        # required files
        for req in required:
            if (PREFIX + req) not in names:
                fail('required file missing: ' + req)

        # secret material scan (report file names only)
        secret_files = set()
        for name in archive.namelist():
            if name.endswith('/'):
                continue
            rel = name[len(PREFIX):]
            data = archive.read(name)
            hit = any(p.search(data.decode('utf-8', errors='ignore')) for p in SECRET_PATTERNS)
            if not hit and not rel.endswith('.py'):
                hit = bool(KEY_CONFIG.search(data.decode('utf-8', errors='ignore')))
            if hit:
                secret_files.add(rel)
        for rel in sorted(secret_files):
            fail('secret-like content in: ' + rel)
        if not secret_files:
            print('secret scan: PASS (0 hits)')

    if failed:
        print('RESULT: FAIL (%d checks)' % len(failed))
        sys.exit(1)
    print('RESULT: ALL CHECKS PASS')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3])
