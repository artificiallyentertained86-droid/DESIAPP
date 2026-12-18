"""Print fresh random values for the secrets production needs (JWT_SECRET, IMAGE_ENCRYPTION_KEY).

    python -m scripts.new_secrets >> .env

Keep them out of git. Changing IMAGE_ENCRYPTION_KEY later makes stored photos unreadable.
"""

import base64
import os
import secrets

if __name__ == "__main__":
    print(f"JWT_SECRET={secrets.token_urlsafe(48)}")
    print(f"IMAGE_ENCRYPTION_KEY={base64.b64encode(os.urandom(32)).decode()}")
