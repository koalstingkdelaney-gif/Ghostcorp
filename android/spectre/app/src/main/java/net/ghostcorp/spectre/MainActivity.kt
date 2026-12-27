package net.ghostcorp.spectre

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Looper
import android.speech.RecognizerIntent
import android.widget.Toast
import org.json.JSONArray
import java.io.ByteArrayOutputStream
import java.nio.charset.StandardCharsets
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import java.util.Locale
import java.util.Date
import java.util.concurrent.Executors

private const val OWNER_PORTAL = "https://ghostcorpnet.com"
private const val SCANNER_DIRECTORY = "https://status.broadcastify.com/listen/ctid/713"
private const val PREFS = "spectre_local"
private const val SYSTEM_HUB_URL_KEY = "system_hub_base_url"
private const val LEGACY_NOTES_KEY = "voice_notes"

private enum class Module(val label: String, val glyph: String) {
    HOME("Home", "⌂"), JARVIS("Jarvis", "✧"), MAPS("Maps", "◎"),
    RADAR("Radar", "⌁"), HIVE("Hive", "◇"), CAMERA("Camera", "▣"), DEVICE("Device", "⌘")
}

class MainActivity : ComponentActivity() {
    private var cameraGranted by mutableStateOf(false)
    private var locationStatus by mutableStateOf("Location not requested")
    private var voiceNotes by mutableStateOf(listOf<String>())
    private var apiBaseUrl by mutableStateOf("")
    private var backendStatus by mutableStateOf("Not checked; enter an approved HTTPS backend and tap Check")
    private var backgroundHealthStatus by mutableStateOf("Disabled")
    private var deviceStatus by mutableStateOf("Not enrolled")
    private var deviceEnrolled by mutableStateOf(false)
    private var deviceBusy by mutableStateOf(false)
    private val deviceExecutor = Executors.newSingleThreadExecutor()

