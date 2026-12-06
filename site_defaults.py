"""The website's built-in content: the starting point for everything you can edit in the app.

Nothing here is used once something has been changed in the app (see content.py), except as the fallback if the database cannot be read.
"""

WORKS = [
    {'title': 'Tic Tac Toe', 'img': 'preview-tictactoe.jpg', 'link': '/tictactoe.html',
     'text': 'This is a game of Tic Tac Toe, made with the help of Java.'},
    {'title': 'Snake', 'img': 'preview-snake.jpg', 'link': '/snake.html',
     'text': 'This is a game of hungry snake. Made with the help of Java.'},
    {'title': 'Chess', 'img': 'preview-chessgame.jpg', 'link': '/chess.html',
     'text': 'Play chess in the browser against a computer opponent at three levels, or against a friend. Full rules, including castling, en passant and promotion.'},
    {'title': 'Sky Stack', 'img': 'preview-skystack.jpg', 'link': '/skystack.html',
     'text': 'A tower-stacking game. Time each drop so the block lines up; whatever hangs over is cut off, and perfect drops build combos.'},
    {'title': 'Sky Stack 3D', 'img': 'preview-skystack3d.jpg', 'link': '/skystack3d.html',
     'text': 'The same stacking game in real 3D. Blocks slide along both axes, overhangs tumble away, and the camera climbs with your tower.'},
    {'title': 'Arrow Dash', 'img': 'preview-arrowdash.jpg', 'link': '/arrowdash.html',
     'text': 'A fast lane-dashing reflex game. Tap left or right to dash your arrow between four lanes, dodge the blocks and grab the gems as the speed climbs.'},
    {'title': 'AR Restaurant Menu', 'img': 'preview-restaurant.jpg', 'link': '/qr.html',
     'text': 'Augments restaurant dishes in the real world without having them physically. Made in Unity Game Engine.'},
    {'title': 'Password Generator', 'img': 'preview-password.jpg', 'link': '/password.html',
     'text': 'An application that creates a strong password that has not been used before. Made with the help of Java.'},
    {'title': 'AR Hotwheels', 'img': 'preview-hotwheels.jpg', 'link': '/HotWheelsAR.html',
     'text': 'Augments Hot Wheels cars in the real world without having them physically. Made in Unity Game Engine.'},
    {'title': 'AR Car Interior', 'img': 'preview-carinterior.jpg', 'link': '/CarInteriorAR.html',
     'text': 'Showcases the interior design of a car in the AR world. Made in Unity Engine.'},
    {'title': 'AR Real Estate', 'img': 'preview-realestate.jpg', 'link': '/RealEstateAR.html',
     'text': 'A simple AR view of real estate that showcases 3D models of houses while sitting at home.'},
    {'title': 'AR Ben10 Omnitrix', 'img': 'preview-omnitrix.jpg', 'link': '/OmnitrixAR.html',
     'text': 'Augments the Aliens of the Omnitrix inspired by Ben 10. Made in Unity with models in Autodesk Maya.'},
    {'title': 'VR Door Lock System', 'img': 'preview-doorlock.jpg', 'link': '/DoorLockVR.html',
     'text': 'A VR prototype of a password-operated door lock, and how it feels to open a locked door in VR.'},
    {'title': 'VR Classroom Simulator', 'img': 'preview-classroom.jpg', 'link': '/ClassroomVR.html',
     'text': 'A VR classroom made in Unity, including a key to open a locked door in VR.'},
]

