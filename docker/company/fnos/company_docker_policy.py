"""Apply the two reviewed Docker settings before dockerd starts."""
import json
import os
import secrets
import stat
import sys

DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


def require(value):
    if not value:
        raise RuntimeError('policy precondition failed')


def reject_constant(_):
    raise ValueError('nonstandard JSON constant')


def signature(value):
    return (value.st_dev, value.st_ino, value.st_mode, value.st_uid,
            value.st_gid, value.st_nlink, value.st_size,
            value.st_mtime_ns, value.st_ctime_ns)


def read_config(directory):
    fd = os.open('daemon.json', READ_FLAGS, dir_fd=directory)
    with os.fdopen(fd, 'rb') as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_uid == 0
                and before.st_mode & 0o022 == 0)
        raw = stream.read(1024 * 1024 + 1)
        require(len(raw) <= 1024 * 1024)
        require(signature(os.fstat(stream.fileno())) == signature(before))
        return raw, before


def main():
    require(os.geteuid() == 0)
    descriptors, metadata, temporary = [], [], None
    try:
        for name in ('/', 'etc', 'docker'):
            fd = os.open(name, DIRECTORY_FLAGS,
                         dir_fd=descriptors[-1] if descriptors else None)
            descriptors.append(fd)
            value = os.fstat(fd)
            require(stat.S_ISDIR(value.st_mode) and value.st_uid == 0
                    and value.st_mode & 0o022 == 0)
            metadata.append(value)
        directory = descriptors[-1]
        original, before = read_config(directory)
        config = json.loads(original, parse_constant=reject_constant)
        require(isinstance(config, dict))
        if (config.get('live-restore') is False
                and type(config.get('shutdown-timeout')) is int
                and config['shutdown-timeout'] == 120):
            return
        config['live-restore'] = False
        config['shutdown-timeout'] = 120
        replacement = (json.dumps(config, ensure_ascii=False, indent=2,
                                  allow_nan=False) + '\n').encode('utf-8')
        temporary = '.company-docker-policy-' + str(os.getpid()) + '-' + secrets.token_hex(8)
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                     | os.O_NOFOLLOW, 0o600, dir_fd=directory)
        with os.fdopen(fd, 'wb') as stream:
            require(stream.write(replacement) == len(replacement))
            stream.flush()
            os.fchown(stream.fileno(), before.st_uid, before.st_gid)
            os.fchmod(stream.fileno(), stat.S_IMODE(before.st_mode))
            os.fsync(stream.fileno())
        for index, name in enumerate(('etc', 'docker'), 1):
            value = os.stat(name, dir_fd=descriptors[index - 1], follow_symlinks=False)
            require(stat.S_ISDIR(value.st_mode) and value.st_uid == 0
                    and value.st_mode & 0o022 == 0)
            require((value.st_dev, value.st_ino) ==
                    (metadata[index].st_dev, metadata[index].st_ino))
        current, current_metadata = read_config(directory)
        require(current == original and signature(current_metadata) == signature(before))
        os.replace(temporary, 'daemon.json', src_dir_fd=directory, dst_dir_fd=directory)
        temporary = None
        os.fsync(directory)
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary, dir_fd=descriptors[-1])
            except OSError:
                pass
        for fd in reversed(descriptors):
            os.close(fd)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print('company-docker-policy: ' + type(error).__name__, file=sys.stderr)
        sys.exit(1)
