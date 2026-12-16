import flask
import logging
import requests  # noqa: F401

from art17 import models

logger = logging.getLogger(__name__)


def set_user(user_id, is_ldap_user=False):
    user = models.db.session.get(models.RegisteredUser, user_id)
    flask.g.user_credentials = {
        "user_id": user_id,
        "is_ldap_user": is_ldap_user,
    }
    if user is None:
        logger.warning("Autheticated user %r not found in database", user_id)
    elif user.is_ldap != is_ldap_user:
        logger.warning(
            "Mix-up between LDAP and non-LDAP users: " "Ldap says %r, database says %r",
            is_ldap_user,
            user.is_ldap,
        )
    else:
        if user.is_active:
            flask.g.user = user
        else:
            logger.warning("User %r is marked as inactive", user_id)
