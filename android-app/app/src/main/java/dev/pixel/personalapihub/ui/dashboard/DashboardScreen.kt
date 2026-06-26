package dev.pixel.personalapihub.ui.dashboard

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Clear
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material.ExperimentalMaterialApi
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.SnackbarResult
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material.pullrefresh.PullRefreshIndicator
import androidx.compose.material.pullrefresh.pullRefresh
import androidx.compose.material.pullrefresh.rememberPullRefreshState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import dev.pixel.personalapihub.R
import dev.pixel.personalapihub.ui.components.AndroidPanel
import dev.pixel.personalapihub.ui.components.AuditFailuresPanel
import dev.pixel.personalapihub.ui.components.EnrichmentPanel
import dev.pixel.personalapihub.ui.components.OverviewMetrics
import dev.pixel.personalapihub.ui.components.PortsPanel
import dev.pixel.personalapihub.ui.components.StatusHero
import dev.pixel.personalapihub.ui.components.SwipeableTaskCard
import dev.pixel.personalapihub.ui.components.SystemPanel
import dev.pixel.personalapihub.ui.components.TaskSummaryPanel
import dev.pixel.personalapihub.data.model.Task
import dev.pixel.personalapihub.ui.theme.AccentWarn
import dev.pixel.personalapihub.ui.theme.Background
import dev.pixel.personalapihub.ui.theme.TextMuted
import dev.pixel.personalapihub.ui.theme.TextPrimary
import kotlinx.coroutines.launch
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

