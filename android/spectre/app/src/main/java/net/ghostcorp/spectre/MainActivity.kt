package net.ghostcorp.spectre

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat

private const val OWNER_PORTAL = "https://ghostcorpnet.com"

class MainActivity : ComponentActivity() {
    private var cameraGranted by mutableStateOf(false)
    private val cameraPermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) {
        cameraGranted = it
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        cameraGranted = ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED
        setContent {
            MaterialTheme(colorScheme = darkColorScheme()) {
                Surface(Modifier.fillMaxSize(), color = Color(0xFF0C1018)) {
                    Column(Modifier.fillMaxSize().padding(18.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                        Text("GHOSTCORP SPECTRE", style = MaterialTheme.typography.headlineSmall, color = Color(0xFF75E0C0))
                        Text("PRIVATE OWNER PREVIEW", color = Color.LightGray, style = MaterialTheme.typography.labelMedium)
                        Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF1B2634))) {
                            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text("Private access required", color = Color.White, style = MaterialTheme.typography.titleMedium)
                                Text("Spectre is not publicly released. Owner authentication and app-bound session exchange are not yet connected, so this preview remains locked from GhostCorp services.", color = Color.LightGray)
                                Button(onClick = {
                                    startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("$OWNER_PORTAL/auth/github/start")))
                                }) { Text("Open GhostCorp owner sign-in") }
                                Text("Signing in on the website does not yet authenticate this Android app. App session exchange is a required backend milestone.", color = Color(0xFFFFC58A), style = MaterialTheme.typography.bodySmall)
                            }
                        }
                        if (cameraGranted) {
                            CameraPanel(this@MainActivity)
                        } else {
                            Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF1B2634))) {
                                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Text("Camera permission required", color = Color.White)
                                    Text("Camera access is used only for visible-scene preview in this local prototype.", color = Color.LightGray)
                                    Button(onClick = { cameraPermission.launch(Manifest.permission.CAMERA) }) { Text("Enable camera") }
                                }
                            }
                        }
                        Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF1B2634))) {
                            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                Text("Network status", color = Color.White)
                                Text(networkSummary(this@MainActivity), color = Color(0xFF75E0C0))
                                Text("This reports the phone's current network connection. It does not scan other people's devices.", color = Color.LightGray)
                            }
                        }
                        Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF30251D))) {
                            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                Text("Radio sensing: not available in this build", color = Color(0xFFFFC58A))
                                Text("A camera cannot capture Wi-Fi radio waves. Through-wall Wi-Fi sensing requires compatible radio measurements (such as CSI) exposed by supported hardware. This app does not claim through-wall imaging.", color = Color.White)
                            }
                        }
                        Text("Build 0.2.0 • Private preview • Backend session exchange pending • No telemetry", color = Color.Gray, style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }
    }
}

@Composable
private fun CameraPanel(context: Context) {
    val previewView = remember { PreviewView(context).apply { scaleType = PreviewView.ScaleType.FILL_CENTER } }
    LaunchedEffect(previewView) {
        val future = ProcessCameraProvider.getInstance(context)
        future.addListener({
            val provider = future.get()
            val preview = Preview.Builder().build().also { it.setSurfaceProvider(previewView.surfaceProvider) }
            try {
                provider.unbindAll()
                provider.bindToLifecycle(context as androidx.lifecycle.LifecycleOwner, CameraSelector.DEFAULT_BACK_CAMERA, preview)
            } catch (_: Exception) { }
        }, ContextCompat.getMainExecutor(context))
    }
    Card(shape = RoundedCornerShape(16.dp), colors = CardDefaults.cardColors(containerColor = Color(0xFF1B2634))) {
        Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Live camera preview", color = Color.White)
            AndroidView(factory = { previewView }, modifier = Modifier.fillMaxWidth().height(260.dp))
            Text("Visible-scene camera only. Motion classification is not yet implemented.", color = Color.LightGray)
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