    private val cameraPermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) {
        cameraGranted = it
    }
    private val locationPermission = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { grants ->
        if (grants[android.Manifest.permission.ACCESS_FINE_LOCATION] == true || grants[android.Manifest.permission.ACCESS_COARSE_LOCATION] == true) {
            fetchCurrentLocation()
        } else {
            locationStatus = "Location permission denied. No location was collected."
        }
    }
    private val exportNotesLauncher = registerForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        if (uri != null) exportLocalNotes(uri)
    }
    private val importNotesLauncher = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) importLocalNotes(uri)
    }
    private val voiceNoteLauncher = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        if (result.resultCode == RESULT_OK) {
            val spoken = result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()?.trim()
            if (!spoken.isNullOrBlank()) {
                voiceNotes = (listOf(spoken.take(4000)) + voiceNotes).take(100)
                LocalNoteStore.save(this, voiceNotes)
                Toast.makeText(this, "Voice note saved on this device", Toast.LENGTH_SHORT).show()
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        cameraGranted = ContextCompat.checkSelfPermission(this, android.Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED
        val localPrefs = getSharedPreferences(PREFS, MODE_PRIVATE)
        voiceNotes = LocalNoteStore.load(this)
        if (voiceNotes.isEmpty()) {
            val legacyNotes = localPrefs.getString(LEGACY_NOTES_KEY, null)
            if (!legacyNotes.isNullOrBlank()) {
                voiceNotes = legacyNotes.split("\n---NOTE---\n")
                    .filter { it.isNotBlank() }
                    .take(100)
                    .map { it.take(4000) }
                try {
                    LocalNoteStore.save(this, voiceNotes)
                    localPrefs.edit().remove(LEGACY_NOTES_KEY).apply()
                } catch (_: Exception) {
                    // Keep the legacy copy if secure migration cannot complete.
                }
            }
        }
        apiBaseUrl = localPrefs.getString(SYSTEM_HUB_URL_KEY, "").orEmpty()
        refreshBackgroundHealthStatus()
        localPrefs.edit().putString(SYSTEM_HUB_URL_KEY, apiBaseUrl).apply()
        deviceEnrolled = InstallationCredentialStore.load(this) != null
        deviceStatus = if (deviceEnrolled) "Installation credential is stored in Android Keystore" else "This phone is not enrolled"
        setContent {
            MaterialTheme(colorScheme = darkColorScheme(
                primary = Color(0xFF75E0C0), secondary = Color(0xFF83B7FF),
                background = Color(0xFF0C1018), surface = Color(0xFF1B2634)
            )) {
                SpectreApp(
                    network = networkSummary(this@MainActivity), backendStatus = backendStatus,
                    backgroundHealthStatus = backgroundHealthStatus, cameraGranted = cameraGranted,
                    notes = voiceNotes,
                    locationStatus = locationStatus,
                    onRequestLocation = { requestLocation() },
                    onRequestCamera = { cameraPermission.launch(android.Manifest.permission.CAMERA) },
                    onVoiceNote = { startVoiceNote() },
                    onOpenScanner = { openExternal(SCANNER_DIRECTORY) },
                    onOwnerSignIn = { openExternal("$OWNER_PORTAL/auth/github/start") },
                    onOpenLocalChat = { openExternal("https://ghostcorpnet.com/vr/chat.html") },
                    onOpenVrWorld = { openExternal("$OWNER_PORTAL/vr/") },
                    onOpenPairingPage = { openExternal("$OWNER_PORTAL/device-pairing.html") },
                    apiBaseUrl = apiBaseUrl,
                    deviceStatus = deviceStatus,
                    deviceEnrolled = deviceEnrolled,
                    deviceBusy = deviceBusy,
                    onCheckBackend = { checkBackendConnection() },
                    onApiBaseUrlChange = { value ->
                        apiBaseUrl = value
                        localPrefs.edit().putString(SYSTEM_HUB_URL_KEY, value).apply()
                    },
                    onEnrollDevice = { code, consent -> enrollDevice(code, consent) },
                    onDeviceHeartbeat = { sendDeviceHeartbeat() },
                    onRemoveDevice = { removeDevice() },
                    onSaveNote = { note ->
                        voiceNotes = (listOf(note.trim().take(4000)) + voiceNotes).take(100)
                        LocalNoteStore.save(this@MainActivity, voiceNotes)
                    },
                    onDeleteNotes = {
                        voiceNotes = emptyList()
                        LocalNoteStore.clear(this@MainActivity)
                    },
                    onExportNotes = { exportNotesLauncher.launch("ghostcorp-spectre-notes.json") },
                    onImportNotes = { importNotesLauncher.launch(arrayOf("application/json", "text/json")) }
                )
            }
        }
        // Cancel a job left by an earlier preview. No automatic network requests.
        SpectreBackgroundWork.cancel(this)
    }

    override fun onResume() {
        super.onResume()
        refreshBackgroundHealthStatus()
    }

    private fun refreshBackgroundHealthStatus() {
        val prefs = getSharedPreferences(PREFS, MODE_PRIVATE)
        val result = prefs.getString(BACKEND_HEALTH_LAST_RESULT_KEY, null)
        val checkedAt = prefs.getLong(BACKEND_HEALTH_LAST_CHECKED_KEY, 0L)
        backgroundHealthStatus = if (result == null || checkedAt <= 0L) {
            "Disabled"
        } else {
            "$result • ${Date(checkedAt)}"
        }
    }

    private fun checkBackendConnection() {
        val base = SystemHubClient.normalizeBaseUrl(apiBaseUrl)
        if (base == null) {
            backendStatus = "Backend URL is invalid"
            return
        }
        backendStatus = "Checking GhostCorp…"
        deviceExecutor.execute {
            try {
                val healthy = SystemHubClient.health(base)
                runOnUiThread {
                    backendStatus = if (healthy) "Connected • backend health verified" else "Backend responded but health was not confirmed"
                }
            } catch (error: Exception) {
                runOnUiThread {
                    backendStatus = "Unreachable • check the approved backend and try again"
                }
            }
        }
    }

    private fun requestLocation() {
        val fine = ContextCompat.checkSelfPermission(this, android.Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
        val coarse = ContextCompat.checkSelfPermission(this, android.Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED
        if (fine || coarse) {
            fetchCurrentLocation()
        } else {
            locationPermission.launch(arrayOf(
                android.Manifest.permission.ACCESS_FINE_LOCATION,
                android.Manifest.permission.ACCESS_COARSE_LOCATION
            ))
        }
    }

    private fun fetchCurrentLocation() {
        val fine = ContextCompat.checkSelfPermission(this, android.Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
        val coarse = ContextCompat.checkSelfPermission(this, android.Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED
        if (!fine && !coarse) {
            locationStatus = "Location permission is required."
            return
        }
        val manager = getSystemService(Context.LOCATION_SERVICE) as LocationManager
        val candidates = if (fine) listOf(LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER)
                         else listOf(LocationManager.NETWORK_PROVIDER)
        val provider = candidates.firstOrNull { name ->
            try { manager.isProviderEnabled(name) } catch (_: Exception) { false }
        }
        if (provider == null) {
            locationStatus = "No permitted location provider is currently enabled."
            return
        }
        locationStatus = "Requesting a one-time location fix…"
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            try {
                manager.getCurrentLocation(provider, null, ContextCompat.getMainExecutor(this)) { location ->
                    if (location == null) {
                        locationStatus = "No current location fix. Try again where the phone has a clearer signal."
                    } else {
                        showLocation(location, "current fix")
                    }
                }
            } catch (_: SecurityException) {
                locationStatus = "Location permission was not available."
            } catch (error: Exception) {
                locationStatus = "Location unavailable: " + (error.message ?: "provider error")
            }
        } else {
            try {
                val last = manager.getLastKnownLocation(provider)
                if (last != null) showLocation(last, "last known")
                manager.requestSingleUpdate(provider, object : LocationListener {
                    override fun onLocationChanged(location: Location) {
                        manager.removeUpdates(this)
                        showLocation(location, "current fix")
                    }
                    @Deprecated("Deprecated in Android")
                    override fun onStatusChanged(provider: String?, status: Int, extras: Bundle?) { }
                    override fun onProviderEnabled(provider: String) { }
                    override fun onProviderDisabled(provider: String) { }
                }, Looper.getMainLooper())
            } catch (_: SecurityException) {
                locationStatus = "Location permission was not available."
            } catch (error: Exception) {
                locationStatus = "Location unavailable: " + (error.message ?: "provider error")
            }
        }
    }

    private fun showLocation(location: Location, source: String) {
        val accuracy = if (location.hasAccuracy()) "±${location.accuracy.toInt()} m" else "accuracy unavailable"
        locationStatus = String.format(
            Locale.US,
            "%s: %.5f, %.5f • %s • kept on this phone",
            source, location.latitude, location.longitude, accuracy
        )
    }

    private fun exportLocalNotes(uri: Uri) {
        try {
            val json = JSONArray()
            voiceNotes.take(100).forEach { json.put(it.take(4000)) }
            val bytes = json.toString(2).toByteArray(StandardCharsets.UTF_8)
            contentResolver.openOutputStream(uri)?.use { it.write(bytes) }
                ?: throw IllegalStateException("Could not open the selected export destination")
            Toast.makeText(this, "Local notes exported as a plaintext JSON file", Toast.LENGTH_LONG).show()
        } catch (error: Exception) {
            Toast.makeText(this, "Note export failed: " + (error.message ?: "file error"), Toast.LENGTH_LONG).show()
        }
    }

    private fun importLocalNotes(uri: Uri) {
        try {
            val bytes = contentResolver.openInputStream(uri)?.use { input ->
                val output = ByteArrayOutputStream()
                val buffer = ByteArray(8192)
                var total = 0
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    total += count
                    if (total > 1_000_000) throw IllegalArgumentException("Import file exceeds 1 MB")
                    output.write(buffer, 0, count)
                }
                output.toByteArray()
            } ?: throw IllegalStateException("Could not open the selected import file")
            val json = JSONArray(String(bytes, StandardCharsets.UTF_8))
            if (json.length() > 1000) throw IllegalArgumentException("Import contains too many entries")
            val imported = (0 until json.length()).mapNotNull { index ->
                (json.opt(index) as? String)?.trim()?.takeIf { it.isNotBlank() }?.take(4000)
            }
            voiceNotes = (imported + voiceNotes).distinct().take(100)
            LocalNoteStore.save(this, voiceNotes)
            Toast.makeText(this, "Notes imported and encrypted on this device", Toast.LENGTH_LONG).show()
        } catch (error: Exception) {
            Toast.makeText(this, "Note import failed: " + (error.message ?: "invalid JSON"), Toast.LENGTH_LONG).show()
        }
    }

    private fun startVoiceNote() {
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_PROMPT, "Dictate a GhostCorp voice note")
            putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
        }
        try { voiceNoteLauncher.launch(intent) }
        catch (_: ActivityNotFoundException) {
            Toast.makeText(this, "No speech recognition service is installed", Toast.LENGTH_LONG).show()
        }
    }

    private fun openExternal(url: String) {
        startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
    }

    private fun enrollDevice(pairingCode: String, consent: Boolean) {
        val base = SystemHubClient.normalizeBaseUrl(apiBaseUrl)
        if (base == null) {
            deviceStatus = "Enter the HTTPS origin of the deployed GhostCorp backend."
            return
        }
        if (!consent) {
            deviceStatus = "Enrollment requires your explicit consent."
            return
        }
        if (pairingCode.trim().length < 20) {
            deviceStatus = "Enter a valid one-use owner pairing code."
            return
        }
        deviceBusy = true
        deviceStatus = "Requesting owner-approved enrollment…"
        deviceExecutor.execute {
            try {
                val credential = SystemHubClient.enroll(base, pairingCode, BuildConfig.VERSION_NAME)
                InstallationCredentialStore.save(this, credential.installationId, credential.token)
                runOnUiThread {
                    apiBaseUrl = base
                    deviceEnrolled = true
                    deviceBusy = false
                    deviceStatus = "Enrolled. Installation credential is protected by Android Keystore."
                }
            } catch (error: Exception) {
                runOnUiThread {
                    deviceBusy = false
                    deviceStatus = "Enrollment failed: " + (error.message ?: "connection error")
                }
            }
        }
    }

    private fun sendDeviceHeartbeat() {
        val base = SystemHubClient.normalizeBaseUrl(apiBaseUrl)
        val credential = InstallationCredentialStore.load(this)
        if (base == null || credential == null) {
            deviceStatus = "No valid HTTPS backend or enrolled device credential."
            deviceEnrolled = false
            return
        }
        deviceBusy = true
        deviceStatus = "Sending a user-requested heartbeat…"
        deviceExecutor.execute {
            try {
                SystemHubClient.heartbeat(base, credential, BuildConfig.VERSION_NAME)
                runOnUiThread {
                    deviceBusy = false
                    deviceStatus = "Heartbeat accepted by GhostCorp System Hub."
                }
            } catch (error: Exception) {
                runOnUiThread {
                    deviceBusy = false
                    deviceStatus = "Heartbeat failed: " + (error.message ?: "connection error")
                }
            }
        }
    }

    private fun removeDevice() {
        val base = SystemHubClient.normalizeBaseUrl(apiBaseUrl)
        val credential = InstallationCredentialStore.load(this)
        if (base == null || credential == null) {
            deviceStatus = "No valid HTTPS backend or enrolled device credential."
            return
        }
        deviceBusy = true
        deviceStatus = "Requesting removal of this installation…"
        deviceExecutor.execute {
            try {
                SystemHubClient.remove(base, credential)
                InstallationCredentialStore.clear(this)
                runOnUiThread {
                    deviceEnrolled = false
                    deviceBusy = false
                    deviceStatus = "Device removed and local credential erased."
                }
            } catch (error: Exception) {
                runOnUiThread {
                    deviceBusy = false
                    deviceStatus = "Removal failed: " + (error.message ?: "connection error")
                }
            }
        }
    }

    override fun onDestroy() {
        deviceExecutor.shutdownNow()
        super.onDestroy()
    }
}

@Composable
private fun SpectreApp(
    network: String, backendStatus: String, backgroundHealthStatus: String,
    cameraGranted: Boolean, notes: List<String>, locationStatus: String,
    onRequestLocation: () -> Unit,
    onRequestCamera: () -> Unit, onVoiceNote: () -> Unit,
    onOpenScanner: () -> Unit, onOwnerSignIn: () -> Unit, onOpenLocalChat: () -> Unit, onOpenVrWorld: () -> Unit, onOpenPairingPage: () -> Unit,
    apiBaseUrl: String, deviceStatus: String, deviceEnrolled: Boolean, deviceBusy: Boolean,
    onApiBaseUrlChange: (String) -> Unit, onCheckBackend: () -> Unit, onEnrollDevice: (String, Boolean) -> Unit,
    onDeviceHeartbeat: () -> Unit, onRemoveDevice: () -> Unit,
    onSaveNote: (String) -> Unit, onDeleteNotes: () -> Unit,
    onExportNotes: () -> Unit, onImportNotes: () -> Unit
) {
    var selected by remember { mutableStateOf(Module.HOME) }
    Scaffold(
        containerColor = Color(0xFF0C1018),
        bottomBar = {
            NavigationBar(containerColor = Color(0xFF121B27)) {
                Module.entries.forEach { module ->
                    NavigationBarItem(
                        selected = selected == module, onClick = { selected = module },
                        icon = { Text(module.glyph, color = if (selected == module) Color(0xFF75E0C0) else Color.LightGray) },
                        label = { Text(module.label) },
                        colors = NavigationBarItemDefaults.colors(
                            selectedIconColor = Color(0xFF75E0C0), selectedTextColor = Color(0xFF75E0C0),
                            indicatorColor = Color(0xFF263B49), unselectedTextColor = Color.LightGray
                        )
                    )
                }
            }
        }
    ) { padding ->
        Column(
            Modifier.fillMaxSize().padding(padding).verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            Text("GHOSTCORP SPECTRE", style = MaterialTheme.typography.headlineSmall, color = Color(0xFF75E0C0))
            Text("OWNER APP PREVIEW • ANDROID", color = Color.LightGray, style = MaterialTheme.typography.labelMedium)
            when (selected) {
                Module.HOME -> HomeScreen(network, backendStatus, backgroundHealthStatus, onOwnerSignIn)
                Module.JARVIS -> JarvisScreen(notes, onVoiceNote, onSaveNote, onDeleteNotes, onExportNotes, onImportNotes, onOpenLocalChat)
                Module.MAPS -> MapsScreen(locationStatus, onRequestLocation, onOpenVrWorld)
                Module.RADAR -> RadarScreen(locationStatus, onRequestLocation, onOpenScanner)
                Module.HIVE -> HiveScreen()
                Module.CAMERA -> CameraScreen(cameraGranted, onRequestCamera)
                Module.DEVICE -> DeviceScreen(apiBaseUrl, deviceStatus, deviceEnrolled, deviceBusy, onApiBaseUrlChange, onCheckBackend, onEnrollDevice, onDeviceHeartbeat, onRemoveDevice, onOpenPairingPage)
            }
            Text("Spectre " + BuildConfig.VERSION_NAME + " • Private preview • Service connections are shown only when verified", color = Color.Gray, style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
private fun DeviceScreen(
    apiBaseUrl: String,
    deviceStatus: String,
    deviceEnrolled: Boolean,
    deviceBusy: Boolean,
    onApiBaseUrlChange: (String) -> Unit,
    onCheckBackend: () -> Unit,
    onEnrollDevice: (String, Boolean) -> Unit,
    onDeviceHeartbeat: () -> Unit,
    onRemoveDevice: () -> Unit,
    onOpenPairingPage: () -> Unit
) {
    var pairingCode by remember { mutableStateOf("") }
    var consent by remember { mutableStateOf(false) }
    SectionCard("Connect this phone to GhostCorp", "Enrollment uses a short-lived one-use code created by an authenticated owner session. It grants installation heartbeat/removal only, not access to private business data.") {
        OutlinedTextField(
            value = apiBaseUrl,
            onValueChange = onApiBaseUrlChange,
            modifier = Modifier.fillMaxWidth(),
            label = { Text("GhostCorp backend HTTPS origin") },
            placeholder = { Text("https://your-backend.example") },
            singleLine = true
        )
        OutlinedButton(onClick = onCheckBackend) { Text("Check backend health") }
        Text("Only enter the verified GhostCorp backend origin. Your one-use pairing code and installation credential are sent to this host over HTTPS.", color = Color.LightGray, style = MaterialTheme.typography.bodySmall)
        if (!deviceEnrolled) {
            OutlinedTextField(
                value = pairingCode,
                onValueChange = { if (it.length <= 128) pairingCode = it },
                modifier = Modifier.fillMaxWidth(),
                label = { Text("One-use owner pairing code") },
                singleLine = true
            )
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Checkbox(checked = consent, onCheckedChange = { consent = it })
                Text("I consent to register this app installation and send a heartbeat only when I request one.", color = Color.LightGray, style = MaterialTheme.typography.bodySmall)
            }
            Button(
                onClick = { onEnrollDevice(pairingCode, consent); pairingCode = "" },
                enabled = false // Backend pairing routes are not present in this branch.
            ) { Text(if (deviceBusy) "Connecting…" else "Enroll this phone") }
            Text("Enrollment is disabled: pairing endpoints are not implemented in this backend branch.", color = Color(0xFFFFC58A), style = MaterialTheme.typography.bodySmall)
            Text("The backend and HTTPS API proxy must be deployed. Sign in with the owner account on the pairing page, create a one-use code, then return here and paste it. Codes expire and cannot be reused.", color = Color(0xFFFFC58A), style = MaterialTheme.typography.bodySmall)
        } else {
            Button(onClick = onDeviceHeartbeat, enabled = false) { Text("Send test heartbeat") }
            OutlinedButton(onClick = onRemoveDevice, enabled = false) { Text("Remove this device") }
            Text("Heartbeat and server removal are disabled until enrollment and endpoint binding are reviewed. No automatic heartbeat is sent.", color = Color.LightGray, style = MaterialTheme.typography.bodySmall)
        }
        Text(deviceStatus, color = if (deviceEnrolled) Color(0xFF75E0C0) else Color(0xFFFFC58A), style = MaterialTheme.typography.bodySmall)
    }
    SectionCard("Credential protection", "The installation token is encrypted with an AES-GCM key held by Android Keystore. The app never stores the plaintext token in ordinary preferences or logs. Removing the installation erases the local credential after the backend confirms removal.") {}
}

@Composable
private fun HomeScreen(network: String, backendStatus: String, backgroundHealthStatus: String, onOwnerSignIn: () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
        Card(
            shape = RoundedCornerShape(24.dp),
            colors = CardDefaults.cardColors(containerColor = Color(0xFF142A35)),
            modifier = Modifier.fillMaxWidth()
        ) {
            Column(
                Modifier.padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Text("GHOSTCORP  /  SPECTRE", color = Color(0xFF75E0C0), style = MaterialTheme.typography.labelLarge)
                Text(
                    "Your operations.\nOne command center.",
                    color = Color.White,
                    style = MaterialTheme.typography.headlineMedium
                )
                Text(
                    "A private control surface for Jarvis, the Hive, maps, public-safety intelligence and your connected devices.",
                    color = Color(0xFFD0DCE4),
                    style = MaterialTheme.typography.bodyMedium
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    StatusPill("PHONE", network, Color(0xFF75E0C0))
                }
                Button(
                    onClick = onOwnerSignIn,
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    Text("Continue to owner sign-in")
                }
            }
        }

        Text("SYSTEM OVERVIEW", color = Color(0xFF75E0C0), style = MaterialTheme.typography.labelLarge)
        Row(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            StatusTile(
                "BACKEND",
                backendStatus,
                "HTTPS health check",
                Modifier.weight(1f)
            )
            StatusTile(
                "BACKGROUND",
                backgroundHealthStatus,
                "Last health result",
                Modifier.weight(1f)
            )
        }
        Row(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            StatusTile(
                "JARVIS",
                "Not connected",
                "Conversation service",
                Modifier.weight(1f)
            )
            StatusTile(
                "AI HIVE",
                "Workers unavailable",
                "Live execution",
                Modifier.weight(1f)
            )
        }
        Row(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            StatusTile(
                "MAPS",
                "Provider missing",
                "Tiles and place search",
                Modifier.weight(1f)
            )
            StatusTile(
                "RADAR",
                "Feeds unverified",
                "Public-source coverage",
                Modifier.weight(1f)
            )
        }

        Card(
            shape = RoundedCornerShape(18.dp),
            colors = CardDefaults.cardColors(containerColor = Color(0xFF1B2634)),
            modifier = Modifier.fillMaxWidth()
        ) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("OWNER CONTROL", color = Color.White, style = MaterialTheme.typography.titleMedium)
                Text(
                    "Your website session and this Android installation are separate security identities. Pair this device only through the verified GhostCorp owner flow.",
                    color = Color.LightGray,
                    style = MaterialTheme.typography.bodyMedium
                )
                Text(
                    "No simulated agent counts, invented incident feeds or fake connection indicators are shown here.",
                    color = Color(0xFFFFC58A),
                    style = MaterialTheme.typography.bodySmall
                )
            }
        }
    }
}

@Composable
private fun StatusPill(label: String, value: String, accent: Color) {
    Surface(
        color = Color(0xFF203C46),
        contentColor = accent,
        shape = RoundedCornerShape(50)
    ) {
        Text(
            "$label  •  $value",
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
            style = MaterialTheme.typography.labelMedium,
            maxLines = 2
        )
    }
}

@Composable
private fun StatusTile(title: String, value: String, detail: String, modifier: Modifier = Modifier) {
    Card(
        modifier = modifier,
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = Color(0xFF1B2634))
    ) {
        Column(
            Modifier.padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(7.dp)
        ) {
            Text(title, color = Color(0xFF75E0C0), style = MaterialTheme.typography.labelMedium)
            Text(value, color = Color.White, style = MaterialTheme.typography.titleSmall)
            Text(detail, color = Color.LightGray, style = MaterialTheme.typography.bodySmall)
        }
    }
}
@Composable
private fun JarvisScreen(notes: List<String>, onVoiceNote: () -> Unit, onSaveNote: (String) -> Unit, onDeleteNotes: () -> Unit, onExportNotes: () -> Unit, onImportNotes: () -> Unit, onOpenLocalChat: () -> Unit) {
    var draft by remember { mutableStateOf("") }
    SectionCard("Jarvis assistant", "Backend conversation: not connected\nLive voice conversation: not connected\nVoice-note transcription: device speech-recognition service") {
        Text("Dictation is handled by the speech service installed on Android; Spectre saves the returned transcript, not the raw audio. Provider privacy and offline behavior vary. The app does not invent Jarvis replies. Secure owner authentication and a real conversation API must be connected before messages can reach Jarvis.", color = Color(0xFFFFC58A), style = MaterialTheme.typography.bodySmall)
        OutlinedButton(onClick = onOpenLocalChat) { Text("Open existing on-device AI chat in browser") }
        Text("This opens a separate small local starter model, not the Jarvis backend. It requires HTTPS and WebGPU, downloads roughly 580 MB plus runtime files, and mobile support on this phone is not yet verified. It has no private business-data access or tools.", color = Color.LightGray, style = MaterialTheme.typography.bodySmall)
        OutlinedTextField(value = draft, onValueChange = { if (it.length <= 4000) draft = it }, modifier = Modifier.fillMaxWidth(),
            label = { Text("Private note or task draft") }, placeholder = { Text("Write something to keep on this device") }, minLines = 2)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { if (draft.isNotBlank()) { onSaveNote(draft); draft = "" } }, enabled = draft.isNotBlank()) { Text("Save locally") }
            OutlinedButton(onClick = onVoiceNote) { Text("Dictate voice note") }
        }
    }
    SectionCard("Local notes (${notes.size})", "Notes remain on this phone and are not synced to Jarvis yet.") {
        if (notes.isEmpty()) {
            Text("No saved notes yet.", color = Color.LightGray)
            OutlinedButton(onClick = onImportNotes) { Text("Import JSON notes") }
        }
        else {
            notes.take(20).forEachIndexed { index, note ->
                Text("${index + 1}. $note", color = Color.White)
                HorizontalDivider(color = Color(0xFF354354))
            }
            Text("Showing the latest 20 notes. Up to 100 are retained.", color = Color.Gray, style = MaterialTheme.typography.bodySmall)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = onExportNotes) { Text("Export JSON") }
                OutlinedButton(onClick = onImportNotes) { Text("Import JSON") }
            }
            Text("Exported JSON is plaintext. Keep the file private; imported notes are encrypted again on this device.", color = Color.LightGray, style = MaterialTheme.typography.bodySmall)
            TextButton(onClick = onDeleteNotes) { Text("Delete all local notes", color = Color(0xFFFFA6A6)) }
        }
    }
}

