import bcrypt


def hash_password(password):

    hashed = bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt()
    )

    return hashed.decode("utf-8")


def verify_password(
    password,
    hashed
):
    # Las cuentas creadas con Google no tienen contraseña: nunca validan.
    if not isinstance(password, str) or not isinstance(hashed, str) or not hashed:
        return False

    try:
        return bcrypt.checkpw(
            password.encode("utf-8"),
            hashed.encode("utf-8")
        )
    except ValueError:
        return False
