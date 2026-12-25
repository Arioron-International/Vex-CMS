"""Command line tools.

    python manage.py run                       start a development server
    python manage.py setup --name "My site" --username owner [--template blog]
    python manage.py upgrade                   after updating: add new tables and columns
    python manage.py backup [FILE]             save the whole site in one zip file
    python manage.py restore FILE              replace the whole site with a backup
    python manage.py password USERNAME         set a new password
    python manage.py two-step-off USERNAME     let someone in who has lost their phone
    python manage.py templates                 list the starter templates
    python manage.py --version                 show which version this is
"""

import argparse
import getpass
import os
import sys

from version import VERSION


def ask_password():
    if os.environ.get("ADMIN_PASSWORD"):
        return os.environ["ADMIN_PASSWORD"]
    first = getpass.getpass("Password (10 characters or more): ")
    if first != getpass.getpass("Again: "):
        sys.exit("The two passwords do not match.")
    return first


def main():
    parser = argparse.ArgumentParser(description="Vex CMS", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    parser.add_argument("--version", action="version", version="Vex CMS " + VERSION)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("--host", default="127.0.0.1")
    run.add_argument("--port", type=int, default=8000)
    new = commands.add_parser("setup")
    new.add_argument("--name", required=True)
    new.add_argument("--username", required=True)
    new.add_argument("--email", default="")
    new.add_argument("--template", default="blank")
    commands.add_parser("upgrade")
    commands.add_parser("templates")
    commands.add_parser("backup").add_argument("file", nargs="?")
    back = commands.add_parser("restore")
    back.add_argument("file")
    back.add_argument("--yes", action="store_true", help="do not ask first")
    commands.add_parser("password").add_argument("username")
    commands.add_parser("two-step-off").add_argument("username")
    args = parser.parse_args()

    from app import create_app
    if args.command == "upgrade":
        from app.setup.upgrade import upgrade
        added = upgrade()
        print("\n".join("+ " + name for name in added) or "Already up to date.")
        return
    app = create_app()
    if args.command == "run":
        from app.setup.install import announce
        announce(app)
        app.run(host=args.host, port=args.port, threaded=True)
        return
    with app.app_context():
        from app.extensions import db
        from app.models import AdminUser
        from app.setup import install
        if args.command == "templates":
            for kit in install.kits():
                print("%-12s %s" % (kit["key"], kit["description"]))
        elif args.command == "setup":
            if install.is_installed():
                sys.exit("This site is already set up.")
            try:
                install.install(args.name, args.username, ask_password(), args.template, args.email)
            except install.SetupError as problem:
                sys.exit(str(problem))
            install.forget_code(app)
            print("Done. Sign in at /admin")
        elif args.command in ("backup", "restore"):
            from app.setup import backup
            folder = os.path.join(app.instance_path, "backups")
            try:
                if args.command == "backup":
                    print("Saved " + backup.save(args.file or os.path.join(folder, backup.file_name())))
                    return
                if not backup.is_empty():
                    if not args.yes and input("This replaces everything on the site. Type yes to go on: ").strip().lower() != "yes":
                        sys.exit("Nothing was changed.")
                    print("The site as it was: " + backup.save(os.path.join(folder, "before-restore-" + backup.file_name())))
                backup.restore(args.file)
            except backup.BackupError as problem:
                sys.exit(str(problem))
            install.forget_code(app)
            print("Restored. Restart the site, then sign in with an account from the backup.")
        elif args.command == "password":
            user = AdminUser.query.filter_by(username=args.username).first() or sys.exit("No such user.")
            password = ask_password()
            if len(password) < 10:
                sys.exit("The password needs at least 10 characters.")
            user.set_password(password)
            db.session.commit()
            print("Password changed.")
        elif args.command == "two-step-off":
            from app.auth import two_step
            user = AdminUser.query.filter_by(username=args.username).first() or sys.exit("No such user.")
            two_step.turn_off(user)
            db.session.commit()
            print("Two-step sign-in is off for %s." % user.username)


if __name__ == "__main__":
    main()
