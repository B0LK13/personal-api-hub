package dev.pixel.personalapihub

import dev.pixel.personalapihub.data.api.HubApiProvider
import dev.pixel.personalapihub.data.model.TaskListResponse
import dev.pixel.personalapihub.data.model.WorkstationStatus
import dev.pixel.personalapihub.ui.dashboard.DashboardViewModel
import java.io.IOException
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.advanceUntilIdle
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class DashboardViewModelTest {

    @get:Rule
    val mainDispatcherRule = MainDispatcherRule()

    private fun provider(fake: FakeHubApi): HubApiProvider =
        HubApiProvider("http://localhost").also { it.api = fake }

    private fun fakeWith(vararg names: String): FakeHubApi {
        val items = names.mapIndexed { index, name -> task(id = index + 1, name = name) }
        return FakeHubApi().apply {
            status = WorkstationStatus(
                ok = true,
                currentTasks = TaskListResponse(available = true, items = items)
            )
        }
    }

    @Test
    fun load_populates_state_from_status() {
        val fake = fakeWith("Alpha", "Beta")
        val vm = DashboardViewModel(provider(fake))

        assertTrue(vm.uiState.isOnline)
        assertFalse(vm.uiState.isLoading)
        assertEquals(2, vm.uiState.items.size)
        assertEquals(null, vm.uiState.error)
    }

    @Test
    fun load_failure_marks_offline() {
        val fake = FakeHubApi().apply { statusError = IOException("boom") }
        val vm = DashboardViewModel(provider(fake))

        // Fast-forward the startup retry delays.
        mainDispatcherRule.scheduler.advanceUntilIdle()

        assertFalse(vm.uiState.isOnline)
        assertFalse(vm.uiState.isLoading)
        assertEquals("boom", vm.uiState.error)
    }

    @Test
    fun completeTask_sends_completed_patch() {
        val fake = fakeWith("Alpha", "Beta")
        val vm = DashboardViewModel(provider(fake))

        vm.completeTask(vm.uiState.items.first())

        assertEquals(1, fake.updatedTasks.size)
        assertEquals(1, fake.updatedTasks.first().first)
        assertEquals("Completed", fake.updatedTasks.first().second.status)
    }

    @Test
    fun deleteTask_calls_delete() {
        val fake = fakeWith("Alpha")
        val vm = DashboardViewModel(provider(fake))

        vm.deleteTask(vm.uiState.items.first())

        assertEquals(listOf(1), fake.deletedIds)
    }

    @Test
    fun applyEnrichment_calls_apply() {
        val fake = fakeWith("Alpha")
        val vm = DashboardViewModel(provider(fake))

        vm.applyEnrichment()

        assertEquals(1, fake.enrichApplyCalls)
    }

    @Test
    fun visibleItems_filters_by_query_and_status() {
        val fake = FakeHubApi().apply {
            status = WorkstationStatus(
                ok = true,
                currentTasks = TaskListResponse(
                    available = true,
                    items = listOf(
                        task(1, "Alpha", status = "Todo"),
                        task(2, "Beta", status = "In Progress"),
                        task(3, "Alphabet", status = "Todo")
                    )
                )
            )
        }
        val vm = DashboardViewModel(provider(fake))

        vm.updateQuery("alph")
        assertEquals(listOf(1, 3), vm.visibleItems.map { it.id })

        vm.updateQuery("")
        vm.updateStatusFilter("In Progress")
        assertEquals(listOf(2), vm.visibleItems.map { it.id })
    }
}
