package net.ghostcorp.spectre

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.Uri
import android.os.Bundle
import android.speech.RecognizerIntent
import android.widget.Toast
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

private const val OWNER_PORTAL = "https://ghostcorpnet.com"
private const val SCANNER_DIRECTORY = "https://www.broadcastify.com/listen/ctid/713"
private const val PREFS = "spectre_local"
private const val NOTES_KEY = "voice_notes"

private enum class Module(val label: String, val glyph: String) {
    HOME("Home", "⌂"), JARVIS("Jarvis", "✧"), MAPS("Maps", "◎"),
    RADAR("Radar", "⌁"), HIVE("Hive", "◇"), CAMERA("Camera", "▣")
}

class MainActivity : ComponentActivity() {
    private var cameraGranted by mutableStateOf(false)
    private var voiceNotes by mutableStateOf(listOf<String>())

    private val cameraPermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) {
        cameraGranted = it
    }
    private val voiceNoteLauncher = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        if (result.resultCode == RESULT_OK) {
            val spoken = result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()?.trim()
            if (!spoken.isNullOrBlank()) {
                voiceNotes = (listOf(spoken.take(4000)) + voiceNotes).take(100)
                getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                    .putString(NOTES_KEY, voiceNotes.joinToString("\n---NOTE---\n")).apply()
                Toast.makeText(this, "Voice note saved on this device", Toast.LENGTH_SHORT).show()
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        cameraGranted = ContextCompat.checkSelfPermission(this, android.Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED
        voiceNotes = getSharedPreferences(PREFS, MODE_PRIVATE).getString(NOTES_KEY, "").orEmpty()
            .split("\n---NOTE---\n").filter { it.isNotBlank() }
        setContent {
            MaterialTheme(colorScheme = darkColorScheme(
                primary = Color(0xFF75E0C0), secondary = Color(0xFF83B7FF),
                background = Color(0xFF0C1018), surface = Color(0xFF1B2634)
            )) {
                SpectreApp(
                    network = networkSummary(this@MainActivity), cameraGranted = cameraGranted,
                    notes = voiceNotes,
                    onRequestCamera = { cameraPermission.launch(android.Manifest.permission.CAMERA) },
                    onVoiceNote = { startVoiceNote() },
                    onOpenScanner = { openExternal(SCANNER_DIRECTORY) },
                    onOwnerSignIn = { openExternal("$OWNER_PORTAL/auth/github/start") },
                    onOpenLocalChat = { openExternal("https://ghostcorpnet.com/vr/chat.html") },
                    onOpenVrWorld = { openExternal("$OWNER_PORTAL/vr/") },
                    onSaveNote = { note ->
                        voiceNotes = (listOf(note.trim().take(4000)) + voiceNotes).take(100)
                        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                            .putString(NOTES_KEY, voiceNotes.joinToString("\n---NOTE---\n")).apply()
                    },
                    onDeleteNotes = {
                        voiceNotes = emptyList()
                        getSharedPreferences(PREFS, MODE_PRIVATE).edit().remove(NOTES_KEY).apply()
                    }
                )
            }
        }
    }

    private fun startVoiceNote() {
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_PROMPT, "Record a GhostCorp voice note")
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
}

@Composable
private fun SpectreApp(
    network: String, cameraGranted: Boolean, notes: List<String>,
    onRequestCamera: () -> Unit, onVoiceNote: () -> Unit,
    onOpenScanner: () -> Unit, onOwnerSignIn: () -> Unit, onOpenLocalChat: () -> Unit, onOpenVrWorld: () -> Unit,
    onSaveNote: (String) -> Unit, onDeleteNotes: () -> Unit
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
            Text("PRIVATE OWNER WORKSPACE • ANDROID", color = Color.LightGray, style = MaterialTheme.typography.labelMedium)
            when (selected) {
                Module.HOME -> HomeScreen(network, onOwnerSignIn)
                Module.JARVIS -> JarvisScreen(notes, onVoiceNote, onSaveNote, onDeleteNotes, onOpenLocalChat)
                Module.MAPS -> MapsScreen(onOpenVrWorld)
                Module.RADAR -> RadarScreen(onOpenScanner)
                Module.HIVE -> HiveScreen()
                Module.CAMERA -> CameraScreen(cameraGranted, onRequestCamera)
            }
            Text("Spectre 0.2.0 • Private preview • Service connections are shown only when verified", color = Color.Gray, style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
private fun HomeScreen(network: String, onOwnerSignIn: () -> Unit) {
    SectionCard("System status", "Phone connectivity: $network\nGhostCorp backend: not connected in this build\nOwner app session: not enrolled") {
        Text("Website browser sign-in does not authenticate this Android installation. Device authorization is still required.", color = Color(0xFFFFC58A), style = MaterialTheme.typography.bodySmall)
        Button(onClick = onOwnerSignIn) { Text("Open GhostCorp owner sign-in") }
    }
    SectionCard("Your GhostCorp workspace", "One app shell for Jarvis, maps, public safety, the AI hive and device tools.") {
        Text("Use the navigation bar to open each module. Offline features are separated from services that still need a secure backend connection.", color = Color.LightGray)
    }
    SectionCard("Privacy controls", "Camera runs only when opened and permission is granted. Voice notes are stored locally on this device. No background camera or microphone capture.") {}
}

@Composable
private fun JarvisScreen(notes: List<String>, onVoiceNote: () -> Unit, onSaveNote: (String) -> Unit, onDeleteNotes: () -> Unit, onOpenLocalChat: () -> Unit) {
    var draft by remember { mutableStateOf("") }
    SectionCard("Jarvis assistant", "Backend conversation: not connected\nLive voice conversation: not connected\nVoice-note transcription: device speech-recognition service") {
        Text("The app does not invent Jarvis replies. Secure owner authentication and a real conversation API must be connected before messages can reach Jarvis.", color = Color(0xFFFFC58A), style = MaterialTheme.typography.bodySmall)
        OutlinedButton(onClick = onOpenLocalChat) { Text("Open existing on-device AI chat in browser") }
        Text("This opens the existing WebGPU chat page. It runs separately in the browser and is not yet linked to private business data or native app sessions.", color = Color.LightGray, style = MaterialTheme.typography.bodySmall)
        OutlinedTextField(value = draft, onValueChange = { if (it.length <= 4000) draft = it }, modifier = Modifier.fillMaxWidth(),
            label = { Text("Private note or task draft") }, placeholder = { Text("Write something to keep on this device") }, minLines = 2)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { if (draft.isNotBlank()) { onSaveNote(draft); draft = "" } }, enabled = draft.isNotBlank()) { Text("Save locally") }
            OutlinedButton(onClick = onVoiceNote) { Text("Record voice note") }
        }
    }
    SectionCard("Local notes (${notes.size})", "Notes remain on this phone and are not synced to Jarvis yet.") {
        if (notes.isEmpty()) Text("No saved notes yet.", color = Color.LightGray)
        else {
            notes.take(20).forEachIndexed { index, note ->
                Text("${index + 1}. $note", color = Color.White)
                HorizontalDivider(color = Color(0xFF354354))
            }
            Text("Showing the latest 20 notes. Up to 100 are retained.", color = Color.Gray, style = MaterialTheme.typography.bodySmall)
            TextButton(onClick = onDeleteNotes) { Text("Delete all local notes", color = Color(0xFFFFA6A6)) }
        }
    }
}

@Composable
private fun MapsScreen(onOpenVrWorld: () -> Unit) {
    SectionCard("GhostCorp Maps", "Native map provider: not connected\nSatellite imagery provider: not connected\nLive geographic event layers: not connected") {
        Text("The existing website VR client includes a verified-building address renderer, but its current building feed is empty. No global satellite tile provider or populated global map dataset is connected in the inspected repository.", color = Color(0xFFFFC58A), style = MaterialTheme.typography.bodySmall)
        OutlinedButton(onClick = onOpenVrWorld) { Text("Open existing GhostCorp VR world") }
    }
    SectionCard("Planned map layers", "Street and place search • satellite and aerial imagery • terrain and elevation • historical imagery • public event overlays • route planning") {}
    SectionCard("Data integrity", "Every layer needs a source, license, coverage area, update time and resolution metadata. Inferred or generated details must never be labeled as measured satellite imagery.") {}
}

@Composable
private fun RadarScreen(onOpenScanner: () -> Unit) {
    SectionCard("Crime & public-safety radar", "Incident intelligence: not connected\nScanner audio: external public directory\nCamera feeds: not connected") {
        Text("Public dispatch audio can be delayed, incomplete or unavailable. Restricted or encrypted channels are not accessed.", color = Color(0xFFFFC58A), style = MaterialTheme.typography.bodySmall)
        Button(onClick = onOpenScanner) { Text("Open Fayette County public scanner directory") }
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
