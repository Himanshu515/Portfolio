"""Set up and manage the private admin portal. Run this in your PythonAnywhere Bash console:

    cd ~/himanshujoshi && python3 admin_setup.py          first time: choose a password, then get a pairing code
                                                          later: get a new pairing code for another browser
    python3 admin_setup.py passwd                         change the password (every browser must be paired again)
    python3 admin_setup.py devices                        list the paired browsers
    python3 admin_setup.py revoke <id-start>              lock one browser out
    python3 admin_setup.py revoke-all                     lock every browser out

The password is typed at a hidden prompt, so it never appears on screen or in the command history.
"""
import getpass
import json
import os
import secrets
import sys

import store

SECRETS_PATH = os.environ.get('HJ_ADMIN_SECRETS', os.path.expanduser('~/admin_secrets.json'))
SITE = 'https://himanshu515.pythonanywhere.com'


def load():
    try:
        with open(SECRETS_PATH, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save(cfg):
    tmp = SECRETS_PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(cfg, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, SECRETS_PATH)


def ask_password():
    while True:
        first = getpass.getpass('Choose an admin password (at least 12 characters, hidden): ')
        if len(first) < 12:
            print('  Too short. Use at least 12 characters, for example three or four random words.')
            continue
        if len(set(first)) < 5:
            print('  Too simple. Use a mix of different characters or words.')
            continue
        if first != getpass.getpass('Type it again to confirm: '):
            print('  They did not match. Try again.')
            continue
        return first


def give_code(cfg):
    code = store.create_pair_code(cfg['secret_key'])
    print('\nTo pair your PC:')
    print('  1. On that PC, open  %s/admin/pair' % SITE)
    print('  2. Enter this code:  %s' % code)
    print('  (valid for %d minutes, works once. Run this script again for a new one.)' % store.PAIR_MINUTES)
    print('  3. Then sign in with your password.')


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ''
    store.init()
    cfg = load()
    if cmd in ('', 'setup', 'pair'):
        if not cfg:
            print('First-time setup for the admin portal.\n')
            cfg = {'password_hash': store.hash_password(ask_password()), 'secret_key': secrets.token_hex(32)}
            save(cfg)
            print('\nSaved. The admin portal is now switched on, and invisible to everyone until a PC is paired.')
        give_code(cfg)
    elif cmd == 'passwd':
        if not cfg:
            print('Nothing to change yet: run  python3 admin_setup.py  first.')
            return 1
        cfg['password_hash'] = store.hash_password(ask_password())
        cfg['secret_key'] = secrets.token_hex(32)           # a new key also signs out everything that was open
        save(cfg)
        store.revoke_all_devices()
        print('\nPassword changed. All browsers were signed out and unpaired.')
        give_code(cfg)
    elif cmd == 'devices':
        rows = store.list_devices()
        if not rows:
            print('No paired browsers yet.')
        for d in rows:
            print('%s  %-18s paired %s  last seen %s  %s' % (d['id'][:8], d['label'], d['created_at'], d['last_seen'], 'REVOKED' if d['revoked'] else 'active'))
    elif cmd == 'revoke' and len(argv) > 2:
        print('Revoked %d browser(s).' % store.revoke_device(argv[2]))
    elif cmd == 'revoke-all':
        print('Revoked %d browser(s). Nobody can open the admin portal until you pair again.' % store.revoke_all_devices())
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
