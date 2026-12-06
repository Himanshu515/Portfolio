"""Put the website's app-edited content back from a copy of the GitHub repository (the folder site-data/).

    git clone https://github.com/Himanshu515/Portfolio.git ~/Portfolio-copy
    cd ~/himanshujoshi && python3 restore_content.py ~/Portfolio-copy

It restores the mini projects, apps, playables list and page texts, and the playables and demo pages. Uploaded pictures and videos come
back with the code (they are in static/assets/images/ in the repository). Nothing in the messages or the admin login is touched.
"""
import json
import os
import shutil
import sys

import content
import store


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    root = os.path.join(argv[1], 'site-data')
    try:
        with open(os.path.join(root, 'site.json'), encoding='utf-8') as f:
            site = json.load(f)
    except (OSError, ValueError) as err:
        print('Could not read site-data/site.json in %s: %s' % (argv[1], err))
        return 1
    store.init()
    for name, folder in (('playables', content.play_dir()), ('demos', content.demo_dir())):
        src = os.path.join(root, name)
        if os.path.isdir(src):
            os.makedirs(folder, exist_ok=True)
            for f in os.listdir(src):
                if f.endswith('.html'):
                    shutil.copy2(os.path.join(src, f), os.path.join(folder, f))
    d = {'items': site.get('items', []), 'playables': site.get('playables', []), 'texts': site.get('texts', {})}
    content._commit(d)
    print('Restored %d projects/apps, %d playables and %d page texts.' % (len(d['items']), len(d['playables']), len(d['texts'])))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
