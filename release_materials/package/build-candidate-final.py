# -*- coding: utf-8 -*-
"""Final correction candidate ZIP builder (local judge package).

1. git archive of the frozen correction SHA with the handover allow-list
   (DriveMind-V3/ prefix, direct pathspec archive - no whole-tree pruning).
2. Inject the owner-authorized project .env so judges need no API setup.
   (Local candidate only; this ZIP is never committed to GitHub.)
3. Full checks: CRC (zipfile.testzip), exact manifest match (allow-list +
   .env injection), path safety, case collisions, forbidden segments at all
   levels, symlink/bit scan, secret material scan (.env/.env.example exempt as
   the owner-authorized config; every other file must be clean), required
   files, size cap. Any failure exits non-zero without publishing.
"""
import os
import re
import subprocess
import sys
import zipfile

FORBIDDEN_SEGMENTS = {'.drivemind', 'node_modules', '.venv', '__pycache__',
                      '.pytest_cache', 'test-results', 'playwright-report'}
PREFIX = 'DriveMind-V3/'
MAX_BYTES = 200 * 1024 * 1024
SECRET_PATTERNS = [re.compile(r'sk-[a-zA-Z0-9]{20}')]
KEY_CONFIG = re.compile(r'(AMAP_WEB_KEY|DEEPSEEK_API_KEY|DASHSCOPE_API_KEY|AMAP_JS_KEY|AMAP_JS_SECURITY_CODE)\s*[=:]\s*["\']?[A-Za-z0-9+/_-]{12,}')


def read_allowlist(repo, sha, path):
    text = subprocess.run(['git', 'show', '%s:%s' % (sha, path)], cwd=repo,
                          capture_output=True, text=True, check=True).stdout
    return [line.split('#', 1)[0].strip() for line in text.splitlines()
            if line.split('#', 1)[0].strip() != '']


