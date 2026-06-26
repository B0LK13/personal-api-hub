package dev.pixel.personalapihub

import androidx.compose.runtime.Composable
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import dev.pixel.personalapihub.data.api.HubApiProvider
import dev.pixel.personalapihub.data.repository.SettingsRepository
import dev.pixel.personalapihub.ui.dashboard.DashboardScreen
import dev.pixel.personalapihub.ui.dashboard.DashboardViewModel
import dev.pixel.personalapihub.ui.settings.SettingsScreen
import dev.pixel.personalapihub.ui.settings.SettingsViewModel
import dev.pixel.personalapihub.ui.taskedit.TaskEditScreen
import dev.pixel.personalapihub.ui.taskedit.TaskEditViewModel

object Routes {
    const val DASHBOARD = "dashboard"
    const val SETTINGS = "settings"
    const val TASK_EDIT = "task/{taskId}"
    const val TASK_NEW = "task/new"

    fun taskEdit(taskId: Int) = "task/$taskId"
}

@Composable
fun PersonalApiHubApp() {
    val navController = rememberNavController()
    val app = LocalApplication.current
    val provider = app.hubApiProvider
    val settingsRepository = app.settingsRepository

    NavHost(navController = navController, startDestination = Routes.DASHBOARD) {
        composable(Routes.DASHBOARD) {
            val viewModel: DashboardViewModel = viewModel {
                DashboardViewModel(provider, settingsRepository)
            }
            DashboardScreen(
                viewModel = viewModel,
                onNavigateToSettings = { navController.navigate(Routes.SETTINGS) },
                onNavigateToTask = { taskId ->
                    navController.navigate(Routes.taskEdit(taskId))
                },
                onNewTask = { navController.navigate(Routes.TASK_NEW) }
            )
        }
        composable(Routes.SETTINGS) {
            val viewModel: SettingsViewModel = viewModel {
                SettingsViewModel(settingsRepository)
            }
            SettingsScreen(
                viewModel = viewModel,
                provider = provider,
                onBack = { navController.popBackStack() }
            )
        }
        composable(
            route = Routes.TASK_EDIT,
            arguments = listOf(navArgument("taskId") { type = NavType.IntType })
        ) { backStackEntry ->
            val taskId = backStackEntry.arguments?.getInt("taskId") ?: 0
            val viewModel: TaskEditViewModel = viewModel {
                TaskEditViewModel(provider)
            }
            TaskEditScreen(
                taskId = taskId,
                viewModel = viewModel,
                onSaved = { navController.popBackStack() },
                onCancel = { navController.popBackStack() }
            )
        }
        composable(Routes.TASK_NEW) {
            val viewModel: TaskEditViewModel = viewModel {
                TaskEditViewModel(provider)
            }
            TaskEditScreen(
                taskId = null,
                viewModel = viewModel,
                onSaved = { navController.popBackStack() },
                onCancel = { navController.popBackStack() }
            )
        }
    }
}