# slug -> (category, tools, web version of the project or None, note about the web version)
META = {
    'tictactoe': ('Games', ['Java', 'JavaScript'], 'projects/tictactoe.html',
                  'Rebuilt for the browser: play against an unbeatable minimax AI, an easier AI, or a friend, with a running score.'),
    'snake': ('Games', ['Java', 'JavaScript'], 'projects/snake.html',
              'Rebuilt for the browser: speed ramps up with each level, gold bonus food, wrap-around walls option, swipe controls and a saved best score.'),
    'chess': ('Games', ['JavaScript', 'HTML5'], 'projects/chess.html',
              'Play against the computer (easy, medium or hard) or a friend. Tap a piece to see its legal moves. The rules are complete: check, checkmate, stalemate, castling, en passant, promotion and draws. Undo and flip the board any time.'),
    'skystack': ('Games', ['JavaScript', 'HTML5 Canvas'], 'projects/skystack.html',
                 'Tap, click or press space to drop the sliding block. Land it on the tower and the overhang is cut away, so the block gets narrower. Land it almost perfectly to snap into place and start a combo that widens your block again.'),
    'skystack3d': ('Games', ['JavaScript', 'Three.js', 'WebGL'], 'projects/skystack3d.html',
                   'The stacking game in 3D. Blocks alternate sliding along the two axes, cut-off pieces fall away, and the camera rises with the tower. Needs a browser with WebGL; it falls back to a link to the 2D version if 3D is not available.'),
    'arrowdash': ('Games', ['JavaScript', 'HTML5 Canvas'], 'projects/arrowdash.html',
                  'Tap the left or right half of the screen, press the arrow keys, or use A and D to dash your arrow one lane at a time. Blocks come down faster and closer together the longer you last, and every pattern is guaranteed to leave you a way through. Gems are worth three points each.'),
    'qr': ('AR', ['Unity', 'Augmented Reality'], None, ''),
    'password': ('Tools', ['Java', 'JavaScript'], 'projects/password.html',
                 'Rebuilt for the browser: strength meter with entropy, look-alike filter, one-tap copy and secure randomness from the Web Crypto API.'),
    'HotWheelsAR': ('AR', ['Unity', 'Augmented Reality'], None, ''),
    'CarInteriorAR': ('AR', ['Unity', 'Augmented Reality'], None, ''),
    'RealEstateAR': ('AR', ['Unity', 'Augmented Reality'], None, ''),
    'OmnitrixAR': ('AR', ['Unity', 'Autodesk Maya', 'Augmented Reality'], None, ''),
    'DoorLockVR': ('VR', ['Unity', 'Virtual Reality'], None, ''),
    'ClassroomVR': ('VR', ['Unity', 'Virtual Reality'], None, ''),
}

APPS = [
    {'title': 'InHuman', 'img': 'inhuman.jpg', 'link': '/inhuman.html', 'genre': 'Horror'},
    {'title': 'Run', 'img': 'run.png', 'link': '/run.html', 'genre': 'Runner'},
    {'title': 'Assignment', 'img': 'assignment.png', 'link': '/assignment.html', 'genre': 'Horror'},
    {'title': 'Nightmare Escape', 'img': 'Nightmareescape.jpeg', 'link': '/nightmareescape.html', 'genre': 'Endless Runner'},
]

# Playframe Interactive demos, served from static/playables/<slug>.html
PLAYABLES = [
    {'slug': 'arrow-escape', 'title': 'Arrow Escape'},
    {'slug': 'block-clear', 'title': 'Block Clear'},
    {'slug': 'block-n-grid', 'title': 'Block n Grid'},
    {'slug': 'bus-jam', 'title': 'Bus Jam'},
    {'slug': 'gem-swap', 'title': 'Gem Swap'},
    {'slug': 'lemon-stand', 'title': 'Lemon Stand'},
    {'slug': 'magic-sort', 'title': 'Magic Sort'},
    {'slug': 'merge-block', 'title': 'Merge Block'},
    {'slug': 'neon-gates', 'title': 'Neon Gates'},
    {'slug': 'pixel-defense', 'title': 'Pixel Defense'},
    {'slug': 'sky-stack', 'title': 'Sky Stack'},
    {'slug': 'slice-frenzy', 'title': 'Slice Frenzy'},
    {'slug': 'sweet-match', 'title': 'Sweet Match'},
]
