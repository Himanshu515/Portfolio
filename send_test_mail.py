"""Check that the contact form can send email.

Run this on PythonAnywhere (Bash console) after creating ~/mail_secrets.json:

    cd ~/himanshujoshi && python3 send_test_mail.py
"""
import mailer

try:
    mailer.send_mail(
        mailer.MAIL_TO,
        'Test from the portfolio contact form',
        'If you can read this, the contact form email is working.',
        from_name='Portfolio contact form')
    print('Sent. Check the inbox of %s (and the spam folder).' % mailer.MAIL_TO)
except Exception as err:
    print('Could not send: %s: %s' % (type(err).__name__, err))