@Composable
private fun MapsScreen(locationStatus: String, onRequestLocation: () -> Unit, onOpenVrWorld: () -> Unit) {
    SectionCard("Your location", locationStatus) {
        Button(onClick = onRequestLocation) { Text("Get current location") }
        Text("Location is requested only after you tap. It stays on this device in this build.", color = Color.LightGray, style = MaterialTheme.typography.bodySmall)
    }
    SectionCard("GhostCorp Maps", "Native map provider: not connected\nSatellite imagery provider: not connected\nLive geographic event layers: not connected") {
        Text("The existing website VR client includes a verified-building address renderer, but its current building feed is empty. No global satellite tile provider or populated global map dataset is connected in the inspected repository.", color = Color(0xFFFFC58A), style = MaterialTheme.typography.bodySmall)
        OutlinedButton(onClick = onOpenVrWorld) { Text("Open existing GhostCorp VR world") }
    }
    SectionCard("Planned map layers", "Street and place search • satellite and aerial imagery • terrain and elevation • historical imagery • public event overlays • route planning") {}
    SectionCard("Data integrity", "Every layer needs a source, license, coverage area, update time and resolution metadata. Inferred or generated details must never be labeled as measured satellite imagery.") {}
}

@Composable
private fun RadarScreen(locationStatus: String, onRequestLocation: () -> Unit, onOpenScanner: () -> Unit) {
    SectionCard("Your current area", locationStatus) {
        Button(onClick = onRequestLocation) { Text("Locate this device") }
        Text("Location is used only for local display. It is not uploaded. This build has not yet matched scanner feeds automatically by location.", color = Color.LightGray, style = MaterialTheme.typography.bodySmall)
    }
    SectionCard("Crime & public-safety radar", "Incident intelligence: not connected\nScanner audio: external public directory\nCamera feeds: not connected") {
        Text("Public dispatch audio can be delayed, incomplete or unavailable. Restricted or encrypted channels are not accessed.", color = Color(0xFFFFC58A), style = MaterialTheme.typography.bodySmall)
        Button(onClick = onOpenScanner) { Text("Open Fayette County public scanner directory") }
        Text("The configured public directory is for Fayette County. Location does not automatically select or validate feed coverage yet.", color = Color.LightGray, style = MaterialTheme.typography.bodySmall)
    }
    SectionCard("AI incident analysis", "Planned: classify public incident reports, attach source and timestamp, compare independent public sources, map affected areas and summarize verified changes.") {}
    SectionCard("Privacy boundary", "The radar is designed around incidents, agencies and public records, not persistent dossiers or location tracking of individual officers or residents.") {}
}

