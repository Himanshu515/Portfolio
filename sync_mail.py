"""Check Gmail for replies and file them into the admin portal.

    cd ~/himanshujoshi && python3 sync_mail.py            check now and import any replies
    cd ~/himanshujoshi && python3 sync_mail.py --check    only test the Gmail login (read-only, reads no emails)

The portal already does this by itself every minute while it is open. You can also add this as a daily task on the
PythonAnywhere "Tasks" tab so the inbox is up to date even if you have not opened the portal for a while.
"""
import sys

import mailsync
import store

store.init()
if '--check' in sys.argv:
    try:
        print(mailsync.selftest())
    except Exception as err:
        print('Could not log in to Gmail: %s' % mailsync.friendly(err))
        sys.exit(1)
else:
    result = mailsync.sync(force=True)
    if result['ok']:
        print('Checked Gmail. %d new repl%s imported.' % (result['imported'], 'y' if result['imported'] == 1 else 'ies'))
    else:
        print('Could not check Gmail: %s' % result['error'])
        sys.exit(1)
