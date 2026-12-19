from app.engine import manifest, validate_name, validate_repo_url


def test_valid_repo():
    assert validate_repo_url("https://github.com/user/my-repo")


def test_invalid_repo_other_site():
    assert not validate_repo_url("https://evil.com/user/repo")


def test_invalid_repo_injection():
    assert not validate_repo_url("https://github.com/user/repo; rm -rf /")


def test_valid_name():
    assert validate_name("my-app-1")


def test_invalid_name_uppercase():
    assert not validate_name("MyApp")


def test_invalid_name_short():
    assert not validate_name("a")


def test_manifest_contains_host_and_image():
    y = manifest("demo", "user/dh-demo:1", 80)
    assert "demo." in y and "user/dh-demo:1" in y
