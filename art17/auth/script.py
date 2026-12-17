import click
from flask.cli import AppGroup

from art17 import models

user_manager = AppGroup("user")


@user_manager.command()
def ls():
    for user in models.RegisteredUser.query:
        print(f"{user.id} <{user.email}>")


@user_manager.command()
@click.argument("user_id")
def activate(user_id):
    from art17.auth.common import set_user_active

    user = models.db.session.get(models.RegisteredUser, user_id)
    set_user_active(user, True)
    print(f"user {user.id} has been activated")


@user_manager.command()
@click.argument("user_id")
def deactivate(user_id):
    from art17.auth.common import set_user_active

    user = models.db.session.get(models.RegisteredUser, user_id)
    set_user_active(user, False)
    print(f"user {user.id} has been deactivated")


@user_manager.command()
@click.argument("user_id")
def remove(user_id):
    user = models.db.session.get(models.RegisteredUser, user_id)
    models.db.session.delete(user)
    models.db.session.commit()


@user_manager.command()
@click.argument("user_id")
def info(user_id):
    user = models.db.session.get(models.RegisteredUser, user_id)
    print(user.id)
    print(f"name: {user.name}")
    print(f"active: {user.active}")
    print(f"ldap: {user.is_ldap}")
    print("roles:", [r.name for r in user.roles])


@user_manager.command()
@click.argument("user_id")
def reset_password(user_id):
    from getpass import getpass

    from art17.auth.security import encrypt_password

    user = models.db.session.get(models.RegisteredUser, user_id)
    if user.is_ldap:
        print("Can't change password for EIONET users")
        return
    plaintext_password = getpass("new password: ")
    user.password = encrypt_password(plaintext_password)
    models.db.session.commit()
    print(f"password for {user_id} has been changed")


role_manager = AppGroup("role")


@role_manager.command("ls")
def role_ls():
    for role in models.Role.query:
        print(f"{role.name}: {role.description}")


@role_manager.command()
@click.argument("role")
def members(role):
    role_ob = models.Role.query.filter_by(name=role).first()
    if role_ob is None:
        print(f"No such role {role}")
        return
    for user in role_ob.users:
        print(f"{user.id} <{user.email}>")
