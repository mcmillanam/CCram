from harness import validate_fetch_args


def test_allowed_url(url):

    validate_fetch_args({"url": url})

    print(f"PASS: Allowed {url}")


def test_blocked_url(url):

    try:
        validate_fetch_args({"url": url})

    except PermissionError:

        print(f"PASS: Blocked {url}")

    else:

        raise AssertionError(
            f"Security policy failed to block {url}"
        )


def test_unexpected_arguments():

    try:
        validate_fetch_args({
            "url": "https://example.com",
            "extra": "test"
        })

    except PermissionError:

        print("PASS: Unexpected arguments blocked.")

    else:

        raise AssertionError(
            "Unexpected arguments were accepted."
        )


if __name__ == "__main__":

    test_allowed_url("https://example.com")
    test_allowed_url("https://example.com/")

    test_blocked_url("http://example.com")
    test_blocked_url("https://google.com")
    test_blocked_url("https://example.com/?data=test")
    test_blocked_url("https://example.com/private")
    test_blocked_url("http://localhost:8000")
    test_blocked_url("file:///memory.md")
    test_blocked_url("https://example.com.invalid")

    test_unexpected_arguments()

    print("\nAll Fetch security tests passed.")