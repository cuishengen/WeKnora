"""Run only inside a disposable, network-none root Python container."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile

ROOT = Path('/etc/docker')
HELPER = Path('/input/company_docker_policy.py')
OUTPUT = Path('/output')
MARKER = 'fixture-private-marker'

def require(value):
    if not value:
        raise AssertionError('fixture check failed')

def snapshot(path):
    value = path.stat()
    return (path.read_bytes(), value.st_dev, value.st_ino, value.st_uid,
            value.st_gid, stat.S_IMODE(value.st_mode), value.st_mtime_ns, value.st_ctime_ns)

def invoke(success):
    value = subprocess.run([sys.executable, '-I', '-S', '-B', str(HELPER)],
        stdin=subprocess.DEVNULL, capture_output=True, timeout=10,
        env={'PATH': '/usr/local/bin:/usr/bin:/bin', 'LC_ALL': 'C'})
    require((value.returncode == 0) is success and value.stdout == b'')
    require(MARKER.encode() not in value.stderr)
    if success:
        require(value.stderr == b'')
    else:
        require(re.fullmatch(rb'company-docker-policy: [A-Za-z_][A-Za-z0-9_]*\n', value.stderr))

def reset():
    if ROOT.is_symlink():
        ROOT.unlink()
    elif ROOT.exists():
        require(ROOT.is_dir())
        for path in ROOT.iterdir():
            require(path.name == 'daemon.json' or path.name.startswith('.company-docker-policy-'))
            require(path.is_symlink() or path.is_file())
            path.unlink()
        ROOT.rmdir()
    ROOT.mkdir(mode=0o755)

def write_config(raw):
    path = ROOT / 'daemon.json'
    path.write_bytes(raw)
    os.chown(path, 0, 12345)
    os.chmod(path, 0o640)
    return path


def main():
    require(sys.platform == 'linux' and os.geteuid() == 0 and Path('/.dockerenv').is_file())
    require({name for _, name in socket.if_nameindex()} == {'lo'})
    require(not os.path.lexists('/var/run/docker.sock'))
    require(not ROOT.is_symlink() and (not ROOT.exists() or ROOT.is_dir() and not any(ROOT.iterdir())))
    # A bind-mounted host /etc or /etc/docker is never a valid fixture root.
    for line in Path('/proc/self/mountinfo').read_text().splitlines():
        mountpoint = line.split()[4]
        require(mountpoint != '/etc' and mountpoint != '/etc/docker' and not mountpoint.startswith('/etc/docker/'))
    require(HELPER.is_file() and not HELPER.is_symlink())
    require(OUTPUT.is_dir() and not OUTPUT.is_symlink() and not any(OUTPUT.iterdir()))
    os.umask(0o077)
    os.chown(OUTPUT, 0, 0)
    os.chmod(OUTPUT, 0o700)
    initially_present = ROOT.exists()
    temporary = Path(tempfile.mkdtemp(prefix='company-docker-policy-fixture-'))
    result = {'success': False, 'helper_sha256': hashlib.sha256(HELPER.read_bytes()).hexdigest(),
              'cases': {}, 'network_none': True, 'host_configuration_mounted': False}
    current = 'change_and_preserve'
    try:
        reset()
        original = {'live-restore': True, 'shutdown-timeout': 7,
                    'unknown': {'nested': [1, True, {'marker': MARKER}]}}
        path = write_config(json.dumps(original).encode())
        before = snapshot(path)
        invoke(True)
        expected = dict(original, **{'live-restore': False, 'shutdown-timeout': 120})
        require(json.loads(path.read_bytes()) == expected)
        require(snapshot(path)[3:6] == before[3:6])
        result['cases'][current] = True
        current = 'unchanged_bytes_inode_times'
        reset()
        path = write_config(json.dumps(expected, separators=(',', ':')).encode())
        before = snapshot(path)
        invoke(True)
        require(snapshot(path) == before)
        result['cases'][current] = True
        current = 'malformed_unchanged_and_redacted'
        reset()
        path = write_config(('{' + json.dumps(MARKER) + ':').encode())
        before = snapshot(path)
        invoke(False)
        require(snapshot(path) == before)
        result['cases'][current] = True
        current = 'file_symlink_rejected'
        reset()
        target = temporary / 'target.json'
        target.write_bytes(json.dumps(original).encode())
        before = snapshot(target)
        (ROOT / 'daemon.json').symlink_to(target)
        invoke(False)
        require((ROOT / 'daemon.json').is_symlink() and snapshot(target) == before)
        result['cases'][current] = True
        current = 'directory_symlink_rejected'
        reset()
        ROOT.rmdir()
        target_directory = temporary / 'directory'
        target_directory.mkdir()
        target = target_directory / 'daemon.json'
        target.write_bytes(json.dumps(original).encode())
        before = snapshot(target)
        ROOT.symlink_to(target_directory, target_is_directory=True)
        invoke(False)
        require(ROOT.is_symlink() and snapshot(target) == before)
        result['cases'][current] = True
        result['success'] = True
    except Exception as error:
        result['cases'][current] = False
        result['error_type'] = type(error).__name__
    finally:
        reset()
        if not initially_present:
            ROOT.rmdir()
        shutil.rmtree(temporary)
        raw = (json.dumps(result, sort_keys=True) + '\n').encode()
        fd = os.open(OUTPUT / 'result.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            os.fchown(stream.fileno(), 1000, 1000)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.chown(OUTPUT, 1000, 1000)
    print(json.dumps({'success': result['success'], 'cases': result['cases']}))
    return 0 if result['success'] else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        print('company-docker-policy-test: ' + type(error).__name__, file=sys.stderr)
        sys.exit(1)
