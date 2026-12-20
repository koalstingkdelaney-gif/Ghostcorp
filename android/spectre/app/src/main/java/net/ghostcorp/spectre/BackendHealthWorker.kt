package net.ghostcorp.spectre

import android.content.Context
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import java.util.concurrent.TimeUnit

private const val SPECTRE_PREFS = "spectre_local"
private const val SYSTEM_HUB_URL_KEY = "system_hub_base_url"
private const val BACKEND_HEALTH_WORK = "ghostcorp_backend_health"
const val BACKEND_HEALTH_LAST_CHECKED_KEY = "backend_health_last_checked_at"
const val BACKEND_HEALTH_LAST_RESULT_KEY = "backend_health_last_result"

class BackendHealthWorker(
    context: Context,
    params: WorkerParameters
) : Worker(context, params) {
    override fun doWork(): Result {
        val preferences = applicationContext.getSharedPreferences(SPECTRE_PREFS, Context.MODE_PRIVATE)
        val rawUrl = preferences.getString(SYSTEM_HUB_URL_KEY, "https://ghostcorpnet.com").orEmpty()
        val baseUrl = SystemHubClient.normalizeBaseUrl(rawUrl)
        if (baseUrl == null) {
            recordResult(preferences, "invalid_url")
            return Result.failure()
        }
        return try {
            val healthy = SystemHubClient.health(baseUrl)
            recordResult(preferences, if (healthy) "healthy" else "unhealthy")
            if (healthy) Result.success() else Result.retry()
        } catch (_: Exception) {
            recordResult(preferences, "unreachable")
            Result.retry()
        }
    }

    private fun recordResult(
        preferences: android.content.SharedPreferences,
        result: String
    ) {
        preferences.edit()
            .putLong(BACKEND_HEALTH_LAST_CHECKED_KEY, System.currentTimeMillis())
            .putString(BACKEND_HEALTH_LAST_RESULT_KEY, result)
            .apply()
    }
}

object SpectreBackgroundWork {
    fun cancel(context: Context) {
        WorkManager.getInstance(context).cancelUniqueWork(BACKEND_HEALTH_WORK)
    }

    private fun schedule(context: Context) {
        val constraints = Constraints.Builder()
            .setRequiredNetworkType(NetworkType.CONNECTED)
            .build()
        val request = PeriodicWorkRequestBuilder<BackendHealthWorker>(
            15, TimeUnit.MINUTES
        )
            .setConstraints(constraints)
            .setBackoffCriteria(
                androidx.work.BackoffPolicy.EXPONENTIAL,
                30,
                TimeUnit.SECONDS
            )
            .build()

        WorkManager.getInstance(context).enqueueUniquePeriodicWork(
            BACKEND_HEALTH_WORK,
            ExistingPeriodicWorkPolicy.KEEP,
            request
        )
    }
}