@Composable
private fun HiveScreen() {
    SectionCard("GhostCorp AI Hive", "Target architecture: 6,000+ specialized logical agent identities\nConnected agents reported by backend: unavailable\nLive inference workers: not connected") {
        Text("The target is not a claim that thousands of frontier models are running simultaneously. Agents will be scheduled against available compute, model capacity and explicit resource limits.", color = Color(0xFFFFC58A), style = MaterialTheme.typography.bodySmall)
    }
    SectionCard("Specialist divisions", "Research & verification • memory and knowledge graph • development and testing • business operations • security • communications • geographic intelligence • forecasting") {}
    SectionCard("Governance", "Agents require scoped permissions, isolated workspaces, audit trails, spend limits, approval gates and a global pause control.") {}
}

@Composable
private fun CameraScreen(cameraGranted: Boolean, onRequestCamera: () -> Unit) {
    if (cameraGranted) CameraPanel()
    else SectionCard("Camera access", "The camera is optional and is not started in the background.") {
        Button(onClick = onRequestCamera) { Text("Grant camera permission") }
    }
    SectionCard("Camera processing", "Visible-scene preview only in this prototype. No motion analytics, remote streaming, public-feed ingestion or face recognition is implemented.") {}
}

@Composable
private fun SectionCard(title: String, summary: String, content: @Composable ColumnScope.() -> Unit) {
    Card(shape = RoundedCornerShape(16.dp), colors = CardDefaults.cardColors(containerColor = Color(0xFF1B2634)), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(title, color = Color.White, style = MaterialTheme.typography.titleMedium)
            Text(summary, color = Color.LightGray, style = MaterialTheme.typography.bodyMedium)
            content()
        }
    }
}

