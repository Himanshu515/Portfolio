"""Copy Playframe's playables to this website from the server itself (only works on an account with open internet access).

Run:   cd ~/himanshujoshi && python3 sync_playframe.py
On a free PythonAnywhere account this reports that Playframe cannot be reached; the app on your phone does the sync instead.
"""
import playframe
import store

store.init()
st = playframe.pull()
if st.get('ok'):
    print('Playframe: %d playables listed, %d new, %d updated, %d hidden because they are gone.' % (st['seen'], len(st['new']), len(st['updated']), len(st['gone'])))
else:
    print('Sync did not work:', st.get('error'))