def main(repo, sha, out_ascii, env_path):
    failed = []

    def fail(msg):
        failed.append(msg)
        print('CHECK FAIL: ' + msg)

    allow = read_allowlist(repo, sha, 'handover/final-source-allowlist.txt')
    print('allow-list rules: %d' % len(allow))

    entries = subprocess.run(['git', 'ls-tree', '-r', sha], cwd=repo,
                             capture_output=True, text=True, check=True).stdout.splitlines()
    tracked = [line.split('\t', 1)[1] for line in entries]
    symlinks = [line for line in entries if line.startswith('120000')]
    if symlinks:
        fail('symlink entries in tree: %d' % len(symlinks))

    wanted = []
    for rule in allow:
        if rule in tracked:
            wanted.append(rule)
            continue
        matches = [p for p in tracked if p.startswith(rule + '/')]
        if matches:
            wanted.extend(matches)
        else:
            fail('manifest path not in frozen tree: ' + rule)
    wanted = sorted(set(wanted))
    print('allow-list resolved: %d files' % len(wanted))
    if not wanted:
        fail('zero files resolved')

    raw_zip = out_ascii + '.raw.zip'
    subprocess.run(['git', 'archive', '--format=zip', '--prefix=' + PREFIX,
                    '-o', raw_zip, sha, '--'] + wanted, cwd=repo, check=True)

    env_data = open(env_path, 'rb').read()

    # ---- assemble final zip: raw entries + injected .env ------------------------
    final_path = out_ascii
    with zipfile.ZipFile(raw_zip) as raw, \
            zipfile.ZipFile(final_path, 'w', zipfile.ZIP_DEFLATED) as final:
        for info in raw.infolist():
            data = raw.read(info.filename)
            target = info.filename
            rel = target[len(PREFIX):] if target.startswith(PREFIX) else target
            if rel == '' or rel.endswith('/'):
                for seg in rel.split('/'):
                    if seg in FORBIDDEN_SEGMENTS:
                        fail('forbidden segment %r in dir marker' % seg)
                if rel:
                    final.writestr(info, data)
                continue
            if rel == '.env':
                fail('.env already present in archive (unexpected)')
                continue
            final.writestr(info, data)
        final.writestr(PREFIX + '.env', env_data)

    # ---- checks -----------------------------------------------------------------
    import zipfile as zf
    size = os.path.getsize(final_path)
    print('final size: %d bytes (%.2f MB)' % (size, size / 1048576))
    if size > MAX_BYTES:
        fail('ZIP exceeds 200MB')

    with zf.ZipFile(final_path) as archive:
        bad = archive.testzip()
        if bad is not None:
            fail('CRC failure at: ' + bad)
        else:
            print('CRC: all entries OK (zipfile.testzip)')

        names = archive.namelist()
        files = []
        for name in names:
            if not name.startswith(PREFIX):
                fail('entry outside prefix: ' + name)
                continue
            rel = name[len(PREFIX):]
            if rel == '' or rel.endswith('/'):
                for seg in rel.split('/'):
                    if seg in FORBIDDEN_SEGMENTS:
                        fail('forbidden segment %r in dir marker' % seg)
                continue
            if rel.startswith('/') or '\\' in rel or '..' in rel.split('/') or re.match(r'^[A-Za-z]:', rel):
                fail('unsafe path: ' + rel)
            files.append(rel)

        expected = set(wanted) | {'.env'}
        extra = sorted(set(files) - expected)
        missing = sorted(expected - set(files))
        for item in extra:
            fail('extra file not on allow-list: ' + item)
        for item in missing:
            fail('expected file missing from ZIP: ' + item)
        print('set match: %d files, expected %d (+.env), extra=%d missing=%d'
              % (len(files), len(wanted), len(extra), len(missing)))

        seen = {}
        for rel in files:
            key = rel.lower()
            if key in seen:
                fail('case collision: %s vs %s' % (seen[key], rel))
            seen[key] = rel
            for seg in rel.split('/'):
                if seg in FORBIDDEN_SEGMENTS:
                    fail('forbidden segment %r in: %s' % (seg, rel))

        required = ['README.md', 'versions.md', 'requirements.txt', 'requirements.lock.txt',
                    '.env.example', '.env',
                    'scripts/setup.ps1', 'scripts/setup.sh', 'scripts/start-v3.ps1',
                    'scripts/start-v3.sh', 'scripts/start-v3.py',
                    'scripts/generate-v3-contract.py',
                    'drivemind/api.py', 'drivemind/evaluate.py',
                    'evaluation_adapter/__init__.py',
                    'frontend/package.json', 'frontend/package-lock.json',
                    'third_party/cockpit-agent/LICENSE',
                    'tests/v3/test_baseline.py']
        for req in required:
            if (PREFIX + req) not in names:
                fail('required file missing: ' + req)

        secret_files = set()
        for rel in files:
            if rel in ('.env', '.env.example'):
                continue  # owner-authorized config / empty template
            data = archive.read(PREFIX + rel)
            text = data.decode('utf-8', errors='ignore')
            hit = any(p.search(text) for p in SECRET_PATTERNS)
            if not hit and not rel.endswith('.py'):
                hit = bool(KEY_CONFIG.search(text))
            if hit:
                secret_files.add(rel)
        for rel in sorted(secret_files):
            fail('secret-like content in: ' + rel)
        if not secret_files:
            print('secret scan: PASS (.env/.env.example exempt by owner authorization; 0 hits elsewhere)')

    os.remove(raw_zip)
    if failed:
        print('RESULT: FAIL (%d checks)' % len(failed))
        sys.exit(1)
    print('RESULT: ALL CHECKS PASS - candidate published: ' + final_path)


if __name__ == '__main__':
    if len(sys.argv) != 4:
        print('usage: build-candidate-final.py <repo> <sha> <out_ascii_zip>')
        sys.exit(2)
    env_path = r'C:\Users\Root Turing\Desktop\drivemind\Release\.env'
    if not os.path.exists(env_path):
        print('owner .env missing at Release workspace - not authorized to substitute')
        sys.exit(2)
    main(sys.argv[1], sys.argv[2], sys.argv[3], env_path)
