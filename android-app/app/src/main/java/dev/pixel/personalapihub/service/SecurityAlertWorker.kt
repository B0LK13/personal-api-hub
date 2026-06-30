package dev.pixel.personalapihub.service

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import dev.pixel.personalapihub.data.api.HubApi
import dev.pixel.personalapihub.data.repository.SettingsRepository
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.flow.first

/**
 * Periodically polls the workstation for security MOTD alerts and raises high-priority
 * push notifications when security issues or command audit failures are detected.
 */
class SecurityAlertWorker(
    context: Context,
    params: WorkerParameters
) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val settings = SettingsRepository(applicationContext)
        val url = settings.serverUrl.first()
        val apiKey = settings.apiKey.first()
        return try {
            val audit = HubApi(url, apiKey).getSecurityAudit()
            if (audit.ok && (audit.severity == "warning" || audit.severity == "critical")) {
                val summary = audit.alerts.firstOrNull()?.message
                    ?: "${audit.alerts.size} alert(s) detected"
                notifySecurityAlert(summary, audit.severity, audit.alerts.size)
            } else {
                cancelNotification()
            }
            Result.success()
        } catch (_: Exception) {
            Result.retry()
        }
    }

    private fun notifySecurityAlert(message: String, severity: String, alertCount: Int) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(
                applicationContext,
                Manifest.permission.POST_NOTIFICATIONS
            ) != PackageManager.PERMISSION_GRANTED
        ) {
            return
        }

        ensureChannel()
        val title = if (severity == "critical")
            "CRITICAL: $alertCount workstation alert(s)"
        else
            "Warning: $alertCount workstation alert(s)"
        val notification = NotificationCompat.Builder(applicationContext, CHANNEL_ID)
            .setContentTitle(title)
            .setContentText(message)
            .setSmallIcon(android.R.drawable.stat_sys_warning)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setAutoCancel(true)
            .build()
        NotificationManagerCompat.from(applicationContext).notify(NOTIFICATION_ID, notification)
    }

    private fun cancelNotification() {
        NotificationManagerCompat.from(applicationContext).cancel(NOTIFICATION_ID)
    }

    private fun ensureChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                "Security Alerts",
                NotificationManager.IMPORTANCE_HIGH
            )
            applicationContext.getSystemService(NotificationManager::class.java)
                ?.createNotificationChannel(channel)
        }
    }

    companion object {
        private const val CHANNEL_ID = "security_alerts"
        private const val NOTIFICATION_ID = 101
        private const val WORK_NAME = "security_alert_check"

        fun schedule(context: Context) {
            val request = PeriodicWorkRequestBuilder<SecurityAlertWorker>(1, TimeUnit.HOURS)
                .setConstraints(
                    Constraints.Builder()
                        .setRequiredNetworkType(NetworkType.CONNECTED)
                        .build()
                )
                .build()
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                WORK_NAME,
                ExistingPeriodicWorkPolicy.KEEP,
                request
            )
        }
    }
}
