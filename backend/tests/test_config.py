import pytest
from pydantic import ValidationError

from app.core.config import DEV_IMAGE_KEY, DEV_JWT_SECRET, Settings


def test_production_refuses_default_jwt_secret():
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(app_env="production", jwt_secret=DEV_JWT_SECRET)


def test_production_accepts_real_secret():
    settings = Settings(
        app_env="production",
        jwt_secret="a-long-random-secret-value-of-40-characters",
        otp_delivery="smtp",
        smtp_host="smtp.example.com",
        smtp_from="no-reply@example.com",
        vision_provider="anthropic",
        vision_model="claude-sonnet-5-5",
        anthropic_api_key="sk-ant-test",
        image_encryption_key=REAL_KEY,
    )
    assert settings.app_env == "production"


REAL_KEY = "q3Kx0b9kS2v8yJ1pW6mT4rN7cE5aH0dZ2uF8gL1iQ3o="
PRODUCTION = dict(
    app_env="production",
    jwt_secret="a-long-random-secret-value-of-40-characters",
    otp_delivery="smtp",
    smtp_host="smtp.example.com",
    smtp_from="no-reply@example.com",
    vision_provider="anthropic",
    vision_model="claude-sonnet-5-5",
    anthropic_api_key="sk-ant-test",
    image_encryption_key=REAL_KEY,
)


def test_production_refuses_the_development_photo_key():
    with pytest.raises(ValidationError, match="IMAGE_ENCRYPTION_KEY"):
        Settings(**{**PRODUCTION, "image_encryption_key": DEV_IMAGE_KEY})


@pytest.mark.parametrize("key", ["not base64!", "c2hvcnQ="])
def test_photo_key_must_be_32_bytes_of_base64(key):
    with pytest.raises(ValidationError, match="IMAGE_ENCRYPTION_KEY"):
        Settings(image_encryption_key=key)


def test_s3_needs_its_settings():
    with pytest.raises(ValidationError, match="S3_BUCKET"):
        Settings(image_store="s3")


@pytest.mark.parametrize("entry", ["dietitian:plaintextpassword", ":scrypt.x", "nobody"])
def test_admin_users_must_be_hashes(entry):
    with pytest.raises(ValidationError, match="ADMIN_USERS"):
        Settings(admin_users=entry)


def test_access_tokens_are_short_lived_by_default():
    assert Settings().access_token_minutes == 15


def test_config_folders_exist():
    settings = Settings()
    for folder in (settings.config_dir, settings.prompts_dir, settings.schemas_dir):
        assert folder.is_dir(), f"missing folder: {folder}"


def test_production_refuses_console_code_delivery():
    with pytest.raises(ValidationError, match="OTP_DELIVERY=console"):
        Settings(app_env="production", jwt_secret="x" * 40, otp_delivery="console")


def test_production_refuses_short_jwt_secret():
    with pytest.raises(ValidationError, match="32\\+ characters"):
        Settings(app_env="production", jwt_secret="short", otp_delivery="console")


def test_smtp_needs_host_and_sender():
    with pytest.raises(ValidationError, match="SMTP_HOST and SMTP_FROM"):
        Settings(otp_delivery="smtp")


def test_production_refuses_fake_vision():
    with pytest.raises(ValidationError, match="VISION_PROVIDER=fake"):
        Settings(
            app_env="production",
            jwt_secret="x" * 40,
            otp_delivery="smtp",
            smtp_host="smtp.example.com",
            smtp_from="no-reply@example.com",
            vision_provider="fake",
        )


def test_anthropic_vision_needs_model_and_key():
    with pytest.raises(ValidationError, match="VISION_MODEL and ANTHROPIC_API_KEY"):
        Settings(vision_provider="anthropic", vision_model="claude-sonnet-5-5")
