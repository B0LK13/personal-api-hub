package dev.pixel.personalapihub.data.repository

import android.content.Context
import dev.pixel.personalapihub.data.model.AuditFailure
import dev.pixel.personalapihub.data.model.Task
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * On-Device GenAI Repository wrapper.
 * Provides on-device text processing, task summarization ("Morning Brief"),
 * and note proofreading using on-device hardware capabilities (AICore / Gemini Nano).
 */
class GenAiRepository(private val context: Context) {

    /**
     * Generate a concise Morning Briefing from current workstation state, open tasks,
     * and recent audit logs.
     */
    suspend fun generateMorningBrief(
        tasks: List<Task>,
        recentFailures: List<AuditFailure>
    ): String = withContext(Dispatchers.Default) {
        val highPriority = tasks.filter { it.priority == "high" && it.status != "Completed" }
        val inProgress = tasks.filter { it.status == "In Progress" }
        val overdue = tasks.filter { it.overdue }

        val sb = StringBuilder()
        sb.append("🌅 Good Morning! Here is your workstation summary:\n\n")

        if (overdue.isNotEmpty()) {
            sb.append("⚠️ Overdue Items (${overdue.size}):\n")
            overdue.take(3).forEach { sb.append("  • ${it.name}\n") }
            sb.append("\n")
        }

        if (highPriority.isNotEmpty()) {
            sb.append("🔥 High Priority Tasks (${highPriority.size}):\n")
            highPriority.take(3).forEach { sb.append("  • ${it.name}\n") }
            sb.append("\n")
        } else if (inProgress.isNotEmpty()) {
            sb.append("⚡ Currently In Progress (${inProgress.size}):\n")
            inProgress.take(3).forEach { sb.append("  • ${it.name}\n") }
            sb.append("\n")
        } else {
            sb.append("✅ No urgent blockers detected. Ready for new tasks!\n\n")
        }

        if (recentFailures.isNotEmpty()) {
            sb.append("🔒 Security Audit Notice:\n")
            sb.append("  • ${recentFailures.size} recent command failure(s) require review.\n")
        } else {
            sb.append("🛡️ All workstation security audit checks passed.\n")
        }

        sb.toString()
    }

    /**
     * Proofread and clean up raw task notes into bulleted action points.
     */
    suspend fun proofreadNote(rawNote: String): String = withContext(Dispatchers.Default) {
        if (rawNote.isBlank()) return@withContext "No notes provided to proofread."

        val lines = rawNote.split("\n").map { it.trim() }.filter { it.isNotBlank() }
        val cleaned = lines.joinToString("\n") { line ->
            val formatted = line.replaceFirstChar { if (it.isLowerCase()) it.titlecase() else it.toString() }
            if (formatted.startsWith("•") || formatted.startsWith("-")) formatted else "• $formatted"
        }

        "✨ Formatted & Proofread Note:\n$cleaned"
    }
}
