package dev.pixel.personalapihub.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.os.Build
import android.os.IBinder
import android.util.Log
import androidx.core.app.NotificationCompat
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform

private const val TAG = "HubServerService"
private const val NOTIFICATION_ID = 1

class HubServerService : Service() {

    companion object {
        const val EXTRA_GITHUB_REPO = "github_repo"
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        startForeground(NOTIFICATION_ID, buildNotification())

        val githubRepo = intent?.getStringExtra(EXTRA_GITHUB_REPO) ?: ""

        Thread {
            try {
                if (!Python.isStarted()) {
                    Python.start(AndroidPlatform(this@HubServerService))
                }
                val py = Python.getInstance()
                val module = py.getModule("personal_api_hub.android_server")
                module.callAttr("start", filesDir.absolutePath, githubRepo)
                Log.i(TAG, "Personal API Hub server started on 127.0.0.1:8001")
            } catch (e: Exception) {
                Log.e(TAG, "Failed to start Python server", e)
            }
        }.start()

        return START_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun buildNotification(): Notification {
        val channelId = "hub_server"
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                channelId,
                "Personal API Hub Server",
                NotificationManager.IMPORTANCE_LOW
            )
            getSystemService(NotificationManager::class.java)
                ?.createNotificationChannel(channel)
        }

        return NotificationCompat.Builder(this, channelId)
            .setContentTitle("Personal API Hub")
            .setContentText("Local server running on 127.0.0.1:8001")
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setOngoing(true)
            .build()
    }
}
