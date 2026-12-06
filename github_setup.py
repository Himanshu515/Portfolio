"""One-time setup of the GitHub backup (run in the PythonAnywhere Bash console).

    cd ~/himanshujoshi && python3 github_setup.py

It asks for a GitHub token (typing is hidden, nothing is shown or saved anywhere except ~/github_secrets.json, readable only by you),
checks that it can write to the repository, and switches the backup on.

Make the token first: GitHub -> Settings -> Developer settings -> Personal access tokens -> Fine-grained tokens -> Generate new token.
  Repository access: "Only select repositories" -> Portfolio.   Permissions -> Repository permissions -> Contents: Read and write.
"""
import getpass
import json
import os
import stat
import sys

import github_backup as gb

DEFAULT_REPO = 'Himanshu515/Portfolio'


def main(argv):
    repo = (argv[1] if len(argv) > 1 else DEFAULT_REPO).strip()
    token = getpass.getpass('Paste the GitHub token (hidden), then press Enter: ').strip()
    if not token:
        print('Nothing was entered, so nothing was changed.')
        return 1
    cfg = {'token': token, 'repo': repo, 'branch': 'main'}
    try:
        st, info = gb.call(cfg, 'GET', '')
        if not (info.get('permissions') or {}).get('push', True):
            print('That token can only READ %s. It needs "Contents: Read and write".' % repo)
            return 1
        gb.call(cfg, 'GET', '/git/ref/heads/main')
    except gb.GitHubError as err:
        print('That did not work:', err)
        return 1
    path = gb.SECRETS_PATH
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(cfg, f)
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass
    print('Saved. The token works for %s.' % repo)
    print('The first backup runs the next time you change something in the app, or press "Back up to GitHub now" on the Website page.')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