@Composable
private fun CameraPanel() {
    val context = androidx.compose.ui.platform.LocalContext.current
    val previewView = remember { PreviewView(context).apply { scaleType = PreviewView.ScaleType.FILL_CENTER } }
    var boundProvider by remember { mutableStateOf<ProcessCameraProvider?>(null) }
    LaunchedEffect(previewView) {
        val future = ProcessCameraProvider.getInstance(context)
        future.addListener({
            val provider = future.get()
            val preview = Preview.Builder().build().also { it.setSurfaceProvider(previewView.surfaceProvider) }
            try {
                provider.unbindAll()
                provider.bindToLifecycle(context as androidx.lifecycle.LifecycleOwner, CameraSelector.DEFAULT_BACK_CAMERA, preview)
                boundProvider = provider
            } catch (_: Exception) { }
        }, ContextCompat.getMainExecutor(context))
    }
    DisposableEffect(previewView) {
        onDispose {
            boundProvider?.unbindAll()
            boundProvider = null
        }
    }
    Card(shape = RoundedCornerShape(16.dp), colors = CardDefaults.cardColors(containerColor = Color(0xFF1B2634))) {
        Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Live camera preview", color = Color.White)
            AndroidView(factory = { previewView }, modifier = Modifier.fillMaxWidth().height(260.dp))
            Text("Visible-scene preview only. Camera stops when the screen lifecycle ends.", color = Color.LightGray)
        }
    }
}

private fun networkSummary(context: Context): String {
    val manager = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
    val network = manager.activeNetwork ?: return "Offline"
    val caps = manager.getNetworkCapabilities(network) ?: return "Network state unavailable"
    return when {
        caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "Connected via Wi-Fi"
        caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> "Connected via mobile data"
        caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET) -> "Connected via Ethernet"
        else -> "Connected via another transport"
    }
}
