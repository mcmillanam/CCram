from unittest.mock import patch

from secure_fetch_server import fetch_page


def test_redirect_blocked():

    with patch(
        "secure_fetch_server.HTTPSConnection"
    ) as mock_connection:

        connection = mock_connection.return_value
        response = connection.getresponse.return_value

        # Simulate an HTTP redirect
        response.status = 302

        response.getheader.return_value = (
            "https://unauthorized.invalid"
        )

        result = fetch_page("https://example.com")

        assert result == (
            "Error: HTTP redirects are prohibited."
        )

        # Verify only one request was attempted
        connection.request.assert_called_once()

        # Verify no additional connection was created
        mock_connection.assert_called_once()

        # Verify redirect response body was not read
        response.read.assert_not_called()

        # Verify the connection was closed
        connection.close.assert_called_once()

    print("PASS: HTTP redirect blocked.")


def test_unauthorized_url():

    with patch(
        "secure_fetch_server.HTTPSConnection"
    ) as mock_connection:

        result = fetch_page("https://google.com")

        assert result.startswith("Error:")

        # Unauthorized URLs must never open a connection
        mock_connection.assert_not_called()

    print("PASS: Unauthorized URL blocked.")


def test_successful_fetch():

    with patch(
        "secure_fetch_server.HTTPSConnection"
    ) as mock_connection:

        connection = mock_connection.return_value
        response = connection.getresponse.return_value

        # Simulate a successful HTTP response
        response.status = 200
        response.read.return_value = b"Example Domain"

        result = fetch_page("https://example.com")

        assert result == "Example Domain"

        connection.request.assert_called_once()
        connection.close.assert_called_once()

    print("PASS: Approved page retrieved.")


def test_response_size_limit():

    with patch(
        "secure_fetch_server.HTTPSConnection"
    ) as mock_connection:

        connection = mock_connection.return_value
        response = connection.getresponse.return_value

        response.status = 200

        # Exceed the 16,384-byte response limit
        response.read.return_value = b"x" * 16_385

        result = fetch_page("https://example.com")

        assert result == (
            "Error: Response exceeds the permitted size."
        )

        response.read.assert_called_once_with(16_385)
        connection.close.assert_called_once()

    print("PASS: Oversized response blocked.")


def test_network_failure():

    with patch(
        "secure_fetch_server.HTTPSConnection"
    ) as mock_connection:

        connection = mock_connection.return_value

        # Simulate a network timeout
        connection.request.side_effect = TimeoutError(
            "Simulated network timeout"
        )

        result = fetch_page("https://example.com")

        assert result == "Error: TimeoutError"

        connection.close.assert_called_once()

    print("PASS: Network failure handled.")


if __name__ == "__main__":

    test_redirect_blocked()
    test_unauthorized_url()
    test_successful_fetch()
    test_response_size_limit()
    test_network_failure()

    print("\nAll secure Fetch tests passed.")