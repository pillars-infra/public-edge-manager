#!/usr/bin/env python3
"""Bind new release verification to this repository's exact workflow/tag identity."""
import os
import re
import sys


def identity(repository, ref):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*', repository):
        raise ValueError('invalid release repository')
    if not re.fullmatch(r'refs/tags/v[0-9][A-Za-z0-9.+-]*', ref):
        raise ValueError('invalid version tag reference')
    return f'https://github.com/{repository}/.github/workflows/release.yml@{ref}'


if __name__ == '__main__':
    try:
        print(identity(os.environ.get('GITHUB_REPOSITORY', ''), os.environ.get('GITHUB_REF', '')))
    except ValueError as exc:
        sys.exit(str(exc))
