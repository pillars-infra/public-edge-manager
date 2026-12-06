#!/usr/bin/env python3
"""Pin a release chart to its published controller, using build-time inputs."""
import argparse
import io
import re
import tarfile
from pathlib import Path


def pin(text, image, digest):
    match = re.search(r'^image:\n(?P<body>(?:[ \t].*\n|\n)*)', text, re.M)
    if not match:
        raise ValueError('missing image block')
    body = match.group('body')
    for key, value in [('repository', image), ('digest', digest)]:
        body, count = re.subn(r'^  ' + key + r':[^\n]*', '  ' + key + ': "' + value + '"', body, flags=re.M)
        if count != 1:
            raise ValueError('expected one image.' + key)
    return text[:match.start('body')] + body + text[match.end('body'):]


def verify(archive, image, digest):
    with tarfile.open(fileobj=io.BytesIO(archive), mode='r:gz') as tar:
        values = tar.extractfile('public-edge-manager/values.yaml').read().decode()
        if pin(values, image, digest) != values:
            raise ValueError('packaged controller does not match the published image')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--image', required=True)
    parser.add_argument('--digest', required=True)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--verify-archive', type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r'ghcr\.io/[a-z0-9._-]+/[a-z0-9._-]+', args.image) or not re.fullmatch(r'sha256:[0-9a-f]{64}', args.digest):
        parser.error('expected repository-owned image and immutable SHA256 digest')
    if args.verify_archive:
        verify(args.verify_archive.read_bytes(), args.image, args.digest)
    else:
        path = args.root / 'values.yaml'
        path.write_text(pin(path.read_text(), args.image, args.digest))


if __name__ == '__main__':
    main()
