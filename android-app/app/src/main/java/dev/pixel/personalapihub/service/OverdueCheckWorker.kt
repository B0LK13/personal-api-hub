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
import androidx.glance.appwidget.updateAll
import dev.pixel.personalapihub.R
import dev.pixel.personalapihub.data.api.HubApi
import dev.pixel.personalapihub.data.local.CacheStore
import dev.pixel.personalapihub.data.repository.SettingsRepository
import dev.pixel.personalapihub.ui.widget.HubWidget
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.flow.first

/**
 * Periodically polls the configured server and raises a notification when there
 * are overdue tasks. Runs via WorkManager so it survives process death.
 */
class OverdueCheckWorker(
    context: Context,
    params: WorkerParameters
) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val settings = SettingsRepository(applicationContext)
        val url = settings.serverUrl.first()
        val apiKey = settings.apiKey.first()
        return try {
            val status = HubApi(url, apiKey).getStatus()
            if (status.currentTasks.available) {
                CacheStore(applicationContext).save(
                    status.currentTasks.items, status.tasks, status.time
                )
                HubWidget().updateAll(applicationContext)
            }
            val overdue = status.tasks.overdue
            if (overdue > 0) {
                notifyOverdue(overdue)
            } else {
                cancelNotification()
            }
            Result.success()
        } catch (_: Exception) {
            Result.retry()
        }
    }

    private fun notifyOverdue(count: Int) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(
                applicationContext,
                Manifest.permission.POST_NOTIFICATIONS
            ) != PackageManager.PERMISSION_GRANTED
        ) {
            return
        }

        ensureChannel()
        val text = applicationContext.resources.getQuantityString(
            R.plurals.overdue_notification, count, count
        )
        val notification = NotificationCompat.Builder(applicationContext, CHANNEL_ID)
            .setContentTitle(applicationContext.getString(R.string.overdue_notification_title))
            .setContentText(text)
            .setSmallIcon(android.R.drawable.stat_notify_error)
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
                "Overdue tasks",
                NotificationManager.IMPORTANCE_DEFAULT
            )
            applicationContext.getSystemService(NotificationManager::class.java)
                ?.createNotificationChannel(channel)
        }
    }

    companion object {
        private const val CHANNEL_ID = "overdue_tasks"
        private const val NOTIFICATION_ID = 2
        private const val WORK_NAME = "overdue_check"

        fun schedule(context: Context) {
            val request = PeriodicWorkRequestBuilder<OverdueCheckWorker>(6, TimeUnit.HOURS)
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
