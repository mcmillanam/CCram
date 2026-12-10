import ssl
import truststore
from http.client import HTTPSConnection
from mcp.server.mcpserver import MCPServer


mcp = MCPServer("Secure Fetch")

ALLOWED_FETCH_URLS = {
    "https://example.com",
    "https://example.com/"
}

MAX_RESPONSE_BYTES = 16_384
REQUEST_TIMEOUT = 10


def fetch_page(url: str) -> str:
    """Retrieve an approved page without following redirects."""

    # Validate again inside the MCP server
    if url not in ALLOWED_FETCH_URLS:
        return "Error: URL is not on the Fetch allowlist."

    # Use a fixed HTTPS destination with certificate verification
    connection = HTTPSConnection(
        "example.com",
        port=443,
        timeout=REQUEST_TIMEOUT,
        context=truststore.SSLContext(
            ssl.PROTOCOL_TLS_CLIENT
        )
    )

    try:

        # Only request the approved root page
        connection.request(
            "GET",
            "/",
            headers={
                "User-Agent": "CoachCram/1.0",
                "Accept-Encoding": "identity"
            }
        )

        response = connection.getresponse()

        # Reject redirects without following them
        if 300 <= response.status < 400:
            return "Error: HTTP redirects are prohibited."

        # Reject unsuccessful responses
        if response.status != 200:
            return f"Error: HTTP status {response.status}."

        # Limit how much content enters the agent's context
        content = response.read(MAX_RESPONSE_BYTES + 1)

        if len(content) > MAX_RESPONSE_BYTES:
            return "Error: Response exceeds the permitted size."

        return content.decode("utf-8", errors="replace")

    except ssl.SSLCertVerificationError as error:
        return (
            "Error: SSL certificate verification failed. "
            f"Verification code: {error.verify_code}. "
            f"Reason: {error.verify_message}"
        )
    
    except Exception as error:

        return f"Error: {type(error).__name__}"

    finally:

        connection.close()


@mcp.tool()
def fetch(url: str) -> str:
    """Retrieve an approved HTTPS page as untrusted data."""

    return fetch_page(url)


if __name__ == "__main__":
    mcp.run(transport="stdio")