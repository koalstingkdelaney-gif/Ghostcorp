package net.ghostcorp.spectre

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.json.JSONObject
import java.net.URI
import java.net.URL
import java.net.URLEncoder
import java.nio.charset.StandardCharsets
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import javax.net.ssl.HttpsURLConnection

internal data class InstallationCredential(val installationId: String, val token: String)

internal object InstallationCredentialStore {
    private const val PREFS = "spectre_installation_secure"
    private const val KEY_ALIAS = "ghostcorp.spectre.installation.v1"
    private const val ID_KEY = "installation_id"
    private const val IV_KEY = "token_iv"
    private const val DATA_KEY = "token_ciphertext"

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        val existing = store.getKey(KEY_ALIAS, null)
        if (existing is SecretKey) return existing

        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build()
        )
        return generator.generateKey()
    }

    fun save(context: Context, installationId: String, token: String) {
        require(installationId.isNotBlank() && token.isNotBlank())
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key())
        val ciphertext = cipher.doFinal(token.toByteArray(StandardCharsets.UTF_8))
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putString(ID_KEY, installationId)
            .putString(IV_KEY, Base64.encodeToString(cipher.iv, Base64.NO_WRAP))
            .putString(DATA_KEY, Base64.encodeToString(ciphertext, Base64.NO_WRAP))
            .apply()
    }

    fun load(context: Context): InstallationCredential? {
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val id = prefs.getString(ID_KEY, null) ?: return null
        val ivText = prefs.getString(IV_KEY, null) ?: return null
        val dataText = prefs.getString(DATA_KEY, null) ?: return null
        return try {
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            val iv = Base64.decode(ivText, Base64.NO_WRAP)
            val encrypted = Base64.decode(dataText, Base64.NO_WRAP)
            cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, iv))
            val token = String(cipher.doFinal(encrypted), StandardCharsets.UTF_8)
            InstallationCredential(id, token).takeIf { token.isNotBlank() }
        } catch (_: Exception) {
            null
        }
    }

    fun clear(context: Context) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().clear().apply()
        try {
            KeyStore.getInstance("AndroidKeyStore").apply {
                load(null)
                if (containsAlias(KEY_ALIAS)) deleteEntry(KEY_ALIAS)
            }
        } catch (_: Exception) { }
    }
}

internal object SystemHubClient {
    fun health(baseUrl: String): Boolean {
        val response = request(baseUrl, "GET", "/health", null, null)
        return response.optBoolean("ok", false)
    }

    fun normalizeBaseUrl(raw: String): String? {
        return try {
            val uri = URI(raw.trim())
            if (!uri.scheme.equals("https", ignoreCase = true) ||
                uri.host.isNullOrBlank() ||
                (uri.port != -1 && uri.port !in 1..65535) ||
                uri.userInfo != null ||
                uri.query != null ||
                uri.fragment != null ||
                (uri.path.isNotEmpty() && uri.path != "/")
            ) return null
            uri.toASCIIString().trimEnd('/')
        } catch (_: Exception) {
            null
        }
    }

    fun enroll(baseUrl: String, pairingCode: String, appVersion: String): InstallationCredential {
        val payload = JSONObject()
            .put("pairing_code", pairingCode.trim())
            .put("display_name", "GhostCorp Spectre Android")
            .put("platform", "android")
            .put("app_version", appVersion)
            .put("channel", "stable")
            .put("consent", true)
        val response = request(
            baseUrl,
            "POST",
            "/api/system-hub/installations/enroll",
            payload,
            null
        )
        return InstallationCredential(
            response.getString("installation_id"),
            response.getString("installation_token")
        )
    }

    fun heartbeat(baseUrl: String, credential: InstallationCredential, appVersion: String) {
        val payload = JSONObject()
            .put("installation_id", credential.installationId)
            .put("state", "active")
            .put("app_version", appVersion)
        val response = request(
            baseUrl,
            "POST",
            "/api/system-hub/installations/heartbeat",
            payload,
            credential.token
        )
        if (!response.optBoolean("accepted", false)) {
            throw IllegalStateException("System Hub did not accept the heartbeat")
        }
    }

    fun remove(baseUrl: String, credential: InstallationCredential) {
        val id = URLEncoder.encode(credential.installationId, StandardCharsets.UTF_8.name())
        val response = request(
            baseUrl,
            "DELETE",
            "/api/system-hub/installations/me?installation_id=$id",
            null,
            credential.token
        )
        if (!response.optBoolean("removed", false)) {
            throw IllegalStateException("System Hub did not confirm device removal")
        }
    }

    private fun request(
        baseUrl: String,
        method: String,
        path: String,
        body: JSONObject?,
        installationToken: String?
    ): JSONObject {
        val connection = (URL(baseUrl + path).openConnection() as HttpsURLConnection).apply {
            requestMethod = method
            instanceFollowRedirects = false
            connectTimeout = 12_000
            readTimeout = 12_000
            setRequestProperty("Accept", "application/json")
            if (installationToken != null) setRequestProperty("X-Installation-Token", installationToken)
            if (body != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
            }
        }
        try {
            if (body != null) {
                connection.outputStream.use {
                    it.write(body.toString().toByteArray(StandardCharsets.UTF_8))
                }
            }
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val responseText = stream?.bufferedReader(StandardCharsets.UTF_8)?.use { it.readText() }.orEmpty()
            if (status !in 200..299) {
                throw IllegalStateException("System Hub returned HTTP $status")
            }
            return if (responseText.isBlank()) JSONObject() else JSONObject(responseText)
        } finally {
            connection.disconnect()
        }
    }
}