@OptIn(ExperimentalMaterial3Api::class, ExperimentalMaterialApi::class)
@Composable
fun DashboardScreen(
    viewModel: DashboardViewModel,
    onNavigateToSettings: () -> Unit,
    onNavigateToTask: (Int) -> Unit,
    onNewTask: () -> Unit
) {
    val state = viewModel.uiState
    val scrollBehavior = TopAppBarDefaults.pinnedScrollBehavior()
    val snackbarHostState = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()
    var pendingDelete by remember { mutableStateOf<Task?>(null) }
    val visible = viewModel.visibleItems

    val pullRefreshState = rememberPullRefreshState(
        refreshing = state.isLoading,
        onRefresh = { viewModel.load() }
    )

    LaunchedEffect(state.error) {
        state.error?.let { snackbarHostState.showSnackbar(it) }
    }

    Scaffold(
        modifier = Modifier.nestedScroll(scrollBehavior.nestedScrollConnection),
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text(stringResource(R.string.dashboard_title))
                        Text(
                            text = state.lastUpdated?.let { formatUpdatedTime(it) } ?: stringResource(R.string.loading),
                            style = MaterialTheme.typography.bodySmall,
                            color = TextMuted
                        )
                    }
                },
                actions = {
                    IconButton(onClick = { viewModel.load() }) {
                        Icon(Icons.Default.Refresh, contentDescription = stringResource(R.string.refresh))
                    }
                    IconButton(onClick = onNavigateToSettings) {
                        Icon(Icons.Default.Settings, contentDescription = stringResource(R.string.settings))
                    }
                },
                scrollBehavior = scrollBehavior,
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = Background,
                    titleContentColor = TextPrimary
                )
            )
        },
        floatingActionButton = {
            FloatingActionButton(onClick = onNewTask) {
                Icon(Icons.Default.Add, contentDescription = stringResource(R.string.new_task))
            }
        },
        snackbarHost = { SnackbarHost(snackbarHostState) },
        containerColor = Background
    ) { padding ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .pullRefresh(pullRefreshState)
        ) {
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                if (state.isStale) {
                    item {
                        Text(
                            text = state.lastUpdated?.let {
                                stringResource(R.string.offline_cached_at, it)
                            } ?: stringResource(R.string.offline_cached),
                            style = MaterialTheme.typography.bodySmall,
                            color = TextPrimary,
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(12.dp))
                                .background(AccentWarn.copy(alpha = 0.18f))
                                .padding(12.dp)
                        )
                    }
                }
                item {
                    StatusHero(
                        isOnline = state.isOnline,
                        summary = state.tasks
                    )
                }
                item {
                    OverviewMetrics(
                        isOnline = state.isOnline,
                        tasks = state.tasks,
                        ports = state.ports,
                        ai = state.status?.ai ?: dev.pixel.personalapihub.data.model.AiStatus()
                    )
                }
                item {
                    Text(
                        text = stringResource(R.string.open_tasks),
                        style = MaterialTheme.typography.titleMedium,
                        color = TextPrimary,
                        modifier = Modifier.padding(top = 8.dp, bottom = 4.dp)
                    )
                }
                if (state.items.isNotEmpty()) {
                    item {
                        TaskFilterBar(
                            query = viewModel.query,
                            onQueryChange = viewModel::updateQuery,
                            statusFilter = viewModel.statusFilter,
                            onStatusFilterChange = viewModel::updateStatusFilter
                        )
                    }
                }
                if (state.isLoading && state.items.isEmpty()) {
                    item {
                        Box(
                            modifier = Modifier.fillMaxWidth(),
                            contentAlignment = Alignment.Center
                        ) {
                            CircularProgressIndicator()
                        }
                    }
                }
                if (!state.isLoading && state.items.isEmpty()) {
                    item {
                        Text(
                            text = stringResource(R.string.no_open_tasks),
                            style = MaterialTheme.typography.bodyMedium,
                            color = TextPrimary.copy(alpha = 0.6f)
                        )
                    }
                } else if (!state.isLoading && visible.isEmpty()) {
                    item {
                        Text(
                            text = stringResource(R.string.no_matching_tasks),
                            style = MaterialTheme.typography.bodyMedium,
                            color = TextPrimary.copy(alpha = 0.6f)
                        )
                    }
                }
                items(visible, key = { it.id }) { task ->
                    SwipeableTaskCard(
                        task = task,
                        githubRepo = viewModel.githubRepo,
                        modifier = Modifier.fillMaxWidth(),
                        onClick = { onNavigateToTask(task.id) },
                        onComplete = {
                            viewModel.completeTask(task)
                            scope.launch {
                                val result = snackbarHostState.showSnackbar(
                                    message = task.name,
                                    actionLabel = "Undo"
                                )
                                if (result == SnackbarResult.ActionPerformed) {
                                    viewModel.reopenTask(task)
                                }
                            }
                        },
                        onRequestDelete = { pendingDelete = task }
                    )
                }

                state.status?.let { status ->
                    item { SystemPanel(device = status.device, runtime = status.runtime) }
                    item { PortsPanel(ports = state.ports) }
                    item { AndroidPanel(android = status.android) }
                    item { TaskSummaryPanel(summary = state.tasks) }
                    item {
                        EnrichmentPanel(
                            enrichment = state.enrichment,
                            onPreview = { viewModel.load() },
                            onApply = { viewModel.applyEnrichment() }
                        )
                    }
                    item { AuditFailuresPanel(audit = state.auditFailures) }
                }

                item { Spacer(modifier = Modifier.height(80.dp)) }
            }

            PullRefreshIndicator(
                refreshing = state.isLoading,
                state = pullRefreshState,
                modifier = Modifier.align(Alignment.TopCenter)
            )
        }

        pendingDelete?.let { task ->
            AlertDialog(
                onDismissRequest = { pendingDelete = null },
                title = { Text(stringResource(R.string.delete_task_title)) },
                text = { Text(stringResource(R.string.delete_task_message, task.name)) },
                confirmButton = {
                    TextButton(onClick = {
                        viewModel.deleteTask(task)
                        pendingDelete = null
                    }) {
                        Text(stringResource(R.string.delete), color = MaterialTheme.colorScheme.error)
                    }
                },
                dismissButton = {
                    TextButton(onClick = { pendingDelete = null }) {
                        Text(stringResource(R.string.cancel))
                    }
                }
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun TaskFilterBar(
    query: String,
    onQueryChange: (String) -> Unit,
    statusFilter: String?,
    onStatusFilterChange: (String?) -> Unit
) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedTextField(
            value = query,
            onValueChange = onQueryChange,
            placeholder = { Text(stringResource(R.string.search_tasks)) },
            leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
            trailingIcon = {
                if (query.isNotEmpty()) {
                    IconButton(onClick = { onQueryChange("") }) {
                        Icon(Icons.Default.Clear, contentDescription = stringResource(R.string.clear))
                    }
                }
            },
            singleLine = true,
            modifier = Modifier.fillMaxWidth()
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            val filters: List<Pair<String, String?>> = listOf(
                stringResource(R.string.filter_all) to null,
                stringResource(R.string.todo) to "Todo",
                stringResource(R.string.in_progress) to "In Progress"
            )
            filters.forEach { (label, value) ->
                FilterChip(
                    selected = statusFilter == value,
                    onClick = { onStatusFilterChange(value) },
                    label = { Text(label) }
                )
            }
        }
    }
}

private fun formatUpdatedTime(isoTime: String): String {
    return try {
        val instant = Instant.parse(isoTime)
        val formatter = DateTimeFormatter.ofPattern("HH:mm:ss").withZone(ZoneId.systemDefault())
        "Updated ${formatter.format(instant)}"
    } catch (_: Exception) {
        isoTime
    }
}
