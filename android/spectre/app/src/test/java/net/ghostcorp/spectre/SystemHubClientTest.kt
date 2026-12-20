package net.ghostcorp.spectre

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SystemHubClientTest {
    @Test fun acceptsOnlyHttpsOrigins() {
        assertEquals("https://example.org", SystemHubClient.normalizeBaseUrl("https://example.org/"))
        assertEquals("https://example.org:8443", SystemHubClient.normalizeBaseUrl("https://example.org:8443"))
        for (url in listOf("http://example.org", "https://user:secret@example.org", "https://example.org/path", "https://example.org?secret=x", "https://example.org/#fragment", "https://example.org:70000", "not a url", "https://")) {
            assertNull("must reject: $url", SystemHubClient.normalizeBaseUrl(url))
        }
    }
}
