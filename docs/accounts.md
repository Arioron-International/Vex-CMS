# Accounts and sign-in

[Back to the front page](../README.md)

## Staff roles

| Role | Publish pages and content | Design, settings and custom code | Manage users |
| --- | :---: | :---: | :---: |
| Super Administrator | Yes | Yes | Yes |
| Administrator | Yes | Yes | Yes |
| Editor | Yes | No | No |
| Author, Reviewer, Researcher, Media Manager, SEO Manager, Analyst | No | No | No |

Only the Super Administrator can make backups or change another Super
Administrator.

## Two-step sign-in

Each person can turn it on in **My account**. Signing in then needs a code from
an authenticator app as well as the password. Ten recovery codes cover a lost
phone. If those are gone too, the Super Administrator can turn it off for that
person in **Users**, or on the server:

```bash
.venv/bin/python manage.py two-step-off USERNAME
```

With Docker:

```bash
docker compose exec site python manage.py two-step-off USERNAME
```

Codes depend on the time, so the server's clock must be right.

**Sign out other devices** in **My account** ends every other sign-in for that
person. Changing a password, turning on two-step sign-in and restoring a backup
do the same.

## When someone leaves

**Disable account** in **Users** signs them out at once and stops them signing
in. What they made stays, and the account can be enabled again. Administrators
can do this for everyone except Super Administrators.
