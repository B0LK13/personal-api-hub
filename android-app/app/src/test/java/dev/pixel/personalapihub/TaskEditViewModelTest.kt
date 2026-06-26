package dev.pixel.personalapihub

import dev.pixel.personalapihub.data.api.HubApiProvider
import dev.pixel.personalapihub.data.model.TaskResponse
import dev.pixel.personalapihub.ui.taskedit.TaskEditViewModel
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class TaskEditViewModelTest {

    @get:Rule
    val mainDispatcherRule = MainDispatcherRule()

    private fun provider(fake: FakeHubApi): HubApiProvider =
        HubApiProvider("http://localhost").also { it.api = fake }

    @Test
    fun load_populates_fields_from_task() {
        val fake = FakeHubApi().apply {
            taskResponse = TaskResponse(
                ok = true,
                item = task(7, name = "Write tests", status = "In Progress", priority = "high")
            )
        }
        val vm = TaskEditViewModel(provider(fake))

        vm.load(7)

        assertEquals("Write tests", vm.uiState.name)
        assertEquals("In Progress", vm.uiState.status)
        assertEquals("high", vm.uiState.priority)
    }

    @Test
    fun save_new_task_calls_create() {
        val fake = FakeHubApi()
        val vm = TaskEditViewModel(provider(fake))
        var saved = false

        vm.updateName("Fresh task")
        vm.save(taskId = null) { saved = true }

        assertTrue(saved)
        assertEquals(1, fake.createdTasks.size)
        assertEquals("Fresh task", fake.createdTasks.first().name)
    }

    @Test
    fun save_existing_task_calls_update() {
        val fake = FakeHubApi().apply {
            taskResponse = TaskResponse(ok = true, item = task(3, name = "Old"))
        }
        val vm = TaskEditViewModel(provider(fake))

        vm.load(3)
        vm.updateName("Edited")
        vm.save(taskId = 3) {}

        assertEquals(1, fake.updatedTasks.size)
        assertEquals(3, fake.updatedTasks.first().first)
        assertEquals("Edited", fake.updatedTasks.first().second.name)
    }

    @Test
    fun delete_calls_delete() {
        val fake = FakeHubApi()
        val vm = TaskEditViewModel(provider(fake))
        var done = false

        vm.delete(taskId = 5) { done = true }

        assertTrue(done)
        assertEquals(listOf(5), fake.deletedIds)
    }
}
